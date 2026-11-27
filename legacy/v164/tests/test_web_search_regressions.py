from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import actions.web_search as web_search


def test_simple_query_uses_read_only_wikipedia_fallback(monkeypatch):
    monkeypatch.setattr(web_search, "_gemini_search", lambda query: "Ainda não encontrei nada sobre esse tema.")
    monkeypatch.setattr(web_search, "_ddg_search", lambda query: [])
    monkeypatch.setattr(
        web_search,
        "_wiki_search",
        lambda query: [{
            "title": "Bos taurus",
            "snippet": "A vaca é um bovino doméstico.",
            "url": "https://pt.wikipedia.org/wiki/Bos_taurus",
        }],
    )

    result = web_search._search("vaca")

    assert "Bos taurus" in result
    assert "https://pt.wikipedia.org/wiki/Bos_taurus" in result
    assert "No results found" not in result


def test_non_empty_gemini_answer_is_kept(monkeypatch):
    monkeypatch.setattr(web_search, "_gemini_search", lambda query: "A vaca é um mamífero ruminante domesticado.")
    monkeypatch.setattr(web_search, "_ddg_search", lambda query: (_ for _ in ()).throw(AssertionError("fallback não deveria ser chamado")))
    monkeypatch.setattr(web_search, "_wiki_search", lambda query: (_ for _ in ()).throw(AssertionError("fallback não deveria ser chamado")))

    assert web_search._search("vaca") == "A vaca é um mamífero ruminante domesticado."


def test_empty_answer_markers_are_detected():
    assert web_search._looks_like_empty_answer("Ainda não encontrei nada sobre vaca.")
    assert web_search._looks_like_empty_answer("No results found for: vaca")
    assert not web_search._looks_like_empty_answer("A vaca é um bovino doméstico.")


def test_news_uses_rss_after_no_result_providers(monkeypatch):
    monkeypatch.setattr(web_search, "_gemini_search", lambda query: "No news found for: energia solar")
    monkeypatch.setattr(web_search, "_ddg_news", lambda query, max_results=8: [])
    monkeypatch.setattr(
        web_search,
        "_google_news_rss",
        lambda query, max_results=8: [{
            "title": "Energia solar avança no Brasil",
            "snippet": "Resumo de teste.",
            "url": "https://example.test/noticia",
            "source": "Fonte de teste",
        }],
    )

    result = web_search._news("energia solar")

    assert "Energia solar avança no Brasil" in result
    assert "https://example.test/noticia" in result


def test_images_format_metadata_without_downloading(monkeypatch):
    monkeypatch.setattr(
        web_search,
        "_commons_image_search",
        lambda query, max_results=6: [{
            "title": "Cow example.jpg",
            "snippet": "image/jpeg | 1200x800",
            "url": "https://upload.wikimedia.org/example.jpg",
            "page_url": "https://commons.wikimedia.org/wiki/File:Cow_example.jpg",
        }],
    )

    result = web_search._images("vaca")

    assert "Cow example.jpg" in result
    assert "Image: https://upload.wikimedia.org/example.jpg" in result
    assert "Metadata/licença:" in result


def test_research_uses_wikipedia_when_ddg_is_empty(monkeypatch):
    def fail_gemini(query):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(web_search, "_gemini_search", fail_gemini)
    monkeypatch.setattr(web_search, "_ddg_search", lambda query, max_results=10: [])
    monkeypatch.setattr(
        web_search,
        "_wiki_search",
        lambda query, max_results=8: [{
            "title": "Energia solar",
            "snippet": "Fonte de teste para pesquisa aprofundada.",
            "url": "https://pt.wikipedia.org/wiki/Energia_solar",
        }],
    )

    result = web_search._research("energia solar residencial")

    assert "Energia solar" in result
    assert "https://pt.wikipedia.org/wiki/Energia_solar" in result
