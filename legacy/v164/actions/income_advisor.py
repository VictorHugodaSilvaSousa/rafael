"""Orientação local e somente leitura sobre renda, criação de conteúdo e investimentos.

O módulo é deliberadamente leve: a base JSON é carregada sob demanda e fica em
cache de uma entrada; nenhuma API financeira é chamada no startup. Pesquisa
atual só ocorre quando o usuário solicita explicitamente ``research``. O módulo
não executa ordens, não transfere dinheiro, não promete lucro e não substitui
profissionais habilitados.
"""
from __future__ import annotations

import json
import re
import time
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

_BASE_DIR = Path(__file__).resolve().parent.parent
_KNOWLEDGE_PATH = _BASE_DIR / "knowledge" / "income_finance.json"
_MAX_QUERY_CHARS = 2_000
_MAX_OUTPUT_CHARS = 12_000
_DISCLAIMER = "Não sou consultor financeiro licenciado; isto é análise informativa, não garantia de retorno."


def _fold(value: object) -> str:
    text = str(value or "").strip().lower()
    return "".join(
        char for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    )


def _tokens(value: object) -> set[str]:
    return {part for part in re.split(r"[^a-z0-9+#.]+", _fold(value)) if len(part) > 1}


@lru_cache(maxsize=1)
def _load_knowledge() -> dict[str, Any]:
    try:
        data = json.loads(_KNOWLEDGE_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}


def _all_items(kind: str) -> list[dict[str, Any]]:
    data = _load_knowledge().get(kind, [])
    return [item for item in data if isinstance(item, dict) and item.get("id") and item.get("title")]


def _score(item: dict[str, Any], query: str) -> int:
    folded = _fold(query)
    wanted = _tokens(query)
    searchable = " ".join(
        str(item.get(key, "")) + " " + " ".join(str(value) for value in (item.get(key, []) or []))
        for key in ("id", "title", "summary", "paths", "first_steps", "questions", "risks")
    )
    haystack = _fold(searchable)
    score = 0
    if folded and folded == _fold(item.get("id")):
        score += 100
    if folded and folded in _fold(item.get("title")):
        score += 60
    score += sum(4 for token in wanted if token in _tokens(searchable))
    if folded and folded in haystack:
        score += 15
    return score


def _select(kind: str, query: str, limit: int = 3) -> list[dict[str, Any]]:
    items = _all_items(kind)
    if not query:
        return items[: max(1, min(limit, 6))]
    ranked = sorted(items, key=lambda item: (-_score(item, query), str(item.get("title", ""))))
    positive = [item for item in ranked if _score(item, query) > 0]
    return positive[: max(1, min(limit, 6))]


def _list_values(values: object, limit: int = 6) -> str:
    items = [str(value).strip() for value in (values or []) if str(value).strip()]
    return "\n".join(f"- {value}" for value in items[:limit]) or "- Não informado na base local."


def _source_lines(items: list[dict[str, Any]]) -> str:
    seen: set[str] = set()
    lines: list[str] = []
    for item in items:
        for source in item.get("sources", []) or []:
            if not isinstance(source, dict):
                continue
            url = str(source.get("url", "")).strip()
            title = str(source.get("title", "Fonte oficial")).strip()
            if url and url not in seen:
                seen.add(url)
                lines.append(f"- [{title}]({url})")
    return "\n".join(lines) or "- Nenhuma fonte local cadastrada; solicite uma pesquisa atual para buscar referências."


def _format_items(kind: str, items: list[dict[str, Any]], query: str) -> str:
    heading = "formas de gerar renda" if kind == "income" else "alternativas de investimento"
    lines = [f"## Orientação sobre {heading}", f"Consulta local para: **{query or 'visão geral'}**", ""]
    for item in items:
        lines.extend([
            f"### {item.get('title')}",
            str(item.get("summary", "")).strip(),
            "",
            "**Possibilidades ou perguntas-chave**",
            _list_values(item.get("paths") if kind == "income" else item.get("questions")),
            "",
            "**Primeiros passos ou riscos**",
            _list_values(item.get("first_steps") if kind == "income" else item.get("risks")),
            "",
        ])
    lines.extend(["**Fontes de referência**", _source_lines(items)])
    return "\n".join(lines)


