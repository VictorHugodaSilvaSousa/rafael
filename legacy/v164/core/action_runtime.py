"""Safe execution boundary for registered actions."""
from __future__ import annotations

import asyncio
import inspect
import time
from dataclasses import dataclass
from typing import Any

@dataclass(slots=True)
class ActionContext:
    request_id: str = ""
    source: str = "unknown"
    timeout: float | None = None
    metadata: dict[str, Any] | None = None

@dataclass(slots=True)
class ActionResult:
    ok: bool
    data: Any = None
    error: str | None = None
    elapsed_ms: float = 0.0
    request_id: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "data": self.data, "error": self.error,
                "elapsed_ms": round(self.elapsed_ms, 2), "request_id": self.request_id}

class BaseAction:
    """Base contract: action failures are isolated from main.py."""
    name = "base"
    timeout = 30.0

    async def execute(self, params: dict[str, Any], context: ActionContext) -> Any:
        raise NotImplementedError

    async def run(self, params: dict[str, Any] | None = None, context: ActionContext | None = None) -> ActionResult:
        params = params or {}
        context = context or ActionContext()
        started = time.perf_counter()
        try:
            result = self.execute(params, context)
            if inspect.isawaitable(result):
                if context.timeout or self.timeout:
                    result = await asyncio.wait_for(result, timeout=context.timeout or self.timeout)
                else:
                    result = await result
            return ActionResult(True, result, elapsed_ms=(time.perf_counter() - started) * 1000, request_id=context.request_id)
        except asyncio.TimeoutError:
            return ActionResult(False, error=f"A ação '{self.name}' excedeu o tempo limite.", elapsed_ms=(time.perf_counter() - started) * 1000, request_id=context.request_id)
        except Exception as exc:
            return ActionResult(False, error=f"A ação '{self.name}' falhou de forma isolada: {str(exc)[:500]}", elapsed_ms=(time.perf_counter() - started) * 1000, request_id=context.request_id)

async def run_registered_action(name: str, params: dict[str, Any] | None = None, context: ActionContext | None = None) -> ActionResult:
    from .action_registry import get_action
    fn = get_action(name)
    if fn is None:
        return ActionResult(False, error=f"Ação '{name}' não está registrada.", request_id=(context.request_id if context else ""))
    context = context or ActionContext()
    started = time.perf_counter()
    try:
        value = fn(params or {})
        if inspect.isawaitable(value):
            value = await asyncio.wait_for(value, timeout=context.timeout) if context.timeout else await value
        return ActionResult(True, value, elapsed_ms=(time.perf_counter()-started)*1000, request_id=context.request_id)
    except asyncio.TimeoutError:
        return ActionResult(False, error=f"Ação '{name}' excedeu o timeout.", elapsed_ms=(time.perf_counter()-started)*1000, request_id=context.request_id)
    except Exception as exc:
        return ActionResult(False, error=f"Ação '{name}' falhou isoladamente: {str(exc)[:500]}", elapsed_ms=(time.perf_counter()-started)*1000, request_id=context.request_id)
