"""Apoio aos testes de API: servidor de teste com dados isolados em ``tmp_path``."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from rafael.api.app import create_app
from rafael.bootstrap import AppContext, build_context
from rafael.config.settings import load_settings
from rafael.core.clock import FrozenClock

BASE_URL = "http://127.0.0.1:8765"
ORIGIN = BASE_URL
# O TestClient ignora base_url em WebSocket (usaria Host: testserver); URL absoluta.
WS_URL = "ws://127.0.0.1:8765/ws"


@dataclass
class ApiEnv:
    ctx: AppContext
    client: TestClient
    clock: FrozenClock
    files_root: Path

    def call(self, fn: Callable[..., Any], *args: Any) -> Any:
        """Executa uma corrotina no event loop do servidor de teste."""
        portal = self.client.portal
        assert portal is not None
        return portal.call(fn, *args)

    def login(self) -> str:
        secret: str = self.call(self.ctx.sessions.rotate_login_secret)
        response = self.client.post("/api/auth/login", json={"secret": secret},
                                    headers={"origin": ORIGIN})
        assert response.status_code == 200, response.text
        return secret

    def csrf(self) -> dict[str, str]:
        return {"x-csrf-token": self.client.cookies.get("rafael_csrf") or "", "origin": ORIGIN}

    def post(self, path: str, body: Any = None) -> Any:
        return self.client.post(path, json=body, headers=self.csrf())

    def ws(self, origin: str = ORIGIN) -> Any:
        """Abre o WebSocket enviando os cookies atuais (o TestClient não os envia sozinho)."""
        cookie = "; ".join(f"{k}={v}" for k, v in self.client.cookies.items())
        return self.client.websocket_connect(WS_URL, headers={"origin": origin, "cookie": cookie})

    def chat(self, message: str, session_id: str | None = None) -> dict[str, Any]:
        response = self.post("/api/chat", {"message": message, "session_id": session_id})
        assert response.status_code == 200, response.text
        data: dict[str, Any] = response.json()
        return data


class FakeSystemBackend:
    """Backend de sistema falso: registra chamadas, nunca toca o Windows de verdade."""

    supported = True

    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.apps = [{"name": "Bloco de Notas", "app_id": "notepad"},
                     {"name": "Spotify", "app_id": "SpotifyAB.Spotify!Spotify"},
                     {"name": "Google Chrome", "app_id": "Chrome"}]
        self.recyclable = True

    def discover_apps(self) -> list[dict[str, str]]:
        self.calls.append(("discover", None))
        return list(self.apps)

    def launch_app(self, app_id: str) -> None:
        self.calls.append(("launch", app_id))

    def recycle_bin_available(self, path: Path) -> bool:
        return self.recyclable

    def move_to_recycle_bin(self, path: Path) -> None:
        self.calls.append(("recycle", path))
        if path.is_file():
            path.unlink()

    def schedule_shutdown(self, *, restart: bool, delay_seconds: int, message: str) -> None:
        self.calls.append(("shutdown", (restart, delay_seconds)))

    def abort_shutdown(self) -> bool:
        self.calls.append(("abort", None))
        return True


class FakeSTT:
    """Reconhecimento de fala simulado: devolve um texto fixo (ou o próximo da fila)."""

    name = "fake-stt"

    def __init__(self, *texts: str, delay: float = 0.0) -> None:
        self.texts = list(texts) or ["status"]
        self.delay = delay
        self.calls: list[int] = []

    async def transcribe(self, audio: bytes, sample_rate: int) -> str:
        import asyncio

        from rafael.voice.base import validate_pcm16

        validate_pcm16(audio, sample_rate)
        self.calls.append(len(audio))
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.texts.pop(0) if len(self.texts) > 1 else self.texts[0]


def pcm_silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(16_000 * seconds)


def make_api_env(tmp_path: Path, backend: FakeSystemBackend | None = None,
                 stt: Any = None, **overrides: Any) -> Iterator[ApiEnv]:
    files_root = tmp_path / "docs"
    files_root.mkdir(exist_ok=True)
    (files_root / "a.txt").write_text("a")
    settings = load_settings(_env_file=None, data_dir=tmp_path / "data", env="test",
                             file_roots={"docs": files_root}, **overrides)
    clock = FrozenClock(datetime.now(UTC))
    ctx = build_context(settings, clock=clock, configure_logs=False,
                        system_backend=backend or FakeSystemBackend(),
                        stt=stt or FakeSTT())
    app = create_app(ctx, ws_heartbeat_seconds=0.2)
    with TestClient(app, base_url=BASE_URL) as client:
        yield ApiEnv(ctx, client, clock, files_root)
