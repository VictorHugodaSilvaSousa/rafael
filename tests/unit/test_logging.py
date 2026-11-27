from __future__ import annotations

import asyncio
import io
import json
import logging
from collections.abc import Iterator

import pytest

from rafael.core.logging import bind_context, configure_logging, get_logger
from rafael.security.redaction import Redactor

SECRET = "sk-" + "Lg7" * 8


@pytest.fixture
def stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    redactor = Redactor()
    redactor.register_secret("valor-secreto-registrado")
    configure_logging(level="DEBUG", redactor=redactor, stream=buffer)
    yield buffer
    configure_logging(level="WARNING")


def _lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def test_output_is_json_with_context_ids(stream: io.StringIO) -> None:
    with bind_context(correlation_id="cor_1", session_id="sess_1"):
        get_logger("t").info("hello", tool="x")
    get_logger("t").info("outside")
    first, second = _lines(stream)
    assert first["event"] == "hello"
    assert first["correlation_id"] == "cor_1"
    assert first["session_id"] == "sess_1"
    assert first["level"] == "info"
    assert "timestamp" in first
    assert "correlation_id" not in second


async def test_context_is_isolated_between_concurrent_tasks(stream: io.StringIO) -> None:
    async def work(session: str) -> None:
        with bind_context(session_id=session):
            await asyncio.sleep(0)
            get_logger("t").info("work", expected=session)

    await asyncio.gather(*(work(f"sess_{i}") for i in range(10)))
    lines = [line for line in _lines(stream) if line["event"] == "work"]
    assert len(lines) == 10
    for line in lines:
        assert line["session_id"] == line["expected"]


def test_secrets_in_fields_messages_and_exceptions_are_redacted(stream: io.StringIO) -> None:
    log = get_logger("t")
    log.info("chamando provider", api_key=SECRET, headers={"Authorization": f"Bearer {SECRET}"})
    log.info(f"url=https://api.test/v1?key={SECRET}")
    try:
        secret_local = SECRET  # noqa: F841 - variável local não pode aparecer no traceback
        raise RuntimeError(f"falhou com {SECRET} e valor-secreto-registrado")
    except RuntimeError:
        log.exception("provider_failed")
    output = stream.getvalue()
    assert SECRET not in output
    assert "valor-secreto-registrado" not in output
    assert "secret_local" not in output
    assert "provider_failed" in output


def test_stdlib_loggers_from_libraries_are_redacted(stream: io.StringIO) -> None:
    logging.getLogger("thirdparty").warning("token=%s enviado", SECRET)
    output = stream.getvalue()
    assert SECRET not in output
    assert "thirdparty" in output
