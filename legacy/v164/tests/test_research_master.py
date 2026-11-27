"""Pesquisa de mestre: confiança das fontes, datas, exploração de site, equipe de agentes. Sem rede."""
import time

import pytest

from core import research_sources as rs
from core import research_team
from core.deep_research import date_passages, deep_research, format_for_voice, rank
from core.site_explorer import explore_site, extract_links, score_link

NOW = time.mktime((2026, 11, 23, 12, 0, 0, 0, 0, 0))


@pytest.mark.parametrize("url, kind", [
    ("https://www.ifb.edu.br/x", "official"), ("https://sisu.mec.gov.br/", "official"), ("https://www.cebraspe.org.br/", "official"),
    ("https://g1.globo.com/df/", "press"), ("https://pt.wikipedia.org/wiki/X", "reference"),
    ("https://www.instagram.com/p/abc", "low"), ("https://pt.scribd.com/document/1", "low"), ("https://blogdeconcursos.com.br", "other"),
])
def test_trust_tiers(url, kind):
    assert rs.trust(url)[1] == kind
    assert rs.trust("https://www.ifb.edu.br")[0] > rs.trust("https://g1.globo.com")[0] > rs.trust("https://blog.com")[0] > rs.trust("https://scribd.com")[0]


def test_lookalike_and_shortener_warnings():
    assert "órgão oficial" in rs.lookalike_reason("https://ifb-inscricoes.com/matricula")
    assert "órgão oficial" in rs.lookalike_reason("https://sisu.pro.br/x")
    assert "encurtado" in rs.lookalike_reason("https://bit.ly/abc")
    assert "punycode" in rs.lookalike_reason("https://xn--ifb-abc.com/")
    assert "HTTPS" in rs.lookalike_reason("http://exemplo.com/x")
    assert rs.lookalike_reason("https://www.ifb.edu.br/processo") == "" and rs.lookalike_reason("https://g1.globo.com/a") == ""


def test_years_and_dates_are_extracted():
    text = "Matrícula da 3ª chamada: 11/8/2025 a 12/08/2025. Resultado dia 15 de dezembro de 2026 e 20 de janeiro."
    assert rs.years_in(text) == [2025, 2026]
    assert rs.extract_dates(text) == ["11/08/2025", "12/08/2025", "15/12/2026", "20/01"]
    assert rs.extract_dates("sem datas aqui 99/99") == []
    assert rs.year_of("edital-2024", "processo 2026.2") == 2026 and rs.year_of("nada") == 0
    assert rs.recency_adjust(2026, NOW) > 0 > rs.recency_adjust(2023, NOW) and rs.recency_adjust(0, NOW) == 0


def test_user_sites_become_favorites_and_seeds_work(tmp_path):
    path = tmp_path / "sites.json"
    assert rs.learn_urls("olha https://www.agenciabrasilia.df.gov.br/noticias e https://bit.ly/x", path) == ["agenciabrasilia.df.gov.br"]
    favs = rs.favorite_domains("3ª chamada do IFB", path)
    assert "ifb.edu.br" in favs and "agenciabrasilia.df.gov.br" in favs
    assert rs.favorite_domains("pergunta com https://exemplo.gov.br/a", path)[0] == "exemplo.gov.br"
    assert rs.learn_urls("sem link", path) == []


def test_rank_prefers_official_recent_and_the_right_institution():
    hits = [
        {"title": "3ª chamada IFB 2025", "url": "https://blog.com/ifb-2025", "snippet": "chamada"},
        {"title": "3ª chamada IFB 2026", "url": "https://www.ifb.edu.br/chamada-2026", "snippet": "chamada"},
        {"title": "3ª chamada IFBA 2026", "url": "https://portal.ifba.edu.br/chamada", "snippet": "chamada"},
    ]
    urls = [h["url"] for h in rank("3ª chamada do IFB", hits, now=NOW)]
    assert urls[0] == "https://www.ifb.edu.br/chamada-2026" and urls[-1] == "https://portal.ifba.edu.br/chamada"


def test_date_passages_pick_calendar_lines():
    text = "O IFB é uma instituição.\n30/06/2026 - Resultado final e convocação para matrícula.\nTexto qualquer sem data."
    assert date_passages(text) == ["30/06/2026 - Resultado final e convocação para matrícula."]


HOME = ('<a href="/chamada-3-2026">Convocação 3ª chamada 2026</a><a href="/sobre">Sobre</a><a href="https://outro.com/x">fora</a>'
        '<a href="/login">Entrar</a><a href="/edital-2020.pdf">Edital</a><a href="/resultado-2025">Resultado 2025</a>')


def test_explorer_follows_relevant_same_site_links_only():
    read = []
    out = explore_site("https://www.ifb.edu.br/", "3ª chamada IFB", fetch_html=lambda u: HOME,
                       fetch_text=lambda u: read.append(u) or f"texto de {u}", now=NOW)
    assert out["ok"] and read and read[0] == "https://www.ifb.edu.br/chamada-3-2026"
    assert all("outro.com" not in u and "login" not in u and u.endswith(".pdf") is False for u in read)
    assert out["links"][0]["url"].endswith("/chamada-3-2026")


def test_explorer_respects_bot_walls_and_failures():
    wall = explore_site("https://www.ifb.edu.br/", "x", fetch_html=lambda u: "<title>Radware Captcha Page</title>", fetch_text=lambda u: "")
    assert not wall["ok"] and wall["blocked"] and "navegador" in wall["message"]
    assert not explore_site("https://x.gov.br/", "x", fetch_html=lambda u: "", fetch_text=lambda u: "")["ok"]


