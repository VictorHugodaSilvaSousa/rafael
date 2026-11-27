"""GRANDE SABIO: registra falhas, propõe remendos, aplica só com testes verdes e desfaz. Tudo em pasta temporária."""
import json

from actions import ias_stark as tool
from core import human_approval
from core.agent_voices import PROFILES, parse_call
from core.grande_sabio import Sabio, is_apply_request, signature
from core.stark_crew import AGENTS

BROKEN = "def soma(a, b):\n    return a + c\n"
FIXED = "def soma(a, b):\n    return a + b\n"


def project(tmp_path, text=BROKEN):
    (tmp_path / "actions").mkdir(parents=True)
    (tmp_path / "core").mkdir(parents=True)
    (tmp_path / "actions" / "calc.py").write_text(text, encoding="utf-8")
    return tmp_path


def trace_for(tmp_path):
    return f'Traceback (most recent call last):\n  File "{tmp_path / "actions" / "calc.py"}", line 2, in soma\nNameError: name \'c\' is not defined'


def llm_with(old, new, why="variável errada"):
    return lambda system, prompt: json.dumps({"old": old, "new": new, "why": why})


def make(tmp_path, llm, tests=lambda p: (True, "1 passed")):
    proj = project(tmp_path / "proj")
    return proj, Sabio(directory=tmp_path / "sabio", project=proj, llm=llm, test_runner=tests)


def test_team_has_the_sage_with_its_own_voice_and_name():
    assert "GRANDE SABIO" in AGENTS and "GRANDE SABIO" in PROFILES
    assert parse_call("grande sábio, conserta o erro") == ("GRANDE SABIO", "conserta o erro")
    others = [(p["pitch"], p["rate"], p["voice_hint"]) for a, p in PROFILES.items() if a != "GRANDE SABIO"]
    assert (PROFILES["GRANDE SABIO"]["pitch"], PROFILES["GRANDE SABIO"]["rate"], PROFILES["GRANDE SABIO"]["voice_hint"]) not in others


def test_failures_are_deduplicated_and_keep_only_argument_names(tmp_path):
    proj, wise = make(tmp_path, llm_with("", ""))
    a = wise.record("calc", {"senha": "123456", "x": 1}, "erro em 10 itens", "tb")
    b = wise.record("calc", {}, "erro em 99 itens", "tb")
    assert a == b == signature("calc", "erro em 5 itens")
    row = wise.failures()[0]
    assert row["count"] == 2 and "123456" not in json.dumps(row)


def test_propose_apply_and_rollback_cycle(tmp_path):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    return a + b\n"))
    wise.record("calc", {}, "NameError", trace_for(proj))
    out = wise.propose()
    assert out["ok"] and out["file"] == "actions/calc.py" and (proj / "actions" / "calc.py").read_text() == BROKEN  # só propôs
    assert len(wise.pending()) == 1
    done = wise.apply()
    assert done["ok"] and (proj / "actions" / "calc.py").read_text() == FIXED
    assert wise.failures() == [] and list((tmp_path / "sabio" / "backups").glob("*calc.py"))
    assert wise.rollback()["ok"] and (proj / "actions" / "calc.py").read_text() == BROKEN


def test_failing_tests_undo_the_patch(tmp_path):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    return a + b\n"), tests=lambda p: (False, "1 failed"))
    wise.record("calc", {}, "NameError", trace_for(proj))
    wise.propose()
    out = wise.apply()
    assert not out["ok"] and "desfiz" in out["message"] and (proj / "actions" / "calc.py").read_text() == BROKEN


def test_rollback_refuses_if_file_changed_afterwards(tmp_path):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    return a + b\n"))
    wise.record("calc", {}, "NameError", trace_for(proj))
    wise.propose()
    wise.apply()
    (proj / "actions" / "calc.py").write_text(FIXED + "# meu trabalho\n", encoding="utf-8")
    assert not wise.rollback()["ok"] and "# meu trabalho" in (proj / "actions" / "calc.py").read_text()


