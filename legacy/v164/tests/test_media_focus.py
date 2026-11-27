from datetime import datetime
from unittest.mock import patch

from actions.media_focus import auto_brightness, media_focus


def test_brightness_schedule_day_evening_night():
    assert auto_brightness("status", now=datetime(2026, 8, 16, 12, 0))["schedule"] == (85, 6500)
    assert auto_brightness("status", now=datetime(2026, 8, 16, 19, 0))["schedule"] == (65, 4200)
    assert auto_brightness("status", now=datetime(2026, 8, 16, 23, 0))["schedule"] == (40, 3000)


def test_start_requires_confirmation():
    assert auto_brightness("start", confirmed=False)["error"] == "explicit_confirmation_required"
    assert media_focus("start", confirmed=False)["error"] == "explicit_confirmation_required"


def test_media_poll_requires_opt_in():
    result = media_focus("poll", confirmed=False)
    assert result["ok"] is False
    assert result["error"] == "media_focus_not_enabled"


def test_media_focus_transition_is_reversible():
    with patch("actions.media_focus.detect_fullscreen_media", side_effect=[
        {"supported": True, "fullscreen": True, "process": "vlc.exe"},
        {"supported": True, "fullscreen": False, "process": "explorer.exe"},
     ]), patch("actions.media_focus.focus_mode", return_value={"ok": True}) as focus, patch("actions.media_focus.detect_fullscreen_media") as detect_mock:
        assert media_focus("start", confirmed=True)["enabled"] is True
        # start performs a capability snapshot; reset the scripted poll sequence.
        detect_mock.side_effect = [
            {"supported": True, "fullscreen": True, "process": "vlc.exe"},
            {"supported": True, "fullscreen": False, "process": "explorer.exe"},
        ]
        entered = media_focus("poll")["event"]
        left = media_focus("poll")["event"]
        assert entered == "entered"
        assert left == "left"
        assert focus.call_count == 2
        assert media_focus("stop", confirmed=True)["enabled"] is False


def test_apply_without_start_is_safe():
    result = auto_brightness("apply")
    assert result["ok"] is False
    assert result["error"] == "auto_brightness_not_enabled"
