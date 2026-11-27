import json


def test_llm_keep_alive_defaults_to_short_retention(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_provider": "ollama"}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)

    assert llm_client.get_llm_keep_alive() == "30s"


def test_llm_keep_alive_accepts_explicit_unload(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_keep_alive": 0}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)

    assert llm_client.get_llm_keep_alive() == 0


def test_llm_keep_alive_infinite_is_explicit_only(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_keep_alive": -1}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)

    assert llm_client.get_llm_keep_alive() == -1


def test_llm_keep_alive_rejects_invalid_values_to_safe_default(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_keep_alive": "forever"}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)

    assert llm_client.get_llm_keep_alive() == "30s"


def test_llm_config_cache_invalidates_when_file_changes(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_model": "tiny-model"}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)
    assert llm_client.get_llm_settings()[1] == "tiny-model"

    config.write_text(json.dumps({"llm_model": "larger-model"}), encoding="utf-8")
    assert llm_client.get_llm_settings()[1] == "larger-model"


def test_llm_url_normalizes_known_api_suffixes(tmp_path, monkeypatch):
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_url": "http://127.0.0.1:11434/api", "llm_model": "llama3.2"}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)
    assert llm_client.get_llm_settings()[0] == "http://127.0.0.1:11434"

    config.write_text(json.dumps({"llm_provider": "openai", "llm_url": "http://127.0.0.1:1234/v1", "llm_model": "local"}), encoding="utf-8")
    assert llm_client.get_llm_settings()[0] == "http://127.0.0.1:1234"


def test_llm_text_404_explains_provider_and_base_url(tmp_path, monkeypatch):
    import pytest
    import requests
    from core import llm_client

    config = tmp_path / "api_keys.json"
    config.write_text(json.dumps({"llm_provider": "ollama", "llm_url": "http://127.0.0.1:11434/api", "llm_model": "llama3.2"}), encoding="utf-8")
    monkeypatch.setattr(llm_client, "CONFIG_PATH", config)

    class Response404:
        status_code = 404
        text = "not found"

        def raise_for_status(self):
            raise requests.exceptions.HTTPError("404", response=self)

    class FakeSession:
        # O cliente usa uma sessão HTTP própria; nada aqui pode tocar a rede real.
        @staticmethod
        def post(*args, **kwargs):
            return Response404()

        @staticmethod
        def get(*args, **kwargs):
            raise requests.exceptions.ConnectionError("sem rede no teste")

    monkeypatch.setattr(llm_client, "_HTTP_SESSION", FakeSession())
    with pytest.raises(RuntimeError, match="respondeu 404"):
        llm_client.call_llm_text("teste", timeout=1)
