"""Dia a dia: gastos, listas, hábitos, datas importantes, calculadora, foco e resumo do dia.

Uma ferramenta só (``daily_life``) para não inflar o catálogo. Tudo local, em
``memory/agent/daily_life.json``; sem rede e sem dependências. Apagar em massa
(``clear``) exige ``confirmed``.
"""
from __future__ import annotations

import ast
import json
import math
import operator
import re
import threading
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "memory" / "agent" / "daily_life.json"

MAX_EXPENSES = 5000
MAX_LIST_ITEMS = 200
MAX_LISTS = 30
MAX_HABITS = 30
MAX_DATES = 200

_LOCK = threading.Lock()


def _clean(value: object, limit: int = 120) -> str:
    return " ".join(str(value or "").split())[:limit]


def _key(value: object) -> str:
    raw = unicodedata.normalize("NFKD", _clean(value, 60).lower())
    return "".join(ch for ch in raw if not unicodedata.combining(ch))


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("expenses", [])
    data.setdefault("lists", {})
    data.setdefault("habits", {})
    data.setdefault("dates", [])
    return data


def _save(data: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_name(STATE_PATH.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(STATE_PATH)


def _money(value: float) -> str:
    return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ── gastos ───────────────────────────────────────────────────────────────────

def _parse_amount(value: object) -> float | None:
    text = str(value if value is not None else "").strip().lower().replace("r$", "").replace(" ", "")
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        amount = round(float(text), 2)
    except ValueError:
        return None
    return amount if 0 < amount < 10_000_000 else None


def _expense_add(data: dict, p: dict, today: date) -> dict[str, Any]:
    amount = _parse_amount(p.get("amount"))
    if amount is None:
        return {"ok": False, "message": "Preciso do valor (amount), ex.: 35,90."}
    entry = {"date": _clean(p.get("date"), 10) or today.isoformat(), "amount": amount,
             "category": _key(p.get("category")) or "outros", "note": _clean(p.get("text"))}
    try:
        date.fromisoformat(entry["date"])
    except ValueError:
        return {"ok": False, "message": "date precisa ser YYYY-MM-DD."}
    data["expenses"] = (data["expenses"] + [entry])[-MAX_EXPENSES:]
    month = _month_total(data, entry["date"][:7])
    return {"ok": True, "message": f"Anotado: {_money(amount)} em {entry['category']}. Total do mês: {_money(month)}."}


def _month_total(data: dict, month: str) -> float:
    return round(sum(e["amount"] for e in data["expenses"] if e["date"].startswith(month)), 2)


def _expense_summary(data: dict, p: dict, today: date) -> dict[str, Any]:
    month = _clean(p.get("month"), 7) or today.isoformat()[:7]
    rows = [e for e in data["expenses"] if e["date"].startswith(month)]
    by_category: dict[str, float] = {}
    for entry in rows:
        by_category[entry["category"]] = round(by_category.get(entry["category"], 0) + entry["amount"], 2)
    ranked = dict(sorted(by_category.items(), key=lambda item: -item[1]))
    return {"ok": True, "month": month, "total": _month_total(data, month), "count": len(rows),
            "by_category": ranked, "last": rows[-5:]}


# ── listas ───────────────────────────────────────────────────────────────────

def _list_action(data: dict, action: str, p: dict) -> dict[str, Any]:
    lists = data["lists"]
    name = _key(p.get("list")) or "compras"
    if action == "lists":
        return {"ok": True, "lists": {key: len(items) for key, items in lists.items()}}
    items = lists.get(name, [])
    if action == "list_show":
        return {"ok": True, "list": name, "items": items}
    text = _clean(p.get("text"))
    if action == "list_add":
        new = [_clean(part) for part in text.replace(";", ",").split(",") if _clean(part)]
        if not new:
            return {"ok": False, "message": "Diga o que adicionar (text)."}
        if name not in lists and len(lists) >= MAX_LISTS:
            return {"ok": False, "message": f"Limite de {MAX_LISTS} listas."}
        have = {_key(item) for item in items}
        added = [item for item in new if _key(item) not in have]
        lists[name] = (items + added)[:MAX_LIST_ITEMS]
        return {"ok": True, "list": name, "added": added, "items": lists[name]}
    if action == "list_remove":
        target = _key(text)
        kept = [item for item in items if target not in _key(item)] if target else items
        if len(kept) == len(items):
            return {"ok": False, "message": "Não achei esse item na lista."}
        lists[name] = kept
        return {"ok": True, "list": name, "removed": len(items) - len(kept), "items": kept}
    if action == "list_clear":
        if not bool(p.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True, "message": f"Apagar a lista '{name}' inteira? Confirme."}
        lists.pop(name, None)
        return {"ok": True, "message": f"Lista '{name}' apagada."}
    return {"ok": False, "message": "Ação de lista inválida."}


# ── hábitos ──────────────────────────────────────────────────────────────────

def _streak(days: list[str], today: date) -> int:
    done = set(days)
    cursor = today if today.isoformat() in done else today - timedelta(days=1)
    count = 0
    while cursor.isoformat() in done:
        count += 1
        cursor -= timedelta(days=1)
    return count


def _habit_action(data: dict, action: str, p: dict, today: date) -> dict[str, Any]:
    habits = data["habits"]
    if action == "habit_status":
        return {"ok": True, "habits": [
            {"habit": name, "done_today": today.isoformat() in days, "streak": _streak(days, today)}
            for name, days in habits.items()]}
    name = _key(p.get("text"))
    if not name:
        return {"ok": False, "message": "Diga o hábito (text)."}
    if action == "habit_remove":
        return {"ok": True, "message": "Hábito removido."} if habits.pop(name, None) is not None \
            else {"ok": False, "message": "Não achei esse hábito."}
    if name not in habits and len(habits) >= MAX_HABITS:
        return {"ok": False, "message": f"Limite de {MAX_HABITS} hábitos."}
    days = habits.setdefault(name, [])
    if today.isoformat() not in days:
        days.append(today.isoformat())
        habits[name] = days[-400:]
    streak = _streak(habits[name], today)
    return {"ok": True, "message": f"Hábito '{name}' feito hoje. Sequência: {streak} dia(s).", "streak": streak}


# ── datas importantes ────────────────────────────────────────────────────────

def _next_occurrence(entry: dict, today: date) -> date | None:
    try:
        when = date.fromisoformat(entry["date"])
    except (KeyError, ValueError):
        return None
    if not entry.get("yearly"):
        return when if when >= today else None
    for year in (today.year, today.year + 1):
        try:
            candidate = when.replace(year=year)
        except ValueError:  # 29/02 em ano não bissexto
            candidate = date(year, 2, 28)
        if candidate >= today:
            return candidate
    return None


def upcoming_dates(data: dict, today: date, days: int = 30) -> list[dict[str, Any]]:
    rows = []
    for entry in data["dates"]:
        when = _next_occurrence(entry, today)
        if when is not None and (when - today).days <= days:
            rows.append({"text": entry["text"], "date": when.isoformat(), "in_days": (when - today).days})
    return sorted(rows, key=lambda row: row["in_days"])


def _date_action(data: dict, action: str, p: dict, today: date) -> dict[str, Any]:
    if action == "date_list":
        return {"ok": True, "upcoming": upcoming_dates(data, today, int(p.get("days", 60) or 60))}
    text = _clean(p.get("text"))
    if action == "date_remove":
        kept = [entry for entry in data["dates"] if _key(text) not in _key(entry["text"])] if text else data["dates"]
        if len(kept) == len(data["dates"]):
            return {"ok": False, "message": "Não achei essa data."}
        data["dates"] = kept
        return {"ok": True, "message": "Data removida."}
    try:
        when = date.fromisoformat(_clean(p.get("date"), 10))
    except ValueError:
        return {"ok": False, "message": "date precisa ser YYYY-MM-DD."}
    if not text:
        return {"ok": False, "message": "Diga do que é a data (text)."}
    yearly = bool(p.get("yearly", "anivers" in _key(text)))
    data["dates"] = (data["dates"] + [{"text": text, "date": when.isoformat(), "yearly": yearly}])[-MAX_DATES:]
    return {"ok": True, "message": f"Guardei: {text} em {when:%d/%m}" + (" (todo ano)." if yearly else f"/{when.year}.")}


# ── calculadora segura ───────────────────────────────────────────────────────

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow,
        ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max, "log": math.log,
          "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan, "floor": math.floor,
          "ceil": math.ceil}
_NAMES = {"pi": math.pi, "e": math.e}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 200 or abs(left) > 1e6):
            raise ValueError("potência grande demais")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(arg) for arg in node.args])
    raise ValueError("expressão não permitida")


