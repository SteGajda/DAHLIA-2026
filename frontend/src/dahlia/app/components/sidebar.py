"""Shared sidebar navigation component."""

from __future__ import annotations

from typing import Any

from nicegui import app, ui

from dahlia.services.config import APP_VERSION
from dahlia.services.predefined_sets import can_manage_predefined_sets


def _open_exit_dialog() -> None:
    """Show a confirmation dialog to safely shut down the desktop application."""
    dialog = ui.dialog()
    with dialog, ui.card().classes("dahlia-modal-card gap-3"):
        ui.label("Exit DAHLIA?").classes("dahlia-modal-title")
        ui.label("Are you sure you want to close the application?").classes(
            "dahlia-modal-copy"
        )
        with ui.row().classes("w-full justify-end gap-2 mt-2"):
            ui.button("Cancel", on_click=dialog.close).classes("dahlia-secondary-btn")
            ui.button("Exit", on_click=lambda: app.shutdown()).classes("dahlia-danger-btn")
    dialog.open()


def _format_status_badge(is_online: bool, *, checking: bool = False) -> str:
    """Format connection status badge HTML."""
    if checking:
        return '<span class="dahlia-status-badge dahlia-status-offline">Checking...</span>'
    if is_online:
        return '<span class="dahlia-status-badge dahlia-status-online">Online</span>'
    return '<span class="dahlia-status-badge dahlia-status-offline">Offline mode</span>'


def render_sidebar(controller: Any, active: str) -> None:
    """Render the left sidebar with brand, navigation and connection status.

    Parameters
    ----------
    controller:
        Application controller used for navigation callbacks.
    active:
        Key of the currently active screen.  Valid values: ``"setup"``,
        ``"my_results"``, ``"profile"``.  Login and register sub-screens
        pass ``"profile"`` to keep that item highlighted.
    """
    with ui.column().classes("dahlia-sidebar gap-0"):
        # Branding + connection status
        with ui.column().classes("dahlia-sidebar-top gap-1"):
            with ui.row().classes("items-baseline gap-2"):
                ui.label("DAHLIA").classes("dahlia-brand")
                ui.label(APP_VERSION).classes("dahlia-version")
            is_online = bool(getattr(controller, "is_online", False))
            status_badge = ui.html(_format_status_badge(
                is_online, checking=getattr(controller, "connection_label", "") == "Checking...",
            ), sanitize=False)
            controller._status_badge = status_badge



        # Main navigation
        with ui.column().classes("dahlia-sidebar-nav gap-0"):
            _nav_item(
                icon="science",
                label="Experiment Setup",
                is_active=(active == "setup"),
                on_click=lambda: controller.show_setup(reset_defaults=False),
            )
            _nav_item(
                icon="bar_chart",
                label="My Results",
                is_active=(active == "my_results"),
                on_click=controller.show_my_results,
            )
            if can_manage_predefined_sets(controller.current_user):
                _nav_item(
                    icon="playlist_add",
                    label="Predefined Sets",
                    is_active=(active == "predefined_sets"),
                    on_click=controller.show_predefined_sets,
                )
            if controller.current_user and controller.current_user.get("role") == "DEVELOPER":
                _nav_item(
                    icon="admin_panel_settings",
                    label="Admin Panel",
                    is_active=(active == "admin"),
                    on_click=controller.show_admin,
                )

        # Profile & Exit
        with ui.column().classes("dahlia-sidebar-bottom gap-0"):
            _nav_item(
                icon="person",
                label="Profile",
                is_active=(active == "profile"),
                on_click=controller.show_profile,
            )
            _nav_item(
                icon="power_settings_new",
                label="Exit Application",
                is_active=False,
                on_click=_open_exit_dialog,
            )


def _nav_item(
    icon: str,
    label: str,
    *,
    is_active: bool,
    on_click: Any,
) -> None:
    """Render a single sidebar navigation button with icon and label."""
    extra = "active" if is_active else ""
    with ui.button(on_click=on_click).props("flat no-caps").classes(
        f"dahlia-nav-item {extra}"
    ):
        ui.icon(icon)
        ui.label(label).classes("text-sm")
