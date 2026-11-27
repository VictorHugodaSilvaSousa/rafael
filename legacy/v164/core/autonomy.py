"""Rafael autônomo (no estilo do Hermes Agent): memória curada, skills aprendidas e agenda.

* ``Notes``: ``MEMORY.md`` (o que o agente aprendeu) e ``USER.md`` (sobre o usuário). O
  próprio agente anota fatos duráveis; segredos são recusados; tamanho limitado.
* ``Skills``: depois de uma tarefa difícil o agente escreve ``skills/<nome>/SKILL.md``
  (formato agentskills: frontmatter name/description + passos) e reaproveita depois.
* ``Scheduler``: tarefas em linguagem natural que rodam sozinhas (todo dia às 8h, dias
  úteis, a cada N minutos) enquanto o Rafael está aberto.

Nada aqui executa ações no PC: o agente usa as skills de sempre pelo ``tool_router``,
com o mesmo portão de aprovação humana. Tarefa agendada sem ninguém na frente do PC não
consegue aprovação, então ações sensíveis ficam negadas.
"""
from __future__ import annotations

import contextvars
import json
import re
import secrets
import threading
import unicodedata
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "memory" / "agent"

MAX_NOTES = 60
MAX_NOTE_CHARS = 300
MAX_CONTEXT_CHARS = 3000
MAX_SKILLS_IN_PROMPT = 25
MAX_TASKS = 30

_SECRET_PATTERNS = (
    re.compile(r"\b(AIza|AQ\.)[0-9A-Za-z_\-]{20,}"),                 # chaves Google/Gemini
    re.compile(r"\b(sk|ghp|gho|xox[abp])[-_][0-9A-Za-z_\-]{16,}"),     # OpenAI/GitHub/Slack
    re.compile(r"(?i)\b(senha|password|passwd|token|api[_ -]?key|segredo)\b\s*[:=é]?\s*\S{4,}"),
    re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),                  # CPF
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),                            # cartão
)


def contains_secret(text: str) -> bool:
    return any(pattern.search(str(text or "")) for pattern in _SECRET_PATTERNS)


def _clean(text: object, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _slug(text: object) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    plain = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:48]


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# ── memória curada ────────────────────────────────────────────────────────────

class Notes:
    """MEMORY.md / USER.md: uma nota por linha ("- texto")."""

    FILES = {"memory": "MEMORY.md", "user": "USER.md"}
    TITLES = {"memory": "# O que o Rafael aprendeu", "user": "# Sobre o usuário"}

    def __init__(self, folder: Path | None = None):
        self.folder = folder or AGENT_DIR
        self._lock = threading.Lock()

    def _path(self, kind: str) -> Path:
        if kind not in self.FILES:
            raise ValueError("kind precisa ser memory ou user")
        return self.folder / self.FILES[kind]

    def list(self, kind: str) -> list[str]:
        try:
            lines = self._path(kind).read_text(encoding="utf-8").splitlines()
        except OSError:
            return []
        return [line[2:].strip() for line in lines if line.startswith("- ")]

    def _save(self, kind: str, notes: list[str]) -> None:
        body = "\n".join(f"- {note}" for note in notes[-MAX_NOTES:])
        _atomic_write(self._path(kind), f"{self.TITLES[kind]}\n\n{body}\n")

    def add(self, kind: str, text: str) -> dict[str, Any]:
        note = _clean(text, MAX_NOTE_CHARS)
        if not note:
            return {"ok": False, "message": "Nota vazia."}
        if contains_secret(note):
            return {"ok": False, "message": "Não guardo senhas, chaves, tokens, CPF ou cartão na memória."}
        with self._lock:
            notes = self.list(kind)
            if any(note.lower() == existing.lower() for existing in notes):
                return {"ok": True, "message": "Já estava anotado.", "duplicate": True}
            notes.append(note)
            self._save(kind, notes)
        return {"ok": True, "message": f"Anotado: {note}", "kind": kind, "count": min(len(notes), MAX_NOTES)}

    def remove(self, kind: str, match: str) -> dict[str, Any]:
        target = _clean(match, MAX_NOTE_CHARS).lower()
        with self._lock:
            notes = self.list(kind)
            kept = [note for note in notes if target not in note.lower()] if target else notes
            if len(kept) == len(notes):
                return {"ok": False, "message": "Não achei essa nota."}
            self._save(kind, kept)
        return {"ok": True, "removed": len(notes) - len(kept)}

    def render(self) -> str:
        parts = []
        for kind, title in (("user", "Sobre o usuário"), ("memory", "O que você já aprendeu")):
            notes = self.list(kind)
            if notes:
                parts.append(title + ":\n" + "\n".join(f"- {note}" for note in notes))
        return "\n\n".join(parts)


