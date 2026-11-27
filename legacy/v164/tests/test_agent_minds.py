"""IA própria de cada agente e mente do Rafael. Nenhum modelo real é chamado."""
import json

import pytest

from actions import ias_stark as tool
from actions import mente as mente_tool
from core import human_approval
from core.agent_brains import DEFAULTS, Brains
from core.mind import MODES, Mind, evidence_from_memory, parse_mind_command
from core.stark_crew import AGENTS, Crew


def recorder(answer="ok"):
    calls = []

    def llm(system, prompt, cfg):
        calls.append({"system": system, "prompt": prompt, "cfg": dict(cfg)})
        return answer

    return llm, calls


def test_every_agent_has_its_own_way_of_thinking():
    assert set(DEFAULTS) == set(AGENTS)
    methods = {v["method"] for v in DEFAULTS.values()}
    assert len(methods) == len(AGENTS)  # nenhum igual ao outro
    assert DEFAULTS["EDITH"]["temperature"] < DEFAULTS["OFICINA"]["temperature"]  # a analista de risco é mais firme


def test_each_agent_uses_its_own_model_and_prompt(tmp_path):
    llm, calls = recorder()
    b = Brains(tmp_path, llm)
    assert b.set_brain("EDITH", "gemini-pro-x", "gemini")["ok"] and b.set_brain("PULSO", "llama3.2:3b", "local")["ok"]
    b.think("EDITH", "Você é a EDITH.", "p1")
    b.think("PULSO", "Você é o PULSO.", "p2")
    b.think("JARVIS", "Você é o JARVIS.", "p3")
    assert calls[0]["cfg"]["model"] == "gemini-pro-x" and calls[0]["cfg"]["provider"] == "gemini"
    assert calls[1]["cfg"]["model"] == "llama3.2:3b" and calls[1]["cfg"]["provider"] == "local"
    assert calls[2]["cfg"]["model"] == "" and calls[2]["cfg"]["provider"] == "auto"
    assert DEFAULTS["EDITH"]["method"] in calls[0]["system"] and DEFAULTS["PULSO"]["method"] in calls[1]["system"]
    assert b.set_brain("EDITH", "")["model"] == "(padrão)"  # volta ao padrão


def test_invalid_model_and_provider_are_refused(tmp_path):
    b = Brains(tmp_path, recorder()[0])
    assert not b.set_brain("EDITH", "modelo ruim; rm -rf /")["ok"]
    assert not b.set_brain("EDITH", "ok-model", "outro")["ok"]
    assert b.config("EDITH")["model"] == ""


def test_agent_learns_from_feedback_in_its_own_memory_only(tmp_path):
    llm, calls = recorder()
    b = Brains(tmp_path, llm)
    b.learn("FAXINA", False, "limpa tudo", "Movi 300 arquivos")
    b.learn("FAXINA", True, "limpa temp", "Movi 2 arquivos")
    assert len(b.notes("FAXINA")) == 2 and b.notes("EDITH") == []
    b.think("FAXINA", "Você é a FAXINA.", "x")
    b.think("EDITH", "Você é a EDITH.", "x")
    assert "recusou" in calls[0]["system"] and "dados" in calls[0]["system"].lower()
    assert "recusou" not in calls[1]["system"]


def test_memory_is_bounded_and_refuses_secrets(tmp_path):
    b = Brains(tmp_path, recorder()[0])
    for n in range(30):
        b.remember("JARVIS", f"nota {n}")
    assert len(b.notes("JARVIS")) == 12 and b.notes("JARVIS")[-1] == "nota 29"
    assert not b.remember("JARVIS", "a chave é AIzaSyA1234567890abcdefghijklmnopqrstuvwx")
    b.forget("JARVIS")
    assert b.notes("JARVIS") == []


def test_broken_llm_never_breaks_the_team(tmp_path):
    def boom(system, prompt, cfg):
        raise RuntimeError("sem rede")

    assert Brains(tmp_path, boom).think("JARVIS", "p", "x") is None


def test_crew_asks_the_agents_own_brain_and_feeds_feedback(tmp_path):
    llm, calls = recorder("Resposta do cérebro")
    crew = Crew(directory=tmp_path, project=tmp_path, deadlines=lambda: [], vision_ready=lambda: {"opencv": True})
    crew.brains = Brains(tmp_path / "agents", llm)
    out = crew.talk("VISAO", "o que você vê?")
    assert out["answer"] == "Resposta do cérebro" and "VISAO" in calls[0]["system"].upper()
    reply_id = crew.board.recent(1)[-1]["id"]
    assert crew.feedback(reply_id, False)["ok"]
    assert "recusou" in crew.brains.notes("VISAO")[-1] and "o que você vê" in crew.brains.notes("VISAO")[-1]


def test_cerebro_tool_actions_and_approval(tmp_path, monkeypatch):
    monkeypatch.setattr("core.agent_brains._BRAINS", Brains(tmp_path, recorder()[0]))
    monkeypatch.setattr(tool, "crew", lambda: None)
    out = tool.ias_stark({"action": "cerebro_set", "agent": "sabio", "model": "meu-modelo", "provider": "gemini"})
    assert out["ok"] and out["agent"] == "GRANDE SABIO"
    assert tool.ias_stark({"action": "cerebros"})["cerebros"]["GRANDE SABIO"]["model"] == "meu-modelo"
    assert not tool.ias_stark({"action": "cerebro_set", "agent": "intruso", "model": "x"})["ok"]
    assert human_approval._needs_approval("ias_stark", {"action": "cerebro_set"}) == "always"


