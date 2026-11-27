from pathlib import Path

from actions.light_automations import (
    clipboard_channel,
    cleanup_confirmed,
    dopamine_guard,
    inspect_cleanup,
    safe_orphan_scan,
    thermal_trend,
)


def test_clipboard_channels_are_local_and_separate():
    clipboard_channel("clear", "alpha")
    clipboard_channel("clear", "beta")
    assert clipboard_channel("set", "alpha", "um")['ok'] is True
    assert clipboard_channel("set", "beta", "dois")['ok'] is True
    assert clipboard_channel("get", "alpha")['text'] == "um"
    assert clipboard_channel("get", "beta")['text'] == "dois"


def test_dopamine_guard_is_advisory_only():
    result = dopamine_guard(scroll_events=60, threshold=60)
    assert result["triggered"] is True
    assert result["enforcement"] == "advisory_only"


def test_cleanup_is_dry_run_and_confirmation_protected(tmp_path: Path):
    old_file = tmp_path / "old.log"
    old_file.write_text("x", encoding="utf-8")
    report = inspect_cleanup([str(tmp_path)], older_days=1)
    assert report["dry_run"] is True
    assert old_file.exists()
    denied = cleanup_confirmed([str(tmp_path)], older_days=1, confirmed=False)
    assert denied["ok"] is False
    assert old_file.exists()


def test_orphan_scan_never_classifies_automatically(tmp_path: Path):
    result = safe_orphan_scan([str(tmp_path)])
    assert result["classification"] == "review_required"
    assert result["dry_run"] is True


def test_thermal_trend_has_bounded_sampling():
    result = thermal_trend(samples=2, interval_seconds=0.5)
    assert result["ok"] is True
    assert "supported" in result
