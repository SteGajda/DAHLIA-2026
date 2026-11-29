"""Profile, Login and Register screens."""

from __future__ import annotations

from typing import Any

from nicegui import ui

from dahlia.app.components.layout import sidebar_page
from dahlia.app.components.database_access import render_database_access


def is_wut_email(email: str) -> bool:
    """Return True if the email domain is pw.edu.pl or an official WUT subdomain."""
    if not email or "@" not in email:
        return False
    domain = email.strip().lower().split("@")[-1]
    return domain == "pw.edu.pl" or domain.endswith(".pw.edu.pl")


# Public render functions

def render_profile(controller: Any) -> None:
    """Landing screen for unauthenticated users: Log in / Register / offline."""
    with sidebar_page(controller, "profile", "Profile"):
        with ui.element("main").classes("dahlia-setup-main"):
            with ui.column().classes("dahlia-profile-card gap-0"):
                ui.label("Profile").classes("dahlia-title")
                ui.label(
                    "You can continue to use DAHLIA offline without an account. "
                    "An account is required for uploading results to the database."
                ).classes("text-sm dahlia-muted mb-6")
                ui.button(
                    "Log in",
                    on_click=controller.show_login,
                ).classes("dahlia-primary-btn w-full mb-3")
                ui.button(
                    "Register",
                    on_click=controller.show_register,
                ).classes("dahlia-secondary-btn w-full mb-3")
                ui.button(
                    "Continue offline",
                    on_click=lambda: controller.show_setup(reset_defaults=False),
                ).props("flat no-caps").classes("w-full text-sm mt-1").style(
                    "color: var(--dahlia-muted)"
                )


def render_login(controller: Any, error: str | None = None) -> None:
    """Log-in form screen."""
    with sidebar_page(controller, "profile", "Profile"):
        with ui.element("main").classes("dahlia-setup-main"):
            with ui.column().classes("dahlia-profile-card gap-0"):
                ui.button(
                    "← Back",
                    on_click=controller.show_profile,
                ).props("flat no-caps dense").classes(
                    "dahlia-back-link self-start mb-4"
                )
                ui.label("Log in").classes("dahlia-title")

                if error:
                    ui.label(error).classes("dahlia-error mb-4")

                with ui.column().classes("w-full gap-5"):
                    with ui.column().classes("w-full gap-0"):
                        ui.label("Email").classes("dahlia-field-label")
                        email_input = (
                            ui.input(placeholder="you@example.com")
                            .props("outlined dense type=email")
                            .classes("dahlia-field")
                        )
                    with ui.column().classes("w-full gap-0"):
                        ui.label("Password").classes("dahlia-field-label")
                        password_input = (
                            ui.input(placeholder="••••••••")
                            .props("outlined dense type=password")
                            .classes("dahlia-field")
                        )
                        with ui.row().classes("w-full justify-end mt-1"):
                            forgot_btn = ui.button(
                                "Forgot password?",
                                on_click=lambda: forgot_dialog.open(),
                            ).props("flat dense no-caps").classes("text-xs dahlia-link")

                forgot_dialog = ui.dialog()
                with forgot_dialog, ui.card().classes("dahlia-modal-card gap-3").style("min-width: 380px"):
                    ui.label("Reset password").classes("dahlia-modal-title")
                    ui.label(
                        "Enter your account email address and we will send you a password reset link."
                    ).classes("dahlia-modal-copy")
                    forgot_email = (
                        ui.input(placeholder="you@example.com")
                        .props("outlined dense type=email")
                        .classes("w-full dahlia-field")
                    )
                    forgot_status = ui.label("").classes("text-xs text-red-700 mt-1")
                    forgot_status.set_visibility(False)

                    async def submit_forgot() -> None:
                        forgot_status.set_visibility(False)
                        send_reset_btn.disable()
                        try:
                            ok, msg = await controller.do_forgot_password(str(forgot_email.value or ""))
                            if ok:
                                ui.notify(msg, type="positive", timeout=8000)
                                forgot_dialog.close()
                            else:
                                forgot_status.text = msg
                                forgot_status.set_visibility(True)
                        finally:
                            send_reset_btn.enable()

                    with ui.row().classes("w-full justify-end gap-2 mt-2"):
                        ui.button("Cancel", on_click=forgot_dialog.close).classes("dahlia-secondary-btn")
                        send_reset_btn = ui.button("Send reset link", on_click=submit_forgot).classes("dahlia-primary-btn")

                error_label = ui.label("").classes("text-xs text-red-700 mt-2")
                error_label.set_visibility(False)
                login_pending = False

                async def do_login() -> None:
                    nonlocal login_pending
                    if login_pending or login_button.is_deleted:
                        return
                    login_pending = True
                    login_button.disable()
                    login_button.props("loading")
                    try:
                        error_label.set_visibility(False)
                        msg = await controller.do_login(
                            email_input.value or "", password_input.value or ""
                        )
                        # Navigation may have removed this form while awaiting the API.
                        if login_button.is_deleted:
                            return
                        if msg:
                            error_label.set_text(msg)
                            error_label.set_visibility(True)
                        else:
                            controller.show_profile()
                    finally:
                        login_pending = False
                        if not login_button.is_deleted:
                            login_button.props(remove="loading")
                            login_button.enable()

                login_button = ui.button("Log in", on_click=do_login).classes(
                    "dahlia-primary-btn w-full mt-5"
                )


