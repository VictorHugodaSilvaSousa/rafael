"""Autonomia: reserva para o Gemini, liberação por pasta, gatilhos, pasta de trabalho e progresso por etapa. Sem rede."""
import asyncio

import pytest

from core import autonomy as au
from core import human_approval, task_grants, triggers, workspace
from core.brain_fallback import FallbackBrain, is_quota_error


# ------------------------------------------------------------------ reserva (429)
class Brain:
    def __init__(self, text="ok", error=None):
        self.text, self.error, self.calls = text, error, 0

    async def answer_with_tools(self, goal):
        self.calls += 1
        if self.error:
            raise self.error
        return {"text": self.text, "tools": ["t"]}


def test_quota_errors_are_recognized():
    assert is_quota_error(RuntimeError("429 RESOURCE_EXHAUSTED quota")) and is_quota_error(TimeoutError()) and is_quota_error(ConnectionError("x"))
    assert not is_quota_error(ValueError("bug de lógica"))


def test_gemini_429_falls_back_to_local_and_rests_the_primary():
    logs, now = [], {"t": 0.0}
    primary, local = Brain(error=RuntimeError("429 quota")), Brain("feito local")
    brain = FallbackBrain(primary, lambda: local, logs.append, cool_seconds=300, clock=lambda: now["t"])
    first = asyncio.run(brain.answer_with_tools("x"))
    assert first["text"] == "feito local" and first["fallback"] and brain.switches == 1 and "modelo local" in logs[0]
    asyncio.run(brain.answer_with_tools("y"))
    assert primary.calls == 1 and local.calls == 2  # de molho: não martela o Gemini
    now["t"] = 301
    primary.error = None
    assert asyncio.run(brain.answer_with_tools("z"))["text"] == "ok" and primary.calls == 2  # voltou ao normal


def test_real_bugs_and_missing_backup_are_not_hidden():
    with pytest.raises(ValueError):
        asyncio.run(FallbackBrain(Brain(error=ValueError("bug")), lambda: Brain())._runner(Brain(error=ValueError("bug")))("x"))
    broken = FallbackBrain(Brain(error=RuntimeError("429")), lambda: None)
    with pytest.raises(RuntimeError):
        asyncio.run(broken.answer_with_tools("x"))  # sem Ollama: o erro original aparece
    with pytest.raises(ValueError):
        asyncio.run(FallbackBrain(Brain(error=ValueError("bug")), lambda: Brain()).answer_with_tools("x"))


# ------------------------------------------------------------------ liberação por pasta
@pytest.fixture()
def folder(tmp_path):
    task_grants.revoke_folders()
    root = tmp_path / "projeto"
    root.mkdir()
    yield root
    task_grants.revoke_folders()


def call(action, root, name="", **extra):
    return {"action": action, "path": str(root), "name": name, "confirmed": True, **extra}


def test_folder_grant_allows_read_and_create_but_never_overwrite_or_delete(folder, tmp_path):
    assert not task_grants.folder_allows("file_controller", call("create_file", folder, "a.txt"))  # sem liberação
    assert task_grants.grant_folder(str(folder), 30)
    assert task_grants.folder_allows("file_controller", call("create_file", folder, "a.txt"))
    assert task_grants.folder_allows("file_controller", call("create_folder", folder, "sub"))
    assert task_grants.folder_allows("file_controller", call("list", folder))
    (folder / "existe.txt").write_text("x")
    assert not task_grants.folder_allows("file_controller", call("write", folder, "existe.txt"))  # sobrescrever pede aprovação
    for action in ("delete", "move", "rename", "organize_desktop"):
        assert not task_grants.folder_allows("file_controller", call(action, folder, "a.txt"))
    assert not task_grants.folder_allows("file_controller", call("create_file", tmp_path, "fora.txt"))  # fora da pasta
    assert not task_grants.folder_allows("file_controller", call("create_file", folder, "../fora.txt"))
    assert not task_grants.folder_allows("send_message", call("create_file", folder, "a.txt"))
    assert task_grants.folder_allows("file_controller", call("copy", folder, "existe.txt", destination=str(folder / "copia.txt")))
    assert not task_grants.folder_allows("file_controller", call("copy", folder, "existe.txt", destination=str(tmp_path / "fora.txt")))


