"""Rotinas: sequências de ferramentas do Rafael que você dispara pelo nome, por frase ou por horário.

Exemplo: "modo estudo" = abrir o site da aula + ligar o foco + tocar música de concentração.

Segurança:
* cada passo roda pelo mesmo caminho das ferramentas normais (``core.tool_router`` com a aprovação humana);
  passo sensível continua pedindo permissão na hora, mesmo dentro de uma rotina;
* criar ou apagar rotina exige aprovação (ver ``ALWAYS_ASK``), pois ela passa a rodar sozinha;
* só ferramentas que existem no catálogo; sem rotina dentro de rotina, sem agendar tarefa por dentro;
* limites: 20 rotinas, 10 passos, 1000 caracteres de argumentos por passo; um passo que falha para a rotina.
"""
from __future__ import annotations

import json
import re
import threading
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "memory" / "routines.json"
MAX_ROUTINES = 20
MAX_STEPS = 10
MAX_ARGS_CHARS = 1000
FORBIDDEN_TOOLS = {"rotinas", "scheduled_task", "use_skill"}  # sem recursão e sem agendar por dentro
Runner = Callable[[str, dict[str, Any]], Awaitable[Any]]


def _norm(text: Any) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", plain).split())


class Routines:
    def __init__(self, path: Path | None = None, tool_names: Callable[[], set[str]] | None = None) -> None:
        self.path = Path(path or STATE_PATH)
        self._tool_names = tool_names or _catalog_names
        self._lock = threading.Lock()

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict) or not isinstance(data.get("routines"), dict):
            data = {"routines": {}}
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    # --- cadastro
    def add(self, name: str, steps: Any, phrases: Any = None, at: str = "", days: Any = None) -> dict[str, Any]:
        key = _norm(name)[:40]
        if not key:
            return {"ok": False, "message": "Dê um nome à rotina."}
        if isinstance(steps, str):
            try:
                steps = json.loads(steps)
            except ValueError:
                return {"ok": False, "message": "steps precisa ser uma lista JSON de {tool, args}."}
        if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
            return {"ok": False, "message": f"A rotina precisa de 1 a {MAX_STEPS} passos."}
        known = self._tool_names()
        clean = []
        for step in steps:
            tool = str(step.get("tool") if isinstance(step, dict) else "").strip()
            args = step.get("args") if isinstance(step, dict) else {}
            if tool in FORBIDDEN_TOOLS or (known and tool not in known):
                return {"ok": False, "message": f"Ferramenta não permitida ou desconhecida: {tool or '(vazia)'}."}
            if not isinstance(args, dict) or len(json.dumps(args, ensure_ascii=False)) > MAX_ARGS_CHARS:
                return {"ok": False, "message": f"Argumentos inválidos ou grandes demais em {tool}."}
            clean.append({"tool": tool, "args": args})
        at = str(at or "").strip()
        if at and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", at):
            return {"ok": False, "message": "Horário no formato HH:MM (24 h)."}
        week = sorted({int(d) for d in (days or []) if str(d).isdigit() and 0 <= int(d) <= 6})
        phrase_list = [p for p in (_norm(x)[:60] for x in (phrases or [])) if len(p) >= 4][:5] or [key]
        with self._lock:
            data = self._load()
            if key not in data["routines"] and len(data["routines"]) >= MAX_ROUTINES:
                return {"ok": False, "message": f"Limite de {MAX_ROUTINES} rotinas."}
            data["routines"][key] = {"steps": clean, "phrases": phrase_list, "at": at, "days": week, "last_run": ""}
            self._save(data)
        when = f" todo dia às {at}" if at and not week else f" às {at} nos dias {week}" if at else ""
        return {"ok": True, "name": key, "message": f"Rotina '{key}' salva com {len(clean)} passo(s){when}."}

    def remove(self, name: str) -> dict[str, Any]:
        key = _norm(name)
        with self._lock:
            data = self._load()
            if key not in data["routines"]:
                return {"ok": False, "message": "Rotina não encontrada."}
            del data["routines"][key]
            self._save(data)
        return {"ok": True, "message": f"Rotina '{key}' apagada."}

    def list(self) -> list[dict[str, Any]]:
        return [{"name": k, "steps": [s["tool"] for s in v["steps"]], "phrases": v["phrases"], "at": v["at"], "days": v["days"]}
                for k, v in sorted(self._load()["routines"].items())]

    def get(self, name: str) -> dict[str, Any] | None:
        return self._load()["routines"].get(_norm(name))

    # --- gatilhos
    def match_phrase(self, text: str) -> str:
        """Nome da rotina cuja frase aparece no texto ("liga o modo estudo"), ou vazio."""
        if len(str(text).split()) > 8:  # frase longa é conversa, não comando
            return ""
        said = f" {_norm(text)} "
        best, best_len = "", 0
        for name, item in self._load()["routines"].items():
            for phrase in item["phrases"]:
                if f" {phrase} " in said and len(phrase) > best_len:
                    best, best_len = name, len(phrase)
        return best

    def due(self, now: datetime | None = None) -> list[str]:
        """Rotinas com horário que já passou hoje e ainda não rodaram hoje (nos dias certos)."""
        now = now or datetime.now()
        today, hhmm = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
        out = []
        for name, item in self._load()["routines"].items():
            if item["at"] and item["at"] <= hhmm and item["last_run"] != today and (not item["days"] or now.weekday() in item["days"]):
                out.append(name)
        return out

    def mark_run(self, name: str, now: datetime | None = None) -> None:
        with self._lock:
            data = self._load()
            if name in data["routines"]:
                data["routines"][name]["last_run"] = (now or datetime.now()).strftime("%Y-%m-%d")
                self._save(data)

    # --- execução
    async def run(self, name: str, runner: Runner) -> dict[str, Any]:
        """Roda os passos em ordem pelo ``runner`` (que aplica a aprovação). Para no primeiro passo que falha."""
        key = _norm(name)
        item = self.get(key)
        if item is None:
            return {"ok": False, "message": "Rotina não encontrada."}
        report = []
        for index, step in enumerate(item["steps"], 1):
            try:
                result = await runner(step["tool"], dict(step["args"]))
            except Exception as exc:  # noqa: BLE001 - qualquer falha de ferramenta vira relatório, não derruba o Rafael
                report.append(f"{index}. {step['tool']}: erro ({type(exc).__name__})")
                return {"ok": False, "name": key, "report": report, "message": f"Parei no passo {index}: {step['tool']} falhou."}
            text = str(result.get("message") if isinstance(result, dict) and result.get("message") else result)[:120]
            if isinstance(result, dict) and result.get("ok") is False:
                report.append(f"{index}. {step['tool']}: recusado ou falhou ({text})")
                return {"ok": False, "name": key, "report": report, "message": f"Parei no passo {index}: {text}"}
            report.append(f"{index}. {step['tool']}: ok")
        self.mark_run(key)
        return {"ok": True, "name": key, "report": report, "message": f"Rotina '{key}' concluída ({len(report)} passo(s))."}


def _catalog_names() -> set[str]:
    try:
        from core.tool_catalog import TOOL_DECLARATIONS

        return {str(t.get("name")) for t in TOOL_DECLARATIONS}
    except ImportError:
        return set()


_ROUTINES: Routines | None = None


def routines() -> Routines:
    global _ROUTINES
    if _ROUTINES is None:
        _ROUTINES = Routines()
    return _ROUTINES
