from config_helpers import point_config
import main


def test_live_speech_style_defaults_to_slow_language():
    style = main._voice_style_for_pace("slow")
    assert "slower than normal" in style
    assert "15 percent" in style
    assert "specific actor" in style


def test_live_speech_style_accepts_only_known_paces():
    assert "natural" in main._voice_style_for_pace("normal")
    assert "efficient" in main._voice_style_for_pace("fast")
    assert "slower than normal" in main._voice_style_for_pace("unknown")


def test_local_tts_pace_maps_to_bounded_rates():
    from core.tts import _edge_rate, _local_tts_speed

    assert _edge_rate({"speech_pace": "slow"}) == "-15%"
    assert _edge_rate({"speech_pace": "normal"}) == "+0%"
    assert _local_tts_speed({"speech_pace": "slow"}) == 0.88
    assert _local_tts_speed({"speech_pace": "fast"}) == 1.10


def test_explicit_local_tts_speed_is_clamped():
    from core.tts import _local_tts_speed

    assert _local_tts_speed({"tts_speed": 0.1}) == 0.5
    assert _local_tts_speed({"tts_speed": 2.0}) == 1.5
    assert _local_tts_speed({"tts_speed": "invalid", "speech_pace": "slow"}) == 0.88


def test_environment_override_has_priority(monkeypatch):
    from core.tts import _edge_rate

    monkeypatch.setenv("RAFAEL_SPEECH_PACE", "normal")
    assert _edge_rate({"speech_pace": "slow"}) == "+0%"

    monkeypatch.setenv("RAFAEL_SPEECH_PACE", "invalid")
    assert _edge_rate({"speech_pace": "slow"}) == "-15%"


def test_live_config_keeps_minimal_optional_objects(monkeypatch, tmp_path):
    import json

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"speech_pace": "slow"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}

    instance = object.__new__(main.JarvisLive)
    instance._live_resumption_handle = None
    instance._asst_name = "Rafael"
    cfg = instance._build_config()

    assert list(cfg.response_modalities or []) == ["AUDIO"]
    assert cfg.input_audio_transcription is None
    assert cfg.output_audio_transcription is None
    assert cfg.session_resumption is None
    assert "slower than normal" in str(cfg.system_instruction)

    monkeypatch.delenv("RAFAEL_SPEECH_PACE", raising=False)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}


if __name__ == "__main__":
    raise SystemExit("Run with pytest")



def test_speech_pace_is_explicitly_configurable():
    assert main._voice_style_for_pace("slow") != main._voice_style_for_pace("normal")
    assert main._voice_style_for_pace("normal") != main._voice_style_for_pace("fast")



def test_speech_pace_does_not_add_transport_fields():
    source = main.JarvisLive._build_config.__code__.co_names
    assert "speech_rate" not in source
    assert "audio_rate" not in source



def test_speech_pace_is_not_a_network_buffer_setting():
    style = main._voice_style_for_pace("slow")
    assert "buffer" not in style.lower()
    assert "latency" not in style.lower()



def test_speech_pace_invalid_config_falls_back_to_slow(monkeypatch, tmp_path):
    import json

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"speech_pace": "very-fast"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}
    monkeypatch.delenv("RAFAEL_SPEECH_PACE", raising=False)

    assert main._get_speech_pace() == "slow"
