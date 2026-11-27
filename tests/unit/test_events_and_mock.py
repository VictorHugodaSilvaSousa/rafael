from __future__ import annotations

from datetime import timedelta

from rafael.core.clock import FrozenClock
from rafael.core.events import EventBus
from rafael.core.metrics import Metrics
from rafael.llm.base import ChatMessage
from rafael.llm.mock_provider import HELP, MockProvider
from rafael.tools.catalog import build_default_registry


async def test_events_are_delivered_per_user() -> None:
    bus = EventBus(FrozenClock())
    mine, other = bus.subscribe("u1"), bus.subscribe("u2")
    bus.publish("x", "u1", {"n": 1})
    assert (await mine.get()).data == {"n": 1}
    assert other.queue.empty()


async def test_slow_subscriber_is_dropped_not_blocking() -> None:
    bus = EventBus(FrozenClock(), queue_size=3)
    slow = bus.subscribe("u1")
    fast = bus.subscribe("u1")
    for i in range(5):
        bus.publish("x", "u1", {"n": i})
        while not fast.queue.empty():
            fast.queue.get_nowait()
    assert slow.overflowed and slow.closed
    assert not fast.closed
    assert bus.subscriber_count("u1") == 1


def test_unsubscribe_on_close() -> None:
    bus = EventBus(FrozenClock())
    sub = bus.subscribe("u1")
    sub.close()
    sub.close()
    assert bus.subscriber_count() == 0


def test_metrics_snapshot() -> None:
    m = Metrics()
    m.observe("a", 10)
    m.observe("a", 30)
    assert m.snapshot() == {"a": {"count": 2, "avg_ms": 20.0, "max_ms": 30.0}}


SPECS = build_default_registry().specs()


async def mock_call(text: str) -> tuple[str, dict[str, object]] | str:
    clock = FrozenClock()
    response = await MockProvider(clock).complete([ChatMessage(role="user", content=text)],
                                                  SPECS)
    if response.tool_calls:
        call = response.tool_calls[0]
        return call.name, call.arguments
    return response.text


async def test_mock_commands() -> None:
    assert await mock_call("Status") == ("get_system_status", {})
    assert await mock_call("minhas notas") == ("list_notes", {})
    assert await mock_call("Nota: Mercado | pão") == ("create_note",
                                                      {"title": "Mercado", "body": "pão"})
    assert await mock_call("arquivos docs/sub") == ("list_files", {"root": "docs",
                                                                   "path": "sub"})
    name, args = await mock_call("lembrete em 2 horas: Ligar")  # type: ignore[misc]
    assert name == "create_reminder" and args["text"] == "Ligar"
    assert args["due_at"] == (FrozenClock().now() + timedelta(hours=2)).isoformat()
    assert await mock_call("faça qualquer coisa") == HELP


async def test_mock_summary_reflects_executor_status_only() -> None:
    provider = MockProvider(FrozenClock())
    messages = [
        ChatMessage(role="user", content="nota: x"),
        ChatMessage(role="tool", name="create_note", tool_call_id="1",
                    content='{"status": "pending_approval", "summary": "Aguardando"}'),
    ]
    response = await provider.complete(messages, SPECS)
    assert response.text.startswith("Aguardando sua aprovação")
    assert "Feito" not in response.text


async def test_mock_ignores_tools_not_offered() -> None:
    response = await MockProvider(FrozenClock()).complete(
        [ChatMessage(role="user", content="status")], [])
    assert response.text == HELP
