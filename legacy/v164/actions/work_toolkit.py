"""Kit de trabalho local: calculadora segura, conversor de unidades, prazos e diário.

Tudo offline, sem rede e sem executar código: a calculadora lê só aritmética via ``ast``.
Estado em ``memory/work_toolkit.json`` (prazos e diário).

* ``calc``: expressão aritmética (+ - * / // % **, parênteses, sqrt, round, abs, min, max, pi, e);
* ``convert``: value, from, to (comprimento, massa, volume, dados, tempo, velocidade, temperatura);
* ``deadline_add`` / ``deadline_list`` / ``deadline_done`` / ``deadline_remove``: prazos com dias restantes;
* ``journal_add`` / ``journal_list`` / ``journal_week``: diário curto com humor 1-5 e resumo da semana.
"""
from __future__ import annotations

import ast
import json
import math
import operator
import re
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "memory" / "work_toolkit.json"
MAX_ITEMS = 300
MAX_TEXT = 1000

_lock = threading.Lock()


def _today() -> date:
    return date.today()


def _fail(message: str) -> dict[str, Any]:
    return {"ok": False, "message": message}


def _clean(value: Any, limit: int = MAX_TEXT) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    for key in ("deadlines", "journal"):
        if not isinstance(data.get(key), list):
            data[key] = []
    return data


def _save(data: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


# ---------------------------------------------------------------- calculadora
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}
_FUNCS = {"sqrt": math.sqrt, "round": round, "abs": abs, "min": min, "max": max, "floor": math.floor,
          "ceil": math.ceil, "log": math.log, "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan}
_NAMES = {"pi": math.pi, "e": math.e}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _NAMES:
        return _NAMES[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval(node.operand)
        return value if isinstance(node.op, ast.UAdd) else -value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 1000 or abs(left) > 1e12):
            raise ValueError("potência grande demais")
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(arg) for arg in node.args[:4]])
    raise ValueError("expressão não permitida")


def calc(expression: str) -> dict[str, Any]:
    text = _clean(expression, 200).replace(",", ".").replace("^", "**").replace("×", "*").replace("÷", "/")
    if not text:
        return _fail("Envie expression, ex.: 12*(3+4)/2.")
    try:
        value = _eval(ast.parse(text, mode="eval"))
    except (ValueError, SyntaxError, TypeError, ZeroDivisionError, OverflowError) as exc:
        return _fail(f"Não consegui calcular: {exc}")
    shown = int(value) if isinstance(value, float) and value.is_integer() and abs(value) < 1e15 else round(value, 10)
    return {"ok": True, "result": shown, "message": f"{text} = {shown}"}


# ------------------------------------------------------------------ conversor
_UNITS: dict[str, tuple[str, float]] = {}
for _group, _table in {
    "comprimento": {"mm": 0.001, "cm": 0.01, "m": 1, "km": 1000, "in": 0.0254, "pol": 0.0254, "ft": 0.3048,
                    "pe": 0.3048, "yd": 0.9144, "mi": 1609.344},
    "massa": {"mg": 1e-6, "g": 0.001, "kg": 1, "t": 1000, "lb": 0.45359237, "oz": 0.028349523125},
    "volume": {"ml": 0.001, "l": 1, "gal": 3.785411784, "xicara": 0.2365882365},
    "dados": {"b": 1, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "kib": 1024, "mib": 1024 ** 2,
              "gib": 1024 ** 3, "tib": 1024 ** 4},
    "tempo": {"ms": 0.001, "s": 1, "min": 60, "h": 3600, "d": 86400, "sem": 604800},
    "velocidade": {"ms": 1, "kmh": 1 / 3.6, "mph": 0.44704, "kn": 0.514444},
}.items():
    for _name, _factor in _table.items():
        _UNITS.setdefault(f"{_group}:{_name}", (_group, _factor))
