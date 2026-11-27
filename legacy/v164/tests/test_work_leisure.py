"""work_toolkit e leisure_hub: offline, estado isolado em tmp_path."""
from datetime import date

import pytest

from actions import leisure_hub as lh
from actions import work_toolkit as wt


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(wt, "STATE_PATH", tmp_path / "work.json")
    monkeypatch.setattr(lh, "STATE_PATH", tmp_path / "leisure.json")
    monkeypatch.setattr(wt, "_today", lambda: date(2026, 11, 12))


def w(**kw):
    return wt.work_toolkit(kw)


def l(**kw):
    return lh.leisure_hub(kw)


@pytest.mark.parametrize("expr, out", [("12*(3+4)/2", 42), ("2^10", 1024), ("sqrt(144)+1,5", 13.5), ("10 ÷ 4", 2.5)])
def test_calc(expr, out):
    assert w(action="calc", expression=expr)["result"] == out


@pytest.mark.parametrize("expr", ["__import__('os').system('x')", "2**99999", "1/0", "abs.__class__", "a+1", ""])
def test_calc_refuses_unsafe(expr):
    assert w(action="calc", expression=expr)["ok"] is False


@pytest.mark.parametrize("value, src, dst, out", [(5, "km", "mi", 3.106856), (100, "c", "f", 212), (1, "gb", "mb", 1000),
                                                    (2, "h", "min", 120), (72, "km/h", "m/s", 20), (1, "lb", "kg", 0.453592)])
def test_convert(value, src, dst, out):
    assert w(action="convert", value=value, **{"from": src, "to": dst})["result"] == pytest.approx(out, rel=1e-4)


def test_convert_rejects_mixed_groups():
    assert w(action="convert", value=1, **{"from": "kg", "to": "km"})["ok"] is False


def test_deadlines():
    assert w(action="deadline_add", title="Entrega TCC", date="20/11")["deadline"]["days_left"] == 8
    assert w(action="deadline_add", title="Pagar boleto", date="+2")["deadline"]["days_left"] == 2
    assert w(action="deadline_add", title="Velho", date="2026-11-01")["deadline"]["status"] == "atrasado"
    assert w(action="deadline_add", title="x", date="32/13")["ok"] is False
    rows = w(action="deadline_list")["deadlines"]
    assert [r["title"] for r in rows] == ["Velho", "Pagar boleto", "Entrega TCC"]
    assert w(action="deadline_done", title="boleto")["ok"]
    assert len(w(action="deadline_list")["deadlines"]) == 2
    assert len(w(action="deadline_list", all=True)["deadlines"]) == 3
    assert w(action="deadline_remove", title="velho")["ok"] and w(action="deadline_remove", title="nada")["ok"] is False


def test_journal_week():
    w(action="journal_add", text="Dia bom", mood=5)
    w(action="journal_add", text="Cansado", mood=2)
    w(action="journal_add", text="sem humor")
    week = w(action="journal_week")
    assert week["entries"] == 3 and week["mood_avg"] == 3.5 and week["days_written"] == 1
    assert w(action="journal_add", text="")["ok"] is False


def test_unknown_actions():
    assert w(action="rm -rf")["ok"] is False and l(action="rm -rf")["ok"] is False


def test_watch_queue():
    assert l(action="watch_add", title="Frieren", kind="Anime")["ok"]
    assert l(action="watch_add", title="frieren")["ok"] is False  # repetido
    l(action="watch_add", title="Hades", kind="game")
    assert l(action="watch_pick", kind="anime")["pick"]["title"] == "Frieren"
    assert l(action="watch_done", title="friE", rating=9)["message"].endswith("nota 5.")
    assert l(action="watch_pick", kind="anime")["ok"] is False
    assert [i["title"] for i in l(action="watch_list")["items"]] == ["Hades"]
    assert l(action="watch_remove", title="hades")["ok"]


def test_roll_and_decide():
    for _ in range(50):
        r = l(action="roll", dice="2d6+3")
        assert 5 <= r["total"] <= 15 and len(r["rolls"]) == 2
    assert 1 <= l(action="roll", dice="d20")["total"] <= 20
    assert l(action="roll", dice="99d6")["ok"] is False and l(action="roll", dice="abc")["ok"] is False
    assert l(action="decide", options="pizza ou sushi")["choice"] in {"pizza", "sushi"}
    assert l(action="decide")["choice"] in {"cara", "coroa"}
    assert l(action="decide", options=["só uma"])["ok"] is False


def test_quiz_score():
    l(action="quiz_record", topic="Historia", correct=True)
    l(action="quiz_record", topic="historia", correct=True)
    assert l(action="quiz_record", topic="historia", correct=False)["streak"] == 0
    stats = l(action="quiz_stats")["topics"]["historia"]
    assert (stats["right"], stats["wrong"], stats["best_streak"], stats["accuracy"]) == (2, 1, 2, 67)
    assert l(action="quiz_record", topic="x")["ok"] is False


def test_rpg_campaign():
    assert l(action="rpg_state")["ok"] is False
    l(action="rpg_start", name="Rafa", setting="floresta")
    r = l(action="rpg_update", hp_delta=-5, gold_delta=15, add_item="espada")
    assert r["state"]["hp"] == 15 and r["state"]["gold"] == 25 and r["state"]["items"] == ["espada"]
    assert l(action="rpg_update", hp_delta=-99)["state"]["hp"] == 0
    assert l(action="rpg_update", hp_delta=500)["state"]["hp"] == 20  # nunca passa do máximo
    assert l(action="rpg_update", hp_delta="abc")["ok"] is False
    l(action="rpg_log", text="Achou a caverna")
    assert l(action="rpg_state")["state"]["log"] == ["Achou a caverna"]