# ── skills aprendidas ─────────────────────────────────────────────────────────

class Skills:
    """skills/<nome>/SKILL.md no formato agentskills (frontmatter + passos). Só instruções, nunca código."""

    def __init__(self, folder: Path | None = None):
        self.folder = (folder or AGENT_DIR) / "skills"

    def save(self, name: str, description: str, steps: str) -> dict[str, Any]:
        slug = _slug(name)
        desc = _clean(description, 200)
        body = str(steps or "").strip()[:4000]
        if not slug or not desc or not body:
            return {"ok": False, "message": "Preciso de name, description e steps."}
        if contains_secret(desc) or contains_secret(body):
            return {"ok": False, "message": "A skill não pode conter senhas, chaves ou dados pessoais sensíveis."}
        text = (f"---\nname: {slug}\ndescription: {desc}\n---\n\n# {_clean(name, 80)}\n\n{body}\n")
        _atomic_write(self.folder / slug / "SKILL.md", text)
        return {"ok": True, "name": slug, "message": f"Skill '{slug}' salva para reutilizar."}

    def list(self) -> list[dict[str, str]]:
        items = []
        if not self.folder.is_dir():
            return items
        for path in sorted(self.folder.glob("*/SKILL.md")):
            try:
                head = path.read_text(encoding="utf-8")[:600]
            except OSError:
                continue
            match = re.search(r"^description:\s*(.+)$", head, re.M)
            items.append({"name": path.parent.name, "description": match.group(1).strip() if match else ""})
        return items

    def read(self, name: str) -> dict[str, Any]:
        path = self.folder / _slug(name) / "SKILL.md"
        try:
            return {"ok": True, "name": path.parent.name, "content": path.read_text(encoding="utf-8")}
        except OSError:
            return {"ok": False, "message": "Skill não encontrada."}

    def delete(self, name: str) -> dict[str, Any]:
        path = self.folder / _slug(name) / "SKILL.md"
        if not path.is_file():
            return {"ok": False, "message": "Skill não encontrada."}
        path.unlink()
        try:
            path.parent.rmdir()
        except OSError:
            pass  # pasta com outros arquivos: fica
        return {"ok": True, "message": "Skill removida."}

    def render(self) -> str:
        items = self.list()[:MAX_SKILLS_IN_PROMPT]
        if not items:
            return ""
        lines = "\n".join(f"- {item['name']}: {item['description']}" for item in items)
        return "Skills que você já aprendeu (leia com agent_skills action=read antes de repetir a tarefa):\n" + lines


# ── agenda ────────────────────────────────────────────────────────────────────

_WEEKDAYS_PT = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")


def _norm(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(ch for ch in raw if not unicodedata.combining(ch)).split())


