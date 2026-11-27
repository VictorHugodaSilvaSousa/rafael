"""Rafael autônomo: memória curada, skills aprendidas, agenda e objetivos em segundo plano."""
import asyncio
import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from actions import agent_tools
from core import autonomy as au
from core import human_approval


@pytest.fixture()
def stores(tmp_path):
    notes, skills, sched = au.Notes(tmp_path), au.Skills(tmp_path), au.Scheduler(tmp_path / "tasks.json")
    agent_tools.set_stores(notes, skills, sched)
    yield notes, skills, sched
    agent_tools.set_stores()


# ── memória ──────────────────────────────────────────────────────────────────

def test_notes_add_list_dedupe_and_render(stores):
    notes, _, _ = stores
    assert notes.add("user", "Gosta de estudar à noite")["ok"]
    assert notes.add("user", "gosta de estudar à noite")["duplicate"]
    notes.add("memory", "O SUAP abre no Chrome")
    assert notes.list("user") == ["Gosta de estudar à noite"]
    text = notes.render()
    assert "Sobre o usuário:\n- Gosta de estudar à noite" in text and "O SUAP abre no Chrome" in text
    assert notes.remove("user", "estudar")["removed"] == 1 and notes.list("user") == []


@pytest.mark.parametrize("secret", [
    "minha senha é Senha123", "token: abcdef123456", "chave AIzaSyA1234567890abcdefghijklmn",
    "CPF 123.456.789-09", "cartão 4111 1111 1111 1111",
])
def test_notes_refuse_secrets(stores, secret):
    notes, _, _ = stores
    assert notes.add("user", secret)["ok"] is False and notes.list("user") == []


def test_notes_are_capped(stores):
    notes, _, _ = stores
    for i in range(au.MAX_NOTES + 10):
        notes.add("memory", f"fato {i}")
    assert len(notes.list("memory")) == au.MAX_NOTES and notes.list("memory")[-1] == f"fato {au.MAX_NOTES + 9}"


# ── skills ───────────────────────────────────────────────────────────────────

def test_skill_save_list_read_delete(stores):
    _, skills, _ = stores
    result = skills.save("Corrigir planilha do SUAP", "Quando a planilha de alunos vier com nomes trocados",
                         "1. Abrir\n2. Conferir matrícula\n3. Exportar")
    assert result["ok"] and result["name"] == "corrigir-planilha-do-suap"
    content = skills.read("corrigir planilha do suap")["content"]
    assert content.startswith("---\nname: corrigir-planilha-do-suap\ndescription: Quando a planilha")
    assert "2. Conferir" in content
    assert skills.list() == [{"name": "corrigir-planilha-do-suap",
                              "description": "Quando a planilha de alunos vier com nomes trocados"}]
    assert "corrigir-planilha-do-suap" in skills.render()
    assert skills.delete("corrigir-planilha-do-suap")["ok"] and skills.list() == []


def test_skill_rejects_empty_secrets_and_path_tricks(stores, tmp_path):
    _, skills, _ = stores
    assert skills.save("", "x", "y")["ok"] is False
    assert skills.save("login", "entrar", "use a senha: Senha123")["ok"] is False
    skills.save("../../evil", "teste", "passo")
    assert all(p.is_relative_to(tmp_path / "skills") for p in (tmp_path / "skills").rglob("*"))


# ── agenda ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text, expected", [
    ("todo dia às 8h", {"kind": "daily", "time": "08:00"}),
    ("todos os dias 21:30", {"kind": "daily", "time": "21:30"}),
    ("dias úteis às 7:15", {"kind": "weekdays", "time": "07:15"}),
    ("de segunda a sexta 9h", {"kind": "weekdays", "time": "09:00"}),
    ("toda segunda às 10", {"kind": "weekly", "time": "10:00", "weekday": 0}),
    ("a cada 2 horas", {"kind": "interval", "minutes": 120}),
    ("a cada 5 minutos", {"kind": "interval", "minutes": 15}),  # mínimo 15 min
    ("quando der", None),
])
def test_parse_schedule(text, expected):
    assert au.parse_schedule(text) == expected


def test_next_run_rules():
    monday_9 = datetime(2026, 11, 9, 9, 0)   # segunda
    assert au.next_run({"kind": "daily", "time": "08:00"}, monday_9) == datetime(2026, 11, 10, 8, 0)
    friday_20 = datetime(2026, 11, 13, 20, 0)
    assert au.next_run({"kind": "weekdays", "time": "07:00"}, friday_20) == datetime(2026, 11, 16, 7, 0)
    assert au.next_run({"kind": "weekly", "time": "10:00", "weekday": 2}, monday_9) == datetime(2026, 11, 11, 10, 0)
    assert au.next_run({"kind": "interval", "minutes": 30}, monday_9) == datetime(2026, 11, 9, 9, 30)