def render_register(controller: Any, error: str | None = None) -> None:
    """Registration form screen."""
    with sidebar_page(controller, "profile", "Profile"):
        with ui.element("main").classes("dahlia-setup-main"):
            with ui.column().classes("dahlia-profile-card gap-0"):
                ui.button(
                    "← Back",
                    on_click=controller.show_profile,
                ).props("flat no-caps dense").classes(
                    "dahlia-back-link self-start mb-4"
                )
                ui.label("Register").classes("dahlia-title")

                if error:
                    ui.label(error).classes("dahlia-error mb-4")

                with ui.column().classes("w-full gap-4"):
                    with ui.column().classes("w-full gap-0"):
                        ui.label("Email").classes("dahlia-field-label")
                        email_input = (
                            ui.input(placeholder="you@example.com")
                            .props("outlined dense type=email")
                            .classes("dahlia-field")
                        )
                    with ui.column().classes("w-full gap-0"):
                        ui.label("Username").classes("dahlia-field-label")
                        username_input = (
                            ui.input()
                            .props("outlined dense")
                            .classes("dahlia-field")
                        )
                    with ui.column().classes("w-full gap-0"):
                        ui.label("Password").classes("dahlia-field-label")
                        password_input = (
                            ui.input(placeholder="••••••••")
                            .props("outlined dense type=password")
                            .classes("dahlia-field")
                        )

                    affiliation_badge = ui.label(
                        "✓ Warsaw University of Technology affiliation detected"
                    ).classes("text-xs text-positive font-medium mb-1")
                    affiliation_badge.set_visibility(False)

                    with ui.column().classes("w-full gap-0") as index_container:
                        ui.label("Student index number (optional)").classes(
                            "dahlia-field-label"
                        )
                        index_input = (
                            ui.input(placeholder="e.g. 310123")
                            .props("outlined dense")
                            .classes("dahlia-field dahlia-mono")
                        )
                    index_container.set_visibility(False)

                    def on_email_change(event: Any) -> None:
                        is_pw = is_wut_email(str(event.value or ""))
                        affiliation_badge.set_visibility(is_pw)
                        index_container.set_visibility(is_pw)
                        if not is_pw:
                            index_input.value = ""

                    email_input.on_value_change(on_email_change)

                    consent_check = ui.checkbox(
                        "I agree that my experiment results may be stored and"
                        " processed for research purposes only."
                    ).classes("dahlia-checkbox-consent")

                error_label = ui.label("").classes("text-xs text-red-700 mt-2")
                error_label.set_visibility(False)

                async def submit_register() -> None:
                    await _do_register(
                        controller,
                        email_input,
                        username_input,
                        password_input,
                        index_input,
                        consent_check,
                        error_label,
                    )

                register_btn = ui.button(
                    "Register",
                    on_click=submit_register,
                ).classes("dahlia-primary-btn w-full mt-3")
                register_btn.disable()

                def toggle_consent(event: Any) -> None:
                    if event.value:
                        register_btn.enable()
                    else:
                        register_btn.disable()

                consent_check.on_value_change(toggle_consent)

                ui.label(
                    "Email verification required after registration."
                ).classes("text-xs text-center dahlia-muted mt-3")