def test_validate_blocks_protected_dangerous_and_bad_patches(tmp_path):
    proj, wise = make(tmp_path, llm_with("", ""))
    for name in ("human_approval", "secret_store", "tool_router"):
        (proj / "core" / f"{name}.py").write_text("x = 1\n", encoding="utf-8")
        assert "protegido" in wise.validate(f"core/{name}.py", "x = 1", "x = 2")
    assert "fora de core/" in wise.validate("main.py", "a", "b")
    assert "fora de core/" in wise.validate("../etc/x.py", "a", "b")
    assert "perigoso" in wise.validate("actions/calc.py", "    return a + c", "    import os; os.system('calc')")
    assert "perigoso" in wise.validate("actions/calc.py", "    return a + c", "    return open(secret_path)")
    assert "compila" in wise.validate("actions/calc.py", "    return a + c", "    return (")
    assert "0 vez" in wise.validate("actions/calc.py", "nao existe", "x")
    assert wise.validate("actions/calc.py", "    return a + c", "    return a + b") == ""


def test_model_giving_dangerous_patch_never_becomes_a_proposal(tmp_path):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    import os\n    os.system('x')\n"))
    wise.record("calc", {}, "NameError", trace_for(proj))
    assert not wise.propose()["ok"] and wise.pending() == []


def test_code_with_a_secret_is_not_sent_to_any_model(tmp_path):
    sent = []
    proj, wise = make(tmp_path, lambda s, p: sent.append(p) or "{}")
    (proj / "actions" / "calc.py").write_text("KEY = 'AIzaSyA1234567890abcdefghijklmnopqrstuvwx'\nx = c\n", encoding="utf-8")
    wise.record("calc", {}, "NameError", trace_for(proj))
    assert not wise.propose()["ok"] and sent == []


def test_stale_proposal_is_refused_if_file_changed(tmp_path):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    return a + b\n"))
    wise.record("calc", {}, "NameError", trace_for(proj))
    wise.propose()
    (proj / "actions" / "calc.py").write_text("def soma(a, b):\n    return 0\n", encoding="utf-8")
    assert not wise.apply()["ok"] and (proj / "actions" / "calc.py").read_text().endswith("return 0\n")


def test_applying_always_needs_human_approval():
    assert is_apply_request({"agent": "Grande Sábio", "text": "pode aplicar a correção"})
    assert is_apply_request({"action": "sabio_apply"})
    assert not is_apply_request({"agent": "EDITH", "text": "aplica isso"})
    assert not is_apply_request({"agent": "grande sabio", "text": "o que você acha do erro?"})
    assert human_approval._needs_approval("chamar_agente", {"agent": "GRANDE SABIO", "text": "aplica"}) == "always"
    assert human_approval._needs_approval("ias_stark", {"action": "sabio_apply"}) == "always"
    assert human_approval._needs_approval("ias_stark", {"action": "sabio_fix"}) == ""


def test_tool_routes_fix_and_apply_words(tmp_path, monkeypatch):
    proj, wise = make(tmp_path, llm_with("    return a + c\n", "    return a + b\n"))
    monkeypatch.setattr("core.grande_sabio._SABIO", wise)
    wise.record("calc", {}, "NameError", trace_for(proj))
    monkeypatch.setattr(tool, "crew", lambda: type("C", (), {"board": type("B", (), {"post": lambda *a, **k: None})()})())
    fixed = tool.chamar_agente({"agent": "sabio", "text": "conserta o erro do calc"})
    assert fixed["ok"] and "Grande Sábio" in fixed["message"]
    assert (proj / "actions" / "calc.py").read_text() == BROKEN
    applied = tool.chamar_agente({"agent": "Grande Sábio", "text": "pode aplicar"})
    assert applied["ok"] and (proj / "actions" / "calc.py").read_text() == FIXED


def test_failures_of_agent_tools_are_ignored(tmp_path, monkeypatch):
    from core import grande_sabio

    proj, wise = make(tmp_path, llm_with("", ""))
    monkeypatch.setattr(grande_sabio, "_SABIO", wise)
    assert grande_sabio.note_failure("chamar_agente", {}, "boom", "tb") == ""
    assert wise.failures() == []
