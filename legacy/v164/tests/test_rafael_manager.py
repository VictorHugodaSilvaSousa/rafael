from config_helpers import point_config
import json


def test_manager_state_filters_unknown_workers(tmp_path):
    from rafael_manager import load_state, save_state

    state_path = tmp_path / "memory" / "rafael_manager_state.json"
    saved = save_state(
        {"disabled_workers": ["dashboard", "INVALID", "dashboard", "proactive"]},
        state_path,
    )

    assert saved == {"disabled_workers": ["dashboard", "proactive"]}
    assert load_state(state_path) == saved
    assert json.loads(state_path.read_text(encoding="utf-8")) == saved


def test_manager_environment_is_session_only(monkeypatch, tmp_path):
    from rafael_manager import build_core_environment

    monkeypatch.delenv("RAFAEL_MANAGER_ACTIVE", raising=False)
    monkeypatch.delenv("RAFAEL_DISABLED_WORKERS", raising=False)
    environment = build_core_environment({"disabled_workers": ["topic_monitor", "invalid"]})

    assert environment["RAFAEL_MANAGER_ACTIVE"] == "1"
    assert environment["RAFAEL_DISABLED_WORKERS"] == "topic_monitor"
    assert "api_keys.json" not in str(tmp_path)


def test_manager_module_toggle_is_deferred_to_next_session(tmp_path):
    from rafael_manager import load_state, set_module

    state_path = tmp_path / "state.json"
    ok, message = set_module("resource_monitor", True, state_path=state_path)
    assert ok is True
    assert "próxima inicialização" in message
    assert load_state(state_path)["disabled_workers"] == ["resource_monitor"]

    ok, _ = set_module("resource_monitor", False, state_path=state_path)
    assert ok is True
    assert load_state(state_path)["disabled_workers"] == []


def test_main_session_override_disables_only_selected_workers(monkeypatch, tmp_path):
    import main

    config = tmp_path / "api_keys.json"
    config.write_text(
        # auto_tune desligado: senão a RAM real da máquina (>= 88%) desliga os workers.
        '{"performance":{"auto_tune":false,"background_workers":{"dashboard":true,"proactive":true}}}',
        encoding="utf-8",
    )
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})
    monkeypatch.setenv("RAFAEL_DISABLED_WORKERS", "dashboard, unknown")

    options = main._runtime_options()

    assert options["dashboard"] is False
    assert options["proactive"] is True
    assert options["resource_monitor"] is False


def test_main_session_override_does_not_change_audio_contract(monkeypatch):
    import main

    import core.live_runtime_config as runtime

    names = ("PLAYBACK_BLOCK_SIZE", "PLAYBACK_QUEUE_MAX", "PLAYBACK_PREFILL_BYTES", "PLAYBACK_BUFFER_BYTES")
    before = {name: getattr(runtime, name) for name in names}
    monkeypatch.setenv("RAFAEL_DISABLED_WORKERS", "dashboard,resource_monitor")
    main._runtime_options()
    assert {name: getattr(main, name) for name in names} == before
    assert main.PLAYBACK_BLOCK_SIZE == 2048


def test_desktop_status_reports_missing_shortcut(tmp_path):
    from rafael_manager import desktop_status

    (tmp_path / "Desktop").mkdir()
    message = desktop_status(home=tmp_path)

    assert "ainda não foi criado" in message


def test_desktop_add_requires_explicit_confirmation(tmp_path):
    from rafael_manager import add_desktop_shortcut

    ok, message = add_desktop_shortcut(confirmed=False, home=tmp_path)

    assert ok is False
    assert "requires_confirmation" in message


def test_desktop_remove_requires_explicit_confirmation(tmp_path):
    from rafael_manager import remove_desktop_shortcut

    ok, message = remove_desktop_shortcut(confirmed=False, home=tmp_path)

    assert ok is False
    assert "requires_confirmation" in message


def test_desktop_add_is_windows_only_on_non_windows(tmp_path, monkeypatch):
    from rafael_manager import add_desktop_shortcut

    monkeypatch.setattr("rafael_manager.os.name", "posix")
    ok, message = add_desktop_shortcut(confirmed=True, home=tmp_path)

    assert ok is False
    assert "apenas no Windows" in message
