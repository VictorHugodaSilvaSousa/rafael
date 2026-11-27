"""Voz: sessão (limites, ocupado, cancelamento, timeout), síntese e WebSocket /ws/voice."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from api_support import ORIGIN, ApiEnv, FakeSTT, make_api_env, pcm_silence
from rafael.core.clock import FrozenClock
from rafael.core.errors import InputValidationError, NotFoundError
from rafael.core.events import EventBus
from rafael.core.metrics import Metrics
from rafael.llm.mock_provider import MockProvider
from rafael.services.chat import ChatService
from rafael.storage.database import Database
from rafael.tools.catalog import build_default_registry
from rafael.tools.executor import ToolExecutor
from rafael.voice import service as voice_service
from rafael.voice.base import MAX_UTTERANCE_BYTES, validate_pcm16
from rafael.voice.profiles import VoiceProfileRepository, VoiceSettings
from rafael.voice.service import VoiceService, VoiceSession, speakable

ExecutorFactory = Callable[..., ToolExecutor]
VOICE_URL = "ws://127.0.0.1:8765/ws/voice"


class FakeTTS:
    name = "fake-tts"

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        for part in (b"RIFF", b"chunk1", b"chunk2"):
            yield part


class Recorder:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any] | bytes] = []

    async def __call__(self, message: dict[str, Any] | bytes) -> None:
        self.sent.append(message)

    def types(self) -> list[str]:
        return [m["type"] if isinstance(m, dict) else "<bytes>" for m in self.sent]


@pytest.fixture
def profiles(db: Database, clock: FrozenClock) -> VoiceProfileRepository:
    return VoiceProfileRepository(db, clock)


def voice(make_executor: ExecutorFactory, clock: FrozenClock,
          profiles: VoiceProfileRepository, stt: Any) -> VoiceService:
    registry = build_default_registry()
    chat = ChatService(provider=MockProvider(clock), executor=make_executor(registry),
                       registry=registry, events=EventBus(clock), clock=clock, max_steps=3,
                       llm_timeout_seconds=5)
    return VoiceService(stt=stt, chat=chat, profiles=profiles, voicestudio=None,
                        metrics=Metrics())


async def run_turn(session: VoiceSession, audio: bytes) -> None:
    await session.start()
    session.feed(audio)
    await session.stop("chat_voz")
    await session.wait()


# ---------------------------------------------------------------- unidades
def test_validate_pcm16() -> None:
    assert validate_pcm16(pcm_silence(1), 16_000) == 1.0
    for audio, rate in ((pcm_silence(1), 44_100), (b"\x00" * 9_999, 16_000),
                        (pcm_silence(0.1), 16_000), (b"\x00" * (MAX_UTTERANCE_BYTES + 2), 16_000)):
        with pytest.raises(InputValidationError):
            validate_pcm16(audio, rate)


def test_speakable() -> None:
    assert speakable("**Feito**: `nota` criada  \n\n ok") == "Feito: nota criada ok"
    long = speakable("palavra " * 300)
    assert len(long) < 900 and long.endswith("(resposta completa na tela)")


# ---------------------------------------------------------------- sessão
async def test_full_turn_with_browser_voice(make_executor: ExecutorFactory, clock: FrozenClock,
                                            profiles: VoiceProfileRepository) -> None:
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, FakeSTT("status")),
                           user_id="local", send=send)
    await run_turn(session, pcm_silence(1))
    assert send.types() == ["listening", "transcript", "reply", "speak", "done"]
    reply = send.sent[2]
    assert isinstance(reply, dict)
    assert reply["tool_calls"][0]["tool"] == "get_system_status"
    assert reply["session_id"] == "chat_voz"


async def test_turn_with_synthesized_audio(make_executor: ExecutorFactory, clock: FrozenClock,
                                           profiles: VoiceProfileRepository,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    service = voice(make_executor, clock, profiles, FakeSTT("status"))

    async def fake_tts(user_id: str) -> FakeTTS:
        return FakeTTS()

    monkeypatch.setattr(service, "tts_for", fake_tts)
    send = Recorder()
    await run_turn(VoiceSession(service, user_id="local", send=send), pcm_silence(1))
    assert send.types() == ["listening", "transcript", "reply", "audio_start", "<bytes>",
                            "<bytes>", "<bytes>", "audio_end", "done"]


async def test_voice_actions_still_need_approval(make_executor: ExecutorFactory,
                                                 clock: FrozenClock,
                                                 profiles: VoiceProfileRepository) -> None:
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, FakeSTT("nota: pela voz")),
                           user_id="local", send=send)
    await run_turn(session, pcm_silence(1))
    reply = send.sent[2]
    assert isinstance(reply, dict)
    assert reply["status"] == "pending_approval"
    assert reply["tool_calls"][0]["status"] == "pending_approval"


async def test_too_long_is_discarded_without_transcribing(
    make_executor: ExecutorFactory, clock: FrozenClock, profiles: VoiceProfileRepository
) -> None:
    stt = FakeSTT()
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, stt), user_id="local",
                           send=send)
    await session.start()
    for _ in range(40):
        session.feed(pcm_silence(1))
    await session.stop("chat_voz")
    await session.wait()
    assert send.types() == ["listening", "error"]
    assert stt.calls == []


async def test_too_short_and_empty(make_executor: ExecutorFactory, clock: FrozenClock,
                                   profiles: VoiceProfileRepository) -> None:
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, FakeSTT("   ")),
                           user_id="local", send=send)
    await run_turn(session, pcm_silence(0.1))
    assert send.sent[-1] == {"type": "error", "code": "validation_error",
                             "message": "Não ouvi nada. Segure o botão e fale."}
    await run_turn(session, pcm_silence(1))
    last = send.sent[-1]
    assert isinstance(last, dict) and last["code"] == "empty"


async def test_busy_and_cancel(make_executor: ExecutorFactory, clock: FrozenClock,
                               profiles: VoiceProfileRepository) -> None:
    stt = FakeSTT("status", delay=5)
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, stt), user_id="local",
                           send=send)
    await session.start()
    session.feed(pcm_silence(1))
    await session.stop("chat_voz")
    await asyncio.sleep(0.01)
    await session.start()  # ainda processando: backpressure
    assert send.sent[-1]["type"] == "busy"  # type: ignore[index]
    await session.cancel()
    assert send.types()[-1] == "cancelled"
    assert "reply" not in send.types()
    assert not session.busy


async def test_stt_timeout(make_executor: ExecutorFactory, clock: FrozenClock,
                           profiles: VoiceProfileRepository,
                           monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice_service, "STT_TIMEOUT_SECONDS", 0.05)
    send = Recorder()
    session = VoiceSession(voice(make_executor, clock, profiles, FakeSTT("x", delay=2)),
                           user_id="local", send=send)
    await run_turn(session, pcm_silence(1))
    last = send.sent[-1]
    assert isinstance(last, dict) and last["code"] == "timeout"


async def test_close_cancels_running_turn(make_executor: ExecutorFactory, clock: FrozenClock,
                                          profiles: VoiceProfileRepository) -> None:
    session = VoiceSession(voice(make_executor, clock, profiles, FakeSTT("x", delay=10)),
                           user_id="local", send=Recorder())
    await session.start()
    session.feed(pcm_silence(1))
    await session.stop("chat_voz")
    await session.close()
    assert not session.busy
    assert not [t for t in asyncio.all_tasks() if t.get_name() == "rafael:voice_turn"]


async def test_metrics_recorded(make_executor: ExecutorFactory, clock: FrozenClock,
                                profiles: VoiceProfileRepository) -> None:
    service = voice(make_executor, clock, profiles, FakeSTT("status"))
    await run_turn(VoiceSession(service, user_id="local", send=Recorder()), pcm_silence(1))
    keys = set(service._metrics.snapshot())
    assert {"voice stt", "voice chat", "voice total"} <= keys


# ---------------------------------------------------------------- perfis
async def test_profiles_and_settings(profiles: VoiceProfileRepository) -> None:
    assert await profiles.get_settings("local") == VoiceSettings()
    with pytest.raises(NotFoundError):
        await profiles.update_settings("local", VoiceSettings(tts_engine="voicestudio",
                                                              profile_name="rafael"))
    await profiles.save_profile("rafael", "vs-123")
    await profiles.save_profile("voz_feminina", "vs-456")
    updated = await profiles.update_settings(
        "local", VoiceSettings(tts_engine="voicestudio", profile_name="rafael"))
    assert updated.profile_name == "rafael"
    assert [p["name"] for p in await profiles.profiles()] == ["rafael", "voz_feminina"]
    with pytest.raises(InputValidationError):
        await profiles.save_profile("Rafael Voz!", "x")


# ---------------------------------------------------------------- WebSocket
def voice_ws(env: ApiEnv, origin: str = ORIGIN) -> Any:
    cookie = "; ".join(f"{k}={v}" for k, v in env.client.cookies.items())
    return env.client.websocket_connect(VOICE_URL, headers={"origin": origin, "cookie": cookie})


def until(ws: Any, kind: str) -> list[dict[str, Any]]:
    seen = []
    while True:
        message = ws.receive_json()
        seen.append(message)
        if message["type"] == kind or message["type"] == "error":
            return seen


def test_ws_voice_turn(logged: ApiEnv) -> None:
    with voice_ws(logged) as ws:
        assert ws.receive_json() == {"type": "ready", "tts": "browser"}
        ws.send_json({"type": "start"})
        assert ws.receive_json()["type"] == "listening"
        for _ in range(4):
            ws.send_bytes(pcm_silence(0.25))
        ws.send_json({"type": "stop"})
        messages = until(ws, "done")
    kinds = [m["type"] for m in messages]
    assert kinds == ["transcript", "reply", "speak", "done"]
    assert messages[1]["session_id"].startswith("chat_")
    history = logged.client.get("/api/chat/sessions").json()
    assert history[0]["title"] == "status"  # a fala vira conversa normal


def test_ws_voice_requires_session_and_origin(api: ApiEnv, tmp_path: Path) -> None:
    with pytest.raises(WebSocketDisconnect) as info, voice_ws(api) as ws:
        ws.receive_json()
    assert info.value.code == 4401
    api.login()
    with pytest.raises((WebSocketDisconnect, WebSocketDenialResponse)), \
            voice_ws(api, origin="http://evil.example") as ws:
        ws.receive_json()


def test_ws_voice_rejects_big_frames_and_garbage(logged: ApiEnv) -> None:
    with voice_ws(logged) as ws:
        ws.receive_json()
        ws.send_bytes(b"\x00" * (64 * 1024 + 2))
        assert ws.receive_json()["code"] == "frame_too_large"
        ws.send_text("não é json")
        assert ws.receive_json()["code"] == "bad_message"


def test_ws_voice_rate_limit(logged: ApiEnv) -> None:
    with voice_ws(logged) as ws:
        ws.receive_json()
        codes = []
        for _ in range(21):
            ws.send_json({"type": "start"})
            message = ws.receive_json()
            codes.append(message.get("code", message["type"]))
            ws.send_json({"type": "cancel"})
        assert codes[-1] == "rate_limited"


def test_voice_status_and_settings_api(logged: ApiEnv) -> None:
    status = logged.client.get("/api/voice").json()
    assert status["enabled"] is True
    assert status["stt"]["engine"] == "fake-stt"
    assert status["settings"] == {"tts_engine": "browser", "profile_name": None}
    bad = logged.client.put("/api/voice/settings",
                            json={"tts_engine": "voicestudio", "profile_name": "nao_existe"},
                            headers=logged.csrf())
    assert bad.status_code == 404
    assert logged.client.put("/api/voice/settings", json={"tts_engine": "browser"},
                             headers={"origin": ORIGIN}).status_code == 403  # sem CSRF


def test_voice_disabled(tmp_path: Path) -> None:
    env_iter = make_api_env(tmp_path, voice_enabled=False)
    env = next(env_iter)
    try:
        env.login()
        assert env.client.get("/api/voice").json() == {"enabled": False}
        with pytest.raises(WebSocketDisconnect) as info, voice_ws(env) as ws:
            ws.receive_json()
        assert info.value.code == 4503
    finally:
        env_iter.close()


def test_microphone_allowed_only_for_self(api: ApiEnv) -> None:
    headers = api.client.get("/").headers
    assert "microphone=(self)" in headers["permissions-policy"]
    assert "media-src 'self' blob:" in headers["content-security-policy"]
