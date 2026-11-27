from config_helpers import runtime_source
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_long_answers_are_not_capped_or_blocked():
    source = runtime_source(ROOT)
    assert 'config_kwargs["max_output_tokens"] = 256' not in source
    assert "PLAYBACK_BUFFER_BYTES // 2" not in source
    assert "fr = await self._execute_tool(fc)" not in source


def test_tool_calls_answer_current_session_only():
    import main

    sent = []

    class Session:
        async def send_tool_response(self, function_responses):
            sent.append(function_responses)

    async def fake_execute(fc):
        return f"ok:{fc.name}"

    live, stale = Session(), Session()
    fake = SimpleNamespace(session=live, _execute_tool=fake_execute)
    calls = [SimpleNamespace(name="a"), SimpleNamespace(name="b")]

    asyncio.run(main.JarvisLive._answer_tool_calls(fake, live, calls))
    asyncio.run(main.JarvisLive._answer_tool_calls(fake, stale, calls))
    assert sent == [["ok:a", "ok:b"]]
