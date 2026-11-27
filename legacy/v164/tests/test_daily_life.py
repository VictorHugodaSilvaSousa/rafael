"""Dia a dia: gastos, listas, hábitos, datas, calculadora segura, foco e resumo do dia."""
from datetime import date

import pytest

from actions import daily_life as dl

TODAY = date(2026, 11, 12)  # quinta-feira


@pytest.fixture(autouse=True)
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "STATE_PATH", tmp_path / "daily_life.json")
    monkeypatch.setattr(dl, "_today_reminders", lambda today: ["15:00 Dentista"])
    monkeypatch.setattr(dl, "_planner_tasks", lambda: ["Entregar relatório"])


def run(**params):
    return dl.daily_life(params, today=TODAY)


def test_expenses_add_and_summary():
    assert "R$ 35,90" in run(action="expense_add", amount="35,90", category="Mercado", text="pão")["message"]
    run(action="expense_add", amount=120, category="transporte")
    run(action="expense_add", amount="1.250,00", category="mercado", date="2026-10-30")
    summary = run(action="expense_summary")
    assert summary["total"] == 155.9 and summary["count"] == 2
    assert summary["by_category"] == {"transporte": 120.0, "mercado": 35.9}
    assert run(action="expense_summary", month="2026-10")["total"] == 1250.0


@pytest.mark.parametrize("amount", ["", "abc", -5, 0])
def test_expense_needs_valid_amount(amount):
    assert run(action="expense_add", amount=amount)["ok"] is False


def test_lists_add_dedupe_remove_clear():
    added = run(action="list_add", text="Arroz, feijão; leite")
    assert added["items"] == ["Arroz", "feijão", "leite"]
    assert run(action="list_add", text="arroz, café")["added"] == ["café"]
    assert run(action="list_remove", text="feijao")["items"] == ["Arroz", "leite", "café"]
    run(action="list_add", list="Filmes", text="Duna")
    assert run(action="lists")["lists"] == {"compras": 3, "filmes": 1}
    assert run(action="list_clear")["requires_confirmation"]
    assert run(action="list_show")["items"] == ["Arroz", "leite", "café"]
    assert run(action="list_clear", confirmed=True)["ok"] and run(action="list_show")["items"] == []


def test_habit_streak():
    for day in (date(2026, 11, 10), date(2026, 11, 11)):
        dl.daily_life({"action": "habit_done", "text": "Ler 20 min"}, today=day)
    status = run(action="habit_status")["habits"][0]
    assert status == {"habit": "ler 20 min", "done_today": False, "streak": 2}  # ontem ainda conta
    assert run(action="habit_done", text="ler 20 min")["streak"] == 3
    assert run(action="habit_done", text="ler 20 min")["streak"] == 3  # não conta duas vezes no dia
    assert dl.daily_life({"action": "habit_status"}, today=date(2026, 11, 15))["habits"][0]["streak"] == 0


def test_dates_yearly_and_upcoming():
    assert "todo ano" in run(action="date_add", text="Aniversário da mãe", date="1970-11-15")["message"]
    run(action="date_add", text="Prova de cálculo", date="2026-11-30")
    run(action="date_add", text="Evento passado", date="2026-01-01")
    upcoming = run(action="date_list", days=30)["upcoming"]
    assert upcoming == [{"text": "Aniversário da mãe", "date": "2026-11-15", "in_days": 3},
                        {"text": "Prova de cálculo", "date": "2026-11-30", "in_days": 18}]
    assert run(action="date_add", text="x", date="30/11")["ok"] is False
    assert run(action="date_remove", text="prova")["ok"] and len(run(action="date_list")["upcoming"]) == 1


def test_leap_day_birthday():
    dl.daily_life({"action": "date_add", "text": "Aniversário do Léo", "date": "2000-02-29"}, today=date(2027, 2, 20))
    assert dl.daily_life({"action": "date_list"}, today=date(2027, 2, 20))["upcoming"][0]["date"] == "2027-02-28"


@pytest.mark.parametrize("expression, result", [
    ("2+2*3", 8), ("(1.234,56 + 10) / 2", 622.28), ("15% de 200", 30.0), ("2^10", 1024),
    ("sqrt(144)", 12.0), ("10 % 3", 1), ("max(3, 7)", 7),
])
def test_calc(expression, result):
    assert run(action="calc", text=expression)["result"] == result


@pytest.mark.parametrize("expression", [
    "__import__('os').system('dir')", "open('x')", "a.b", "9**9**9", "1/0", "lambda: 1", "[1,2]", "'a'*3",
])
def test_calc_refuses_code(expression):
    assert run(action="calc", text=expression)["ok"] is False


def test_briefing_gathers_the_day():
    run(action="list_add", text="pão")
    run(action="habit_done", text="água")
    dl.daily_life({"action": "habit_done", "text": "treino"}, today=date(2026, 11, 11))
    run(action="date_add", text="Aniversário da mãe", date="1970-11-15")
    run(action="expense_add", amount=50, category="mercado")
    brief = run(action="briefing")
    assert brief["today"] == "quinta-feira, 12/11/2026"
    assert brief["reminders_today"] == ["15:00 Dentista"] and brief["tasks_open"] == ["Entregar relatório"]
    assert brief["habits_pending"] == ["treino"] and brief["shopping_list"] == ["pão"]
    assert brief["dates_next_7_days"][0]["in_days"] == 3 and brief["spent_this_month"] == 50.0


def test_focus_schedules_a_reminder(monkeypatch):
    from actions import reminder as r

    seen = {}
    monkeypatch.setattr(r, "reminder", lambda params: seen.update(params) or "Lembrete marcado em 12/11 às 10:25: x")
    result = run(action="focus", amount=25)
    assert result["ok"] and seen["in_minutes"] == 25 and "pausa" in seen["message"]


def test_corrupt_state_and_unknown_action(tmp_path):
    dl.STATE_PATH.write_text("{quebrado", encoding="utf-8")
    assert run(action="list_show")["items"] == []
    assert run(action="formatar")["ok"] is False


def test_daily_life_is_in_catalogs():
    from core.tool_catalog import TOOL_DECLARATIONS as full
    from core.tool_catalog.fast_voice import TOOL_DECLARATIONS as fast
    assert "daily_life" in {t["name"] for t in full} and "daily_life" in {t["name"] for t in fast}