_TEMPS = {"c", "f", "k"}
_ALIAS = {"celsius": "c", "fahrenheit": "f", "kelvin": "k", "metro": "m", "metros": "m", "quilometro": "km",
          "quilometros": "km", "quilo": "kg", "quilos": "kg", "grama": "g", "gramas": "g", "litro": "l",
          "litros": "l", "polegada": "in", "polegadas": "in", "milha": "mi", "milhas": "mi", "libra": "lb",
          "libras": "lb", "hora": "h", "horas": "h", "minuto": "min", "minutos": "min", "segundo": "s",
          "segundos": "s", "dia": "d", "dias": "d", "semana": "sem", "semanas": "sem", "°c": "c", "°f": "f",
          "km/h": "kmh", "m/s": "ms", "xícara": "xicara", "pé": "pe", "pés": "pe"}


def _unit(raw: Any) -> str:
    text = _clean(raw, 20).lower()
    return _ALIAS.get(text, text.replace("/", "").replace(" ", ""))


def convert(args: dict[str, Any]) -> dict[str, Any]:
    try:
        value = float(str(args.get("value", "")).replace(",", "."))
    except ValueError:
        return _fail("Envie value numérico, from e to (ex.: 5, km, mi).")
    src, dst = _unit(args.get("from")), _unit(args.get("to"))
    if src in _TEMPS and dst in _TEMPS:
        kelvin = {"c": value + 273.15, "f": (value - 32) * 5 / 9 + 273.15, "k": value}[src]
        result = {"c": kelvin - 273.15, "f": (kelvin - 273.15) * 9 / 5 + 32, "k": kelvin}[dst]
    else:
        found = [(key.split(":")[0], _UNITS[key][1]) for key in _UNITS if key.endswith(f":{src}")]
        target = {key.split(":")[0]: _UNITS[key][1] for key in _UNITS if key.endswith(f":{dst}")}
        match = next(((g, f) for g, f in found if g in target), None)
        if not match:
            return _fail(f"Não converto {src} para {dst}. Unidades: comprimento, massa, volume, dados, tempo, "
                         "velocidade e temperatura (c, f, k).")
        result = value * match[1] / target[match[0]]
    shown = round(result, 6)
    return {"ok": True, "result": shown, "message": f"{value:g} {src} = {shown:g} {dst}"}


# --------------------------------------------------------------------- prazos
_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?$")


def _parse_date(raw: Any) -> date | None:
    text = _clean(raw, 20).lower()
    today = _today()
    if text in {"hoje", "today"}:
        return today
    if text in {"amanha", "amanhã", "tomorrow"}:
        return today + timedelta(days=1)
    match = re.match(r"^\+?(\d{1,3})\s*d?$", text)
    if match and text.startswith("+"):
        return today + timedelta(days=int(match.group(1)))
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        pass
    match = _DATE_RE.match(text)
    if match:
        day, month, year = int(match.group(1)), int(match.group(2)), match.group(3)
        year_n = today.year if not year else int(year) + (2000 if len(year) == 2 else 0)
        try:
            found = date(year_n, month, day)
        except ValueError:
            return None
        if not year and found < today:
            found = found.replace(year=today.year + 1)
        return found
    return None


def _deadline_row(item: dict[str, Any], today: date) -> dict[str, Any]:
    left = (date.fromisoformat(item["date"]) - today).days
    state = "feito" if item.get("done") else "atrasado" if left < 0 else "hoje" if left == 0 else "em dia"
    return {"id": item["id"], "title": item["title"], "date": item["date"], "days_left": left, "status": state}