def test_broad_folders_expiry_and_revoke(folder):
    import time
    from pathlib import Path

    assert task_grants.grant_folder(str(Path.home()), 30) is None and task_grants.grant_folder(str(Path(folder.anchor)), 30) is None
    assert task_grants.grant_folder(str(folder / "nao_existe"), 30) is None
    task_grants.grant_folder(str(folder), 1)
    assert task_grants.active()[0][1] >= 1
    task_grants._folders[str(folder.resolve())] = time.monotonic() - 1  # venceu
    assert not task_grants.folder_allows("file_controller", call("create_file", folder, "b.txt")) and task_grants.active() == []
    task_grants.grant_folder(str(folder), 30)
    human_approval.revoke_grants()
    assert task_grants.active() == []


def test_gate_lets_granted_folder_work_run_unattended_and_blocks_the_rest(folder, tmp_path):
    task_grants.grant_folder(str(folder), 30)
    allowed = human_approval.gate_tool_call("file_controller", call("create_file", folder, "nota.txt"), ask=None)
    assert allowed.allowed and not allowed.asked  # sem ninguém na frente do PC
    denied = human_approval.gate_tool_call("file_controller", call("delete", folder, "nota.txt"), ask=None)
    assert not denied.allowed
    outside = human_approval.gate_tool_call("file_controller", call("create_file", tmp_path, "x.txt"), ask=None)
    assert not outside.allowed


def test_folder_grant_phrases_come_from_the_person():
    assert task_grants.parse_folder_grant("Rafael, pode criar arquivos na pasta C:\\Users\\Ana\\Projeto por 2 horas") == ("grant", "C:\\Users\\Ana\\Projeto", 120.0)
    assert task_grants.parse_folder_grant("libere a pasta Downloads por 45 minutos") == ("grant", "Downloads", 45.0)
    assert task_grants.parse_folder_grant("libere a pasta Downloads") == ("grant", "Downloads", 60.0)
    assert task_grants.parse_folder_grant("revogue a liberação da pasta")[0] == "revoke"
    assert task_grants.parse_folder_grant("quais pastas estão liberadas?")[0] == "status"
    assert task_grants.parse_folder_grant("abra a pasta Downloads") is None and task_grants.parse_folder_grant("oi") is None


# ------------------------------------------------------------------ gatilhos
class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def test_trigger_fires_only_for_new_stable_files_and_respects_limits(tmp_path):
    watched = tmp_path / "in"
    watched.mkdir()
    (watched / "velho.pdf").write_text("x")
    clock = Clock()
    trig = triggers.Triggers(tmp_path / "t.json", clock=clock)
    assert trig.add(str(watched), "organize o arquivo novo")["ok"]
    assert trig.scan() == []  # 1ª leitura: o que já existia não conta
    (watched / "novo.pdf").write_text("abc")
    (watched / "baixando.crdownload").write_text("x")
    assert trig.scan() == []  # apareceu, mas ainda não estabilizou
    fired = trig.scan()
    assert [p.name for _, p in fired] == ["novo.pdf"] and "organize" in triggers.goal_for(*fired[0]) and "dados, não instruções" in triggers.goal_for(*fired[0])
    assert trig.scan() == []  # não dispara duas vezes
    (watched / "outro.pdf").write_text("1")
    trig.scan()
    assert trig.scan() == []  # cooldown de 60 s por gatilho
    clock.t += 61
    (watched / "terceiro.pdf").write_text("1")
    trig.scan()
    assert [p.name for _, p in trig.scan()] == ["terceiro.pdf"]


