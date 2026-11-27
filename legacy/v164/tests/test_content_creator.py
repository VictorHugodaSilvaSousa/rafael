from config_helpers import runtime_source
from pathlib import Path

from actions import content_creator


def test_generate_tiktok_package_works_without_llm():
    result = content_creator.generate_content_package(
        topic="como criar jogos leves no Godot",
        platform="tiktok",
        audience="iniciantes",
        use_local_llm=False,
    )
    assert result["ok"] is True
    assert result["platform"] == "tiktok"
    assert result["package"]["titles"]
    assert result["package"]["description"]
    assert result["package"]["script"]
    assert result["package"]["hashtags"]
    assert result["policy"]["review_required"] is True
    assert result["policy"]["publishing"] is False


def test_generate_youtube_shorts_has_platform_hashtags():
    result = content_creator.content_creator({
        "action": "generate",
        "topic": "dica de programação Python",
        "platform": "youtube_shorts",
        "use_local_llm": False,
    })
    assert result["ok"] is True
    assert result["platform"] == "youtube_shorts"
    assert "#Shorts" in result["package"]["hashtags"]
    assert len(result["package"]["titles"]) <= 5
    assert len(result["package"]["hashtags"]) <= 8


def test_content_checklist_is_read_only_and_requires_review():
    result = content_creator.content_creator({"action": "checklist", "platform": "youtube"})
    assert result["ok"] is True
    assert result["review_required"] is True
    assert len(result["checklist"]) >= 4


def test_empty_topic_and_invalid_action_are_rejected():
    assert content_creator.content_creator({"action": "generate", "topic": ""})["ok"] is False
    invalid = content_creator.content_creator({"action": "publish", "topic": "teste"})
    assert invalid["ok"] is False


def test_ai_disclosure_and_unsafe_promises_are_not_present_in_fallback():
    result = content_creator.generate_content_package(
        topic="formas de estudar programação",
        platform="youtube",
        synthetic=True,
        use_local_llm=False,
    )
    text = str(result["package"]).lower()
    assert "garantia de viral" not in text
    assert "renda garantida" not in text
    assert any("sintético" in warning.lower() or "ia" in warning.lower() for warning in result["policy"]["warnings"])


def test_catalog_and_dispatcher_expose_content_creator():
    main_path = Path(__file__).resolve().parents[1] / "main.py"
    text = runtime_source(main_path.parent)
    assert '"name": "content_creator"' in text
    assert 'elif name == "content_creator"' in text
    assert "content_creator(args)" in text


def test_unknown_platform_is_rejected_instead_of_silently_becoming_tiktok():
    result = content_creator.generate_content_package(
        topic="teste de conteúdo",
        platform="instagram",
        use_local_llm=False,
    )
    assert result["ok"] is False
    assert "supported_platforms" in result


def test_content_creator_bounds_duration_and_normalizes_boolean_strings():
    result = content_creator.generate_content_package(
        topic="rotina de estudos",
        platform="youtube",
        duration_seconds="999999",
        include_cta="não",
        synthetic="sim",
        use_local_llm=False,
    )
    assert result["ok"] is True
    assert result["package"]["duration_seconds"] == 3600
    assert "sintético" in result["package"]["disclosure"].lower()


def test_content_creator_handles_scalar_llm_lists_without_character_iteration():
    fallback = content_creator.generate_content_package(
        topic="python",
        platform="tiktok",
        use_local_llm=False,
    )["package"]
    normalized = content_creator._normalize_package(
        {"titles": "Um título único", "hashtags": "python"},
        fallback,
    )
    assert normalized["titles"] == ["Um título único"]
    assert normalized["hashtags"] == ["#python"]


def test_local_llm_url_rejects_public_endpoints_and_accepts_loopback():
    assert content_creator._is_local_llm_url("http://localhost:11434") is True
    assert content_creator._is_local_llm_url("http://127.0.0.1:1234") is True
    assert content_creator._is_local_llm_url("https://api.openai.com/v1") is False
    assert content_creator._is_local_llm_url("https://example.com") is False