def _deadline(args: dict[str, Any], action: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        items, today = data["deadlines"], _today()
        if action == "deadline_add":
            title, when = _clean(args.get("title"), 160), _parse_date(args.get("date"))
            if not title or when is None:
                return _fail("Envie title e date (AAAA-MM-DD, DD/MM, hoje, amanhã ou +N dias).")
            next_id = max([int(i.get("id", 0)) for i in items] + [0]) + 1
            items.append({"id": next_id, "title": title, "date": when.isoformat(), "done": False})
            data["deadlines"] = items[-MAX_ITEMS:]
            _save(data)
            return {"ok": True, "deadline": _deadline_row(items[-1], today),
                    "message": f"Prazo '{title}' em {when.isoformat()} ({(when - today).days} dias)."}
        if action == "deadline_list":
            rows = [_deadline_row(i, today) for i in items if args.get("all") or not i.get("done")]
            rows.sort(key=lambda r: r["date"])
            return {"ok": True, "deadlines": rows[:50], "message": f"{len(rows)} prazos." if rows else "Nenhum prazo."}
        key = _clean(args.get("title") or args.get("id"), 160).lower()
        target = next((i for i in items if str(i["id"]) == key or (key and key in i["title"].lower())), None)
        if target is None:
            return _fail("Prazo não encontrado. Use id ou parte do título (deadline_list).")
        if action == "deadline_done":
            target["done"] = True
        else:
            items.remove(target)
        _save(data)
        return {"ok": True, "message": f"Prazo '{target['title']}' {'concluído' if action == 'deadline_done' else 'removido'}."}


# --------------------------------------------------------------------- diário
def _journal(args: dict[str, Any], action: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        entries, today = data["journal"], _today()
        if action == "journal_add":
            text = _clean(args.get("text"), 600)
            if not text:
                return _fail("Envie text (o que aconteceu hoje) e, se quiser, mood de 1 a 5.")
            try:
                mood = max(1, min(5, int(args.get("mood")))) if args.get("mood") not in (None, "") else None
            except (TypeError, ValueError):
                mood = None
            entries.append({"date": today.isoformat(), "text": text, "mood": mood})
            data["journal"] = entries[-MAX_ITEMS:]
            _save(data)
            return {"ok": True, "message": "Anotado no diário."}
        try:
            days = max(1, min(90, int(args.get("days") or (7 if action == "journal_week" else 14))))
        except (TypeError, ValueError):
            days = 7
        since = (today - timedelta(days=days - 1)).isoformat()
        recent = [e for e in entries if e.get("date", "") >= since]
        if action == "journal_list":
            return {"ok": True, "entries": recent[-30:], "message": f"{len(recent)} registros nos últimos {days} dias."}
        moods = [e["mood"] for e in recent if isinstance(e.get("mood"), int)]
        return {"ok": True, "days": days, "entries": len(recent), "days_written": len({e["date"] for e in recent}),
                "mood_avg": round(sum(moods) / len(moods), 2) if moods else None,
                "texts": [e["text"] for e in recent][-14:],
                "message": "Resuma o período em 3 pontos: o que foi bem, o que pesou, o que mudar."}


def work_toolkit(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = _clean(p.get("action"), 30).lower()
    if action == "calc":
        return calc(p.get("expression") or p.get("text"))
    if action == "convert":
        return convert(p)
    if action.startswith("deadline_") and action in {"deadline_add", "deadline_list", "deadline_done", "deadline_remove"}:
        return _deadline(p, action)
    if action in {"journal_add", "journal_list", "journal_week"}:
        return _journal(p, action)
    return _fail("Ação inválida. Veja a descrição de work_toolkit.")


DECLARATION = {
    "name": "work_toolkit",
    "description": "Kit de trabalho offline. calc = conta segura (expression, ex. 12*(3+4)/2, sqrt, pi). convert = "
                   "unidades (value, from, to: km/mi, kg/lb, c/f, gb/mb, h/min, km/h). Prazos: deadline_add (title, "
                   "date AAAA-MM-DD, DD/MM, hoje, amanhã ou +N), deadline_list (all = incluir feitos), deadline_done "
                   "e deadline_remove (title ou id). Diário: journal_add (text, mood 1-5), journal_list (days), "
                   "journal_week (resumo e humor médio, depois resuma em 3 pontos).",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "calc | convert | deadline_add | deadline_list | deadline_done | "
                                                     "deadline_remove | journal_add | journal_list | journal_week"},
        "expression": {"type": "STRING", "description": "Conta para calc"},
        "value": {"type": "NUMBER", "description": "Valor a converter"},
        "from": {"type": "STRING", "description": "Unidade de origem"},
        "to": {"type": "STRING", "description": "Unidade de destino"},
        "title": {"type": "STRING", "description": "Título ou trecho do prazo"},
        "date": {"type": "STRING", "description": "Data do prazo"},
        "id": {"type": "INTEGER", "description": "Id do prazo"},
        "all": {"type": "BOOLEAN", "description": "deadline_list: incluir concluídos"},
        "text": {"type": "STRING", "description": "Texto do diário"},
        "mood": {"type": "INTEGER", "description": "Humor 1 a 5"},
        "days": {"type": "INTEGER", "description": "Janela em dias (journal_list/journal_week)"}},
        "required": ["action"]},
}