_BR_NUMBER = re.compile(r"\d{1,3}(?:\.\d{3})+,\d+|\d+,\d+")


def calculate(expression: object) -> dict[str, Any]:
    """Conta sem eval(): só números, + - * / // % **, parênteses e funções matemáticas."""
    text = _clean(expression, 200).replace("^", "**").replace("×", "*").replace("÷", "/")
    # Número brasileiro: 1.234,56 → 1234.56 e 10,5 → 10.5 ("max(3, 7)" com espaço continua sendo dois argumentos).
    text = _BR_NUMBER.sub(lambda m: m.group(0).replace(".", "").replace(",", "."), text)
    if "% de " in text:  # "15% de 200"
        text = text.replace("% de ", "/100*")
    try:
        value = _eval(ast.parse(text, mode="eval"))
    except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError) as exc:
        return {"ok": False, "message": f"Não consegui calcular: {exc}"}
    result = round(value, 10) if isinstance(value, float) else value
    return {"ok": True, "expression": text, "result": result}


# ── resumo do dia ────────────────────────────────────────────────────────────

_WEEKDAYS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


def _today_reminders(today: date) -> list[str]:
    try:
        from actions.reminder import list_reminders
        rows = list_reminders()
    except (ImportError, OSError):
        return []
    marker = today.strftime("%d/%m/%Y")
    return [f"{row['next_run'][11:16]} {row['message']}".strip() for row in rows if row.get("next_run", "").startswith(marker)]


