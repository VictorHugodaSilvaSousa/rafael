"""Acesso às skills que ficam fora do catálogo rápido de voz.

O modo voz rápida manda só ~20 ferramentas ao Gemini Live (as ferramentas ficam fixas
durante a sessão; mandar as 111 deixa a abertura e cada turno mais lentos). A meta-skill
``use_skill`` cobre o resto: ``action=list`` procura por tema e devolve nomes, descrição
curta e parâmetros; ``action=run`` executa pelo router normal, com o mesmo portão de
aprovação humana.
"""
from __future__ import annotations

import json
import unicodedata
from typing import Any

MAX_ARGS_CHARS = 8000
MAX_RESULTS = 8

# 43 descrições do catálogo estão em inglês; a pessoa pede em português.
_SYNONYMS = {
    "clima": "weather", "tempo": "weather", "previsao": "weather", "chuva": "weather",
    "rota": "route", "caminho": "route", "trajeto": "route", "mapa": "route",
    "voo": "flight", "passagem": "flight", "aviao": "flight",
    "dinheiro": "finance", "financas": "finance", "cotacao": "finance", "acao": "finance", "bolsa": "finance",
    "jogo": "game", "jogos": "game", "mod": "minecraft", "mods": "minecraft",
    "casa": "home", "luz": "light", "luzes": "light", "lampada": "light",
    "email": "mail", "emails": "mail", "musica": "music", "video": "video", "youtube": "youtube",
    "arquivo": "file", "arquivos": "file", "pasta": "file", "tela": "screen", "camera": "camera",
    "seguranca": "security", "energia": "power", "desligar": "power", "bateria": "power",
    "lembrete": "reminder", "memoria": "memory", "codigo": "code", "programacao": "code",
    "aluno": "student", "alunos": "student", "planilha": "spreadsheet", "pesquisa": "research",
    "relatorio": "report", "rede": "network", "wifi": "wifi", "bluetooth": "bluetooth",
}

DECLARATION: dict[str, Any] = {
    "name": "use_skill",
    "description": (
        "Usa qualquer outra skill do Rafael que não está nesta lista (ex.: minecraft_studio, "
        "game_development, finance_info, weather_report, route_planner, email_digest, "
        "home_assistant, research_report). Primeiro action=list com topic para ver nomes e "
        "parâmetros; depois action=run com skill e arguments_json."
    ),
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "description": "list | run"},
            "topic": {"type": "STRING", "description": "Tema para procurar skills (action=list)"},
            "skill": {"type": "STRING", "description": "Nome exato da skill (action=run)"},
            "arguments_json": {"type": "STRING", "description": "Argumentos da skill como objeto JSON (action=run)"},
        },
        "required": ["action"],
    },
}


def _norm(text: object) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in raw if not unicodedata.combining(ch))


def _catalog() -> list[dict[str, Any]]:
    from core.tool_catalog import TOOL_DECLARATIONS
    return [tool for tool in TOOL_DECLARATIONS if tool.get("name") != DECLARATION["name"]]


def _summary(tool: dict[str, Any]) -> dict[str, Any]:
    props = (tool.get("parameters") or {}).get("properties") or {}
    return {
        "skill": tool["name"],
        "description": " ".join(str(tool.get("description", "")).split())[:240],
        "parameters": {name: " ".join(str(spec.get("description", "")).split())[:90] for name, spec in props.items()},
        "required": list((tool.get("parameters") or {}).get("required") or []),
    }


def describe_skills(topic: str = "") -> dict[str, Any]:
    """Skills que combinam com o tema (palavras no nome/descrição); sem tema, só os nomes."""
    catalog = _catalog()
    words = [w for w in _norm(topic).replace("_", " ").split() if len(w) > 2]
    words += [_SYNONYMS[w] for w in words if w in _SYNONYMS and _SYNONYMS[w] not in words]
    if not words:
        return {"ok": True, "skills": sorted(tool["name"] for tool in catalog),
                "hint": "Use action=list com topic para ver parâmetros."}
    scored = []
    for tool in catalog:
        name, desc = _norm(tool["name"]).replace("_", " "), _norm(tool.get("description", ""))
        score = sum(3 if word in name else 1 if word in desc else 0 for word in words)
        if score:
            scored.append((score, tool["name"], tool))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return {"ok": True, "topic": topic, "skills": [_summary(tool) for _, _, tool in scored[:MAX_RESULTS]]}


def prepare_call(args: dict[str, Any]) -> dict[str, Any]:
    """Valida skill e argumentos de action=run. Retorna {'skill','arguments'} ou {'error'}."""
    skill = str(args.get("skill") or "").strip()
    names = {tool["name"] for tool in _catalog()}
    if skill not in names:
        return {"error": f"Skill desconhecida: {skill!r}. Use action=list para ver as disponíveis."}
    raw = args.get("arguments_json") or "{}"
    if isinstance(raw, dict):
        arguments = raw
    else:
        text = str(raw)
        if len(text) > MAX_ARGS_CHARS:
            return {"error": "arguments_json grande demais."}
        try:
            arguments = json.loads(text)
        except ValueError as exc:
            return {"error": f"arguments_json não é JSON válido: {exc}"}
    if not isinstance(arguments, dict):
        return {"error": "arguments_json precisa ser um objeto JSON."}
    return {"skill": skill, "arguments": arguments}