def test_link_scoring_prefers_current_year():
    wanted = {"chamada"}
    assert score_link("https://a.br/chamada-2026", "3ª chamada", wanted, NOW) > score_link("https://a.br/chamada-2020", "3ª chamada", wanted, NOW)
    assert extract_links('<a href="/x">Um</a><a href="/x">Dois</a><a href="mailto:a@b.c">m</a>', "https://s.br/")[0] == ("https://s.br/x", "Um")


def fake_search(query):
    return [{"title": "Cronograma IFB 2026", "url": "https://www.ifb.edu.br/cronograma-2026", "snippet": "3ª chamada IFB"},
            {"title": "IFB 3ª chamada 2025", "url": "https://pt.scribd.com/doc/1", "snippet": "3ª chamada IFB 2025"},
            {"title": "Golpe", "url": "https://ifb-vagas.com/x", "snippet": "3ª chamada IFB vagas"}]


PAGES = {"https://www.ifb.edu.br/cronograma-2026": "Cronograma 2026.\n10/12/2026 - Divulgação da 3ª chamada e matrícula do IFB.",
         "https://pt.scribd.com/doc/1": "Matrícula 3ª chamada IFB: 11/8/2025 a 12/8/2025 conforme edital.",
         "https://ifb-vagas.com/x": "Pague a taxa de vaga IFB 3ª chamada agora mesmo."}


def run_research(question="Quando sai a 3ª chamada do IFB?", **kw):
    seen = {}

    def llm(system, prompt):
        seen["prompt"], seen["system"] = prompt, system
        return "A 3ª chamada sai em 10/12/2026 [1]."

    out = deep_research(question, search=fake_search, fetch=lambda u: PAGES.get(u, ""), llm=llm, now=NOW,
                        explorer=lambda url, q, **k: {"pages": [], "links": [{"title": "Seleções", "url": "https://www.ifb.edu.br/selecoes"}], "blocked": False},
                        favorites=["ifb.edu.br"], **kw)
    return out, seen


def test_deep_research_orders_by_trust_labels_sources_and_gives_today_to_the_model():
    out, seen = run_research()
    assert out["ok"] and out["sources"][0]["kind"] == "official" and out["sources"][0]["year"] == 2026
    assert out["sources"][0]["dates"][0].startswith("10/12")
    assert "HOJE: 23/11/2026" in seen["prompt"] and "oficial, 2026" in seen["prompt"] and "ano" in seen["system"]
    assert out["official_links"][0]["url"].endswith("/selecoes") and out["official_sources"] == 1


def test_team_flags_the_scam_and_old_year_and_posts(monkeypatch):
    out, _ = run_research()
    notes = research_team.review(out, 9.0)
    assert "ifb-vagas.com" not in notes["ESCUDO"] or "Desconfie" in notes["ESCUDO"]
    assert "Desconfie" in notes["ESCUDO"] and "oficial" in notes["ESCUDO"]
    assert "10/12" in notes["SEXTA-FEIRA"] and "PULSO" in notes
    posted = []
    fake_board = type("B", (), {"post": lambda self, *a, **k: posted.append(a)})()
    monkeypatch.setattr("core.stark_crew.crew", lambda: type("C", (), {"board": fake_board})())
    research_team.post_to_room("pergunta", notes)
    assert {p[0] for p in posted} >= {"ESCUDO", "SEXTA-FEIRA", "EDITH", "JARVIS"}


def test_agent_angles_cover_dates_official_site_and_confirmation():
    angles = research_team.angles("Quando sai a 3ª chamada do IFB?", now=NOW, favorites=["ifb.edu.br"])
    by = {a["agent"]: a["query"] for a in angles}
    assert "cronograma" in by["SEXTA-FEIRA"] and "site:ifb.edu.br" in by["ESCUDO"] and "2026" in by["EDITH"]
    assert research_team.angles("o que é fotossíntese", now=NOW, favorites=[])[0]["agent"] != "SEXTA-FEIRA"
    assert research_team.angles("", now=NOW) == []


def test_extra_queries_from_agents_reach_the_search():
    queries = []
    deep_research("Quando sai a 3ª chamada do IFB?", search=lambda q: queries.append(q) or [], fetch=lambda u: "", llm=lambda s, p: None,
                  extra_queries=["IFB cronograma datas 2026"], now=NOW, favorites=[])
    assert "IFB cronograma datas 2026" in queries


def test_blocked_official_site_is_reported_honestly_with_the_link():
    def search(q):
        return [{"title": "Processo seletivo IFB", "url": "https://www.ifb.edu.br/reitori/1", "snippet": "chamada do IFB em 2026"}]

    out = deep_research("3ª chamada do IFB", search=search, fetch=lambda u: "", llm=lambda s, p: "Não achei a data.", now=NOW,
                        explorer=lambda *a, **k: {"pages": [], "links": [], "blocked": True}, favorites=[])
    assert out["blocked"] and out["blocked_urls"] == ["https://www.ifb.edu.br/reitori/1"]
    text = format_for_voice(out)
    assert "não contorno" in text and "https://www.ifb.edu.br/reitori/1" in text


def test_web_search_upgrades_factual_questions_to_research(monkeypatch):
    from actions import web_search as ws

    assert ws._needs_deep("quando sai a 3ª chamada do processo seletivo do IFB") and ws._needs_deep("edital novo")
    assert not ws._needs_deep("oi")
    calls = []
    monkeypatch.setattr(ws, "_team_research", lambda q, fn: calls.append(q) or {"ok": True, "answer": "ok", "confidence": "alta", "domains": 1,
                                                                                  "pages_read": 1, "sources": []})
    out = ws.web_search({"query": "Quando sai a 3ª chamada do IFB?", "mode": "search"})
    assert calls and "ok" in out
    monkeypatch.setattr(ws, "_search", lambda q: "busca simples")
    assert ws.web_search({"query": "oi", "mode": "search"}) == "busca simples"