def _planner_tasks() -> list[str]:
    try:
        from actions.daily_planner import daily_planner
        result = daily_planner({"action": "list_tasks"})
    except (ImportError, OSError, ValueError):
        return []
    tasks = result.get("tasks") if isinstance(result, dict) else None
    return [str(task.get("title") or task.get("text") or "")[:80] for task in (tasks or [])
            if isinstance(task, dict) and not task.get("done") and not task.get("completed")][:8]


def briefing(data: dict, today: date) -> dict[str, Any]:
    month = today.isoformat()[:7]
    habits = [name for name, days in data["habits"].items() if today.isoformat() not in days]
    return {
        "ok": True,
        "today": f"{_WEEKDAYS[today.weekday()]}, {today:%d/%m/%Y}",
        "reminders_today": _today_reminders(today),
        "tasks_open": _planner_tasks(),
        "dates_next_7_days": upcoming_dates(data, today, 7),
        "habits_pending": habits,
        "shopping_list": data["lists"].get("compras", [])[:15],
        "spent_this_month": _month_total(data, month),
    }


# ── skill ────────────────────────────────────────────────────────────────────

_WRITES = {"expense_add", "list_add", "list_remove", "list_clear", "habit_done", "habit_remove", "date_add", "date_remove"}


def daily_life(parameters: dict | None = None, player=None, today: date | None = None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "briefing").strip().lower()
    day = today or datetime.now().date()
    if action == "calc":
        return calculate(p.get("text"))
    if action == "focus":
        from actions.reminder import reminder
        minutes = max(1, min(240, int(float(p.get("amount") or 25))))
        message = reminder({"in_minutes": minutes, "message": _clean(p.get("text")) or f"Fim do foco de {minutes} minutos. Faça uma pausa."})
        return {"ok": message.startswith("Lembrete marcado"), "message": f"Foco de {minutes} min iniciado. {message}"}
    with _LOCK:
        data = _load()
        if action == "briefing":
            return briefing(data, day)
        if action == "expense_add":
            result = _expense_add(data, p, day)
        elif action == "expense_summary":
            result = _expense_summary(data, p, day)
        elif action.startswith("list"):
            result = _list_action(data, action, p)
        elif action.startswith("habit"):
            result = _habit_action(data, action, p, day)
        elif action.startswith("date"):
            result = _date_action(data, action, p, day)
        else:
            return {"ok": False, "message": "Ação inválida. Veja a descrição de daily_life."}
        if result.get("ok") and action in _WRITES:
            _save(data)
    return result


DECLARATION = {
    "name": "daily_life",
    "description": "Dia a dia do usuário, tudo local. briefing = resumo do dia (lembretes de hoje, tarefas, datas da "
                   "semana, hábitos pendentes, lista de compras, gasto do mês). Gastos: expense_add (amount, category, "
                   "text) e expense_summary (month YYYY-MM). Listas: list_add/list_remove/list_show/list_clear/lists "
                   "(list = nome, padrão compras; text = itens separados por vírgula). Hábitos: habit_done, "
                   "habit_status, habit_remove (text = hábito). Datas: date_add (text, date YYYY-MM-DD, yearly), "
                   "date_list, date_remove. calc = conta exata (text = expressão). focus = foco/pomodoro com aviso "
                   "(amount = minutos).",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "briefing | expense_add | expense_summary | list_add | list_remove | "
                                                    "list_show | list_clear | lists | habit_done | habit_status | "
                                                    "habit_remove | date_add | date_list | date_remove | calc | focus"},
        "text": {"type": "STRING", "description": "Item, hábito, descrição ou expressão"},
        "amount": {"type": "NUMBER", "description": "Valor em reais (gasto) ou minutos (focus)"},
        "category": {"type": "STRING", "description": "Categoria do gasto (mercado, transporte...)"},
        "list": {"type": "STRING", "description": "Nome da lista"},
        "date": {"type": "STRING", "description": "Data YYYY-MM-DD"},
        "month": {"type": "STRING", "description": "Mês YYYY-MM (expense_summary)"},
        "yearly": {"type": "BOOLEAN", "description": "Repete todo ano (aniversário)"},
        "confirmed": {"type": "BOOLEAN", "description": "Obrigatório para list_clear"}},
        "required": ["action"]},
}