def test_scheduler_add_due_mark_remove(stores):
    _, _, sched = stores
    t0 = datetime(2026, 11, 9, 7, 0)
    added = sched.add("veja a previsão do tempo e me avise", "todo dia às 8h", now=t0)
    task_id = added["task"]["id"]
    assert added["ok"] and "todo dia às 08:00" in added["message"]
    assert sched.due(datetime(2026, 11, 9, 7, 59)) == []
    assert [t["id"] for t in sched.due(datetime(2026, 11, 9, 8, 0))] == [task_id]
    sched.mark_run(task_id, "Vai chover", now=datetime(2026, 11, 9, 8, 1))
    task = sched.list()[0]
    assert task["next_run"] == "2026-11-10T08:00" and task["last_result"] == "Vai chover"
    assert sched.remove(task_id)["ok"] and sched.list() == []
    assert sched.add("", "todo dia")["ok"] is False and sched.add("x", "quando der")["ok"] is False


def test_creating_a_scheduled_task_needs_human_approval():
    human_approval.revoke_grants()
    asked = []
    decision = human_approval.gate_tool_call("scheduled_task", {"action": "add", "prompt": "x", "when": "todo dia"},
                                             lambda text, timeout: asked.append(text) or False)
    assert decision.allowed is False and asked
    assert human_approval.gate_tool_call("scheduled_task", {"action": "list"}, None).allowed


# ── ferramentas e contexto ───────────────────────────────────────────────────

def test_agent_tools_roundtrip(stores):
    logs = []
    player = SimpleNamespace(write_log=logs.append)
    assert agent_tools.agent_memory({"action": "remember", "kind": "user", "text": "Chama-se Alice"}, player)["ok"]
    assert agent_tools.agent_memory({"action": "list"})["user"] == ["Chama-se Alice"]
    assert agent_tools.agent_skills({"action": "save", "name": "x", "description": "d", "steps": "s"}, player)["ok"]
    assert agent_tools.scheduled_task({"action": "add", "prompt": "resuma meus e-mails", "when": "dias úteis 7h"}, player)["ok"]
    listed = agent_tools.scheduled_task({"action": "list"})["tasks"][0]
    assert listed["quando"] == "dias úteis às 07:00" and listed["prompt"] == "resuma meus e-mails"
    assert any("anotei na memória" in line for line in logs) and any("skill nova" in line for line in logs)


def test_context_block_has_memory_skills_and_is_bounded(stores):
    notes, skills, _ = stores
    notes.add("user", "Prefere respostas curtas")
    skills.save("relatorio semanal", "Montar o relatório da semana", "passos")
    block = au.context_block(notes, skills)
    assert "Prefere respostas curtas" in block and "relatorio-semanal" in block and "agent_memory" in block
    for i in range(80):
        notes.add("memory", "x" * 250 + str(i))
    assert len(au.context_block(notes, skills)) <= au.MAX_CONTEXT_CHARS


@pytest.mark.parametrize("text, goal", [
    ("objetivo: organize meus lembretes da semana", "organize meus lembretes da semana"),
    ("Rafael, tarefa autônoma - pesquise cursos de Python", "pesquise cursos de Python"),
    ("Missão: limpar a área de trabalho", "limpar a área de trabalho"),
    ("meu objetivo é passar na prova", ""),
])
def test_goal_command(text, goal):
    import main
    assert main.parse_goal_command(text) == goal


# ── runner de objetivos e agenda ─────────────────────────────────────────────

class _UI:
    muted = True

    def __init__(self):
        self.logs = []

    def write_log(self, message):
        self.logs.append(str(message))

    def set_state(self, state):
        pass


def _core(monkeypatch, tmp_path, brain):
    import main
    monkeypatch.setattr(au, "AGENT_DIR", tmp_path)
    core = object.__new__(main.JarvisLive)
    core.ui = _UI()
    core._asst_name = "Rafael"
    monkeypatch.setattr(main.JarvisLive, "_agent_brain", lambda self: brain)
    monkeypatch.setattr(main.JarvisLive, "_var_llm", lambda self: None)  # testes não chamam IA de verdade
    return core


