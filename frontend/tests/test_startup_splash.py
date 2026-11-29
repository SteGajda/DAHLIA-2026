"""Splash closure must be harmless outside the packaged main application."""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dahlia.core.desktop_runtime import close_startup_splash


def test_source_mode_does_not_touch_a_splash(monkeypatch):
    close = Mock()
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setitem(sys.modules, "pyi_splash", SimpleNamespace(is_alive=lambda: True, close=close))
    close_startup_splash()
    close.assert_not_called()


def test_packaged_splash_closes_only_once(monkeypatch):
    alive = [True]

    def close():
        alive[0] = False

    close = Mock(side_effect=close)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setitem(sys.modules, "pyi_splash", SimpleNamespace(is_alive=lambda: alive[0], close=close))
    close_startup_splash()
    close_startup_splash()
    close.assert_called_once()


@pytest.mark.parametrize("error", [OSError("IPC unavailable"), RuntimeError("not initialized")])
def test_unavailable_splash_does_not_break_startup(monkeypatch, error):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setitem(sys.modules, "pyi_splash", SimpleNamespace(is_alive=lambda: True, close=Mock(side_effect=error)))
    close_startup_splash()


def test_missing_splash_module_is_allowed(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setitem(sys.modules, "pyi_splash", None)
    close_startup_splash()
