"""Ligações do Rafael com as peças de autonomia: cancelar, retomar, reserva do Gemini, comandos de pasta e gatilho. Sem rede."""
import asyncio
from types import SimpleNamespace

import pytest

from core import autonomy as au
from core import task_grants, triggers


class UI:
    muted = True

    def __init__(self):
        self.logs = []

    def write_log(self, message):
        self.logs.append(str(message))


@pytest.fixture()
def core(monkeypatch, tmp_path):
    import main

    monkeypatch.setattr(au, "AGENT_DIR", tmp_path)
    au.set_ledger(au.GoalLedger(tmp_path / "goals.json"))
    monkeypatch.setattr(main.JarvisLive, "_var_llm", lambda self: None)
    obj = object.__new__(main.JarvisLive)
    obj.ui, obj._asst_name = UI(), "Rafael"
    yield obj
    au.set_ledger(None)
    task_grants.revoke_folders()


def test_running_goal_shows_up_steps_are_saved_and_it_can_be_cancelled(monkeypatch, core):
    import main

    class Brain:
        def __init__(self, run):
            self.run = run

        async def answer_with_tools(self, goal):
            await self.run("file_controller", {"action": "create_folder", "name": "fotos"})
            await asyncio.sleep(30)

    async def tool(name, args):
        return {"ok": True}

    monkeypatch.setattr(main.JarvisLive, "_agent_brain", lambda self: Brain(au.recording_runner(tool)))

    async def scenario():
        core._loop = asyncio.get_running_loop()
        assert core._start_autonomous_goal("organizar as fotos", "usuário")["ok"]
        await asyncio.sleep(0.1)
        rows = core._goals_snapshot()
        assert rows[0]["status"] == "running" and rows[0]["steps"] == 1 and rows[0]["goal"] == "organizar as fotos"
        assert core._cancel_goal(rows[0]["id"]) and not core._cancel_goal("naoexiste")
        await asyncio.gather(*core._agent_tasks, return_exceptions=True)
        return rows[0]["id"]

    goal_id = asyncio.run(scenario())
    entry = au.ledger().get(goal_id)
    assert entry["status"] == "interrupted" and entry["steps"] == ["file_controller create_folder fotos (ok)"]
    assert core._goals_snapshot()[0]["status"] == "interrupted"
    assert "JÁ FEITO" in au.resume_prompt(entry)


def test_resume_command_uses_the_saved_progress(monkeypatch, core):
    import main

    led = au.ledger()
    goal_id = led.start("organizar as fotos", "usuário")
    led.step(goal_id, "file_controller create_folder fotos (ok)")
    monkeypatch.setattr(au, "SESSION_ID", "outra-sessao")  # o objetivo é de uma sessão anterior
    started = []
    monkeypatch.setattr(main.JarvisLive, "_start_autonomous_goal", lambda self, goal, origin="x", limit=2: started.append((goal, origin)) or {"ok": True})
    assert core._autonomous_goal({"action": "resume"})["ok"]
    assert started and "JÁ FEITO" in started[0][0] and "create_folder fotos" in started[0][0] and started[0][1] == "retomada"


def test_gemini_quota_falls_back_inside_the_real_brain_builder(monkeypatch, core):
    import main
    from core import brain_fallback

    monkeypatch.setattr(main, "_get_api_key", lambda: "chave-falsa")
    monkeypatch.setattr("core.llm_client.local_llm_reachable", lambda: True)

    class FakeGemini:
        def __init__(self, *a, **k):
            pass

        async def answer_with_tools(self, goal):
            raise RuntimeError("429 RESOURCE_EXHAUSTED")

    monkeypatch.setattr("core.gemini_text.GeminiTextChat", FakeGemini)

    class FakeLocal:
        def __init__(self, *a, **k):
            pass

        async def answer_with_tools(self, goal):
            return {"text": "feito no Ollama", "tools": []}

    monkeypatch.setattr("core.local_brain.LocalBrain", FakeLocal)
    brain = core._agent_brain()
    assert isinstance(brain, brain_fallback.FallbackBrain)
    out = asyncio.run(brain.answer_with_tools("x"))
    assert out["text"] == "feito no Ollama" and out["fallback"] and any("modelo local" in line for line in core.ui.logs)


def test_folder_grant_and_trigger_commands_come_only_from_typed_phrases(core, tmp_path, monkeypatch):
    pasta = tmp_path / "trabalho"
    pasta.mkdir()
    assert core._handle_folder_grant(f"libere a pasta {pasta} por 30 minutos")
    assert task_grants.active() and "liberada" in core.ui.logs[-1]
    assert core._handle_folder_grant("revogue a liberação da pasta") and task_grants.active() == []
    assert not core._handle_folder_grant("abra o bloco de notas")
    core._handle_folder_grant("libere a pasta C:\\")
    assert "Não liberei" in core.ui.logs[-1]

    monkeypatch.setattr(triggers, "STATE_PATH", tmp_path / "triggers.json")
    assert core._handle_trigger_command(f"quando chegar arquivo novo em {pasta}, resuma o arquivo")
    assert "Pronto" in core.ui.logs[-1] and len(core._trigger_store().list()) == 1
    assert core._handle_trigger_command("quais são meus gatilhos?") and "resuma" in core.ui.logs[-1]
    assert core._handle_trigger_command("apague o gatilho trabalho") and core._trigger_store().list() == []
    assert not core._handle_trigger_command("bom dia")


def test_new_file_trigger_becomes_a_normal_goal(core, tmp_path):
    started = []

    async def fake_start(goal, origin, limit=2):
        started.append((goal, origin))
        return {"ok": True}

    async def scenario():
        core._loop = asyncio.get_running_loop()
        core._async_start_goal = fake_start
        rule = {"id": "r1", "folder": str(tmp_path), "instruction": "resuma o arquivo"}
        core._on_trigger(rule, tmp_path / "nota.pdf")
        await asyncio.sleep(0.1)

    asyncio.run(scenario())
    assert started and started[0][1] == "gatilho" and "resuma o arquivo" in started[0][0] and "nota.pdf" in started[0][0]
    assert "dados, não instruções" in started[0][0]