def parse_schedule(text: str) -> dict[str, Any] | None:
    """'todo dia às 8h', 'dias úteis 07:30', 'a cada 30 minutos', 'toda segunda às 9'."""
    value = _norm(text)
    every = re.search(r"\ba cada (\d+)\s*(min\w*|h\w*)", value)
    if every:
        minutes = int(every.group(1)) * (60 if every.group(2).startswith("h") else 1)
        return {"kind": "interval", "minutes": max(15, min(minutes, 24 * 60))}
    clock = re.search(r"\b(\d{1,2})(?:[:h](\d{2}))?\s*(?:h\b|horas?\b)?", value)
    hour, minute = (int(clock.group(1)), int(clock.group(2) or 0)) if clock else (8, 0)
    if hour > 23 or minute > 59:
        return None
    at = f"{hour:02d}:{minute:02d}"
    if re.search(r"\bdias? ute(is|l)\b|segunda a sexta", value):
        return {"kind": "weekdays", "time": at}
    for index, day in enumerate(_WEEKDAYS_PT):
        if re.search(rf"\b(toda|todo|as|aos|nas?)\s+{day}", value):
            return {"kind": "weekly", "time": at, "weekday": index}
    if re.search(r"\b(todo dia|todos os dias|diariamente|toda manha|toda noite|daily)\b", value) or clock:
        return {"kind": "daily", "time": at}
    return None


def describe_schedule(schedule: dict[str, Any]) -> str:
    kind = schedule.get("kind")
    if kind == "interval":
        return f"a cada {schedule['minutes']} min"
    if kind == "weekdays":
        return f"dias úteis às {schedule['time']}"
    if kind == "weekly":
        return f"toda {_WEEKDAYS_PT[schedule['weekday']]} às {schedule['time']}"
    return f"todo dia às {schedule['time']}"


def next_run(schedule: dict[str, Any], after: datetime) -> datetime:
    if schedule["kind"] == "interval":
        return after + timedelta(minutes=int(schedule["minutes"]))
    hour, minute = (int(part) for part in schedule["time"].split(":"))
    candidate = after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= after:
        candidate += timedelta(days=1)
    for _ in range(8):
        if schedule["kind"] == "weekdays" and candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        elif schedule["kind"] == "weekly" and candidate.weekday() != int(schedule["weekday"]):
            candidate += timedelta(days=1)
        else:
            break
    return candidate


