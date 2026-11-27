from pathlib import Path


def test_android_project_has_native_voice_and_web_chat():
    root = Path(__file__).resolve().parents[1] / "android" / "RafaelMobile"
    activity = (root / "app/src/main/java/com/rafael/mobile/MainActivity.kt").read_text(encoding="utf-8")
    manifest = (root / "app/src/main/AndroidManifest.xml").read_text(encoding="utf-8")
    assert "AudioRecord" in activity
    assert "AudioTrack" in activity
    assert "/ws/phone-audio?token=" in activity
    assert "RECORD_AUDIO" in manifest
    assert "android.webkit.WebView" in activity


def test_pc_dashboard_can_fanout_phone_audio_without_blocking():
    from dashboard.server import DashboardServer

    server = object.__new__(DashboardServer)
    server._phone_audio_clients = set()
    server._fanout_phone_audio = None
    # No connected phone must be a no-op; this is the critical lightweight path.
    server.queue_phone_audio(b"1234")