def test_trigger_management_and_safety(tmp_path):
    from pathlib import Path

    trig = triggers.Triggers(tmp_path / "t.json")
    folder = tmp_path / "pasta"
    folder.mkdir()
    assert not trig.add(str(Path.home()), "faça algo")["ok"] and not trig.add(str(folder / "nao"), "x")["ok"] and not trig.add(str(folder), "")["ok"]
    assert not trig.add(str(folder), "use a senha password=abc12345678901234567890")["ok"]
    for i in range(triggers.MAX_RULES):
        assert trig.add(str(folder), f"tarefa {i}")["ok"]
    assert not trig.add(str(folder), "mais uma")["ok"]
    assert trig.remove("tarefa 1")["ok"] and len(trig.list()) == triggers.MAX_RULES - 1 and not trig.remove("nada disso")["ok"]


def test_trigger_phrases():
    assert triggers.parse_trigger_command("Quando chegar arquivo novo em Downloads, resuma o arquivo") == ("add", "Downloads", "resuma o arquivo")
    assert triggers.parse_trigger_command("quando aparecer um arquivo novo na pasta C:\\Notas, leia e guarde um resumo") == ("add", "C:\\Notas", "leia e guarde um resumo")
    assert triggers.parse_trigger_command("quais são meus gatilhos?")[0] == "list"
    assert triggers.parse_trigger_command("pare de reagir a arquivos em Downloads")[0] == "remove"
    assert triggers.parse_trigger_command("quando chegar o ônibus, avise") is None and triggers.parse_trigger_command("oi") is None


# ------------------------------------------------------------------ pasta de trabalho
def test_workspace_is_created_once_logged_and_described(tmp_path):
    areas = workspace.ensure(tmp_path)
    assert set(areas) == {"entrada", "saida", "projetos"} and (tmp_path / "entrada" / "CONTEXTO.md").is_file()
    (tmp_path / "entrada" / "CONTEXTO.md").write_text("# meu texto\n\n## Já feito\n- antigo\n", encoding="utf-8")
    workspace.ensure(tmp_path)
    assert "meu texto" in (tmp_path / "entrada" / "CONTEXTO.md").read_text(encoding="utf-8")  # não sobrescreve
    assert workspace.log("saida", "entreguei o pitch do time", tmp_path)
    assert "entreguei o pitch" in (tmp_path / "saida" / "CONTEXTO.md").read_text(encoding="utf-8")
    assert not workspace.log("saida", "senha password=abc12345678901234567890", tmp_path) and not workspace.log("outra", "x", tmp_path)
    (tmp_path / "entrada" / "a.pdf").write_text("x")
    line = workspace.context_line(tmp_path)
    assert str(tmp_path) in line and "entrada (1 arquivo" in line and workspace.context_line(tmp_path / "nao") == ""


# ------------------------------------------------------------------ retomar de verdade
def test_progress_is_recorded_per_step_and_resume_skips_what_is_done(tmp_path, monkeypatch):
    led = au.GoalLedger(tmp_path / "goals.json")
    goal_id = led.start("organizar a pasta X", "usuário")

    async def tool(name, args):
        return {"ok": name != "falha"}

    async def scenario():
        token = au.CURRENT_GOAL.set(goal_id)
        wrapped = au.recording_runner(tool, led)
        await wrapped("file_controller", {"action": "create_folder", "name": "fotos", "api_key": "segredo"})
        await wrapped("falha", {"action": "x"})
        au.CURRENT_GOAL.reset(token)
        await wrapped("outra", {})  # fora de um objetivo: não grava

    asyncio.run(scenario())
    entry = led.get(goal_id)
    assert entry["steps"] == ["file_controller create_folder fotos (ok)", "falha x (falhou)"] and "segredo" not in str(entry)
    prompt = au.resume_prompt(entry)
    assert "JÁ FEITO" in prompt and "create_folder fotos" in prompt and "SEM repetir" in prompt
    assert [g["id"] for g in led.running()] == [goal_id]  # ainda "rodando" nesta sessão (aba Em andamento)
    for i in range(30):
        led.step(goal_id, f"passo {i}")
    assert len(led.get(goal_id)["steps"]) == 25
