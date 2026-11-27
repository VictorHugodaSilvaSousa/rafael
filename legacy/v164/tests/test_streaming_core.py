from core.action_runtime import ActionContext, BaseAction


def test_base_action_isolates_exception():
    import asyncio

    class Broken(BaseAction):
        name = "broken"
        async def execute(self, params, context):
            raise RuntimeError("boom")

    result = asyncio.run(Broken().run({}, ActionContext(request_id="r1")))
    assert result.ok is False
    assert "isolada" in result.error
    assert result.request_id == "r1"


def test_dynamic_registry_registers_without_main_dispatch():
    from core.action_registry import get_action, register_action

    @register_action("unit_test_action")
    def demo(params):
        return {"ok": True, "value": params.get("x")}

    assert get_action("unit_test_action")({"x": 7})["value"] == 7


def test_vosk_stream_is_available():
    from core.stt import VoskSTT
    assert hasattr(VoskSTT, "transcribe_stream")


def test_tts_stream_api_exists():
    from core.tts import stream_text_to_tts
    assert callable(stream_text_to_tts)
