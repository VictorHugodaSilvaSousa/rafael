"""Contexto visual local, coaching de fala e simulador de debate.

O contexto visual é um buffer curto e opt-in. O coaching analisa texto/transcrição
fornecida pelo usuário; não grava chamadas automaticamente. O debate é
estruturado e não substitui validação profissional.
"""
from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_CONTEXT = _ROOT / "memory" / "live_context.json"
_CAPTURE = _ROOT / "memory" / "live_context_screen.jpg"
_PRINCIPLES = _ROOT / "memory" / "first_principles_plans.json"
_FILLERS = ("né", "tipo", "ahn", "ahm", "ãh", "eh", "então", "assim", "literalmente", "basicamente")


def _save(data: dict[str, Any]) -> None:
    _CONTEXT.parent.mkdir(parents=True, exist_ok=True)
    _CONTEXT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load() -> dict[str, Any]:
    try:
        return json.loads(_CONTEXT.read_text(encoding="utf-8"))
    except Exception:
        return {}


def live_context(action: str = "status", confirmed: bool = False, note: str = "") -> dict[str, Any]:
    action = str(action or "status").lower().strip()
    if action == "status":
        data = _load()
        return {"ok": True, "active": bool(data.get("active")), "last_capture": data.get("last_capture"), "has_screen": _CAPTURE.exists(), "retention_seconds": 300, "local_only": True}
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar o contexto visual local."}
        data = _load(); data.update({"active": True, "started_at": time.time(), "last_note": str(note)[:500]}); _save(data)
        return {"ok": True, "active": True, "message": "Contexto visual ativado. A captura é local e temporária."}
    if action == "stop":
        data = _load(); data["active"] = False; _save(data)
        try:
            _CAPTURE.unlink(missing_ok=True)
        except OSError:
            pass
        return {"ok": True, "active": False}
    if action == "capture":
        data = _load()
        if not data.get("active"):
            return {"ok": False, "message": "Ative o contexto visual antes de capturar."}
        try:
            from actions.screen_processor import _capture_screen
            image, mime = _capture_screen()
            _CAPTURE.write_bytes(image)
            data.update({"last_capture": time.time(), "mime": mime, "last_note": str(note)[:500]}); _save(data)
            return {"ok": True, "path": str(_CAPTURE), "mime": mime, "expires_in_seconds": 300, "message": "Captura local atualizada; não foi enviada para a internet."}
        except Exception as exc:
            return {"ok": False, "message": f"Captura de tela indisponível: {exc}"}
    if action == "note":
        data = _load(); data["last_note"] = str(note)[:1000]; data["last_note_at"] = time.time(); _save(data)
        return {"ok": True, "note": data["last_note"]}
    return {"ok": False, "message": f"Ação de contexto desconhecida: {action}"}


def speech_coach(action: str = "status", transcript: str = "", confirmed: bool = False) -> dict[str, Any]:
    action = str(action or "status").lower().strip()
    if action == "status":
        return {"ok": True, "recording": False, "local_only": True, "message": "O coaching analisa apenas uma transcrição fornecida ou arquivo autorizado."}
    if action in {"start", "record"}:
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de analisar uma gravação local. O microfone não fica ativo por padrão."}
        return {"ok": True, "recording": False, "message": "Forneça uma transcrição ou arquivo local para análise; gravação contínua automática não foi ativada."}
    if action in {"analyze", "report"}:
        text = str(transcript or "").strip()
        if not text:
            return {"ok": False, "message": "Informe a transcrição para gerar o relatório."}
        tokens = re.findall(r"[\wÀ-ÿ']+", text.lower())
        counts = Counter(token for token in tokens if token in _FILLERS)
        total = sum(counts.values())
        return {"ok": True, "word_count": len(tokens), "filler_total": total, "fillers": dict(counts), "rate_per_100_words": round(total * 100 / max(1, len(tokens)), 2), "suggestions": ["Faça pausas silenciosas em vez de preencher o intervalo.", "Revise os trechos com maior frequência e pratique uma frase de transição."]}
    return {"ok": False, "message": f"Ação de coaching desconhecida: {action}"}


def debate_simulator(action: str = "status", idea: str = "", context: str = "") -> dict[str, Any]:
    action = str(action or "status").lower().strip()
    if action == "status":
        return {"ok": True, "mode": "advogado_do_diabo", "local_only": True}
    if action in {"analyze", "debate", "critique"}:
        idea = str(idea or "").strip()
        if len(idea) < 10:
            return {"ok": False, "message": "Descreva a ideia com pelo menos 10 caracteres."}
        return {"ok": True, "idea": idea[:3000], "context": str(context)[:1000], "framework": {"assumptions_to_test": ["Qual hipótese precisa ser verdadeira?", "Que evidência poderia falsificá-la?"], "risks": ["O que pode dar errado operacionalmente?", "Qual é o custo de oportunidade?", "Quais riscos financeiros, legais, de privacidade ou segurança existem?", "Que dependência externa pode falhar?"], "counterarguments": ["Quem seria prejudicado ou discordaria?", "Qual alternativa mais simples compete com a proposta?", "Qual evidência contradiz a ideia?", "Que premissa está sendo tratada como fato sem validação?"], "decision": "Defina um experimento pequeno, métrica de sucesso, orçamento máximo, responsável e critério de parada."}, "message": "Use estes pontos para uma crítica adversarial equilibrada; não trate a saída como decisão definitiva."}
    return {"ok": False, "message": f"Ação de debate desconhecida: {action}"}


