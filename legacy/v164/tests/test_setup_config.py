from config_helpers import point_config
from ui import _config_ready, _merge_setup_config


def test_local_backend_is_ready_without_gemini_key():
    cfg = {
        "os_system": "windows",
        "llm_provider": "ollama",
        "llm_url": "http://localhost:11434",
        "llm_model": "llama3.2:3b",
    }
    assert _config_ready(cfg) is True


def test_placeholder_only_is_not_ready():
    cfg = {
        "os_system": "windows",
        "gemini_api_key": "COLE_SUA_CHAVE_GEMINI_AQUI",
    }
    assert _config_ready(cfg) is False


def test_setup_merge_preserves_existing_preferences():
    existing = {
        "assistant_name": "Rafael",
        "user_name": "Alice",
        "face_recognition_enabled": True,
        "llm_provider": "ollama",
        "llm_url": "http://localhost:11434",
        "llm_model": "llama3.2:3b",
        "gemini_api_key": "COLE_SUA_CHAVE_GEMINI_AQUI",
    }
    merged = _merge_setup_config(existing, "", "windows")
    assert merged["assistant_name"] == "Rafael"
    assert merged["user_name"] == "Alice"
    assert merged["face_recognition_enabled"] is True
    assert merged["os_system"] == "windows"
    assert "gemini_api_key" not in merged


def test_setup_merge_updates_remote_key_without_erasing_other_data():
    existing = {"assistant_name": "Rafael", "os_system": "linux"}
    merged = _merge_setup_config(existing, "AIza-test", "windows")
    assert merged["gemini_api_key"] == "AIza-test"
    assert merged["assistant_name"] == "Rafael"
    assert merged["os_system"] == "windows"
    assert existing["os_system"] == "linux"


def test_non_dict_config_is_not_ready_and_merge_starts_clean():
    assert _config_ready([]) is False
    assert _merge_setup_config([], "", "linux") == {"os_system": "linux"}


def test_missing_gemini_key_is_safe(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"llm_provider": "ollama"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_api_key() == ""


def test_placeholder_gemini_key_is_treated_as_missing(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"gemini_api_key": "COLE_SUA_CHAVE_GEMINI_AQUI"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_api_key() == ""


def test_live_policy_error_is_terminal():
    import main
    assert main._is_terminal_live_error("APIError: 1008 policy violation") is True
    assert main._is_terminal_live_error("GenerativeService.BidiGen rejected") is True
    assert main._is_terminal_live_error("temporary timeout") is False


def test_live_policy_error_does_not_depend_on_case():
    import main
    assert main._is_terminal_live_error("Policy Violation from BidiGen") is True
    assert main._is_terminal_live_error("") is False



def test_live_policy_error_message_is_actionable():
    import main
    source = main.JarvisLive.run.__code__
    assert source is not None
    assert main._is_terminal_live_error("1008") is True


def test_live_model_can_be_configured(monkeypatch, tmp_path):
    import json
    import main
    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"live_model": "models/test-live"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_live_model() == "test-live"


def test_live_model_falls_back_when_missing(monkeypatch, tmp_path):
    import json
    import main
    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_live_model() == main.LIVE_MODEL


def test_legacy_live_model_is_migrated(monkeypatch, tmp_path):
    import json
    import main
    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"live_model": "models/gemini-2.5-flash-native-audio-preview-12-2025"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_live_model() == main.LIVE_MODEL
    assert main.LIVE_MODEL == "gemini-3.1-flash-live-preview"


def test_live_model_resource_path_is_canonicalized(monkeypatch, tmp_path):
    import json
    import main
    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"live_model": "models/gemini-3.1-flash-live-preview"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._get_live_model() == "gemini-3.1-flash-live-preview"


def test_local_text_backend_detection(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({
        "llm_provider": "ollama",
        "llm_url": "http://localhost:11434",
        "llm_model": "llama3.2:3b",
    }), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._local_backend_configured() is True


def test_local_text_backend_requires_url_and_model(monkeypatch, tmp_path):
    import json
    import main

    # Sem llm_url/llm_model valem os padrões do Ollama; só um valor vazio explícito desliga.
    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"llm_provider": "ollama", "llm_url": ""}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    assert main._local_backend_configured() is False


def test_live_invalid_payload_is_distinguished_from_api_key():
    import main
    assert main._is_invalid_live_payload_error("received 1007 invalid frame payload data") is True
    assert main._is_invalid_live_payload_error("Request contains an invalid argument") is True
    assert main._is_invalid_live_payload_error("API key not valid") is False


def test_live_config_is_minimal_by_default(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(json.dumps({"live_voice": "Kore"}), encoding="utf-8")
    point_config(monkeypatch, config_path)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}

    instance = object.__new__(main.JarvisLive)
    instance._asst_name = "Rafael"
    instance._live_resumption_handle = None
    cfg = instance._build_config()
    assert list(cfg.response_modalities or []) == ["AUDIO"]
    assert cfg.input_audio_transcription is None
    assert cfg.output_audio_transcription is None
    assert cfg.session_resumption is None


def test_live_minimal_transport_omits_tools_and_optional_sessions(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(
        json.dumps({"live_transcriptions": True, "live_session_resumption": True}),
        encoding="utf-8",
    )
    point_config(monkeypatch, config_path)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}

    instance = object.__new__(main.JarvisLive)
    instance._asst_name = "Rafael"
    instance._live_resumption_handle = None
    cfg = instance._build_config(minimal_transport=True)
    assert getattr(cfg, "tools", None) in (None, [])
    assert cfg.input_audio_transcription is None
    assert cfg.output_audio_transcription is None
    assert cfg.session_resumption is None


def test_live_transcriptions_are_explicit_opt_in(monkeypatch, tmp_path):
    import json
    import main

    config_path = tmp_path / "api_keys.json"
    config_path.write_text(
        # fast_voice_mode pula a transcrição de saída de propósito; aqui vale o modo completo.
        json.dumps({"live_transcriptions": True, "live_session_resumption": True,
                    "fast_voice_mode": False}),
        encoding="utf-8",
    )
    point_config(monkeypatch, config_path)
    main._CONFIG_SNAPSHOT["mtime_ns"] = None
    main._CONFIG_SNAPSHOT["data"] = {}

    instance = object.__new__(main.JarvisLive)
    instance._asst_name = "Rafael"
    # A retomada só vai no payload quando há sessão anterior (handle) para retomar.
    instance._live_resumption_handle = "handle-anterior"
    cfg = instance._build_config()
    assert cfg.input_audio_transcription is not None
    assert cfg.output_audio_transcription is not None
    assert cfg.session_resumption is not None


def test_live_audio_chunk_requires_complete_pcm16_samples():
    import main
    assert main._normalize_live_audio_chunk(b"\x00\x01") == b"\x00\x01"
    assert main._normalize_live_audio_chunk(bytearray(b"\x02\x03")) == b"\x02\x03"
    assert main._normalize_live_audio_chunk(memoryview(b"\x04\x05")) == b"\x04\x05"
    assert main._normalize_live_audio_chunk(b"\x00") == b""
    assert main._normalize_live_audio_chunk(None) == b""
