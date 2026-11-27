"""Tutor de estudos local, leve e sem monitoramento contínuo.

O módulo mantém planos, materiais e flashcards em JSON. Ele não lê a tela,
não grava microfone e não envia materiais para a rede. Pesquisa externa ou
análise de um arquivo deve ser solicitada separadamente pelo usuário.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from actions import study_tools

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "study_coach.json"
_MAX_ITEMS = 1000


def _clean(value: Any, limit: int = 500) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def _save_note(topic: str, text: str) -> Path:
    """Material colado no chat vira um arquivo em memory/notes (o modelo não precisa inventar um caminho)."""
    notes = _STATE.parent / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", topic.lower()).strip("_")[:40] or "material"
    path = notes / f"{slug}_{uuid.uuid4().hex[:6]}.txt"
    path.write_text(text.replace("\x00", "")[:50_000], encoding="utf-8")
    return path


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_STATE.read_text(encoding="utf-8")) if _STATE.exists() else {}
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix="study_coach_", suffix=".tmp", dir=_STATE.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, _STATE)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def _ensure(data: dict[str, Any]) -> None:
    for key in ("plans", "materials", "cards", "quiz_history"):
        if not isinstance(data.get(key), list):
            data[key] = []


def _find(items: list[dict[str, Any]], item_id: Any) -> dict[str, Any] | None:
    wanted = _clean(item_id, 80)
    return next((item for item in items if str(item.get("id")) == wanted), None)


def _level(value: Any) -> str:
    text = _clean(value, 30).lower()
    return text if text in {"iniciante", "intermediário", "intermediario", "avançado", "avancado"} else "iniciante"


def _due(card: dict[str, Any]) -> bool:
    value = _clean(card.get("next_review"), 40)
    if not value:
        return True
    try:
        return datetime.fromisoformat(value) <= _now()
    except ValueError:
        return True


def _make_question(topic: str, level: str, index: int) -> dict[str, Any]:
    prompts = {
        "iniciante": f"Explique com suas próprias palavras o que é {topic} e dê um exemplo prático.",
        "intermediário": f"Compare duas abordagens importantes em {topic} e diga quando usaria cada uma.",
        "avançado": f"Analise uma limitação ou trade-off de {topic}, proponha uma solução e justifique os riscos.",
    }
    return {"id": f"q{index}_{uuid.uuid4().hex[:6]}", "question": prompts.get(level, prompts["iniciante"]), "topic": topic, "level": level, "expected": "resposta argumentada; a correção será feita pelo Rafael com critérios de clareza, precisão e exemplos"}


def study_coach(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "status"), 50).lower()
    data = _load()
    _ensure(data)
    plans: list[dict[str, Any]] = data["plans"]
    materials: list[dict[str, Any]] = data["materials"]
    cards: list[dict[str, Any]] = data["cards"]
    history: list[dict[str, Any]] = data["quiz_history"]

    if action in {"status", "progress"}:
        due_cards = sum(1 for card in cards if _due(card))
        return {"ok": True, "summary": {"plans": len(plans), "materials": len(materials), "cards": len(cards), "cards_due": due_cards, "quiz_attempts": len(history)}, "local_only": True}

    if action in {"create_plan", "plan"}:
        topic = _clean(args.get("topic") or args.get("goal"), 200)
        if not topic:
            return {"ok": False, "message": "Informe o tema ou objetivo do plano."}
        days = max(1, min(365, int(args.get("days", 7) or 7)))
        minutes = max(10, min(240, int(args.get("minutes_per_day", 25) or 25)))
        plan = {"id": uuid.uuid4().hex[:10], "topic": topic, "level": _level(args.get("level")), "days": days, "minutes_per_day": minutes, "created_at": _now().isoformat(sep=" "), "steps": [
            {"day": 1, "goal": "Mapear conceitos básicos e registrar dúvidas"},
            {"day": max(2, days // 3), "goal": "Resolver exercícios e criar flashcards"},
            {"day": max(3, (days * 2) // 3), "goal": "Fazer quiz sem consultar o material"},
            {"day": days, "goal": "Revisar erros e explicar o tema com suas palavras"},
        ]}
        plans.append(plan)
        data["plans"] = plans[-100:]
        _save(data)
        return {"ok": True, "plan": plan, "message": "Plano criado localmente; ele não inicia tarefas em segundo plano."}

    if action in {"list_plans", "plans"}:
        return {"ok": True, "plans": plans[-100:], "local_only": True}

    if action in {"add_material", "material_add"}:
        path_text = _clean(args.get("path"), 1000)
        path = Path(path_text).expanduser() if path_text else None
        if (path is None or not path.is_file()) and _clean(args.get("text"), 20000):
            path = _save_note(_clean(args.get("topic"), 160) or "material", str(args.get("text")))
        if path is None or not path.exists() or not path.is_file():
            return {"ok": False, "message": "Informe um caminho local de arquivo existente ou o texto do material (text)."}
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        material = {"id": uuid.uuid4().hex[:10], "name": path.name, "path": str(path.resolve()), "bytes": size, "topic": _clean(args.get("topic"), 160), "added_at": _now().isoformat(sep=" ")}
        materials.append(material)
        data["materials"] = materials[-200:]
        _save(data)
        return {"ok": True, "material": material, "message": "Material catalogado localmente; seu conteúdo não foi enviado."}

    if action in {"list_materials", "materials"}:
        return {"ok": True, "materials": materials[-200:], "local_only": True}

    if action in {"add_card", "flashcard_add"}:
        front = _clean(args.get("front") or args.get("question"), 500)
        back = _clean(args.get("back") or args.get("answer"), 800)
        if not front or not back:
            return {"ok": False, "message": "Informe frente/pergunta e verso/resposta do flashcard."}
        card = {"id": uuid.uuid4().hex[:10], "front": front, "back": back, "topic": _clean(args.get("topic"), 160), "level": _level(args.get("level")), "interval_days": 1, "next_review": _now().isoformat(sep=" "), "reviews": 0}
        cards.append(card)
        data["cards"] = cards[-_MAX_ITEMS:]
        _save(data)
        return {"ok": True, "card": card}

    if action == "add_cards":
        result = study_tools.add_cards(data, args, _now(), _MAX_ITEMS)
        if result["ok"]:
            _save(data)
        return result

    if action in {"read_material", "read"}:
        return study_tools.read_material(data, args)

    if action in {"session", "study_now"}:
        return study_tools.session(cards, args, _due)

    if action == "stats":
        return study_tools.stats(data, _now().date(), _due)

    if action in {"list_cards", "flashcards", "review"}:
        topic = _clean(args.get("topic"), 160).lower()
        due = [card for card in cards if (not topic or str(card.get("topic", "")).lower() == topic) and (action != "review" or _due(card))]
        return {"ok": True, "cards": due[:50], "count": len(due), "review_only": action == "review"}

    if action in {"rate_card", "review_card"}:
        card = _find(cards, args.get("card_id"))
        if card is None:
            return {"ok": False, "message": "Flashcard não encontrado."}
        try:
            rating = max(1, min(5, int(args.get("rating", 3))))
        except (TypeError, ValueError):
            rating = 3
        study_tools.sm2(card, rating, _now())  # repetição espaçada SM-2
        study_tools.note_review_day(data, _now().date())
        _save(data)
        return {"ok": True, "card": card, "message": "Revisão registrada localmente."}

    if action in {"quiz", "quiz_adaptive", "test"}:
        topic = _clean(args.get("topic") or "o tema estudado", 200)
        level = _level(args.get("level"))
        try:
            count = max(1, min(10, int(args.get("count", 5) or 5)))
        except (TypeError, ValueError):
            count = 5
        selected = [card for card in cards if (not _clean(args.get("topic"), 160) or str(card.get("topic", "")).lower() == _clean(args.get("topic"), 160).lower())][:count]
        questions = [{"id": card["id"], "question": card["front"], "topic": card.get("topic", topic), "level": card.get("level", level), "answer_expected": card["back"]} for card in selected]
        questions += [_make_question(topic, level, index) for index in range(len(questions) + 1, count + 1)]
        quiz = {"id": uuid.uuid4().hex[:10], "topic": topic, "level": level, "created_at": _now().isoformat(sep=" "), "questions": questions}
        history.append({"id": quiz["id"], "topic": topic, "level": level, "created_at": quiz["created_at"], "questions": len(questions)})
        data["quiz_history"] = history[-100:]
        _save(data)
        return {"ok": True, "quiz": quiz, "adaptive": True, "message": "Responda sem consultar o material; a próxima dificuldade pode ser ajustada pelo seu desempenho."}

    if action in {"answer", "grade"}:
        question = _clean(args.get("question"), 1000)
        answer = _clean(args.get("answer"), 1500)
        if not answer:
            return {"ok": False, "message": "Informe a resposta para eu avaliar."}
        card = next((item for item in cards if item.get("front", "").lower() == question.lower() or str(item.get("id")) == question), None)
        if card:
            expected = str(card.get("back", ""))
            tokens = {token for token in expected.lower().split() if len(token) > 3}
            matched = sum(1 for token in tokens if token in answer.lower())
            score = round(min(1.0, matched / max(1, min(8, len(tokens)))), 2)
            return {"ok": True, "score": score, "level": "consolidado" if score >= 0.7 else "revisar", "feedback": "A resposta contém os conceitos principais." if score >= 0.7 else "Reveja a definição e inclua um exemplo ou consequência.", "expected_concepts": sorted(tokens)[:12]}
        return {"ok": True, "score": None, "feedback": "Para perguntas abertas, avalie clareza, precisão, exemplo, limitações e capacidade de explicar sem copiar.", "answer_received": answer[:300]}

    if action in {"schedule_review", "review_later", "agendar_revisao"}:
        topic = _clean(args.get("topic"), 160)
        if not topic:
            return {"ok": False, "message": "Informe o tema ou atividade a revisar."}
        try:
            days = max(1, min(60, int(args.get("days", 1) or 1)))
            hour, minute = (int(part) for part in (_clean(args.get("time"), 5) or "19:00").split(":"))
            when = (_now() + timedelta(days=days)).replace(hour=hour, minute=minute, second=0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "Use days entre 1 e 60 e time no formato HH:MM."}
        card = {"id": uuid.uuid4().hex[:10],
                "front": _clean(args.get("front") or args.get("question") or f"Revisar: {topic}", 500),
                "back": _clean(args.get("back") or args.get("answer") or "Refaça a atividade sem consultar e explique com suas palavras.", 800),
                "topic": topic, "level": _level(args.get("level")), "interval_days": days,
                "next_review": when.isoformat(sep=" "), "reviews": 0}
        cards.append(card)
        data["cards"] = cards[-_MAX_ITEMS:]
        _save(data)
        try:
            from actions.reminder import reminder
            notice = reminder({"date": when.strftime("%Y-%m-%d"), "time": when.strftime("%H:%M"),
                               "message": f"Hora de revisar: {topic}"}, player=player)
        except Exception as exc:  # o flashcard já está salvo; o lembrete é um extra
            notice = f"Lembrete do Windows não criado: {exc}"
        return {"ok": True, "card": card, "review_at": when.isoformat(sep=" "), "reminder": notice}

    if action in {"debate", "socratic"}:
        topic = _clean(args.get("topic"), 200)
        if not topic:
            return {"ok": False, "message": "Informe a ideia ou tema do debate."}
        return {"ok": True, "topic": topic, "questions": [f"Qual é a afirmação central sobre {topic}?", "Que evidência sustenta essa afirmação?", "Qual é o melhor contraexemplo?", "Que hipótese, se falsa, derrubaria seu argumento?", "Como você explicaria a conclusão para um iniciante?"], "local_only": True}

    return {"ok": False, "message": "Ação inválida. Use status, create_plan, add_material, read_material, add_card, add_cards, session, review, rate_card, stats, quiz, answer ou debate."}


__all__ = ["study_coach"]
