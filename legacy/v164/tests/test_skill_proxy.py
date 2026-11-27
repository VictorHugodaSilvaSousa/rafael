"""use_skill: voz rápida alcança todas as skills sem mandar os 111 schemas ao Live."""
import asyncio
import json
from types import SimpleNamespace

from core import human_approval
from core import skill_proxy


def test_fast_catalog_stays_small_but_reaches_everything():
    import main
    from core.tool_catalog import TOOL_DECLARATIONS as full

    fast = main._fast_voice_tool_declarations()
    size = len(json.dumps(fast, ensure_ascii=False))
    assert size < 32_000 < len(json.dumps(full, ensure_ascii=False))
    assert "use_skill" in {tool["name"] for tool in fast}
    listed = set(skill_proxy.describe_skills("")["skills"])
    assert {tool["name"] for tool in full} == listed


def test_list_by_topic_finds_minecraft_with_parameters():
    result = skill_proxy.describe_skills("mod de minecraft")
    first = result["skills"][0]
    assert first["skill"] == "minecraft_studio"
    assert "action" in first["parameters"] and first["required"] == ["action"]
    assert len(result["skills"]) <= skill_proxy.MAX_RESULTS


def test_prepare_call_validates_skill_and_json():
    assert "desconhecida" in skill_proxy.prepare_call({"skill": "rm_rf"})["error"]
    assert "desconhecida" in skill_proxy.prepare_call({"skill": "use_skill"})["error"]  # sem recursão
    assert "JSON" in skill_proxy.prepare_call({"skill": "weather_report", "arguments_json": "{x"})["error"]
    assert "objeto" in skill_proxy.prepare_call({"skill": "weather_report", "arguments_json": "[1]"})["error"]
    assert "grande" in skill_proxy.prepare_call({"skill": "weather_report", "arguments_json": "x" * 9000})["error"]
    ok = skill_proxy.prepare_call({"skill": "minecraft_studio", "arguments_json": '{"action": "status"}'})
    assert ok == {"skill": "minecraft_studio", "arguments": {"action": "status"}}


class _UI:
    muted = False

    def __init__(self, answer=False):
        self.answer, self.asked, self.logs = answer, [], []

    def ask_approval(self, text, timeout):
        self.asked.append(text)
        return self.answer

    def write_log(self, message):
        self.logs.append(message)

    def set_state(self, state):
        pass


def _call(monkeypatch, args, ui):
    import main
    from core import tool_router

    calls = []
    monkeypatch.setattr(tool_router, "minecraft_studio",
                        lambda parameters, player=None: calls.append(parameters) or {"ok": True}, raising=False)
    core = object.__new__(main.JarvisLive)
    core.ui = ui
    core.speak_error = lambda *a, **k: None
    response = asyncio.run(core._execute_tool_impl(SimpleNamespace(id="7", name="use_skill", args=args)))
    return response, calls


def test_run_dispatches_through_the_router(monkeypatch):
    response, calls = _call(monkeypatch, {"action": "run", "skill": "minecraft_studio",
                                          "arguments_json": '{"action": "status"}'}, _UI())
    assert calls == [{"action": "status"}]
    assert response.name == "use_skill" and response.response["result"] == {"ok": True}


def test_inner_confirmation_still_needs_the_human(monkeypatch):
    human_approval.revoke_grants()
    ui = _UI(answer=False)
    args = {"action": "run", "skill": "minecraft_studio",
            "arguments_json": '{"action": "build", "confirmed": true}'}
    response, calls = _call(monkeypatch, args, ui)
    assert calls == [] and len(ui.asked) == 1 and "minecraft_studio" in ui.asked[0]
    assert response.response["result"]["approved"] is False


def test_list_through_router(monkeypatch):
    response, _ = _call(monkeypatch, {"action": "list", "topic": "clima tempo"}, _UI())
    names = [s["skill"] for s in response.response["result"]["skills"]]
    assert "weather_report" in names


def test_portuguese_topics_find_english_described_skills():
    for topic, skill in (("previsão do clima", "weather_report"), ("passagem de avião", "flight_finder"),
                         ("cotação da bolsa", "finance_info"), ("luzes da casa", "home_assistant")):
        names = [s["skill"] for s in skill_proxy.describe_skills(topic)["skills"]]
        assert skill in names, (topic, names)
