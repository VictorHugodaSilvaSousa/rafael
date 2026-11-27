from actions import file_controller


def test_mutating_file_actions_require_confirmation():
    actions = [
        "create_file",
        "create_folder",
        "delete",
        "move",
        "copy",
        "rename",
        "write",
        "organize_desktop",
    ]
    for action in actions:
        result = file_controller.file_controller({"action": action})
        assert "Confirmação explícita" in result


def test_read_only_file_actions_remain_available(tmp_path, monkeypatch):
    monkeypatch.setattr(file_controller, "_SAFE_ROOTS", [tmp_path])
    target = tmp_path / "sample.txt"
    target.write_text("Alice", encoding="utf-8")
    assert "Alice" in file_controller.file_controller(
        {"action": "read", "path": str(target)}
    )
    assert "sample.txt" in file_controller.file_controller(
        {"action": "list", "path": str(tmp_path)}
    )


def test_confirmed_file_write_is_allowlisted(tmp_path, monkeypatch):
    monkeypatch.setattr(file_controller, "_SAFE_ROOTS", [tmp_path])
    result = file_controller.file_controller(
        {
            "action": "create_file",
            "path": str(tmp_path),
            "name": "created.txt",
            "content": "ok",
            "confirmed": True,
        }
    )
    assert "created.txt" in result
    assert (tmp_path / "created.txt").read_text(encoding="utf-8") == "ok"


def test_file_controller_catalog_documents_confirmation():
    from pathlib import Path

    from config_helpers import runtime_source

    source = runtime_source(Path(__file__).resolve().parents[1])
    block = source[source.index('"name": "file_controller"'):source.index('"name": "desktop_control"')]
    assert '"confirmed"' in block
    assert "confirmed=true" in block