def render_profile_view(controller: Any) -> None:
    """Profile screen for authenticated users."""
    user = controller.current_user
    assert user is not None
    local_count = len(controller.local_experiments)
    role_code = str(user.get("role", "USER")).upper()
    role_labels = {
        "USER": "User",
        "USER_PLUS": "User+",
        "RESEARCHER": "Researcher",
        "DEVELOPER": "Developer",
    }
    role_display = role_labels.get(role_code, role_code)
    sync_status = getattr(controller, "connection_label", "Online" if getattr(controller, "is_online", False) else "Offline mode")

    with sidebar_page(controller, "profile", "Profile"):
        with ui.element("main").classes("dahlia-setup-main"):
            with ui.column().classes("dahlia-profile-card gap-0"):
                ui.label("Profile").classes("dahlia-title")

                with ui.column().classes("w-full gap-3 mb-6"):
                    _info_row("Email", user["email"])
                    _info_row("Username", user["username"])
                    _info_row("Role", role_display)
                    if user.get("affiliated"):
                        _info_row(
                            "WUT affiliation",
                            f"Yes — index: {user.get('index_no') or '–'}",
                        )
                    _info_row("Local experiments", str(local_count))
                    controller._profile_connection_status = _info_row("Sync status", sync_status)
                    _info_row("Email verification", "Verified" if user.get("is_email_verified") else "Not verified")

                if not user.get("is_email_verified"):
                    ui.label(
                        "Verify your email before uploading experiments. "
                        "Open the verification link from your inbox, confirm it, "
                        "then check the status here."
                    ).classes("text-sm dahlia-muted mb-3")

                    async def send_verification() -> None:
                        send_button.disable()
                        try:
                            ok, message = await controller.resend_verification()
                            ui.notify(message, type="positive" if ok else "warning", timeout=6000)
                        finally:
                            send_button.enable()

                    async def check_verification() -> None:
                        check_button.disable()
                        try:
                            ok, message = await controller.refresh_verification_status()
                            ui.notify(message, type="positive" if ok else "warning", timeout=6000)
                        finally:
                            check_button.enable()
                        if ok:
                            controller.show_profile()

                    send_button = ui.button("Send verification email", on_click=send_verification).classes(
                        "dahlia-secondary-btn w-full mb-3"
                    )
                    check_button = ui.button("Check verification status", on_click=check_verification).classes(
                        "dahlia-secondary-btn w-full mb-3"
                    )

                # Upgrade options strictly one level higher:
                # USER -> USER_PLUS, USER_PLUS -> RESEARCHER
                if role_code == "USER":
                    async def on_request_user_plus() -> None:
                        ok, msg = await controller.request_role("USER_PLUS")
                        ui.notify(
                            msg,
                            type="positive" if ok else "warning",
                            timeout=4000,
                        )

                    ui.button(
                        "Request USER+ role",
                        on_click=on_request_user_plus,
                    ).props("outline no-caps").classes(
                        "dahlia-secondary-btn w-full mb-3"
                    )
                elif role_code == "USER_PLUS":
                    async def on_request_researcher() -> None:
                        ok, msg = await controller.request_role("RESEARCHER")
                        ui.notify(
                            msg,
                            type="positive" if ok else "warning",
                            timeout=4000,
                        )

                    ui.button(
                        "Request RESEARCHER role",
                        on_click=on_request_researcher,
                    ).props("outline no-caps").classes(
                        "dahlia-secondary-btn w-full mb-3"
                    )

                render_database_access(controller)

                ui.button(
                    "Log out",
                    on_click=controller.logout,
                ).classes("dahlia-danger-btn w-full")


# Private helpers

async def _do_register(
    controller: Any,
    email_input: Any,
    username_input: Any,
    password_input: Any,
    index_input: Any,
    consent_check: Any,
    error_label: Any,
) -> None:
    """Validate and submit the registration form to the backend."""
    error_label.set_visibility(False)
    email_val = str(email_input.value or "")
    msg = await controller.do_register(
        email=email_val,
        username=str(username_input.value or ""),
        password=str(password_input.value or ""),
        affiliated=is_wut_email(email_val),
        index_no=str(index_input.value or ""),
        agreed=bool(consent_check.value),
    )
    if msg:
        error_label.set_text(msg)
        error_label.set_visibility(True)
    else:
        ui.notify(
            getattr(controller, "registration_message", "Account created. Log in to verify your email."),
            type="positive" if getattr(controller, "registration_email_sent", False) else "warning",
            timeout=8000,
        )
        controller.show_login()


def _info_row(label: str, value: str) -> Any:
    """Render a single key–value info pair in the profile view."""
    with ui.row().classes("w-full items-baseline gap-3"):
        ui.label(f"{label}:").classes("dahlia-profile-info-label")
        return ui.label(value).classes("text-sm")