def _normalise_kind(value: object, query: str = "") -> str:
    raw = _fold(value)
    if raw in {"invest", "investment", "investments", "investimento", "investimentos", "finance", "financas", "financas pessoais"}:
        return "investments"
    if raw in {"income", "renda", "ganhar dinheiro", "monetizacao", "monetizacao de conteudo", "content"}:
        return "income"
    query_folded = _fold(query)
    finance_terms = {"investir", "investimento", "renda fixa", "acoes", "cripto", "bitcoin", "fii", "imovel", "bolsa"}
    return "investments" if any(term in query_folded for term in finance_terms) else "income"


def _normalise_level(value: object) -> str:
    raw = _fold(value)
    if raw in {"avancado", "avancada", "advanced", "3"}:
        return "avançado"
    if raw in {"intermediario", "intermediaria", "intermediate", "2"}:
        return "intermediário"
    return "iniciante"


def _quiz_question(kind: str, topic: str, level: str, progress: int) -> tuple[str, list[str], str]:
    items = _select(kind, topic, 1) or _all_items(kind)[:1]
    item = items[0] if items else {"title": topic or "o tema"}
    title = str(item.get("title", topic or "o tema"))
    if kind == "income":
        if level == "iniciante":
            question = f"Antes de tentar ganhar dinheiro com **{title}**, qual problema você resolveria e para qual público?"
            keys = ["problema", "público", "publico", "necessidade"]
            rubric = "Procure uma necessidade concreta, um público específico e uma forma de testar a ideia sem grande gasto."
        elif level == "intermediário":
            question = f"Em **{title}**, como você distinguiria audiência, receita bruta, custos e lucro líquido?"
            keys = ["receita", "custo", "lucro", "audiência", "audiencia"]
            rubric = "Uma boa resposta separa métricas de atenção, entradas de caixa, custos, impostos e margem."
        else:
            question = f"Crie um pequeno experimento para validar **{title}** e defina uma métrica de decisão antes de investir mais tempo ou dinheiro."
            keys = ["experimento", "métrica", "metrica", "critério", "criterio"]
            rubric = "Procure hipótese, público, prazo, custo limitado, métrica e critério de continuar ou parar."
    else:
        if level == "iniciante":
            question = f"Em **{title}**, qual é o objetivo, o prazo e o principal risco que você precisaria entender antes de aplicar?"
            keys = ["objetivo", "prazo", "risco"]
            rubric = "Uma resposta mínima menciona objetivo, horizonte, liquidez e risco; não basta falar apenas em rentabilidade."
        elif level == "intermediário":
            question = f"Compare retorno nominal e retorno real em **{title}**. Que custos, impostos ou inflação podem mudar a decisão?"
            keys = ["inflação", "inflacao", "imposto", "custo", "real"]
            rubric = "Procure a distinção entre valor antes e depois de inflação, custos e impostos, além do risco de liquidez."
        else:
            question = f"Para **{title}**, formule uma tese, três riscos que a invalidariam e um limite de posição coerente com diversificação."
            keys = ["tese", "risco", "diversificação", "diversificacao", "limite"]
            rubric = "Uma resposta avançada precisa ser falsificável, explicitar riscos e evitar concentração sem justificativa."
    if progress > 0:
        question += f" Esta é a questão {progress + 1}; aumente a precisão e use um exemplo."
    return question, keys, rubric


def _grade(answer: str, keys: list[str]) -> tuple[str, int]:
    folded = _fold(answer)
    hits = sum(1 for key in keys if _fold(key) in folded)
    score = round(100 * hits / max(1, len(keys)))
    if not answer.strip():
        return "Ainda não há resposta para corrigir.", 0
    if score >= 67:
        return "Boa resposta: você abordou os elementos centrais. Agora explicite uma limitação ou um exemplo.", score
    if score > 0:
        return "Resposta parcialmente correta: há um elemento importante, mas faltam critérios de risco, custo ou validação.", score
    return "Vamos revisar: a resposta precisa ligar o tema a objetivo, risco, custo, público ou evidência, conforme a pergunta.", score


def _research(query: str, player=None) -> str:
    if not query:
        return "Informe o assunto que deseja pesquisar."
    try:
        from actions.web_search import web_search
        if player:
            player.write_log("[IncomeAdvisor] Pesquisa atual solicitada; modo somente leitura.")
        result = web_search({"mode": "research", "query": query}, player=player)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S %Z")
        return "\n".join([
            f"## Pesquisa atual: {query}",
            f"Data de referência da consulta: **{stamp}**.",
            "A síntese abaixo é informativa; confira as fontes primárias, a data e as regras da sua região antes de agir.",
            "",
            str(result or "Nenhum resultado retornado."),
            "",
            f"**{_DISCLAIMER}**",
        ])
    except Exception as exc:
        return f"Não consegui executar a pesquisa atual agora: {exc}\n\n**{_DISCLAIMER}**"


