from pathlib import Path

from actions import code_helper


def test_write_edit_run_build_require_confirmation(tmp_path):
    target = tmp_path / "sample.py"
    target.write_text("print('ok')", encoding="utf-8")

    assert "Confirmação explícita" in code_helper.code_helper({"action": "write", "description": "criar arquivo", "output_path": str(target)})
    assert "Confirmação explícita" in code_helper.code_helper({"action": "edit", "file_path": str(target), "description": "alterar arquivo"})
    assert "Confirmação explícita" in code_helper.code_helper({"action": "run", "file_path": str(target)})
    assert "Confirmação explícita" in code_helper.code_helper({"action": "build", "description": "criar script"})


def test_optimize_and_screen_debug_require_confirmation():
    assert "Confirmação explícita" in code_helper.code_helper({"action": "optimize", "code": "x = 1"})
    assert "Confirmação explícita" in code_helper.code_helper({"action": "screen_debug", "description": "analisar"})


def test_timeout_and_args_are_bounded():
    assert code_helper._normalize_timeout(-10) == 1
    assert code_helper._normalize_timeout(9999) == 120
    assert code_helper._normalize_timeout("invalido") == 30
    assert code_helper._normalize_args("--name Alice --count 2") == ["--name", "Alice", "--count", "2"]
    assert code_helper._normalize_args({"bad": "shape"}) == []


def test_save_file_creates_backup(tmp_path):
    target = tmp_path / "sample.py"
    target.write_text("old", encoding="utf-8")
    result = code_helper._save_file(target, "new")
    assert "Backup:" in result
    assert target.read_text(encoding="utf-8") == "new"
    assert target.with_name("sample.py.bak").read_text(encoding="utf-8") == "old"


def test_confirmed_run_uses_allowlisted_interpreter(tmp_path):
    target = tmp_path / "runner.py"
    target.write_text("import sys\nprint(sys.argv[1])", encoding="utf-8")
    result = code_helper.code_helper(
        {
            "action": "run",
            "file_path": str(target),
            "args": "Alice",
            "timeout": 5,
            "confirmed": True,
        }
    )
    assert "Alice" in result
