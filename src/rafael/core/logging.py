"""Logging estruturado (JSON) com contexto por requisição e redação obrigatória.

Logs da aplicação (structlog) e de bibliotecas (stdlib ``logging``, ex.: httpx/uvicorn)
passam pelo mesmo pipeline. O redator é a última etapa antes da renderização, depois que
a exceção já foi convertida em texto, e por isso também alcança mensagens de exceção.
Variáveis locais dos tracebacks nunca são incluídas.

Logs de diagnóstico são separados da auditoria (tabela ``audit_log``).
"""

from __future__ import annotations

import logging
import sys
import uuid
from collections.abc import Iterator, MutableMapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TextIO

import structlog
from structlog.tracebacks import ExceptionDictTransformer
from structlog.types import EventDict, Processor, WrappedLogger

from rafael.security.redaction import Redactor

correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)
session_id_var: ContextVar[str | None] = ContextVar("session_id", default=None)
tool_call_id_var: ContextVar[str | None] = ContextVar("tool_call_id", default=None)

_CONTEXT_VARS = (
    ("correlation_id", correlation_id_var),
    ("session_id", session_id_var),
    ("tool_call_id", tool_call_id_var),
)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


@contextmanager
def bind_context(
    *,
    correlation_id: str | None = None,
    session_id: str | None = None,
    tool_call_id: str | None = None,
) -> Iterator[None]:
    """Vincula IDs ao contexto atual (seguro entre tasks asyncio concorrentes)."""
    values = {
        "correlation_id": correlation_id,
        "session_id": session_id,
        "tool_call_id": tool_call_id,
    }
    tokens = [
        (var, var.set(values[name])) for name, var in _CONTEXT_VARS if values[name] is not None
    ]
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


def _add_context(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    for name, var in _CONTEXT_VARS:
        value = var.get()
        if value is not None:
            event_dict.setdefault(name, value)
    return event_dict


def _make_redaction_processor(redactor: Redactor) -> Processor:
    def redact(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
        cleaned = redactor.redact(dict(event_dict))
        if isinstance(cleaned, MutableMapping):
            return dict(cleaned)
        return {"event": "[unloggable event]"}

    return redact


def configure_logging(
    *,
    level: str = "INFO",
    redactor: Redactor | None = None,
    stream: TextIO | None = None,
) -> Redactor:
    """Configura structlog + stdlib. Idempotente: substitui handlers anteriores."""
    redactor = redactor or Redactor()
    shared: list[Processor] = [
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        _add_context,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
    ]
    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            structlog.processors.ExceptionRenderer(
                ExceptionDictTransformer(show_locals=False, max_frames=20)
            ),
            _make_redaction_processor(redactor),
            structlog.processors.JSONRenderer(),
        ],
    )
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(formatter)

    root = logging.getLogger()
    for existing in list(root.handlers):
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)
    # httpx registra URLs completas em INFO; mantemos em WARNING por padrão.
    logging.getLogger("httpx").setLevel(max(logging.WARNING, root.level))

    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *shared,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=False,
    )
    return redactor


def get_logger(name: str) -> Any:
    return structlog.stdlib.get_logger(name)