def income_advisor(parameters: dict | None = None, player=None) -> str:
    """Return safe income/investment guidance without side effects."""
    p = parameters or {}
    raw_action = str(p.get("action", p.get("mode", "guide")) or "guide").strip().lower()
    aliases = {
        "income": "guide_income", "renda": "guide_income", "invest": "guide_investments",
        "investment": "guide_investments", "investimentos": "guide_investments",
        "quiz_adaptive": "quiz", "test": "quiz", "pesquisar": "research", "deep_research": "research",
    }
    action = aliases.get(raw_action, raw_action)
    query = str(p.get("topic") or p.get("query") or p.get("question") or "").strip()[:_MAX_QUERY_CHARS]

    if action in {"research", "research_income", "research_investments"}:
        return _research(query, player=player)[:_MAX_OUTPUT_CHARS]

    if action in {"quiz", "quiz_adaptive"}:
        kind = _normalise_kind(p.get("kind") or p.get("category") or p.get("topic"), query)
        level = _normalise_level(p.get("level"))
        try:
            progress = max(0, min(20, int(p.get("progress", 0) or 0)))
        except (TypeError, ValueError):
            progress = 0
        question, keys, rubric = _quiz_question(kind, query, level, progress)
        answer = str(p.get("answer") or "").strip()[:4_000]
        lines = [
            "## Quiz adaptativo do Rafael",
            f"Tema: **{'renda' if kind == 'income' else 'investimentos'}**; nível: **{level}**; progresso: **{progress}**.",
        ]
        if answer:
            feedback, score = _grade(answer, keys)
            lines.extend([f"**Resultado indicativo:** {score}/100 — {feedback}", f"**Critério de correção:** {rubric}", ""])
        lines.extend([f"**Pergunta:** {question}", f"**O que vou observar:** {rubric}", "Responda com suas palavras; depois eu ajusto a dificuldade. Não revele sua senha, chave ou dados financeiros pessoais."])
        if kind == "investments":
            lines.append(f"\n**{_DISCLAIMER}**")
        return "\n".join(lines)[:_MAX_OUTPUT_CHARS]

    if action == "compare":
        first = str(p.get("approach_a") or p.get("first") or "").strip()
        second = str(p.get("approach_b") or p.get("second") or "").strip()
        if not first or not second:
            return "Para comparar, informe duas opções em `approach_a` e `approach_b`, por exemplo renda fixa e ações."
        comparison_query = f"{first} {second} {query}".strip()
        kind = _normalise_kind(p.get("category") or comparison_query, comparison_query)
        left = _select(kind, first, 1)
        right = _select(kind, second, 1)
        if not left or not right:
            return f"Não encontrei as duas opções na base local. Solicite `research` para uma comparação atual.\n\n**{_DISCLAIMER}**"
        a, b = left[0], right[0]
        return "\n".join([
            f"## Comparação informativa: {a.get('title')} × {b.get('title')}",
            "",
            f"**{a.get('title')}:** {a.get('summary')}",
            f"**{b.get('title')}:** {b.get('summary')}",
            "",
            "Compare objetivo, prazo, liquidez, risco, custos, impostos, diversificação e evidências; não escolha apenas pelo retorno passado.",
            f"\n**{_DISCLAIMER}**",
            "\n**Fontes locais:**\n" + _source_lines([a, b]),
        ])[:_MAX_OUTPUT_CHARS]

    if action in {"guide_income", "guide_investments", "guide", "overview"}:
        kind = "income" if action == "guide_income" else ("investments" if action == "guide_investments" else _normalise_kind(p.get("category"), query))
        items = _select(kind, query, 3)
        if not items:
            return f"Não encontrei um tema específico na base local. Informe YouTube, freelancing, renda fixa, ações, cripto, fundos imobiliários ou imóveis, ou peça uma pesquisa atual.\n\n**{_DISCLAIMER}**"
        answer = _format_items(kind, items, query)
        return (answer + f"\n\n**{_DISCLAIMER}**")[:_MAX_OUTPUT_CHARS]

    return "Ação inválida. Use guide, guide_income, guide_investments, compare, research ou quiz_adaptive."
