"""Dossiê de pesquisa sob demanda, com data, fontes e limitações explícitas."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_DOSSIER_DIR = _ROOT / "memory" / "research_dossiers"
_MAX_QUERY = 500
_MAX_OUTPUT = 40_000


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9à-ÿ]+", "-", value.casefold()).strip("-")
    return slug[:80] or "pesquisa"


def _urls(text: str) -> list[str]:
    found = re.findall(r"https?://[^\s)\]>]+", text or "")
    return list(dict.fromkeys(url.rstrip(".,;\"'") for url in found))[:30]


def _render(query: str, answer: str, urls: list[str], created_at: str) -> str:
    lines = [
        f"# Dossiê de pesquisa: {query}",
        "",
        f"**Data de referência da consulta:** {created_at}",
        "",
        "> Este dossiê é informativo. A pesquisa pode conter lacunas, resultados desatualizados ou interpretações que precisam de verificação humana.",
        "",
        "## Síntese retornada pela pesquisa",
        "",
        answer[:_MAX_OUTPUT],
        "",
        "## Fontes e URLs identificadas",
        "",
    ]
    if urls:
        lines.extend(f"{index}. {url}" for index, url in enumerate(urls, 1))
    else:
        lines.append("Nenhuma URL foi identificada automaticamente no retorno; solicite uma nova pesquisa com fontes diretas.")
    lines += [
        "",
        "## Critérios de leitura",
        "",
        "- Separar fatos confirmados, interpretação e opinião.",
        "- Conferir a data de publicação e a fonte primária quando a informação for atual ou sensível.",
        "- Não tratar o dossiê como recomendação financeira, médica, jurídica ou de investimento.",
        "",
    ]
    return "\n".join(lines)


def research_dossier(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "research"), 40).lower()
    query = _clean(args.get("query") or args.get("topic"), _MAX_QUERY)
    if not query:
        return {"ok": False, "message": "Informe o tema ou pergunta da pesquisa."}
    if action not in {"research", "create", "save"}:
        return {"ok": False, "message": "Use research, create ou save."}

    # Importação tardia: rede e dependências do buscador só entram quando o usuário pede pesquisa.
    try:
        from actions.web_search import web_search
        answer = web_search({"mode": "research", "query": query}, player=player)
    except Exception as exc:
        return {"ok": False, "message": f"A pesquisa não pôde ser concluída: {exc}"}

    created_at = datetime.now().astimezone().isoformat(timespec="seconds")
    urls = _urls(answer)
    dossier = _render(query, str(answer), urls, created_at)
    save = bool(args.get("save", False)) or action in {"create", "save"}
    output_path = None
    if save:
        _DOSSIER_DIR.mkdir(parents=True, exist_ok=True)
        output_path = _DOSSIER_DIR / f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{_slug(query)}.md"
        output_path.write_text(dossier, encoding="utf-8")
    return {
        "ok": True,
        "query": query,
        "reference_date": created_at,
        "sources": urls,
        "source_count": len(urls),
        "dossier": dossier,
        "saved": bool(output_path),
        "output_path": str(output_path) if output_path else None,
        "message": "Dossiê gerado localmente; nenhuma publicação ou envio automático foi feito.",
    }


__all__ = ["research_dossier"]
