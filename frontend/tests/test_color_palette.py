"""Palettes belong to executions; preserve points, historical payloads and CSV data."""
import asyncio
import sqlite3
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from plotly.colors import sequential

from dahlia.app.components.chart import PLASMA_FIGMA, build_experiment_figure
from dahlia.app.controller import AppController
from dahlia.services.config import IRIS_CONFIG
from dahlia.services.experiment import prepare_experiment
from dahlia.services.local_storage import LocalStorage
from test_complete_local_payload import controller_for
from test_predefined_execution import bundle, controller


@pytest.mark.parametrize('projection', ['pca', 'tsne', 'umap'])
@pytest.mark.parametrize('predefined', [False, True])
def test_palette_preserves_sample_and_projection_and_colors_all_steps(projection, predefined):
    # Avoid six expensive projection runs; assert its inputs are identical instead.
    coordinates = pd.DataFrame(np.arange(300).reshape(150, 2), columns=['x', 'y'])
    kwargs = {'predefined_bundle': bundle()} if predefined else {}
    with patch('dahlia.services.experiment.compute_projection', return_value=coordinates) as compute:
        plasma = prepare_experiment(IRIS_CONFIG, 42, 0.2, projection, **kwargs)
        purp = prepare_experiment(IRIS_CONFIG, 42, 0.2, projection, color_palette='purp', **kwargs)
    assert plasma.color_palette == 'plasma' and purp.color_palette == 'purp'
    pd.testing.assert_frame_equal(compute.call_args_list[0].args[0], compute.call_args_list[1].args[0])
    assert compute.call_args_list[0].args[1:] == compute.call_args_list[1].args[1:]
    assert plasma.annotation_indices.tolist() == purp.annotation_indices.tolist()
    assert plasma.removed_indices.tolist() == purp.removed_indices.tolist()
    assert list(build_experiment_figure(plasma, 5).data[0].marker.colorscale) == [tuple(x) for x in PLASMA_FIGMA]
    for index in purp.annotation_indices:
        fig = build_experiment_figure(purp, 5)
        assert fig.data[0].marker.colorscale == fig.data[1].marker.colorscale
        assert [entry[1] for entry in fig.data[0].marker.colorscale] == sequential.Purp
        assert fig.data[0].marker.cmin == fig.data[1].marker.cmin
        assert fig.data[0].marker.cmax == fig.data[1].marker.cmax
        purp.answers[int(index)] = 5


@pytest.mark.parametrize('mode', ['SEEDED', 'PREDEFINED'])
def test_setup_palette_is_snapshotted_before_loading_a_set(mode):
    ctrl = controller(bundle())
    ctrl.color_palette = 'purp'
    ctrl.experiment_source = mode
    ctrl.setup_elements['source_toggle'].value = mode
    ctrl.set_seed_text = lambda value: AppController.set_seed_text(ctrl, value)
    async def load(_):
        ctrl.color_palette = 'plasma'  # a later setup value cannot change the pending execution
        from dahlia.core.api_client import ApiResult
        return ApiResult(success=True, data=bundle())
    ctrl.api_client.get_execution_set.side_effect = load
    with patch('dahlia.app.controller.start_algorithm_predictions', return_value='future'):
        asyncio.run(AppController.start_experiment(ctrl))
    ctrl.show_experiment.assert_called_once()
    assert ctrl.experiment.color_palette == 'purp'


def test_palette_survives_sqlite_restart_and_both_csv_exports(tmp_path, monkeypatch):
    path = tmp_path / 'local.db'
    ctrl = controller_for(LocalStorage(path))
    ctrl.experiment.color_palette = 'purp'
    ctrl.color_palette = 'plasma'  # saving uses execution state, never current setup
    ctrl._save_current_experiment()
    ctrl.local_experiments = LocalStorage(path).get_experiments()
    assert ctrl.local_experiments[0]['payload']['color_palette'] == 'purp'
    monkeypatch.setattr('dahlia.app.controller.Path.home', lambda: tmp_path)
    with patch('dahlia.app.controller.ui.notify'):
        ctrl.export_local_csv_metrics()
        ctrl.export_local_csv_answers()
    for file in (tmp_path / 'Downloads').glob('*.csv'):
        assert set(pd.read_csv(file)['color_palette']) == {'purp'}
    assert len(list((tmp_path / 'Downloads').glob('*.csv'))) == 2


def test_legacy_csv_uses_plasma_without_rewriting_sqlite(tmp_path, monkeypatch):
    path = tmp_path / 'old.db'
    ctrl = controller_for(LocalStorage(path))
    ctrl.storage.save_experiment(dataset_name='iris', seed=42, na_fraction=0.2,
        projection='pca', results_df=ctrl.results, answers={1: 5}, annotation_indices=[1])
    with sqlite3.connect(path) as db:
        before = db.execute('SELECT payload_json FROM local_experiments').fetchone()[0]
    ctrl.local_experiments = LocalStorage(path).get_experiments()
    monkeypatch.setattr('dahlia.app.controller.Path.home', lambda: tmp_path)
    with patch('dahlia.app.controller.ui.notify'):
        ctrl.export_local_csv_metrics()
        ctrl.export_local_csv_answers()
    for file in (tmp_path / 'Downloads').glob('*.csv'):
        assert set(pd.read_csv(file)['color_palette']) == {'plasma'}
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT payload_json FROM local_experiments').fetchone()[0] == before


def test_invalid_palette_is_rejected_before_preparation():
    with pytest.raises(ValueError, match='palette'):
        prepare_experiment(IRIS_CONFIG, 42, 0.2, 'pca', color_palette='unknown')
