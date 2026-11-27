"""Laboratório local de evolução supervisionada do Rafael.

Este módulo registra ideias e rascunhos de habilidades sem gerar, importar ou
executar código. O usuário precisa confirmar cada transição de estado. A
aprovação representa somente um plano local pronto para revisão posterior.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
STATE_PATH = BASE_DIR / "memory" / "capability_evolution.json"
MAX_PROPOSALS = 80
_FINAL_STATES = {"REJEITADA", "DESCARTADA"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load() -> dict:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("proposals", []), list):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"version": 1, "proposals": []}


def _save(data: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _text(value: object, label: str, minimum: int, maximum: int) -> str:
    clean = re.sub(r"\s+", " ", str(value or "")).strip()
    if not minimum <= len(clean) <= maximum:
        raise ValueError(f"{label} deve ter entre {minimum} e {maximum} caracteres.")
    return clean


def _risk_notes(goal: str) -> list[str]:
    lowered = goal.lower()
    notes: list[str] = []
    if any(word in lowered for word in ("internet", "rede", "api", "email", "enviar", "navegador")):
        notes.append("Acesso à rede exige confirmação explícita no momento de uso.")
    if any(word in lowered for word in ("instalar", "dependência", "programa", "engine", "download")):
        notes.append("Instalações e downloads exigem confirmação explícita.")
    if any(word in lowered for word in ("arquivo", "apagar", "excluir", "pasta", "planilha")):
        notes.append("Alterações em arquivos exigem prévia e confirmação explícita.")
    if any(word in lowered for word in ("processo", "desligar", "reiniciar", "bloquear")):
        notes.append("Ações no sistema exigem confirmação explícita.")
    return notes or ["A habilidade permanece local e sem execução automática."]


def _public(item: dict) -> dict:
    return {
        "id": item.get("id", ""),
        "title": item.get("title", ""),
        "goal": item.get("goal", ""),
        "status": item.get("status", "PROPOSTA"),
        "createdAt": item.get("createdAt", ""),
        "updatedAt": item.get("updatedAt", ""),
        "riskNotes": item.get("riskNotes", []),
        "draft": item.get("draft", {}),
        "execution": "BLOQUEADA_ATÉ_REVISÃO_HUMANA",
    }


def _find(data: dict, proposal_id: object) -> dict | None:
    wanted = str(proposal_id or "").strip()
    return next((item for item in data["proposals"] if item.get("id") == wanted), None)


def list_proposals() -> dict:
    data = _load()
    items = [_public(item) for item in data["proposals"]]
    items.sort(key=lambda item: str(item.get("updatedAt", "")), reverse=True)
    return {
        "ok": True,
        "proposals": items,
        "note": "Propostas e rascunhos não criam plugins, não executam código e não acessam a rede.",
    }


def propose(title: object, goal: object) -> dict:
    data = _load()
    if len(data["proposals"]) >= MAX_PROPOSALS:
        return {"ok": False, "error": "Limite local de propostas atingido. Descarte propostas antigas antes de criar outra."}
    try:
        clean_title = _text(title, "Título", 3, 80)
        clean_goal = _text(goal, "Objetivo", 8, 800)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    now = _now()
    item = {
        "id": f"evo_{secrets.token_hex(5)}",
        "title": clean_title,
        "goal": clean_goal,
        "status": "PROPOSTA",
        "createdAt": now,
        "updatedAt": now,
        "riskNotes": _risk_notes(clean_goal),
        "draft": {},
    }
    data["proposals"].append(item)
    _save(data)
    return {"ok": True, "proposal": _public(item), "note": "Proposta salva para revisão. Nenhuma habilidade foi criada ou ativada."}


def prepare_draft(proposal_id: object, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "Preparar o rascunho exige confirmação explícita."}
    data = _load()
    item = _find(data, proposal_id)
    if not item:
        return {"ok": False, "error": "Proposta não encontrada."}
    if item.get("status") in _FINAL_STATES:
        return {"ok": False, "error": "Proposta encerrada; crie outra proposta se quiser retomar a ideia."}
    item["status"] = "RASCUNHO"
    item["updatedAt"] = _now()
    item["draft"] = {
        "summary": f"Rascunho local para: {item['goal']}",
        "validation": [
            "Validar manifesto e nomes contra o catálogo principal.",
            "Revisar permissões e manter rede, instalação e sistema sob confirmação.",
            "Testar em arquivos isolados antes de qualquer ativação.",
        ],
        "createsCode": False,
        "executesCode": False,
        "installsDependencies": False,
    }
    _save(data)
    return {"ok": True, "proposal": _public(item), "note": "Rascunho preparado. Nenhum arquivo de plugin ou código executável foi criado."}


def decide(proposal_id: object, decision: str, confirmed: bool) -> dict:
    if not confirmed:
        return {"ok": False, "error": "A decisão exige confirmação explícita."}
    data = _load()
    item = _find(data, proposal_id)
    if not item:
        return {"ok": False, "error": "Proposta não encontrada."}
    normalized = str(decision or "").strip().lower()
    if normalized == "approve":
        if item.get("status") != "RASCUNHO":
            return {"ok": False, "error": "Prepare o rascunho antes de aprovar o plano."}
        item["status"] = "APROVADA"
    elif normalized == "reject":
        item["status"] = "REJEITADA"
    elif normalized == "discard":
        item["status"] = "DESCARTADA"
    else:
        return {"ok": False, "error": "Use approve, reject ou discard."}
    item["updatedAt"] = _now()
    _save(data)
    note = "Plano aprovado para futura implementação revisada; nenhuma alteração foi aplicada ao núcleo ou aos plugins."
    if item["status"] in _FINAL_STATES:
        note = "Proposta encerrada sem criar ou executar código."
    return {"ok": True, "proposal": _public(item), "note": note}


def capability_evolution(action: str, args: dict) -> dict:
    action = str(action or "list").strip().lower()
    args = args if isinstance(args, dict) else {}
    if action in {"list", "status"}:
        return list_proposals()
    if action in {"propose", "suggest"}:
        return propose(args.get("title"), args.get("goal"))
    if action in {"draft", "prepare"}:
        return prepare_draft(args.get("proposal_id"), bool(args.get("confirmed", False)))
    if action in {"approve", "reject", "discard"}:
        return decide(args.get("proposal_id"), action, bool(args.get("confirmed", False)))
    return {"ok": False, "error": "Use list, propose, draft, approve, reject ou discard. O laboratório nunca executa código automaticamente."}
