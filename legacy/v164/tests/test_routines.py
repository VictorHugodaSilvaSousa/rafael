"""Rotinas (automação) e vozes OneCore. Nada roda ferramenta real nem fala de verdade."""
import asyncio
from datetime import datetime

from actions import rotinas as tool
from core import human_approval
from core.agent_voices import PROFILES
from core.local_voice import build_onecore_script
from core.routines import Routines

TOOLS = {"open_app", "web_search", "computer_control", "weather_report"}


def book(tmp_path):
    return Routines(path=tmp_path / "r.json", tool_names=lambda: TOOLS)


STEPS = [{"tool": "open_app", "args": {"app": "notepad"}}, {"tool": "web_search", "args": {"query": "x"}}]


def test_add_validates_everything(tmp_path):
    rt = book(tmp_path)
    assert rt.add("Modo Estudo", STEPS, ["modo estudo", "hora de estudar"], "08:30", [0, 1, 9])["ok"]
    assert rt.list()[0]["days"] == [0, 1] and rt.list()[0]["steps"] == ["open_app", "web_search"]
    assert not rt.add("", STEPS)["ok"]
    assert not rt.add("x1", [])["ok"] and not rt.add("x2", STEPS * 6)["ok"]
    assert not rt.add("x3", [{"tool": "inexistente", "args": {}}])["ok"]
    assert not rt.add("x4", [{"tool": "rotinas", "args": {}}])["ok"]          # sem recursão
    assert not rt.add("x5", [{"tool": "scheduled_task", "args": {}}])["ok"]   # sem agendar por dentro
    assert not rt.add("x6", [{"tool": "open_app", "args": {"a": "z" * 2000}}])["ok"]
    assert not rt.add("x7", STEPS, at="25:99")["ok"]
    assert not rt.add("x8", "isto nao e json")["ok"]
    assert rt.add("x9", '[{"tool": "open_app", "args": {}}]')["ok"]            # JSON em texto (vem do modelo)


def test_limit_of_routines(tmp_path):
    rt = book(tmp_path)
    for i in range(20):
        assert rt.add(f"r{i}", STEPS)["ok"]
    assert not rt.add("r20", STEPS)["ok"] and rt.add("r3", STEPS)["ok"]  # substituir uma existente pode


def test_phrase_matching_is_specific(tmp_path):
    rt = book(tmp_path)
    rt.add("modo estudo", STEPS, ["modo estudo"])
    rt.add("modo", STEPS, ["modo"])
    assert rt.match_phrase("liga o modo estudo") == "modo estudo"   # frase mais longa vence
    assert rt.match_phrase("Modo Estudo!") == "modo estudo"
    assert rt.match_phrase("eu estudo muito no modo noturno do celular de manha cedo") == ""  # texto longo = conversa
    assert rt.match_phrase("bom dia") == ""


def test_due_once_per_day_on_right_weekday(tmp_path):
    rt = book(tmp_path)
    rt.add("manha", STEPS, at="08:00", days=[0])          # segunda
    monday = datetime(2026, 11, 23, 8, 5)                 # 2026-11-23 é segunda
    assert rt.due(monday.replace(hour=7, minute=59)) == []
    assert rt.due(monday) == ["manha"]
    rt.mark_run("manha", monday)
    assert rt.due(monday.replace(hour=9)) == []
    assert rt.due(datetime(2026, 11, 24, 9, 0)) == []     # terça: fora dos dias


def test_run_stops_at_first_failure_and_reports(tmp_path):
    rt = book(tmp_path)
    rt.add("a", STEPS + [{"tool": "weather_report", "args": {}}])
    calls = []

    async def ok(tool_name, args):
        calls.append(tool_name)
        return {"ok": True, "message": "feito"}

    out = asyncio.run(rt.run("a", ok))
    assert out["ok"] and calls == ["open_app", "web_search", "weather_report"] and len(out["report"]) == 3

    async def denied(tool_name, args):
        return {"ok": False, "message": "aprovação negada"} if tool_name == "web_search" else {"ok": True}

    out = asyncio.run(rt.run("a", denied))
    assert not out["ok"] and "passo 2" in out["message"] and len(out["report"]) == 2

    async def boom(tool_name, args):
        raise RuntimeError("falhou")

    assert not asyncio.run(rt.run("a", boom))["ok"]
    assert not asyncio.run(rt.run("nao existe", ok))["ok"]


def test_tool_actions_and_launcher(tmp_path, monkeypatch):
    rt = book(tmp_path)
    monkeypatch.setattr(tool, "routines", lambda: rt)
    monkeypatch.setattr(tool, "_LAUNCHER", None)  # outro teste pode ter registrado um Rafael de mentira
    assert tool.rotinas({"action": "list"})["routines"] == []
    assert tool.rotinas({"action": "add", "name": "oi", "steps": STEPS})["ok"]
    assert tool.rotinas({"action": "run", "name": "oi"})["ok"] is False  # sem launcher: Rafael fechado
    started = []
    tool.set_launcher(lambda name: started.append(name) or True)
    try:
        assert tool.rotinas({"action": "run", "name": "oi"})["ok"] and started == ["oi"]
        assert tool.rotinas({"action": "run", "name": "nada"})["ok"] is False
    finally:
        tool.set_launcher(None)
    assert tool.rotinas({"action": "remove", "name": "oi"})["ok"] and tool.rotinas({"action": "xyz"})["ok"] is False


def test_creating_and_removing_need_approval():
    assert human_approval.ALWAYS_ASK["rotinas"] == frozenset({"add", "remove"})


def test_corrupt_state_file_is_harmless(tmp_path):
    rt = book(tmp_path)
    (tmp_path / "r.json").write_text("{quebrado")
    assert rt.list() == [] and rt.add("a", STEPS)["ok"]


def test_onecore_script_is_sanitized_and_profiles_cover_both_genders():
    script = build_onecore_script("pt-BR", pitch=4, volume=85, rate=3, voice_hint="Maria'; Remove-Item *")
    assert "Remove-Item *" not in script and "AudioPitch = 1.260" in script and "SpeakingRate = 1.240" in script
    assert "AudioVolume = 0.85" in script and "-like '*MariaRemoveItem*'" in script
    low = build_onecore_script(pitch=-99, rate=-99, volume=1)
    assert "AudioPitch = 0.561" in low and "SpeakingRate = 0.600" in low and "AudioVolume = 0.20" in low
    assert {p["voice_hint"] for p in PROFILES.values()} == {"Daniel", "Maria"}
