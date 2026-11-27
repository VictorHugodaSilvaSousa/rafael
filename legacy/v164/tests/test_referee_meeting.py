"""VAR (árbitro de objetivos) e contexto de reunião. Sem rede, sem IA, sem janelas reais."""
import asyncio

from core import meeting_context as mc
from core import referee


def test_rules_catch_empty_missing_action_and_admitted_failure():
    assert referee.rules("diga bom dia", "Bom dia!", []) == []  # resposta curta e legítima passa
    assert "vazio" in referee.rules("faça x", "  ", ["t"])[0]
    assert any("nenhuma ferramenta" in i for i in referee.rules("crie um arquivo notas.txt", "Pronto, criei.", []))
    assert any("admite falha" in i for i in referee.rules("abra o bloco de notas", "Não consegui abrir o programa.", ["open_app"]))
    assert referee.rules("quanto é 2+2?", "4", []) == []  # pergunta sem ação não exige ferramenta


def test_judge_can_reject_and_failures_of_the_judge_do_not_block():
    approved = referee.review("crie o arquivo", "Criei o arquivo a.txt.", ["escrever"], llm=lambda s, p: "APROVADO")
    assert approved["approved"] and approved["judged"]
    rejected = referee.review("crie o arquivo", "Criei.", ["escrever"], llm=lambda s, p: "AJUSTAR\n- faltou conferir o conteúdo")
    assert not rejected["approved"] and "faltou conferir" in rejected["notes"][0]
    assert referee.review("crie o arquivo", "ok feito", ["escrever"], llm=lambda s, p: None)["approved"]  # juiz sem resposta: só regras

    def broken(system, prompt):
        raise RuntimeError("cota")

    assert referee.review("crie o arquivo", "Criei.", ["escrever"], llm=broken)["approved"]
    assert "faltou" in referee.correction_prompt("g", ["faltou X"]) and "ÁRBITRO" in referee.correction_prompt("g", ["faltou X"])


def test_secrets_never_reach_the_judge():
    seen = []
    referee.review("crie o arquivo", "senha password=abc12345678901234567890 criada", ["escrever"], llm=lambda s, p: seen.append(p) or "APROVADO")
    assert seen == []


def test_goal_runner_sends_the_goal_back_once_when_the_referee_rejects(monkeypatch, tmp_path):
    import main
    from core import autonomy as au

    class UI:
        muted = True
        logs = []

        def write_log(self, m):
            self.logs.append(m)

    class Brain:
        calls = []

        async def answer_with_tools(self, goal):
            self.calls.append(goal)
            return ({"text": "Não consegui abrir.", "tools": ["open_app"]} if len(self.calls) == 1
                    else {"text": "Abri o programa e conferi a janela.", "tools": ["open_app", "screen_vision"]})

    brain = Brain()
    monkeypatch.setattr(au, "AGENT_DIR", tmp_path)
    core = object.__new__(main.JarvisLive)
    core.ui, core._asst_name = UI(), "Rafael"
    monkeypatch.setattr(main.JarvisLive, "_agent_brain", lambda self: brain)
    monkeypatch.setattr(main.JarvisLive, "_var_llm", lambda self: None)
    report = asyncio.run(core._run_goal("abra o bloco de notas", "usuário"))
    assert len(brain.calls) == 2 and "ÁRBITRO" in brain.calls[1]  # voltou ao técnico exatamente uma vez
    assert report == "Abri o programa e conferi a janela."  # corrigido e aprovado: texto intacto


def test_meeting_titles_are_recognized():
    assert mc.in_meeting(["Meet - abc-defg-hij - Google Chrome"]) and mc.in_meeting(["Zoom Meeting"])
    assert mc.in_meeting(["Reunião com Ana | Microsoft Teams"])
    assert not mc.in_meeting(["YouTube - Google Chrome", "Meetup de Python", "Discord"]) and not mc.in_meeting([])


def test_watcher_pauses_once_ignores_flicker_and_resume_is_opt_in():
    state = {"titles": [], "playing": True}
    pauses, changes = [], []
    watcher = mc.MeetingWatcher(lambda: pauses.append(1), lambda: state["playing"], lambda: state["titles"], changes.append)
    assert watcher.step() == "" and not pauses
    state["titles"] = ["Zoom Meeting"]
    assert watcher.step() == "start" and len(pauses) == 1 and changes == [True]
    assert watcher.step() == "" and len(pauses) == 1  # já pausou: não pausa de novo
    state["titles"] = []
    assert watcher.step() == "" and watcher.active  # 1 leitura sem reunião: ainda é oscilação
    assert watcher.step() == "end" and not watcher.active and len(pauses) == 1  # não volta a tocar sozinho
    assert changes == [True, False]

    quiet = mc.MeetingWatcher(lambda: pauses.append(2), lambda: False, lambda: ["Zoom Meeting"])
    assert quiet.step() == "start" and 2 not in pauses  # nada tocando: nada para pausar

    resuming = mc.MeetingWatcher(lambda: pauses.append(3), lambda: True, lambda: state["titles"], resume=True)
    state["titles"] = ["Zoom Meeting"]
    resuming.step()
    state["titles"] = []
    resuming.step()
    resuming.step()
    assert pauses.count(3) == 2  # pausou ao entrar e tocou de volta ao sair (opt-in)


def test_default_watcher_respects_the_config_switch():
    assert mc.default_watcher({"meeting": {"enabled": False}}) is None
    assert mc.default_watcher({}) is not None
