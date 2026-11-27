"""Central de lazer local: lista do que assistir/jogar/ler, dados, sorteio, placar de quiz e RPG de mesa.

Tudo offline. Estado em ``memory/leisure_hub.json``.

* ``watch_add`` / ``watch_list`` / ``watch_done`` / ``watch_remove`` / ``watch_pick``: fila de filmes, séries,
  animes, jogos e livros, com nota e sorteio do próximo;
* ``roll``: dados (``2d6+3``, até 20 dados); ``decide``: sorteia entre opções ou cara e coroa;
* ``quiz_record`` / ``quiz_stats``: placar de perguntas (o modelo faz as perguntas, aqui só se guarda o placar);
* ``rpg_start`` / ``rpg_state`` / ``rpg_update`` / ``rpg_log``: ficha e diário de uma campanha de RPG de texto.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "memory" / "leisure_hub.json"
MAX_ITEMS = 300
MAX_DICE = 20
MAX_SIDES = 1000
KINDS = {"filme", "serie", "anime", "jogo", "livro", "outro"}
_KIND_ALIAS = {"série": "serie", "series": "serie", "filmes": "filme", "game": "jogo", "jogos": "jogo",
               "animes": "anime", "livros": "livro"}

_lock = threading.Lock()


def _fail(message: str) -> dict[str, Any]:
    return {"ok": False, "message": message}


def _clean(value: Any, limit: int = 300) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("queue"), list):
        data["queue"] = []
    if not isinstance(data.get("quiz"), dict):
        data["quiz"] = {}
    if not isinstance(data.get("rpg"), dict):
        data["rpg"] = {}
    return data


def _save(data: dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def _kind(raw: Any) -> str:
    text = _clean(raw, 20).lower()
    text = _KIND_ALIAS.get(text, text)
    return text if text in KINDS else "outro"


# --------------------------------------------------------------- fila de lazer
def _queue(args: dict[str, Any], action: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        items = data["queue"]
        if action == "watch_add":
            title = _clean(args.get("title"), 160)
            if not title:
                return _fail("Envie title (e kind: filme, série, anime, jogo, livro).")
            if any(i["title"].lower() == title.lower() for i in items):
                return _fail("Já está na lista.")
            items.append({"title": title, "kind": _kind(args.get("kind")), "done": False, "rating": None,
                          "added": date.today().isoformat()})
            data["queue"] = items[-MAX_ITEMS:]
            _save(data)
            return {"ok": True, "pending": sum(1 for i in data["queue"] if not i["done"]),
                    "message": f"'{title}' na lista."}
        kind = _kind(args.get("kind")) if args.get("kind") else ""
        if action == "watch_list":
            want = _clean(args.get("status"), 12).lower()
            def wanted(item: dict[str, Any]) -> bool:
                if kind and item["kind"] != kind:
                    return False
                return want == "todos" or (item["done"] if want == "feito" else not item["done"])

            rows = [i for i in items if wanted(i)]
            return {"ok": True, "items": rows[:60], "message": f"{len(rows)} itens." if rows else "Lista vazia."}
        if action == "watch_pick":
            pool = [i for i in items if not i["done"] and (not kind or i["kind"] == kind)]
            if not pool:
                return _fail("Nada pendente nessa categoria. Adicione com watch_add.")
            choice = secrets.choice(pool)
            return {"ok": True, "pick": choice, "message": f"Sorteado: {choice['title']} ({choice['kind']})."}
        key = _clean(args.get("title"), 160).lower()
        target = next((i for i in items if key and key in i["title"].lower()), None)
        if target is None:
            return _fail("Item não encontrado. Use parte do título (watch_list).")
        if action == "watch_done":
            target["done"] = True
            try:
                target["rating"] = max(1, min(5, int(args.get("rating")))) if args.get("rating") else None
            except (TypeError, ValueError):
                target["rating"] = None
            _save(data)
            return {"ok": True, "message": f"'{target['title']}' concluído" +
                    (f", nota {target['rating']}." if target["rating"] else ".")}
        items.remove(target)
        _save(data)
        return {"ok": True, "message": f"'{target['title']}' removido."}


# ------------------------------------------------------------ dados e sorteios
_DICE_RE = re.compile(r"^(\d{0,2})d(\d{1,4})\s*([+-]\s*\d{1,4})?$")


def roll(expression: Any) -> dict[str, Any]:
    text = _clean(expression, 30).lower().replace(" ", "") or "1d20"
    match = _DICE_RE.match(text)
    if not match:
        return _fail("Use o formato NdM+K, ex.: 2d6+3, d20, 4d8-1.")
    count, sides = int(match.group(1) or 1), int(match.group(2))
    bonus = int(match.group(3).replace(" ", "")) if match.group(3) else 0
    if not 1 <= count <= MAX_DICE or not 2 <= sides <= MAX_SIDES:
        return _fail(f"Entre 1 e {MAX_DICE} dados, de 2 a {MAX_SIDES} lados.")
    rolls = [secrets.randbelow(sides) + 1 for _ in range(count)]
    total = sum(rolls) + bonus
    return {"ok": True, "rolls": rolls, "bonus": bonus, "total": total,
            "message": f"{text}: {rolls}{f' {bonus:+d}' if bonus else ''} = {total}"}


def decide(args: dict[str, Any]) -> dict[str, Any]:
    options = args.get("options")
    if isinstance(options, str):
        options = [o for o in re.split(r"[,;|]|\bou\b", options) if o.strip()]
    options = [_clean(o, 80) for o in options or [] if _clean(o, 80)][:30]
    if not options:
        side = secrets.choice(["cara", "coroa"])
        return {"ok": True, "choice": side, "message": f"Deu {side}."}
    if len(options) < 2:
        return _fail("Envie pelo menos 2 options (ou nenhuma para cara ou coroa).")
    choice = secrets.choice(options)
    return {"ok": True, "choice": choice, "message": f"Sorteei: {choice}."}


# ------------------------------------------------------------------ quiz
def _quiz(args: dict[str, Any], action: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        topic = _clean(args.get("topic"), 60).lower() or "geral"
        row = data["quiz"].setdefault(topic, {"right": 0, "wrong": 0, "best_streak": 0, "streak": 0})
        if action == "quiz_record":
            if args.get("correct") is None:
                return _fail("Envie correct true ou false (e topic).")
            if bool(args.get("correct")):
                row["right"] += 1
                row["streak"] += 1
                row["best_streak"] = max(row["best_streak"], row["streak"])
            else:
                row["wrong"] += 1
                row["streak"] = 0
            _save(data)
            total = row["right"] + row["wrong"]
            return {"ok": True, "topic": topic, "right": row["right"], "wrong": row["wrong"], "streak": row["streak"],
                    "message": f"{row['right']}/{total} em {topic}, sequência {row['streak']}."}
        topics = {t: {**r, "accuracy": round(100 * r["right"] / max(1, r["right"] + r["wrong"]))}
                  for t, r in data["quiz"].items() if r["right"] + r["wrong"]}
        return {"ok": True, "topics": topics, "message": "Placar por tema." if topics else "Nenhum quiz ainda."}


# ------------------------------------------------------------------ RPG de mesa
def _rpg(args: dict[str, Any], action: str) -> dict[str, Any]:
    with _lock:
        data = _load()
        game = data["rpg"]
        if action == "rpg_start":
            name, setting = _clean(args.get("name"), 40), _clean(args.get("setting"), 200)
            if not name:
                return _fail("Envie name (do personagem) e setting (mundo ou tema).")
            data["rpg"] = {"name": name, "setting": setting or "fantasia medieval", "hp": 20, "max_hp": 20, "gold": 10,
                           "items": [], "log": [], "started": date.today().isoformat()}
            _save(data)
            return {"ok": True, "state": data["rpg"], "message": f"Campanha de {name} começou. Narre a abertura."}
        if not game:
            return _fail("Nenhuma campanha. Use rpg_start (name, setting).")
        if action == "rpg_state":
            return {"ok": True, "state": {**game, "log": game["log"][-8:]}, "message": "Estado da campanha."}
        if action == "rpg_log":
            text = _clean(args.get("text"), 300)
            if not text:
                return _fail("Envie text (resumo do que aconteceu).")
            game["log"] = (game["log"] + [text])[-60:]
            _save(data)
            return {"ok": True, "message": "Registrado na campanha."}
        # rpg_update: aplica só números e itens, nunca texto livre no estado.
        for key, high in (("hp", game["max_hp"]), ("gold", 10 ** 6)):
            if args.get(f"{key}_delta") not in (None, ""):
                try:
                    game[key] = max(0, min(high, int(game[key]) + int(args[f"{key}_delta"])))
                except (TypeError, ValueError):
                    return _fail(f"{key}_delta precisa ser inteiro.")
        item = _clean(args.get("add_item"), 60)
        if item and len(game["items"]) < 40:
            game["items"].append(item)
        gone = _clean(args.get("remove_item"), 60).lower()
        if gone:
            game["items"] = [i for i in game["items"] if gone not in i.lower()][:40]
        _save(data)
        note = " O personagem caiu." if game["hp"] == 0 else ""
        return {"ok": True, "state": {k: game[k] for k in ("name", "hp", "max_hp", "gold", "items")},
                "message": f"Vida {game['hp']}/{game['max_hp']}, ouro {game['gold']}.{note}"}


def leisure_hub(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    p = parameters or {}
    action = _clean(p.get("action"), 30).lower()
    if action in {"watch_add", "watch_list", "watch_done", "watch_remove", "watch_pick"}:
        return _queue(p, action)
    if action == "roll":
        return roll(p.get("dice") or p.get("expression"))
    if action == "decide":
        return decide(p)
    if action in {"quiz_record", "quiz_stats"}:
        return _quiz(p, action)
    if action in {"rpg_start", "rpg_state", "rpg_update", "rpg_log"}:
        return _rpg(p, action)
    return _fail("Ação inválida. Veja a descrição de leisure_hub.")


DECLARATION = {
    "name": "leisure_hub",
    "description": "Lazer offline. Fila: watch_add (title, kind filme|série|anime|jogo|livro), watch_list (kind, "
                   "status pendente|feito|todos), watch_pick (sorteia o próximo pendente), watch_done (title, rating "
                   "1-5), watch_remove. Dados: roll (dice, ex. 2d6+3 ou d20). decide (options lista; vazio = cara ou "
                   "coroa). Quiz: você faz as perguntas e registra com quiz_record (topic, correct true|false); "
                   "quiz_stats mostra o placar. RPG de texto: rpg_start (name, setting), rpg_state, rpg_update "
                   "(hp_delta, gold_delta, add_item, remove_item), rpg_log (text). Em RPG, role os dados com roll e "
                   "aplique o resultado com rpg_update; nunca invente que mudou a ficha sem chamar.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "watch_add | watch_list | watch_pick | watch_done | watch_remove | "
                                                     "roll | decide | quiz_record | quiz_stats | rpg_start | rpg_state "
                                                     "| rpg_update | rpg_log"},
        "title": {"type": "STRING", "description": "Título do item"},
        "kind": {"type": "STRING", "description": "filme | série | anime | jogo | livro"},
        "status": {"type": "STRING", "description": "pendente | feito | todos (watch_list)"},
        "rating": {"type": "INTEGER", "description": "Nota 1 a 5"},
        "dice": {"type": "STRING", "description": "Dados, ex. 2d6+3"},
        "options": {"type": "ARRAY", "items": {"type": "STRING"}, "description": "Opções para decide"},
        "topic": {"type": "STRING", "description": "Tema do quiz"},
        "correct": {"type": "BOOLEAN", "description": "Acertou?"},
        "name": {"type": "STRING", "description": "Nome do personagem de RPG"},
        "setting": {"type": "STRING", "description": "Mundo ou tema da campanha"},
        "hp_delta": {"type": "INTEGER", "description": "Variação de vida"},
        "gold_delta": {"type": "INTEGER", "description": "Variação de ouro"},
        "add_item": {"type": "STRING", "description": "Item a adicionar ao inventário"},
        "remove_item": {"type": "STRING", "description": "Item a remover"},
        "text": {"type": "STRING", "description": "Resumo para o diário da campanha"}},
        "required": ["action"]},
}