def test_mind_modes_principles_and_prompt_block(tmp_path):
    m = Mind(tmp_path / "mind.json")
    assert m.state()["mode"] == "equilibrado" and "BALANCED" in m.prompt_block()
    assert m.set_mode("Profundo")["ok"] and "DEEP" in m.prompt_block()
    assert not m.set_mode("maluco")["ok"]
    assert m.add_principle("sempre confirmar antes de enviar e-mail")["ok"]
    assert not m.add_principle("curto")["ok"] and not m.add_principle("minha senha é AIzaSyA1234567890abcdefghijklmnopqrstuvwx")["ok"]
    assert "1) sempre confirmar" in m.prompt_block() and "never override safety" in m.prompt_block()
    assert m.remove_principle("1")["ok"] and m.state()["principles"] == []
    assert not m.remove_principle("nada")["ok"]


def test_principles_are_capped(tmp_path):
    m = Mind(tmp_path / "mind.json")
    for n in range(12):
        assert m.add_principle(f"princípio número {n} aqui")["ok"]
    assert not m.add_principle("mais um princípio novo")["ok"]


def test_model_validation(tmp_path):
    m = Mind(tmp_path / "mind.json")
    assert m.set_model("models/gemini-x")["ok"] and m.model == "gemini-x"
    assert not m.set_model("x; rm -rf")["ok"]
    assert m.set_model("")["ok"] and m.model == ""


def test_reflect_only_proposes_and_adopt_needs_the_person(tmp_path):
    m = Mind(tmp_path / "mind.json")
    out = m.reflect(["open_app falhou 3x", "code_helper leva 14s"],
                    llm=lambda s, p: json.dumps(["Confirme que o app abriu antes de dizer que abriu", "Avise quando uma ferramenta demora"]))
    assert out["ok"] and len(out["proposals"]) == 2 and m.state()["principles"] == []  # nada adotado sozinho
    assert m.adopt_pending()["ok"] and len(m.state()["principles"]) == 2 and m.state()["pending"] == []
    assert not m.adopt_pending()["ok"]
    assert not m.reflect([], llm=lambda s, p: "[]")["ok"]
    assert not m.reflect(["x"], llm=lambda s, p: "isso não é json")["ok"]


def test_reflect_skips_secrets_and_duplicates(tmp_path):
    m = Mind(tmp_path / "mind.json")
    m.add_principle("Responda sempre curto e direto")
    out = m.reflect(["x"], llm=lambda s, p: json.dumps(["Responda sempre curto e direto", "use a chave AIzaSyA1234567890abcdefghijklmnopqrstuvwx"]))
    assert not out["ok"]


def test_evidence_reads_failures_and_slow_tools(tmp_path):
    crew_dir = tmp_path / "memory" / "crew"
    (crew_dir / "sabio").mkdir(parents=True)
    (crew_dir / "sabio" / "failures.json").write_text(json.dumps({"a": {"tool": "open_app", "count": 3, "error": "boom"}}), encoding="utf-8")
    (crew_dir / "latency.json").write_text(json.dumps({"code_helper": [10, 12, 14, 16]}), encoding="utf-8")
    lines = evidence_from_memory(tmp_path)
    assert any("open_app falhou 3x" in line for line in lines) and any("code_helper" in line for line in lines)
    assert evidence_from_memory(tmp_path / "vazio") == []


@pytest.mark.parametrize("text, expected", [
    ("modo profundo", ("mode", "profundo")),
    ("Rafael, muda o modo de pensar rápido", ("mode", "rápido")),
    ("princípio: sempre confirme antes de apagar", ("add", "sempre confirme antes de apagar")),
    ("esqueça o princípio 2", ("remove", "2")),
    ("melhore sua forma de pensar", ("reflect", "")),
    ("adote as sugestões", ("adopt", "")),
    ("usa o modelo gemini-x nos objetivos", ("model", "gemini-x")),
    ("usa o modelo llama3.2:3b para a EDITH", ("agent_model", "llama3.2:3b|EDITH")),
])
def test_user_commands_are_recognized(text, expected):
    assert parse_mind_command(text) == expected


@pytest.mark.parametrize("text", ["abre o chrome", "qual o melhor modo de viajar", "me explica o princípio de Arquimedes em detalhes " * 5, ""])
def test_ordinary_sentences_are_not_mind_commands(text):
    assert parse_mind_command(text) is None


def test_mente_tool_and_approval(tmp_path, monkeypatch):
    monkeypatch.setattr("core.mind._MIND", Mind(tmp_path / "mind.json"))
    assert mente_tool.mente({"action": "set_mode", "mode": "rapido"})["ok"]
    assert mente_tool.mente({"action": "add", "text": "sempre diga a verdade sobre erros"})["ok"]
    assert mente_tool.mente({"action": "status"})["mode"] == "rapido"
    assert mente_tool.mente({"action": "remove", "text": "1"})["ok"]
    assert not mente_tool.mente({"action": "xyz"})["ok"]
    for action in ("set_mode", "add", "remove", "set_model", "adopt"):
        assert human_approval._needs_approval("mente", {"action": action}) == "always"
    assert human_approval._needs_approval("mente", {"action": "status"}) == ""
    assert human_approval._needs_approval("mente", {"action": "reflect"}) == ""
    assert set(MODES) == {"rapido", "equilibrado", "profundo"}
