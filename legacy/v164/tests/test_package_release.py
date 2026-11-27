from pathlib import Path

import package_release


def test_package_keeps_memory_runtime_code():
    assert not package_release._excluded(package_release.ROOT / "memory" / "__init__.py")
    assert not package_release._excluded(package_release.ROOT / "memory" / "memory_manager.py")
    assert not package_release._excluded(package_release.ROOT / "memory" / "config_manager.py")


def test_package_excludes_memory_state_files():
    assert package_release._excluded(package_release.ROOT / "memory" / "long_term.json")
    assert package_release._excluded(package_release.ROOT / "memory" / "student_import_history.jsonl")
    assert package_release._excluded(package_release.ROOT / "config" / "api_keys.json")


def test_package_includes_new_v76_files():
    included = {path.relative_to(package_release.ROOT).as_posix() for path in package_release._iter_files()}
    assert "memory/memory_manager.py" in included
    assert "actions/income_advisor.py" in included
    assert "knowledge/income_finance.json" in included
    assert "tests/test_package_release.py" not in included