def decision_matrix(action: str = "analyze", options: Any = None, criteria: Any = None) -> dict[str, Any]:
    """Organiza uma escolha por pesos locais, sem recomendar compras ou executar ações."""
    action = str(action or "analyze").lower().strip()
    if action == "status":
        return {
            "ok": True,
            "local_only": True,
            "message": "A matriz organiza critérios, pesos e notas; ela não compra, vende nem substitui uma decisão pessoal ou profissional.",
        }
    if action not in {"analyze", "compare"}:
        return {"ok": False, "message": f"Ação de matriz desconhecida: {action}"}
    clean_options = []
    for option in options if isinstance(options, list) else []:
        value = str(option or "").strip()
        if value and value not in clean_options:
            clean_options.append(value[:120])
    if not 2 <= len(clean_options) <= 8:
        return {"ok": False, "message": "Informe entre 2 e 8 opções diferentes para comparar."}
    if not isinstance(criteria, list) or not criteria:
        return {
            "ok": False,
            "message": "Informe ao menos um critério com name, weight (1 a 5) e scores para cada opção (0 a 10).",
            "template": {"name": "Custo", "weight": 4, "scores": {option: 0 for option in clean_options}},
        }
    if len(criteria) > 10:
        return {"ok": False, "message": "Use no máximo 10 critérios para manter a comparação clara."}
    normalized: list[dict[str, Any]] = []
    totals = {option: 0.0 for option in clean_options}
    total_weight = 0.0
    for index, criterion in enumerate(criteria, start=1):
        if not isinstance(criterion, dict):
            return {"ok": False, "message": f"O critério {index} precisa ser um objeto com name, weight e scores."}
        name = str(criterion.get("name", "")).strip()[:120]
        try:
            weight = float(criterion.get("weight", 0))
        except (TypeError, ValueError):
            weight = 0.0
        scores = criterion.get("scores")
        if not name or not 1 <= weight <= 5 or not isinstance(scores, dict):
            return {"ok": False, "message": f"O critério {index} precisa de nome, peso entre 1 e 5 e notas por opção."}
        clean_scores: dict[str, float] = {}
        for option in clean_options:
            try:
                score = float(scores[option])
            except (KeyError, TypeError, ValueError):
                return {"ok": False, "message": f"Informe uma nota de 0 a 10 para {option!r} no critério {name!r}."}
            if not 0 <= score <= 10:
                return {"ok": False, "message": f"A nota de {option!r} em {name!r} deve ficar entre 0 e 10."}
            clean_scores[option] = score
            totals[option] += score * weight
        total_weight += weight
        normalized.append({"name": name, "weight": weight, "scores": clean_scores})
    ranking = [
        {"option": option, "score": round(totals[option] / total_weight, 2)}
        for option in clean_options
    ]
    ranking.sort(key=lambda item: item["score"], reverse=True)
    return {
        "ok": True,
        "local_only": True,
        "method": "média ponderada de notas de 0 a 10",
        "options": clean_options,
        "criteria": normalized,
        "ranking": ranking,
        "message": "A opção no topo reflete somente os pesos e notas fornecidos. Revise os critérios antes de decidir.",
    }


def first_principles_decon(
    action: str = "analyze",
    problem: str = "",
    goal: str = "",
    constraints: str = "",
    plan_name: str = "",
    confirmed: bool = False,
) -> dict[str, Any]:
    """Transforma uma meta em perguntas fundamentais e microtarefas; salvar é opt-in."""
    action = str(action or "analyze").lower().strip()
    if action == "status":
        return {"ok": True, "local_only": True, "save_requires_confirmation": True}
    problem = str(problem or "").strip()
    goal = str(goal or "").strip()
    constraints = str(constraints or "").strip()
    if len(problem) < 10:
        return {"ok": False, "message": "Descreva o problema ou meta com pelo menos 10 caracteres."}
    plan = {
        "problem": problem[:3000],
        "goal": goal[:800] or "Definir um resultado observável e verificável.",
        "constraints": constraints[:1200] or "Definir tempo, orçamento, privacidade e recursos disponíveis.",
        "fundamental_questions": [
            "Qual resultado pode ser observado quando a meta estiver concluída?",
            "Quais fatos, recursos e restrições são realmente conhecidos — e o que ainda é suposição?",
            "Qual é a menor ação reversível que pode testar a principal suposição?",
            "Que condição faria o plano parar, mudar ou pedir ajuda?",
        ],
        "micro_tasks": [
            "Escrever uma frase de resultado mensurável.",
            "Listar fatos confirmados, suposições e informações faltantes separadamente.",
            "Escolher uma suposição de maior risco e definir uma forma barata de testá-la.",
            "Executar apenas o teste aprovado, registrar a evidência e ajustar o próximo passo.",
        ],
        "safety": "O roteiro é uma prévia local. Ele não executa, instala, compra, envia dados nem altera arquivos por conta própria.",
    }
    if action in {"analyze", "preview", "decompose"}:
        return {"ok": True, "preview_only": True, "plan": plan}
    if action != "save":
        return {"ok": False, "message": f"Ação de primeiros princípios desconhecida: {action}"}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de salvar este plano localmente."}
    try:
        stored = json.loads(_PRINCIPLES.read_text(encoding="utf-8")) if _PRINCIPLES.exists() else []
        if not isinstance(stored, list):
            stored = []
    except (OSError, json.JSONDecodeError):
        stored = []
    record = {"name": (str(plan_name).strip() or f"plano-{int(time.time())}")[:100], "saved_at": time.time(), "plan": plan}
    stored.append(record)
    _PRINCIPLES.parent.mkdir(parents=True, exist_ok=True)
    _PRINCIPLES.write_text(json.dumps(stored[-50:], ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "saved": record["name"], "path": str(_PRINCIPLES), "plan": plan}