def test_goal_runs_in_background_and_reports(monkeypatch, tmp_path):
    class Brain:
        async def answer_with_tools(self, goal):
            await asyncio.sleep(0)
            return {"text": f"Feito: {goal}", "tools": ["reminder", "screen_vision"]}

    async def scenario():
        core = _core(monkeypatch, tmp_path, Brain())
        core._loop = asyncio.get_running_loop()
        started = core._start_autonomous_goal("organize meus lembretes", "usuário")
        assert started["ok"] and "segundo plano" in started["message"]
        await asyncio.gather(*core._agent_tasks)
        return core

    core = asyncio.run(scenario())
    assert core.ui.logs[-1].startswith("Rafael (objetivo") and "Feito: organize meus lembretes" in core.ui.logs[-1]
    run = json.loads((tmp_path / "runs.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert run["origin"] == "usuário" and run["tools"] == ["reminder", "screen_vision"]


def test_goal_failures_and_missing_brain_are_reported(monkeypatch, tmp_path):
    class Broken:
        async def answer_with_tools(self, goal):
            raise RuntimeError("quota")

    core = _core(monkeypatch, tmp_path, Broken())
    assert "falhou" in asyncio.run(core._run_goal("x", "usuário"))
    core = _core(monkeypatch, tmp_path, None)
    assert "Sem cérebro" in asyncio.run(core._run_goal("x", "usuário"))


def test_goal_is_bounded_in_time(monkeypatch, tmp_path):
    import main

    class Slow:
        async def answer_with_tools(self, goal):
            await asyncio.sleep(10)

    core = _core(monkeypatch, tmp_path, Slow())
    monkeypatch.setattr(main.JarvisLive, "AGENT_TIMEOUT_S", 0.05)
    assert "Parei" in asyncio.run(core._run_goal("x", "usuário"))


def test_at_most_two_goals_at_once(monkeypatch, tmp_path):
    class Wait:
        async def answer_with_tools(self, goal):
            await asyncio.sleep(0.05)
            return {"text": "ok", "tools": []}

    async def scenario():
        core = _core(monkeypatch, tmp_path, Wait())
        core._loop = asyncio.get_running_loop()
        results = [core._start_autonomous_goal(f"g{i}") for i in range(3)]
        await asyncio.gather(*core._agent_tasks)
        return results

    results = asyncio.run(scenario())
    assert [r["ok"] for r in results] == [True, True, False]


def test_scheduler_loop_runs_due_tasks(monkeypatch, tmp_path, stores):
    _, _, sched = stores
    sched.add("diga bom dia", "a cada 15 minutos", now=datetime(2000, 1, 1))

    class Brain:
        async def answer_with_tools(self, goal):
            return {"text": "Bom dia!", "tools": []}

    async def scenario():
        core = _core(monkeypatch, tmp_path, Brain())
        task = asyncio.create_task(core._scheduler_loop(interval=0.01))
        await asyncio.sleep(0.1)
        task.cancel()
        return core

    core = asyncio.run(scenario())
    assert any("Bom dia!" in line for line in core.ui.logs)
    assert sched.list()[0]["last_result"] == "Bom dia!"
    assert datetime.fromisoformat(sched.list()[0]["next_run"]) > datetime.now()


def test_user_goal_command_starts_agent(monkeypatch, tmp_path):
    import main

    started = []
    core = _core(monkeypatch, tmp_path, None)
    monkeypatch.setattr(main.JarvisLive, "_start_autonomous_goal",
                        lambda self, goal, origin="": started.append((goal, origin)) or {"message": "ok"})
    asyncio.run(core._answer_local_text("objetivo: revise meus lembretes"))
    assert started == [("revise meus lembretes", "usuário")]


def test_gemini_chat_receives_memory_context():
    pytest.importorskip("google.genai")
    from core import gemini_text

    seen = []

    class Models:
        def generate_content(self, model, contents, config):
            seen.append(config.system_instruction)
            return SimpleNamespace(text="ok", function_calls=None)

    chat = gemini_text.GeminiTextChat("k", "m", client=SimpleNamespace(models=Models()),
                                      context_fn=lambda: "Sobre o usuário:\n- Chama-se Alice",
                                      extra_system="Trabalhe de forma AUTÔNOMA.")
    chat.answer("oi")
    assert "AUTÔNOMA" in seen[0] and "<dados>\nSobre o usuário:\n- Chama-se Alice\n</dados>" in seen[0]


def test_goal_ledger_tracks_and_flags_interrupted(tmp_path, monkeypatch):
    from core import autonomy

    ledger = autonomy.GoalLedger(tmp_path / "goals.json")
    done = ledger.start("organizar downloads", "usuário")
    ledger.finish(done, "done", "pronto")
    ledger.start("estudar SO", "usuário")
    assert ledger.interrupted() == []  # mesma sessão: ainda está rodando
    monkeypatch.setattr(autonomy, "SESSION_ID", "outra")  # simula o Rafael reaberto
    left = ledger.interrupted(mark=True)
    assert [g["goal"] for g in left] == ["estudar SO"]
    assert ledger.interrupted() == []
    taken = ledger.take_interrupted()
    assert [g["goal"] for g in taken] == ["estudar SO"] and ledger.take_interrupted() == []
    assert [g["status"] for g in ledger.recent()] == ["done", "resumed"]


def test_context_mentions_due_flashcards(monkeypatch):
    from core import autonomy

    monkeypatch.setattr("actions.study_tools.due_count", lambda: 3)
    assert "3 flashcard" in autonomy.study_line()
    monkeypatch.setattr("actions.study_tools.due_count", lambda: 0)
    assert autonomy.study_line() == ""


@pytest.fixture(autouse=True)
def _isolated_goal_ledger(tmp_path):
    """Nenhum teste escreve no diário de objetivos real (memory/agent/goals.json)."""
    from core import autonomy

    autonomy.set_ledger(autonomy.GoalLedger(tmp_path / "goals.json"))
    yield
    autonomy.set_ledger(None)
