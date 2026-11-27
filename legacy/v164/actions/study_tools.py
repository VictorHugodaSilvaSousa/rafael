"""Ferramentas de estudo do study_coach: repetição espaçada SM-2, cartões em lote, leitura de
material, sessão de revisão e estatísticas. Tudo local, sem rede.

Funções puras sobre o dicionário de estado do study_coach; quem salva é o chamador.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

MAX_BULK_CARDS = 40
MAX_READ_CHARS = 12_000
MAX_PDF_PAGES = 60
READABLE = {".txt", ".md", ".markdown", ".csv", ".py", ".js", ".json", ".html", ".pdf"}
MIN_EASE = 1.3
MAX_INTERVAL_DAYS = 365


def _clean(value: Any, limit: int) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def sm2(card: dict[str, Any], rating: int, now: datetime) -> dict[str, Any]:
    """SM-2 clássico. rating 1-5 (1 = não lembrei, 5 = fácil): 1 e 2 reiniciam o cartão."""
    quality = {1: 0, 2: 2, 3: 3, 4: 4, 5: 5}[max(1, min(5, int(rating)))]
    ease = float(card.get("ease", 2.5) or 2.5)
    reps = int(card.get("repetitions", 0) or 0)
    interval = int(card.get("interval_days", 1) or 1)
    if quality < 3:
        reps, interval = 0, 1
        card["lapses"] = int(card.get("lapses", 0) or 0) + 1
    else:
        reps += 1
        # 1º acerto: 1 dia (5 dias se foi 'fácil'); 2º: 6 dias; depois intervalo x facilidade.
        interval = (5 if quality == 5 else 1) if reps == 1 else 6 if reps == 2 else max(1, round(interval * ease))
    ease = max(MIN_EASE, ease + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    card.update(ease=round(ease, 2), repetitions=reps, interval_days=min(MAX_INTERVAL_DAYS, interval),
                last_rating=int(rating), last_review=now.isoformat(sep=" "))
    card["next_review"] = (now + timedelta(days=card["interval_days"])).isoformat(sep=" ")
    card["reviews"] = int(card.get("reviews", 0) or 0) + 1
    return card


def note_review_day(data: dict[str, Any], today: date) -> None:
    days = data.setdefault("review_days", [])
    stamp = today.isoformat()
    if stamp not in days:
        days.append(stamp)
        del days[:-400]


def streak(days: list[str], today: date) -> int:
    """Dias seguidos com revisão, contando até ontem se hoje ainda não revisou."""
    seen = {d for d in days if isinstance(d, str)}
    cursor = today if today.isoformat() in seen else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in seen:
        count += 1
        cursor -= timedelta(days=1)
    return count


def add_cards(data: dict[str, Any], args: dict[str, Any], now: datetime, max_items: int) -> dict[str, Any]:
    raw = args.get("cards")
    if not isinstance(raw, list) or not raw:
        return {"ok": False, "message": "Envie cards: lista de {front, back} (até 40 por vez)."}
    topic, level = _clean(args.get("topic"), 160), _clean(args.get("level"), 30).lower() or "iniciante"
    existing = {str(c.get("front", "")).lower() for c in data["cards"]}
    added = skipped = 0
    for item in raw[:MAX_BULK_CARDS]:
        if not isinstance(item, dict):
            skipped += 1
            continue
        front = _clean(item.get("front") or item.get("question"), 500)
        back = _clean(item.get("back") or item.get("answer"), 800)
        if not front or not back or front.lower() in existing:
            skipped += 1
            continue
        existing.add(front.lower())
        data["cards"].append({"id": uuid.uuid4().hex[:10], "front": front, "back": back, "topic": topic, "level": level,
                              "interval_days": 1, "ease": 2.5, "repetitions": 0, "next_review": now.isoformat(sep=" "),
                              "reviews": 0})
        added += 1
    data["cards"] = data["cards"][-max_items:]
    return {"ok": added > 0, "added": added, "skipped": skipped, "total": len(data["cards"]),
            "message": f"{added} cartões criados" + (f", {skipped} ignorados (vazios ou repetidos)." if skipped else ".")}


def read_material(data: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    """Lê o texto de um material catalogado (id) ou de um arquivo (path), em páginas de 12 mil caracteres."""
    path = None
    wanted = _clean(args.get("material_id") or args.get("id"), 80)
    if wanted:
        item = next((m for m in data["materials"] if str(m.get("id")) == wanted), None)
        path = Path(item["path"]) if item else None
    elif args.get("path"):
        path = Path(str(args["path"])).expanduser()
    if path is None or not path.is_file():
        return {"ok": False, "message": "Material não encontrado. Use material_id de list_materials ou path."}
    if path.suffix.lower() not in READABLE:
        return {"ok": False, "message": f"Só leio {', '.join(sorted(READABLE))}."}
    try:
        if path.suffix.lower() == ".pdf":
            from pypdf import PdfReader

            pages = PdfReader(str(path)).pages[:MAX_PDF_PAGES]
            text = "\n\n".join((page.extract_text() or "") for page in pages)
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
    except ImportError:
        return {"ok": False, "message": "Para PDF falta a biblioteca pypdf."}
    except (OSError, ValueError) as exc:
        return {"ok": False, "message": f"Não consegui ler o material: {type(exc).__name__}"}
    try:
        offset = max(0, int(args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    chunk = text[offset:offset + MAX_READ_CHARS]
    more = offset + MAX_READ_CHARS < len(text)
    return {"ok": True, "name": path.name, "text": chunk, "offset": offset, "total_chars": len(text),
            "next_offset": offset + MAX_READ_CHARS if more else None,
            "message": "Texto do material. Crie cartões (add_cards) e perguntas a partir dele."}


def session(cards: list[dict[str, Any]], args: dict[str, Any], is_due) -> dict[str, Any]:
    """Próximos cartões vencidos (mais atrasados primeiro) para estudar agora."""
    try:
        count = max(1, min(20, int(args.get("count") or 8)))
    except (TypeError, ValueError):
        count = 8
    topic = _clean(args.get("topic"), 160).lower()
    due = [c for c in cards if is_due(c) and (not topic or str(c.get("topic", "")).lower() == topic)]
    due.sort(key=lambda c: str(c.get("next_review") or ""))
    return {"ok": True, "cards": [{"id": c["id"], "front": c["front"], "topic": c.get("topic", "")} for c in due[:count]],
            "due_total": len(due),
            "how": "Mostre só a frente, espere a resposta, compare com o verso (back via review) e registre rate_card 1-5."
                   if due else "", "message": "Nada vencido agora." if not due else f"{len(due)} cartões para revisar."}


def stats(data: dict[str, Any], today: date, is_due) -> dict[str, Any]:
    cards = data["cards"]
    topics: dict[str, dict[str, int]] = {}
    for card in cards:
        row = topics.setdefault(str(card.get("topic") or "geral"), {"cards": 0, "dominados": 0, "vencidos": 0})
        row["cards"] += 1
        row["dominados"] += 1 if int(card.get("interval_days", 1) or 1) >= 21 else 0
        row["vencidos"] += 1 if is_due(card) else 0
    reviewed = [c for c in cards if c.get("reviews")]
    hard = sorted((c for c in cards if int(c.get("lapses", 0) or 0) > 0), key=lambda c: -int(c.get("lapses", 0)))[:5]
    return {"ok": True, "cards": len(cards), "due_now": sum(1 for c in cards if is_due(c)), "reviewed": len(reviewed),
            "streak_days": streak(data.get("review_days", []), today), "by_topic": topics,
            "hardest": [{"front": c["front"], "lapses": c.get("lapses", 0)} for c in hard]}


def due_count() -> int:
    """Cartões vencidos agora, para o contexto do agente (0 se não houver estudo)."""
    from actions import study_coach as sc

    data = sc._load()
    sc._ensure(data)
    return sum(1 for card in data["cards"] if sc._due(card))
