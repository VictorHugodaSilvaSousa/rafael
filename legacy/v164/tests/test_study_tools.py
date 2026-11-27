"""Estudo: SM-2, cartões em lote, leitura de material, sessão e estatísticas."""
from datetime import date, datetime

import pytest

from actions import study_coach as sc
from actions import study_tools as st

NOW = datetime(2026, 11, 12, 10, 0, 0)


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "_STATE", tmp_path / "study_coach.json")


def test_sm2_intervals_grow_and_failures_reset():
    card = {}
    st.sm2(card, 4, NOW)
    assert card["interval_days"] == 1 and card["repetitions"] == 1
    st.sm2(card, 4, NOW)
    assert card["interval_days"] == 6
    st.sm2(card, 4, NOW)
    assert card["interval_days"] == round(6 * 2.5)
    st.sm2(card, 1, NOW)
    assert card["interval_days"] == 1 and card["repetitions"] == 0 and card["lapses"] == 1
    assert card["ease"] >= st.MIN_EASE
    assert card["next_review"].startswith("2026-11-13")


def test_ease_never_below_floor():
    card = {}
    for _ in range(30):
        st.sm2(card, 1, NOW)
    assert card["ease"] == st.MIN_EASE


def test_bulk_cards_dedupe_and_limit():
    result = sc.study_coach({"action": "add_cards", "topic": "SO", "cards": [
        {"front": "O que é processo?", "back": "Programa em execução"},
        {"front": "o que é processo?", "back": "repetido"},
        {"front": "", "back": "vazio"},
        "lixo",
    ]})
    assert result["added"] == 1 and result["skipped"] == 3
    assert sc.study_coach({"action": "add_cards", "cards": []})["ok"] is False
    many = [{"front": f"p{n}", "back": "r"} for n in range(100)]
    assert sc.study_coach({"action": "add_cards", "cards": many})["added"] == st.MAX_BULK_CARDS


def test_session_orders_due_cards_and_stats_track_streak():
    sc.study_coach({"action": "add_cards", "topic": "SO", "cards": [{"front": "a", "back": "1"}, {"front": "b", "back": "2"}]})
    session = sc.study_coach({"action": "session", "count": 1})
    assert len(session["cards"]) == 1 and session["due_total"] == 2
    rated = sc.study_coach({"action": "rate_card", "card_id": session["cards"][0]["id"], "rating": 5})
    assert rated["card"]["interval_days"] >= 5
    stats = sc.study_coach({"action": "stats"})
    assert stats["cards"] == 2 and stats["due_now"] == 1 and stats["streak_days"] == 1
    assert sc.study_coach({"action": "session"})["due_total"] == 1


def test_streak_counts_back_from_yesterday():
    today = date(2026, 11, 12)
    assert st.streak(["2026-11-10", "2026-11-11"], today) == 2
    assert st.streak(["2026-11-12", "2026-11-11"], today) == 2
    assert st.streak(["2026-11-09"], today) == 0


def test_read_material_pages_and_refuses_unknown_types(tmp_path):
    book = tmp_path / "so.txt"
    book.write_text("x" * 30_000, encoding="utf-8")
    added = sc.study_coach({"action": "add_material", "path": str(book), "topic": "SO"})
    first = sc.study_coach({"action": "read_material", "material_id": added["material"]["id"]})
    assert len(first["text"]) == st.MAX_READ_CHARS and first["next_offset"] == st.MAX_READ_CHARS
    last = sc.study_coach({"action": "read_material", "material_id": added["material"]["id"], "offset": 24_000})
    assert last["next_offset"] is None
    exe = tmp_path / "x.exe"
    exe.write_bytes(b"MZ")
    assert sc.study_coach({"action": "read_material", "path": str(exe)})["ok"] is False
    assert sc.study_coach({"action": "read_material", "material_id": "nao"})["ok"] is False


def test_due_count_for_agent_context():
    sc.study_coach({"action": "add_cards", "cards": [{"front": "a", "back": "1"}]})
    assert st.due_count() == 1
