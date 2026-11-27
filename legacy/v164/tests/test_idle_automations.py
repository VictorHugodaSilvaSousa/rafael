from __future__ import annotations

from pathlib import Path

import pytest

from actions import idle_automations as idle


@pytest.fixture()
def isolated_idle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(idle, "_STATE_PATH", tmp_path / "idle_state.json")
    monkeypatch.setattr(idle, "_REPORTS_DIR", tmp_path / "reports")
    return tmp_path


def test_idle_automations_start_disabled(isolated_idle: Path):
    outcome = idle.idle_automation_control("status")

    assert outcome["ok"] is True
    assert outcome["state"]["enabled"] is False
    assert outcome["state"]["auto_duplicate_audit"] is False


def test_persistent_idle_automation_changes_require_confirmation(isolated_idle: Path):
    start = idle.idle_automation_control("start", confirmed=False)
    configure = idle.idle_automation_control("configure", confirmed=False)

    assert start["requires_confirmation"] is True
    assert configure["requires_confirmation"] is True
    assert idle.load_state()["enabled"] is False


def test_duplicate_audit_reports_equal_files_without_deleting_them(isolated_idle: Path):
    project = isolated_idle / "project"
    project.mkdir()
    first = project / "first.txt"
    second = project / "second.txt"
    first.write_text("conteúdo igual", encoding="utf-8")
    second.write_text("conteúdo igual", encoding="utf-8")

    report = idle.audit_duplicate_files([str(project)], max_files=100)

    assert report["ok"] is True
    assert len(report["groups"]) == 1
    assert first.exists() and second.exists()
    assert report["deletion_performed"] is False


def test_cache_purge_needs_confirmation_before_touching_cache(isolated_idle: Path, monkeypatch: pytest.MonkeyPatch):
    cache = isolated_idle / "Cache"
    cache.mkdir()
    cached_file = cache / "temporary.bin"
    cached_file.write_bytes(b"x")
    monkeypatch.setattr(idle, "_cache_targets", lambda: [("Teste", cache)])

    result = idle.purge_browser_caches(confirmed=False)

    assert result["requires_confirmation"] is True
    assert cached_file.exists()


def test_email_subject_classification_never_accesses_inbox_or_creates_drafts(isolated_idle: Path):
    result = idle.classify_email_subjects(["URGENTE: prazo do trabalho", "Fatura disponível"])

    assert result["ok"] is True
    assert result["inbox_accessed"] is False
    assert result["drafts_created"] is False
    assert result["groups"]["urgente"] == ["URGENTE: prazo do trabalho"]


def test_idle_cycle_does_nothing_when_feature_is_disabled(isolated_idle: Path):
    alerts: list[tuple[str, str]] = []

    outcome = idle.run_idle_cycle(lambda kind, message, _details=None: alerts.append((kind, message)))

    assert outcome["ok"] is True
    assert outcome["active"] is False
    assert alerts == []


def test_screen_dashboard_payload_is_available_for_the_idle_panel(isolated_idle: Path):
    payload = idle.screen_dashboard_payload()

    assert payload["ok"] is True
    assert "cpu_percent" in payload
    assert "memory_percent" in payload


def test_configuration_uses_named_roots_and_threshold_arguments(isolated_idle: Path):
    root = isolated_idle / "documents"
    root.mkdir()

    result = idle.idle_automation_control(
        "configure",
        confirmed=True,
        roots=[str(root)],
        idle_threshold_seconds=900,
    )

    assert result["ok"] is True
    assert result["state"]["duplicate_roots"] == [str(root.resolve())]
    assert result["state"]["idle_threshold_seconds"] == 900


def test_resource_candidates_only_propose_actions(isolated_idle: Path, monkeypatch: pytest.MonkeyPatch):
    class _Memory:
        rss = 1024

    class _Process:
        info = {"pid": 42, "name": "steam.exe", "memory_info": _Memory(), "status": "sleeping"}

    monkeypatch.setattr(idle.psutil, "process_iter", lambda _attrs: [_Process()])
    result = idle.resource_candidates()

    assert result["ok"] is True
    assert result["candidates"][0]["pid"] == 42
    assert "não encerrou" in result["message"]
