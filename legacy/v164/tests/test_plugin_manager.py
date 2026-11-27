from actions import plugin_manager as pm


def _write(path, text):
    path.write_text(text, encoding="utf-8")


def test_discovery_is_declarative_and_disabled_by_default(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "PLUGINS_DIR", tmp_path / "plugins")
    monkeypatch.setattr(pm, "STATE_PATH", tmp_path / "state.json")
    pm.PLUGINS_DIR.mkdir()
    _write(pm.PLUGINS_DIR / "hello.py", 'PLUGIN={"id":"hello_plugin","name":"Hello","tools":[{"name":"hello_plugin_greet","description":"x","parameters":{"type":"OBJECT","properties":{}}}]}\nraise RuntimeError("must not run")')
    item = pm.discover_plugins()["plugins"][0]
    assert item["status"] == "DESLIGADO"


def test_broken_and_conflicting_plugins_do_not_break_listing(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "PLUGINS_DIR", tmp_path / "plugins")
    monkeypatch.setattr(pm, "STATE_PATH", tmp_path / "state.json")
    pm.PLUGINS_DIR.mkdir()
    _write(pm.PLUGINS_DIR / "bad.py", "PLUGIN = {'id': 'rafael_command_center', 'tools': []}")
    item = pm.discover_plugins()["plugins"][0]
    assert item["status"] == "QUEBRADO"


def test_enable_requires_confirmation(tmp_path, monkeypatch):
    monkeypatch.setattr(pm, "PLUGINS_DIR", tmp_path / "plugins")
    monkeypatch.setattr(pm, "STATE_PATH", tmp_path / "state.json")
    pm.PLUGINS_DIR.mkdir()
    _write(pm.PLUGINS_DIR / "hello.py", 'PLUGIN={"id":"hello_plugin","tools":[{"name":"hello_plugin_greet","parameters":{"type":"OBJECT","properties":{}}}]}')
    assert not pm.set_plugin_enabled("hello_plugin", True, False)["ok"]
    assert pm.set_plugin_enabled("hello_plugin", True, True)["enabled"]
