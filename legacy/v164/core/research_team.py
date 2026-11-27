"""A equipe de IAs ajuda a pesquisar: cada agente olha a pergunta pelo ângulo dele.

* **JARVIS** coordena e junta o resultado;
* **SEXTA-FEIRA** procura datas e cronogramas e diz qual é a data mais nova de cada fonte;
* **ESCUDO** busca o site oficial e desconfia de endereços falsos (nome de órgão em domínio não oficial, link encurtado...);
* **EDITH** busca confirmação oficial e avisa quando as fontes divergem;
* **PULSO** mede quanto tempo a pesquisa levou e diz se valeu o tempo.

Antes da busca os agentes sugerem consultas (``angles``); depois da busca revisam as fontes (``review``). O resultado
sai com a lista do que cada um fez e vai para a Sala. Só regras simples: nada aqui chama LLM nem altera arquivos.
"""
from __future__ import annotations

import re
import time
from typing import Any

from core.research_sources import favorite_domains, lookalike_reason

TIME_WORDS = re.compile(r"quando|data|prazo|chamada|resultado|inscri|edital|cronograma|sai\b|abre|encerra|convoca|matr[ií]cula|"
                        r"lan[cç]amento|libera|divulga", re.I)


def _core(question: str) -> str:
    from core.deep_research import terms

    return " ".join(terms(question)[:7])


def angles(question: str, now: float | None = None, favorites: list[str] | None = None) -> list[dict[str, str]]:
    """Consultas extras sugeridas pelos agentes (até 4), cada uma com o nome de quem sugeriu."""
    core = _core(question)
    if not core:
        return []
    year = time.strftime("%Y", time.localtime(now or time.time()))
    out: list[dict[str, str]] = []
    if TIME_WORDS.search(question):
        out.append({"agent": "SEXTA-FEIRA", "query": f"{core} cronograma datas {year}"})
    sites = favorites if favorites is not None else favorite_domains(question)
    for site in sites[:2]:
        out.append({"agent": "ESCUDO", "query": f"{core} site:{site}"})
    if not sites:
        out.append({"agent": "ESCUDO", "query": f"{core} site oficial gov.br edu.br"})
    out.append({"agent": "EDITH", "query": f"{core} comunicado oficial confirmado {year}"})
    return out[:4]


def review(result: dict[str, Any], seconds: float | None = None) -> dict[str, str]:
    """Revisão dos agentes sobre o que foi achado. Devolve {agente: nota curta}."""
    sources = result.get("sources", []) or []
    notes: dict[str, str] = {}
    flagged = []
    for s in sources:
        reason = lookalike_reason(s.get("url", ""))
        if reason:
            flagged.append(f"[{s.get('n')}] {reason}")
    official = [s for s in sources if s.get("kind") == "official"]
    notes["ESCUDO"] = ("Desconfie: " + "; ".join(flagged[:3])) if flagged else (
        f"{len(official)} fonte(s) oficial(is); nenhum endereço suspeito." if official else "Nenhuma fonte oficial achada; trate com cuidado.")
    dated = [s for s in sources if s.get("dates")]
    if dated:
        newest = sorted(dated, key=lambda s: (s.get("year", 0), s.get("trust", 0)), reverse=True)[:2]
        notes["SEXTA-FEIRA"] = "Datas: " + " | ".join(f"[{s['n']}] ({s.get('year') or 's/ano'}) {', '.join(s['dates'][:4])}" for s in newest)
    else:
        notes["SEXTA-FEIRA"] = "Nenhuma data clara nas fontes lidas."
    by_source = [set(s["dates"]) for s in official if s.get("dates")]
    if len(by_source) >= 2 and not set.intersection(*by_source):
        notes["EDITH"] = "As fontes oficiais citam datas diferentes: confira no site do órgão antes de agir."
    elif result.get("confidence") == "baixa":
        notes["EDITH"] = "Confiança baixa: poucas fontes independentes. Confirme no site oficial."
    else:
        notes["EDITH"] = "Fontes não se contradizem nas datas."
    years = [s.get("year", 0) for s in sources if s.get("year")]
    if years and max(years) < int(time.strftime("%Y")):
        notes["SEXTA-FEIRA"] += " ATENÇÃO: só achei conteúdo de anos anteriores."
    if seconds is not None:
        notes["PULSO"] = f"Pesquisa levou {seconds:.0f}s com {len(sources)} fonte(s)."
    return notes


def post_to_room(question: str, notes: dict[str, str]) -> None:
    """Agentes anotam na Sala o que acharam (JARVIS resume)."""
    try:
        from core.stark_crew import crew

        board = crew().board
        for agent in ("ESCUDO", "SEXTA-FEIRA", "EDITH"):
            if notes.get(agent):
                board.post(agent, "JARVIS", notes[agent][:240], kind="alert" if "Desconfie" in notes[agent] or "ATENÇÃO" in notes[agent] else "msg")
        board.post("JARVIS", "todos", f"Pesquisa sobre '{question[:60]}' revisada pela equipe.", kind="decision")
    except (OSError, ValueError, ImportError):
        pass
