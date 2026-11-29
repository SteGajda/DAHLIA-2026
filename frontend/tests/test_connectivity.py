"""Connection monitoring must not interfere with experiments or manual uploads."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from nicegui import Client, ui
from nicegui.page import page

from dahlia.app.controller import AppController
from dahlia.core.api_client import ApiClient, ApiResult
from dahlia.services.local_storage import LocalStorage


@pytest.fixture
def controller():
    with patch("dahlia.app.controller.context") as context:
        context.client = None
        return AppController(MagicMock(), storage=LocalStorage(":memory:"))


def test_initial_status_is_unknown_until_first_check(controller):
    assert controller.connection_label == "Checking..."
    assert not controller.is_online


def test_disconnect_and_recovery_preserve_experiment_and_do_not_upload(controller):
    async def run():
        experiment = SimpleNamespace(answers={7: 3.5})
        account = {"user_id": 12}
        controller.experiment = experiment
        controller.current_user = account
        controller.sync_local_experiments = AsyncMock()
        controller.api_client.auto_login = AsyncMock()
        controller.api_client.check_health = AsyncMock(side_effect=[
            ApiResult(success=True), ApiResult(success=False, is_offline=True),
            ApiResult(success=False, status_code=503), ApiResult(success=True),
        ])
        for expected in (True, False, False, True):
            await controller.refresh_connection()
            assert controller.is_online is expected
            assert controller.connection_label == ("Online" if expected else "Offline")
            assert controller.experiment is experiment
            assert experiment.answers == {7: 3.5}
            assert controller.current_user is account
        controller.sync_local_experiments.assert_not_awaited()
        controller.api_client.auto_login.assert_not_awaited()
    asyncio.run(run())


def test_health_checks_do_not_overlap_or_block_the_event_loop(controller):
    async def run():
        started, finish = asyncio.Event(), asyncio.Event()

        async def delayed():
            started.set()
            await finish.wait()
            return ApiResult(success=True)

        controller.api_client.check_health = AsyncMock(side_effect=delayed)
        first = asyncio.create_task(controller.refresh_connection())
        await started.wait()
        await controller.refresh_connection()
        controller.api_client.check_health.assert_awaited_once()
        assert not first.done()
        finish.set()
        await first
        assert controller.is_online
    asyncio.run(run())


@pytest.mark.parametrize("probe_online, newer_online", [(False, True), (True, False)])
def test_older_probe_cannot_override_newer_api_result(controller, probe_online, newer_online):
    async def run():
        started, finish = asyncio.Event(), asyncio.Event()

        async def delayed():
            started.set()
            await finish.wait()
            return ApiResult(success=probe_online)

        controller.is_online = newer_online
        controller.api_client.check_health = AsyncMock(side_effect=delayed)
        task = asyncio.create_task(controller.refresh_connection())
        await started.wait()
        # A newer request matters even if the boolean status has not changed.
        controller.is_online = newer_online
        finish.set()
        await task
        assert controller.is_online is newer_online
    asyncio.run(run())


def test_unresponsive_probe_has_total_deadline_and_can_recover(controller):
    async def run():
        async def unresponsive():
            await asyncio.Event().wait()

        controller.is_online = True
        controller.api_client.check_health = AsyncMock(side_effect=unresponsive)
        loop = asyncio.get_running_loop()
        start = loop.time()
        await asyncio.wait_for(controller.refresh_connection(), timeout=5)
        assert loop.time() - start >= 2.8
        assert not controller.is_online
        controller.api_client.check_health = AsyncMock(return_value=ApiResult(success=True))
        await controller.refresh_connection()
        assert controller.is_online
    asyncio.run(run())


def test_probe_exception_is_offline_and_next_probe_can_succeed(controller):
    async def run():
        controller.api_client.check_health = AsyncMock(side_effect=[
            RuntimeError("test failure"), ApiResult(success=True),
        ])
        await controller.refresh_connection()
        assert controller.connection_label == "Offline"
        await controller.refresh_connection()
        assert controller.is_online
    asyncio.run(run())


def test_probe_cancellation_does_not_leave_monitor_locked(controller):
    async def run():
        started = asyncio.Event()

        async def unresponsive():
            started.set()
            await asyncio.Event().wait()

        controller.api_client.check_health = AsyncMock(side_effect=unresponsive)
        task = asyncio.create_task(controller.refresh_connection())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        controller.api_client.check_health = AsyncMock(return_value=ApiResult(success=True))
        await controller.refresh_connection()
        assert controller.is_online
    asyncio.run(run())


def test_status_updates_live_labels_and_skips_deleted_widgets(controller):
    badge = SimpleNamespace(is_deleted=False, content="")
    label = SimpleNamespace(is_deleted=False, text="Checking...", set_text=MagicMock())
    controller._status_badge = badge
    controller._profile_connection_status = label
    controller.is_online = True
    assert ">Online<" in badge.content
    label.set_text.assert_called_once_with("Online")
    badge.is_deleted = label.is_deleted = True
    label.set_text.reset_mock()
    controller.is_online = False
    assert ">Online<" in badge.content
    label.set_text.assert_not_called()


def test_connection_timer_survives_navigation_and_is_deleted_with_client():
    # Create real NiceGUI elements without starting server/background tasks.
    with patch("nicegui.background_tasks.create_or_defer", side_effect=lambda coroutine, **kwargs: coroutine.close()):
        client = Client(page("/connection-monitor-test"))
        try:
            with client:
                root = ui.column()
                with root:
                    controller = AppController(root, storage=LocalStorage(":memory:"))
                timer = controller._connection_timer
                assert timer.parent_slot.parent is client.content
                assert timer.interval == 10
                controller._clear()
                assert not timer.is_deleted
        finally:
            client.delete()
        assert timer.is_deleted


def test_existing_api_client_rejects_non_dahlia_health_response():
    import httpx

    async def run():
        client = ApiClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"unexpected": True})))
        assert not (await client.check_health()).success
    asyncio.run(run())


def test_badge_and_profile_use_identical_offline_wording(controller):
    from dahlia.app.components.sidebar import _format_status_badge
    controller.is_online = False
    assert controller.connection_label == "Offline"
    assert ">Offline<" in _format_status_badge(False)
    assert "Offline mode" not in _format_status_badge(False)
