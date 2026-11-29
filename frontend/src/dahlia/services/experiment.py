"""Experiment preparation, background imputations, and metric calculation."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor, as_completed
import base64
import hashlib
import io
from dataclasses import dataclass, field
from decimal import Decimal
from importlib.metadata import PackageNotFoundError, version
from typing import Mapping

import math
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from dahlia.datasets import ExperimentSampler
from dahlia.imputation import (
    ClusterKNNImputer,
    ClusterMeanImputer,
    KNNImputer,
    MICEImputer,
    MeanImputer,
    RandomForestImputer,
)

from .config import DatasetConfig, METHOD_ORDER, TOTAL_STEPS
from .predefined_sets import CatalogDataset, PredefinedDraft
from .data import load_dataset
from .projection import compute_projection


@dataclass(slots=True)
class PreparedExperiment:
    config: DatasetConfig
    seed: int
    na_fraction: float
    projection_name: str
    original: pd.DataFrame
    incomplete: pd.DataFrame
    coordinates: pd.DataFrame
    removed_indices: np.ndarray
    annotation_indices: np.ndarray
    value_min: float
    value_max: float
    display_ticks: tuple[float, ...]
    answers: dict[int, float] = field(default_factory=dict)
    source_type: str = "SEEDED"
    predefined_set_id: int | None = None
    color_palette: str = "plasma"

    @property
    def current_step(self) -> int:
        return len(self.answers) + 1

    @property
    def is_complete(self) -> bool:
        return len(self.answers) == len(self.annotation_indices)

    @property
    def current_index(self) -> int:
        if self.is_complete:
            raise IndexError("The experiment has no remaining points.")
        return int(self.annotation_indices[len(self.answers)])


def precision_digits(precision: float) -> int:
    return max(0, -Decimal(str(precision)).as_tuple().exponent)


def build_storage_details(
    experiment: PreparedExperiment,
    algorithm_predictions: Mapping[str, pd.Series],
) -> dict:
    """Build a complete, finite JSON payload without persisting the dataframe.

    Point identifiers are the dataset's integer row indices. Annotation order
    is preserved separately by LocalStorage; all removed points are stored,
    including those that the human did not annotate.
    """
    annotations = [int(i) for i in experiment.annotation_indices]
    removed = [int(i) for i in experiment.removed_indices]
    if not annotations or len(set(annotations)) != len(annotations):
        raise ValueError("Annotation indices must be non-empty and unique.")
    if set(experiment.answers) != set(annotations):
        raise ValueError("Only fully annotated experiments can be saved.")
    if len(set(removed)) != len(removed) or not set(annotations).issubset(removed):
        raise ValueError("Removed indices must be unique and contain all annotations.")
    if not experiment.original.index.is_unique:
        raise ValueError("Dataset row indices must be unique.")

    def finite_values(values: pd.Series) -> dict[str, float]:
        if not values.index.is_unique:
            raise ValueError("Prediction indices must be unique.")
        ordered = values.reindex(removed)
        result = {str(i): float(ordered.loc[i]) for i in removed}
        if not all(math.isfinite(v) for v in result.values()):
            raise ValueError("True values and predictions must be finite for every removed point.")
        return result

    if not all(math.isfinite(float(v)) for v in experiment.answers.values()):
        raise ValueError("Human answers must be finite.")
    expected_methods = set(METHOD_ORDER[1:])
    if set(algorithm_predictions) != expected_methods:
        raise ValueError("Predictions from all six baseline methods are required.")
    cfg = experiment.config
    truth = finite_values(experiment.original[cfg.incomplete_column])
    predictions = {
        method: finite_values(algorithm_predictions[method])
        for method in METHOD_ORDER[1:]
    }
    try:
        app_version = version("dahlia")
    except PackageNotFoundError:
        app_version = "1.1.0"
    return {
        "app_version": app_version,
        "dataset_config": {
            "incomplete_column": cfg.incomplete_column,
            "target_column": cfg.target_column,
            "reference_columns": list(cfg.reference_columns),
            "categorical_columns": list(cfg.categorical_columns),
            "precision": cfg.precision,
            "number_of_clusters": cfg.number_of_clusters,
            "knn_number_of_neighbors": cfg.knn_number_of_neighbors,
        },
        "removed_indices": removed,
        "true_values": truth,
        "algorithm_predictions": predictions,
    }


def snap_value(
    value: float,
    minimum: float,
    maximum: float,
    precision: float,
) -> float:
    """Clamp and snap a value to the configured dataset precision."""
    clamped = min(max(float(value), minimum), maximum)
    steps = round((clamped - minimum) / precision)
    snapped = minimum + steps * precision
    return round(
        min(max(snapped, minimum), maximum),
        precision_digits(precision),
    )


def build_display_ticks(
    minimum: float,
    maximum: float,
    precision: float,
    max_labels: int = 9,
) -> tuple[float, ...]:
    """Return evenly spaced tick labels aligned to nice multiples of precision.

    Iterates over multipliers (1, 2, 5, 10, …) of *precision* and picks the
    smallest one whose tick count does not exceed *max_labels*.  This ensures
    the slider and the colorbar always show clean, evenly spaced labels.
    """
    digits = precision_digits(precision)
    span = round(maximum - minimum, digits + 4)
    if span <= 0:
        return (round(minimum, digits),)

    for multiplier in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        step = round(multiplier * precision, digits + 4)
        # First tick: smallest multiple of step that is >= minimum.
        first = math.ceil(round(minimum / step, 10)) * step
        first = round(first, digits)
        ticks: list[float] = []
        t = first
        while round(t, digits) <= round(maximum, digits) + 1e-9:
            ticks.append(round(t, digits))
            t = round(t + step, digits)
        if ticks and len(ticks) <= max_labels:
            return tuple(ticks)

    # Fallback: just the two endpoints.
    return (round(minimum, digits), round(maximum, digits))


def load_predefined_data(config: DatasetConfig, na_fraction: float, predefined_bundle: dict):
    """Verify CSV and complete definition without projecting or sampling."""
    content = base64.b64decode(predefined_bundle["csv_base64"], validate=True)
    if hashlib.sha256(content).hexdigest() != predefined_bundle["csv_sha256"]:
        raise ValueError("Dataset checksum validation failed.")
    original = pd.read_csv(io.BytesIO(content)).reset_index(drop=True)
    if len(original) != predefined_bundle["row_count"]:
        raise ValueError("Central dataset row count does not match the CSV.")
    expected = (config.incomplete_column, config.target_column, list(config.reference_columns),
                list(config.categorical_columns), config.precision)
    actual = tuple(predefined_bundle[key] for key in
                   ("imputed_column", "target_column", "reference_columns", "categorical_columns", "precision"))
    if expected != actual or config.name != predefined_bundle["dataset_name"] or na_fraction != predefined_bundle["na_fraction"]:
        raise ValueError("Central dataset configuration does not match the application's dataset settings.")
    required = set(config.numeric_model_columns) | set(config.categorical_columns)
    if config.target_column:
        required.add(config.target_column)
    if not required.issubset(original.columns) or original[list(config.numeric_model_columns)].isna().any().any():
        raise ValueError("Central dataset has missing columns or values.")
    draft = PredefinedDraft()
    dataset = CatalogDataset(predefined_bundle["dataset_id"], config.name, len(original))
    draft.load_definition(predefined_bundle, {dataset.dataset_id: dataset}, expected_id=predefined_bundle["predefined_set_id"])
    definition = draft.prepare_preview()
    removed = np.array(definition.removed_indices, dtype=int)
    annotations = np.array(definition.annotation_indices, dtype=int)
    return original, removed, annotations


def prepare_experiment(
    config: DatasetConfig,
    seed: int,
    na_fraction: float,
    projection_name: str,
    *,
    predefined_bundle: dict | None = None,
    color_palette: str = "plasma",
) -> PreparedExperiment:
    """Build all deterministic data needed by the active experiment screen."""
    if color_palette not in {"plasma", "purp"}:
        raise ValueError("Unknown color palette.")
    if predefined_bundle is None:
        original = load_dataset(config)
        removed, annotations = ExperimentSampler(seed).select_experiment_points(
            original, na_fraction=na_fraction, n_imputation_steps=TOTAL_STEPS,
        )
    else:
        seed = 0
        original, removed, annotations = load_predefined_data(config, na_fraction, predefined_bundle)

    incomplete = original.copy(deep=True)
    incomplete.loc[removed, config.incomplete_column] = np.nan

    observed = incomplete[config.incomplete_column].dropna()
    digits = precision_digits(config.precision)
    minimum = round(
        float(observed.min() - 3 * config.precision),
        digits,
    )
    maximum = round(
        float(observed.max() + 3 * config.precision),
        digits,
    )

    coordinates = compute_projection(
        original,
        config,
        projection_name,
        seed,
    )
    return PreparedExperiment(
        config=config,
        seed=seed,
        na_fraction=na_fraction,
        projection_name=projection_name,
        color_palette=color_palette,
        original=original,
        incomplete=incomplete,
        coordinates=coordinates,
        removed_indices=removed,
        annotation_indices=annotations,
        value_min=minimum,
        value_max=maximum,
        display_ticks=build_display_ticks(
            minimum,
            maximum,
            config.precision,
        ),
        source_type="PREDEFINED" if predefined_bundle is not None else "SEEDED",
        predefined_set_id=predefined_bundle["predefined_set_id"] if predefined_bundle is not None else None,
    )


def _method_factories(experiment: PreparedExperiment):
    cfg = experiment.config
    seed = experiment.seed
    return {
        "Mean": MeanImputer(),
        "Cluster Mean": ClusterMeanImputer(
            n_clusters=cfg.number_of_clusters,
            random_state=seed,
        ),
        "KNN": KNNImputer(n_neighbors=cfg.knn_number_of_neighbors),
        "Cluster KNN": ClusterKNNImputer(
            n_clusters=cfg.number_of_clusters,
            n_neighbors=cfg.knn_number_of_neighbors,
            random_state=seed,
        ),
        "Random Forest": RandomForestImputer(random_state=seed),
        "MICE": MICEImputer(random_state=seed),
    }


def calculate_algorithm_predictions(
    experiment: PreparedExperiment,
) -> dict[str, pd.Series]:
    """Impute all missing points with all six baseline methods."""
    frame = experiment.incomplete.loc[
        :,
        experiment.config.numeric_model_columns,
    ]
    target = experiment.config.incomplete_column
    methods = _method_factories(experiment)
    predictions: dict[str, pd.Series] = {}

    with ThreadPoolExecutor(
        max_workers=len(methods),
        thread_name_prefix="dahlia-imputer",
    ) as pool:
        pending = {
            pool.submit(imputer.fit_transform, frame): name
            for name, imputer in methods.items()
        }
        for future in as_completed(pending):
            name = pending[future]
            transformed = future.result()
            if transformed[target].isna().any():
                raise RuntimeError(f"{name} returned missing values.")
            predictions[name] = transformed.loc[
                experiment.removed_indices,
                target,
            ].copy()

    return predictions


_BACKGROUND_EXECUTOR = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="dahlia-baselines",
)


def start_algorithm_predictions(
    experiment: PreparedExperiment,
) -> Future[dict[str, pd.Series]]:
    """Start baseline calculations while the annotator works."""
    return _BACKGROUND_EXECUTOR.submit(
        calculate_algorithm_predictions,
        experiment,
    )


def calculate_results(
    experiment: PreparedExperiment,
    algorithm_predictions: Mapping[str, pd.Series],
) -> pd.DataFrame:
    """Compare the annotator and methods on exactly the same 15 points."""
    annotation_indices = [int(index) for index in experiment.annotation_indices]
    if set(experiment.answers) != set(annotation_indices):
        raise ValueError(
            "All 15 annotation values must be confirmed before calculating results."
        )

    target = experiment.config.incomplete_column
    truth = experiment.original.loc[
        annotation_indices,
        target,
    ].to_numpy(dtype=float)
    rows: list[dict[str, float | str]] = []

    annotator = np.asarray(
        [experiment.answers[index] for index in annotation_indices],
        dtype=float,
    )
    rows.append(
        {
            "Method": "Annotator",
            "MAE": mean_absolute_error(truth, annotator),
            "RMSE": root_mean_squared_error(truth, annotator),
        }
    )

    for method in METHOD_ORDER[1:]:
        if method not in algorithm_predictions:
            raise KeyError(f"Missing predictions for method: {method}")
        predicted = algorithm_predictions[method].reindex(
            annotation_indices
        ).to_numpy(dtype=float)
        rows.append(
            {
                "Method": method,
                "MAE": mean_absolute_error(truth, predicted),
                "RMSE": root_mean_squared_error(truth, predicted),
            }
        )

    return pd.DataFrame(rows, columns=["Method", "MAE", "RMSE"])
