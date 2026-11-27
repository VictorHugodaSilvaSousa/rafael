from pathlib import Path

from actions import youtube_video


def test_youtube_url_validation_requires_https_or_http_and_exact_host():
    assert youtube_video._is_valid_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert youtube_video._is_valid_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert not youtube_video._is_valid_youtube_url("javascript://youtube.com/watch?v=dQw4w9WgXcQ")
    assert not youtube_video._is_valid_youtube_url("https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ")
    assert not youtube_video._is_valid_youtube_url("https://evil.test/youtube.com/watch?v=dQw4w9WgXcQ")


def test_missing_gemini_config_is_non_fatal(monkeypatch, tmp_path):
    monkeypatch.setattr(youtube_video, "API_CONFIG_PATH", Path(tmp_path) / "missing.json")
    assert youtube_video._get_api_key() == ""
    monkeypatch.setattr(youtube_video, "call_llm_text", None)
    monkeypatch.setattr(youtube_video, "get_llm_settings", None)
    monkeypatch.setattr(youtube_video, "get_llm_provider", None)
    try:
        youtube_video._summarize_with_gemini("texto", "https://youtu.be/dQw4w9WgXcQ")
    except RuntimeError as exc:
        assert "LLM local" in str(exc)
    else:
        raise AssertionError("Resumo sem backend deveria retornar erro acionável")


def test_local_endpoint_detection_rejects_public_service():
    assert youtube_video._is_local_llm_endpoint("http://localhost:11434")
    assert youtube_video._is_local_llm_endpoint("http://127.0.0.1:1234")
    assert not youtube_video._is_local_llm_endpoint("https://api.openai.com/v1")


def test_transcript_extractor_supports_dict_and_object_entries(monkeypatch):
    class Entry:
        def __init__(self, text):
            self.text = text

    class Transcript:
        def fetch(self):
            return [{"text": "primeiro"}, Entry("segundo")]

    class TranscriptList:
        def find_manually_created_transcript(self, _languages):
            return Transcript()

        def find_generated_transcript(self, _languages):
            return None

    class Api:
        def list(self, _video_id):
            return TranscriptList()

    monkeypatch.setattr(youtube_video, "_TRANSCRIPT_OK", True)
    monkeypatch.setattr(youtube_video, "YouTubeTranscriptApi", Api)
    assert youtube_video._get_transcript("dQw4w9WgXcQ") == "primeiro segundo"
