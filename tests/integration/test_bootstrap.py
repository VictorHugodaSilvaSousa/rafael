from __future__ import annotations

import asyncio
import threading

import pytest

from rafael.bootstrap import build_context
from rafael.config.settings import Settings
from rafael.main import main


async def test_context_starts_and_shuts_down_cleanly(settings: Settings) -> None:
    ctx = build_context(settings, configure_logs=False)
    async with ctx.lifecycle:
        assert ctx.db.path.exists()
        assert not await ctx.sessions.is_initialized()
        ctx.supervisor.spawn("sleeper", lambda: asyncio.sleep(3600))
    assert ctx.supervisor.active_tasks == ()
    assert not any(t.name.startswith("rafael-db") for t in threading.enumerate())
    assert not [t for t in asyncio.all_tasks() if t.get_name().startswith("rafael:")]


async def test_data_lives_only_in_configured_dir(settings: Settings) -> None:
    ctx = build_context(settings, configure_logs=False)
    async with ctx.lifecycle:
        pass
    assert ctx.db.path.parent == settings.data_dir


def test_cli_init_and_check(settings: Settings, monkeypatch: pytest.MonkeyPatch,
                            capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("RAFAEL_DATA_DIR", str(settings.data_dir))
    assert main(["init"]) == 0
    first = capsys.readouterr().out
    assert "Segredo de login" in first
    assert main(["init"]) == 0
    assert "já inicializado" in capsys.readouterr().out
    assert main(["check"]) == 0
    out = capsys.readouterr().out
    assert "http://127.0.0.1:8765" in out
    assert "login criado:   sim" in out


def test_cli_reports_config_error_without_traceback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("RAFAEL_HOST", "0.0.0.0")
    assert main(["check"]) == 2
    err = capsys.readouterr().err
    assert "ALLOW_LAN" in err
    assert "Traceback" not in err
