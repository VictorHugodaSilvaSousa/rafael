"""Evolução supervisionada, local e declarativa do Rafael.

O módulo registra observações limitadas e gerencia propostas de skills usando o
mesmo catálogo declarativo existente. Não executa código gerado, shell,
downloads, processos, áudio, câmera ou alterações automáticas no núcleo.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
EVOLUTION_DIR = BASE_DIR / "memory" / "evolution"
STATE_FILE = EVOLUTION_DIR / "state.json"
MAX_EVENTS = 80
MAX_PROPOSALS = 24
MAX_TEXT = 240
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,39}$")
PROTECTED_CONTRACTS = {
    "audio_pcm_callback", "audio_queue", "audio_buffer", "audio_prefill",
    "audio_latency", "microphone_capture", "api_keys", "operating_system",
}


def _now() -> int:
    return int(time.time())


def _text(value: Any, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _name(value: Any) -> str:
    return "-".join(str(value or "").strip().lower().split())[:40]


def _empty() -> dict:
    return {"schema": 1, "events": [], "preferences": {}, "proposals": [], "installations": []}


def _load() -> dict:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    state = _empty()
    state.update(data)
    state["events"] = list(state.get("events") or [])[-MAX_EVENTS:]
    state["proposals"] = list(state.get("proposals") or [])[-MAX_PROPOSALS:]
    state["installations"] = list(state.get("installations") or [])[-MAX_PROPOSALS:]
    state["preferences"] = dict(state.get("preferences") or {})
    return state


def _save(state: dict) -> None:
    EVOLUTION_DIR.mkdir(parents=True, exist_ok=True)
    state["events"] = list(state.get("events") or [])[-MAX_EVENTS:]
    state["proposals"] = list(state.get("proposals") or [])[-MAX_PROPOSALS:]
    state["installations"] = list(state.get("installations") or [])[-MAX_PROPOSALS:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _steps(raw_steps: Any) -> list[dict]:
    from actions import skill_registry
    output = []
    for raw in list(raw_steps or [])[:8]:
        item = skill_registry._validate_step(raw)
        if item is not None:
            output.append(item)
    return output


def _proposal(state: dict, proposal_id: Any) -> dict | None:
    wanted = _text(proposal_id, 80)
    return next((item for item in state["proposals"] if item.get("id") == wanted), None)


def _view(item: dict) -> dict:
    return {
        "id": item.get("id"), "name": item.get("name"),
        "description": item.get("description", ""),
        "triggers": item.get("triggers", []), "steps": item.get("steps", []),
        "status": item.get("status", "draft"),
        "tested": bool(item.get("tested_at")),
        "created_at": item.get("created_at"), "approved_at": item.get("approved_at"),
    }


def status() -> dict:
    state = _load()
    return {
        "ok": True, "mode": "supervised_local",
        "dynamic_code_execution": False, "automatic_code_changes": False,
        "network_or_downloads": False, "audio_changed": False,
        "protected_contracts": sorted(PROTECTED_CONTRACTS),
        "events": len(state["events"]), "preferences": len(state["preferences"]),
        "proposals": len(state["proposals"]),
        "active_installations": sum(not item.get("reverted_at") for item in state["installations"]),
    }


def observe(args: dict) -> dict:
    category = _text(args.get("category", "general"), 40).lower() or "general"
    key = _text(args.get("key", ""), 80).lower()
    value = _text(args.get("value", ""))
    if not key or not value:
        return {"ok": False, "error": "Uma observação precisa de key e value."}
    if any(secret in f"{category} {key}" for secret in ("key", "token", "senha", "password", "secret")):
        return {"ok": False, "error": "Observações de tokens, senhas e segredos são bloqueadas."}
    state = _load()
    event = {"category": category, "key": key, "value": value, "success": bool(args.get("success", True)), "at": _now()}
    state["events"].append(event)
    if category in {"preference", "performance"}:
        state["preferences"][key] = {"value": value, "at": _now(), "confirmed": False}
    _save(state)
    return {"ok": True, "recorded": {"category": category, "key": key}, "persistent_config_changed": False}


def observations() -> dict:
    state = _load()
    return {"ok": True, "events": state["events"][-20:], "preferences": state["preferences"]}


def propose(args: dict) -> dict:
    name = _name(args.get("name", ""))
    description = _text(args.get("description", ""))
    steps = _steps(args.get("steps"))
    if not _NAME_RE.fullmatch(name):
        return {"ok": False, "error": "Nome inválido para a proposta."}
    if not description or not steps:
        return {"ok": False, "error": "A proposta precisa de descrição e uma etapa declarativa válida."}
    triggers = [_text(item, 80) for item in list(args.get("triggers") or [])[:8] if _text(item, 80)]
    item = {
        "id": f"prop-{uuid.uuid4().hex[:10]}", "name": name,
        "description": description, "triggers": triggers, "steps": steps,
        "status": "draft", "created_at": _now(),
    }
    state = _load()
    state["proposals"].append(item)
    _save(state)
    return {"ok": True, "proposal": _view(item), "requires_approval": True}


def list_proposals() -> dict:
    return {"ok": True, "proposals": [_view(item) for item in _load()["proposals"]]}


def test_proposal(args: dict) -> dict:
    state = _load()
    item = _proposal(state, args.get("proposal_id", ""))
    if not item:
        return {"ok": False, "error": "Proposta não encontrada."}
    steps = _steps(item.get("steps"))
    if len(steps) != len(item.get("steps", [])) or not steps:
        item["status"] = "rejected"
        _save(state)
        return {"ok": False, "error": "A proposta contém etapas inválidas e foi bloqueada."}
    item["tested_at"] = _now()
    item["test_result"] = {"actions": [step["action"] for step in steps], "side_effects": [], "audio_changed": False}
    item["status"] = "tested"
    _save(state)
    return {"ok": True, "sandbox": "simulation_only", "proposal": _view(item), "result": item["test_result"]}


def approve(args: dict) -> dict:
    if not bool(args.get("confirmed", False)):
        return {"ok": False, "error": "Ativar uma evolução exige confirmação explícita."}
    state = _load()
    item = _proposal(state, args.get("proposal_id", ""))
    if not item:
        return {"ok": False, "error": "Proposta não encontrada."}
    if not item.get("tested_at"):
        return {"ok": False, "error": "Teste a proposta no sandbox antes de ativá-la."}
    from actions import skill_registry
    path = skill_registry.SKILLS_DIR / f"{item['name']}.json"
    previous = None
    try:
        if path.exists():
            previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"ok": False, "error": "A skill existente não pôde ser protegida para reversão."}
    result = skill_registry.create_skill(item["name"], item["description"], item["triggers"], item["steps"], True)
    if not result.get("ok"):
        return result
    item["status"] = "approved"
    item["approved_at"] = _now()
    state["installations"].append({"proposal_id": item["id"], "name": item["name"], "previous": previous, "installed_at": _now()})
    _save(state)
    return {"ok": True, "activated": item["name"], "reversible": True, "audio_changed": False}


def revert(args: dict) -> dict:
    if not bool(args.get("confirmed", False)):
        return {"ok": False, "error": "Reverter uma evolução exige confirmação explícita."}
    state = _load()
    installation = next((item for item in reversed(state["installations"]) if item.get("proposal_id") == _text(args.get("proposal_id", ""), 80) and not item.get("reverted_at")), None)
    if not installation:
        return {"ok": False, "error": "Instalação não encontrada ou já revertida."}
    from actions import skill_registry
    path = skill_registry.SKILLS_DIR / f"{installation['name']}.json"
    try:
        if installation.get("previous") is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(installation["previous"], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        return {"ok": False, "error": "Não foi possível reverter a skill."}
    installation["reverted_at"] = _now()
    for proposal in state["proposals"]:
        if proposal.get("id") == installation["proposal_id"]:
            proposal["status"] = "reverted"
    _save(state)
    return {"ok": True, "reverted": installation["name"], "audio_changed": False}


def reset(args: dict) -> dict:
    if not bool(args.get("confirmed", False)):
        return {"ok": False, "error": "Apagar observações exige confirmação explícita."}
    state = _load()
    state["events"], state["preferences"] = [], {}
    _save(state)
    return {"ok": True, "observations_cleared": True}


def evolution_action(action: str, args: dict) -> dict:
    action = str(action or "status").strip().lower()
    args = dict(args or {})
    if action == "status": return status()
    if action == "observe": return observe(args)
    if action in {"observations", "list_observations"}: return observations()
    if action in {"propose", "learn"}: return propose(args)
    if action in {"list", "list_proposals"}: return list_proposals()
    if action in {"test", "sandbox"}: return test_proposal(args)
    if action in {"approve", "activate"}: return approve(args)
    if action in {"revert", "rollback"}: return revert(args)
    if action in {"reset", "reset_observations"}: return reset(args)
    return {"ok": False, "error": "Ação inválida. Use status, observe, propose, list, test, approve, revert ou reset."}


# Explicit contracts used by tests and static audits.
AUDIO_PIPELINE_PROTECTED = True
AUDIO_PIPELINE_CONTRACT = "PCM callback, queue, buffer, prefill and latency are out of scope."
DYNAMIC_CODE_EXECUTION = False
NETWORK_OR_DOWNLOADS = False
AUTOMATIC_CODE_CHANGES = False


def _execute_generated_code(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("Evolução segura não executa código gerado.")


def _run_generated_shell(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("Evolução segura não executa shell gerado.")


def _modify_audio(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("O áudio protegido não pode ser alterado pela evolução automática.")


def _modify_core(*args: Any, **kwargs: Any) -> None:
    raise RuntimeError("O núcleo protegido não pode ser alterado pela evolução automática.")


__all__ = ["evolution_action", "status"]

if __name__ == "__main__":
    print(json.dumps(status(), ensure_ascii=False))