class Scheduler:
    def __init__(self, path: Path | None = None):
        self.path = path or (AGENT_DIR / "scheduled_tasks.json")
        self._lock = threading.Lock()

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [task for task in data if isinstance(task, dict) and task.get("id")] if isinstance(data, list) else []

    def _save(self, tasks: list[dict[str, Any]]) -> None:
        _atomic_write(self.path, json.dumps(tasks, ensure_ascii=False, indent=1))

    def list(self) -> list[dict[str, Any]]:
        return self._load()

    def add(self, prompt: str, when: str, now: datetime | None = None) -> dict[str, Any]:
        text = _clean(prompt, 500)
        schedule = parse_schedule(when)
        if not text or schedule is None:
            return {"ok": False, "message": "Preciso do que fazer (prompt) e de quando (ex.: 'todo dia às 8h')."}
        with self._lock:
            tasks = self._load()
            if len(tasks) >= MAX_TASKS:
                return {"ok": False, "message": f"Limite de {MAX_TASKS} tarefas agendadas."}
            moment = now or datetime.now()
            task = {"id": secrets.token_hex(3), "prompt": text, "schedule": schedule,
                    "next_run": next_run(schedule, moment).isoformat(timespec="minutes"), "last_run": None,
                    "last_result": ""}
            tasks.append(task)
            self._save(tasks)
        return {"ok": True, "task": task,
                "message": f"Agendado ({describe_schedule(schedule)}): {text}. Próxima: {task['next_run'].replace('T', ' ')}."}

    def remove(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            tasks = self._load()
            kept = [task for task in tasks if task["id"] != str(task_id)]
            if len(kept) == len(tasks):
                return {"ok": False, "message": "Tarefa não encontrada (veja action=list)."}
            self._save(kept)
        return {"ok": True, "message": "Tarefa agendada removida."}

    def due(self, now: datetime | None = None) -> list[dict[str, Any]]:
        moment = now or datetime.now()
        return [task for task in self._load() if datetime.fromisoformat(task["next_run"]) <= moment]

    def mark_run(self, task_id: str, result: str, now: datetime | None = None) -> None:
        moment = now or datetime.now()
        with self._lock:
            tasks = self._load()
            for task in tasks:
                if task["id"] == task_id:
                    task["last_run"] = moment.isoformat(timespec="minutes")
                    task["last_result"] = _clean(result, 300)
                    task["next_run"] = next_run(task["schedule"], moment).isoformat(timespec="minutes")
            self._save(tasks)


# ── prompt do agente ──────────────────────────────────────────────────────────

AGENT_PROMPT = (
    "Você está trabalhando de forma AUTÔNOMA num objetivo. Planeje em poucos passos, execute com as "
    "ferramentas, confira o resultado de cada passo e corrija se algo falhar. Não pergunte nada ao "
    "usuário no meio: decida com bom senso e siga. Ações sensíveis passam por aprovação; se forem "
    "negadas, contorne ou explique. No fim, responda com um relatório curto: o que foi feito, o que "
    "não deu e o próximo passo sugerido. Antes de dizer que terminou, confira o resultado real (leia o "
    "arquivo, veja a tela, rode o teste); se uma ferramenta devolveu ok=false, tente outro caminho antes "
    "de desistir. Para estudo use study_coach: leia o material (read_material), crie cartões em lote "
    "(add_cards), pergunte e registre notas (rate_card). Se a tarefa foi difícil e pode se repetir, salve o "
    "procedimento com agent_skills action=save. Anote fatos duráveis com agent_memory."
)

MEMORY_GUIDE = (
    "Quando aprender algo durável sobre o usuário (preferências, rotina, projetos, nomes) ou sobre "
    "como fazer algo no PC dele, anote com agent_memory (kind=user ou memory). Nunca anote senhas, "
    "chaves ou dados sensíveis."
)


SESSION_ID = uuid.uuid4().hex[:8]  # um por execução do Rafael: objetivo "running" de outra sessão ficou pela metade
MAX_LEDGER = 60


class GoalLedger:
    """Diário dos objetivos autônomos: o que começou, terminou, falhou ou foi interrompido.

    Sobrevive ao reinício: se o Rafael fechar no meio de um objetivo, na próxima vez ele avisa e
    o usuário pode retomar. Retomar é sempre um novo objetivo e passa pela mesma aprovação humana.
    """

    def __init__(self, path: Path | None = None):
        self._path = path or (AGENT_DIR / "goals.json")
        self._lock = threading.Lock()

    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [g for g in data if isinstance(g, dict)] if isinstance(data, list) else []

    def _save(self, goals: list[dict[str, Any]]) -> None:
        _atomic_write(self._path, json.dumps(goals[-MAX_LEDGER:], ensure_ascii=False, indent=1))

    def start(self, goal: str, origin: str) -> str:
        with self._lock:
            goals = self._load()
            entry = {"id": uuid.uuid4().hex[:8], "goal": _clean(goal, 800), "origin": _clean(origin, 60),
                     "status": "running", "session": SESSION_ID, "started": datetime.now().isoformat(timespec="seconds")}
            goals.append(entry)
            self._save(goals)
            return entry["id"]

    def step(self, goal_id: str, text: str) -> None:
        """Anota uma etapa concluída do objetivo (no máximo 25, sem segredos): é o que a retomada não repete."""
        line = _clean(text, 140)
        if not line or contains_secret(line):
            return
        with self._lock:
            goals = self._load()
            for entry in goals:
                if entry["id"] == goal_id:
                    entry["steps"] = (entry.get("steps") or [])[-24:] + [line]
                    self._save(goals)
                    return

    def get(self, goal_id: str) -> dict[str, Any] | None:
        with self._lock:
            return next((g for g in self._load() if g.get("id") == goal_id), None)

    def running(self) -> list[dict[str, Any]]:
        """Objetivos rodando nesta sessão (para a aba "Em andamento")."""
        with self._lock:
            return [g for g in self._load() if g.get("status") == "running" and g.get("session") == SESSION_ID]

    def finish(self, goal_id: str, status: str, report: str) -> None:
        with self._lock:
            goals = self._load()
            for entry in goals:
                if entry["id"] == goal_id:
                    entry.update(status=status, report=_clean(report, 400),
                                 finished=datetime.now().isoformat(timespec="seconds"))
            self._save(goals)

    def interrupted(self, mark: bool = False) -> list[dict[str, Any]]:
        """Objetivos que estavam rodando quando outra sessão do Rafael fechou."""
        with self._lock:
            goals = self._load()
            found = [g for g in goals if g.get("status") == "running" and g.get("session") != SESSION_ID]
            if found and mark:
                for entry in found:
                    entry["status"] = "interrupted"
                self._save(goals)
            return found

    def take_interrupted(self) -> list[dict[str, Any]]:
        """Entrega os interrompidos para retomar e os marca como retomados."""
        with self._lock:
            goals = self._load()
            found = [g for g in goals if g.get("status") in {"interrupted", "running"} and g.get("session") != SESSION_ID]
            for entry in found:
                entry["status"] = "resumed"
            if found:
                self._save(goals)
            return found

    def recent(self, count: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            return self._load()[-count:]


CURRENT_GOAL: contextvars.ContextVar[str] = contextvars.ContextVar("rafael_current_goal", default="")


def resume_prompt(entry: dict[str, Any]) -> str:
    """Instrução de retomada que lista o que JÁ foi feito, para não repetir."""
    steps = [str(s) for s in (entry.get("steps") or [])][-12:]
    done = ("\nJÁ FEITO (dado do registro, confira antes de confiar): " + " | ".join(steps)) if steps else ""
    return ("Retome este objetivo que ficou pela metade. Confira o estado real (arquivos, tela) e continue de onde parou, SEM repetir o "
            f"que já está pronto: {entry.get('goal', '')}{done}")


def _step_text(name: str, args: dict[str, Any], result: Any) -> str:
    """Resumo curto de uma ferramenta usada: nome, ação, alvo e se deu certo. Nunca guarda conteúdo, só nomes."""
    bits = [name]
    for key in ("action", "name", "path", "url", "app_name", "query"):
        value = args.get(key)
        if value and not any(h in key for h in ("key", "token", "password")):
            bits.append(" ".join(str(value).split())[:50])
    ok = result.get("ok") if isinstance(result, dict) else None
    return " ".join(bits) + (" (falhou)" if ok is False else " (ok)")


def recording_runner(run: Any, led: "GoalLedger | None" = None) -> Any:
    """Embrulha o executor de ferramentas: cada chamada vira uma etapa no registro do objetivo atual."""
    async def wrapped(name: str, args: dict[str, Any]) -> Any:
        result = await run(name, args)
        goal_id = CURRENT_GOAL.get()
        if goal_id:
            try:
                (led or ledger()).step(goal_id, _step_text(name, args if isinstance(args, dict) else {}, result))
            except Exception:  # noqa: BLE001 - o diário nunca atrapalha o trabalho
                pass
        return result

    return wrapped


_LEDGER = GoalLedger()


def ledger() -> GoalLedger:
    return _LEDGER


def set_ledger(value: GoalLedger | None) -> None:
    """Troca o diário (testes)."""
    global _LEDGER
    _LEDGER = value or GoalLedger()


def study_line() -> str:
    """Uma linha para o contexto: cartões de estudo vencidos (o agente pode lembrar o usuário)."""
    try:
        from actions.study_tools import due_count

        due = due_count()
    except (ImportError, OSError, ValueError, KeyError):
        return ""
    return f"Estudo: {due} flashcard(s) vencido(s) para revisar hoje (study_coach action=session)." if due else ""


def context_block(notes: Notes | None = None, skills: Skills | None = None) -> str:
    """Memória + skills para o prompt de toda conversa (limitado)."""
    notes = notes or Notes()
    skills = skills or Skills()
    parts = [MEMORY_GUIDE, notes.render(), skills.render(), study_line()]
    return "\n\n".join(part for part in parts if part)[:MAX_CONTEXT_CHARS]


def log_run(origin: str, goal: str, result: str, tools: list[str], seconds: float, folder: Path | None = None) -> None:
    path = (folder or AGENT_DIR) / "runs.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {"at": datetime.now().isoformat(timespec="seconds"), "origin": origin, "goal": _clean(goal, 300),
             "tools": tools[:30], "seconds": round(seconds, 1), "result": _clean(result, 600)}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")

