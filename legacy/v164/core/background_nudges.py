"""Lembretes proativos para o modo segundo plano: prazos e flashcards vencidos.

Só lê o estado local (work_toolkit e study_coach) e devolve frases curtas. Cada tipo de aviso aparece
no máximo uma vez por dia (e fora do horário silencioso), para o Rafael ajudar sem virar spam.
Quem mostra o aviso (bandeja ou balão) é o chamador; aqui não há rede nem ação no PC.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "memory" / "nudges.json"
QUIET_FROM, QUIET_TO = 22, 8  # sem avisos das 22h às 8h
MIN_DUE_CARDS = 5


def _load_state() -> dict[str, str]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def _save_state(state: dict[str, str]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    tmp.replace(STATE_PATH)


def is_quiet(now: datetime) -> bool:
    return now.hour >= QUIET_FROM or now.hour < QUIET_TO


def _deadline_line(today: date) -> str:
    from actions import work_toolkit as wt

    rows = wt.work_toolkit({"action": "deadline_list"}).get("deadlines", [])
    late = [r for r in rows if r["status"] == "atrasado"]
    now = [r for r in rows if r["days_left"] in (0, 1)]
    parts = []
    if now:
        parts.append("; ".join(f"{r['title']} ({'hoje' if r['days_left'] == 0 else 'amanhã'})" for r in now[:3]))
    if late:
        parts.append(f"{len(late)} atrasado(s): " + ", ".join(r["title"] for r in late[:3]))
    return "Prazos: " + " | ".join(parts) if parts else ""


def _cards_line() -> str:
    from actions.study_tools import due_count

    due = due_count()
    return f"{due} flashcards para revisar. Diga 'vamos estudar'." if due >= MIN_DUE_CARDS else ""


def collect(now: datetime | None = None) -> list[str]:
    """Avisos novos de agora (marca como mostrados hoje). Lista vazia no horário silencioso."""
    now = now or datetime.now()
    if is_quiet(now):
        return []
    today = now.date().isoformat()
    state = _load_state()
    found: list[str] = []
    for key, builder in (("deadlines", lambda: _deadline_line(now.date())), ("cards", _cards_line)):
        if state.get(key) == today:
            continue
        try:
            line = builder()
        except (OSError, ValueError, KeyError, ImportError):
            continue
        if line:
            found.append(line)
            state[key] = today
    if found:
        _save_state(state)
    return found


def status() -> dict[str, Any]:
    return {"quiet_hours": f"{QUIET_FROM}h-{QUIET_TO}h", "shown_today": [k for k, v in _load_state().items()
                                                                       if v == date.today().isoformat()]}
