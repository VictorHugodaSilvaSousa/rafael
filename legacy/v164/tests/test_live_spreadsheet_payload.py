import pytest
from config_helpers import runtime_source
import asyncio
import importlib
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _catalog_tool(name):
    catalog = importlib.import_module("core.tool_catalog")
    return next(item for item in catalog.TOOL_DECLARATIONS if item["name"] == name)


def test_student_spreadsheet_fields_json_schema_accepts_object():
    tool = _catalog_tool("student_spreadsheet")
    schema = tool["parameters"]["properties"]["fields_json"]
    assert schema["type"] == "OBJECT"
    assert "texto JSON" in schema["description"]


def test_spreadsheet_prompt_and_catalog_agree_on_object_fields():
    prompt = (ROOT / "core" / "prompt.txt").read_text(encoding="utf-8")
    tool = _catalog_tool("student_spreadsheet")
    description = tool["description"]
    assert "fields_json deve ser um objeto JSON" in description
    assert "send fields_json as a JSON object" in prompt


class _FakeUI:
    def __init__(self):
        self.logs = []
        self.states = []

    def write_log(self, text):
        self.logs.append(text)

    def set_state(self, state):
        self.states.append(state)


class _BrokenSession:
    async def close(self):
        self.closed = True


class _JarvisProbe:
    def __init__(self, session, ui):
        self.session = session
        self.ui = ui
        self.speaking = []

    def set_speaking(self, value):
        self.speaking.append(value)

    async def _invalidate_live_session(self, failed_session):
        if self.session is failed_session:
            self.session = None
        await failed_session.close()
        self.set_speaking(False)
        self.ui.set_state("SLEEPING")


def test_invalid_live_send_can_invalidate_only_the_transport():
    async def scenario():
        ui = _FakeUI()
        session = _BrokenSession()
        jarvis = _JarvisProbe(session, ui)
        await jarvis._invalidate_live_session(session)
        assert jarvis.session is None
        assert session.closed is True
        assert jarvis.speaking == [False]
        assert ui.states == ["SLEEPING"]

    asyncio.run(scenario())


def test_invalid_live_callback_uses_owner_loop_for_session_cleanup():
    source = runtime_source(ROOT)
    assert "asyncio.run_coroutine_threadsafe(" in source
    assert "loop = self._loop" in source
    assert "asyncio.create_task(self._invalidate_live_session" not in source


def test_audio_contract_markers_remain_outside_live_cleanup_change():
    source = runtime_source(ROOT)
    assert "def _normalize_live_audio_chunk" in source
    assert "def _send_realtime" in source
    assert "def _listen_audio" in source
    assert "def _receive_audio" in source



def test_live_session_stop_event_stops_workers_after_invalid_transport():
    source = runtime_source(ROOT)
    assert "self._session_stop_event: asyncio.Event | None = None" in source
    assert "self._session_stop_event = asyncio.Event()" in source
    assert "self._session_stop_event = None" in source
    assert "if stop_event is not None and stop_event.is_set():" in source
    assert "def _send_realtime" in source
    assert "def _listen_audio" in source
    assert "def _play_audio" in source


def test_live_session_stop_does_not_change_protected_audio_markers():
    source = runtime_source(ROOT)
    assert "PLAYBACK_BLOCK_SIZE" in source
    assert "PLAYBACK_QUEUE_MAX" in source
    assert "CHUNK_SIZE" in source
    assert "def _normalize_live_audio_chunk" in source
    assert "def _enqueue_mic_chunk" in source


def test_live_session_invalidation_sets_stop_event_before_transport_close():
    source = runtime_source(ROOT)
    invalidation = source.split("async def _invalidate_live_session", 1)[1].split("def _on_text_command", 1)[0]
    assert "stop_event.set()" in invalidation
    assert "await result" in invalidation
    assert "self.set_speaking(False)" in invalidation


def test_gemini31_text_uses_realtime_input_contract():
    source = runtime_source(ROOT)
    helper = source.split("async def _send_live_text", 1)[1].split("async def _send_live_image_and_text", 1)[0]
    assert "session.send_realtime_input(text=text)" in helper
    assert "model.startswith(\"gemini-3.1\")" in helper
    assert "turn_complete=True" in helper  # legacy branch remains explicit


def test_gemini31_vision_uses_specific_video_and_text_fields():
    source = runtime_source(ROOT)
    helper = source.split("async def _send_live_image_and_text", 1)[1].split("async def _answer_local_text", 1)[0]
    assert "session.send_realtime_input(" in helper
    assert "video=types.Blob" in helper
    assert "await session.send_realtime_input(text=text)" in helper
    assert "send_client_content" in helper  # legacy branch remains available


def test_text_paths_delegate_to_live_helper():
    source = runtime_source(ROOT)
    assert "asyncio.run_coroutine_threadsafe(self._send_live_text(text), self._loop)" in source
    assert "await self._send_live_text(p1)" in source
    assert "await self._send_live_text(alert)" in source
    assert "await self._send_live_text(prompt)" in source


def test_protected_audio_contract_values_are_unchanged():
    source = runtime_source(ROOT)
    assert "SEND_SAMPLE_RATE    = 16000" in source
    assert "RECEIVE_SAMPLE_RATE = 24000" in source
    assert "CHUNK_SIZE          = 512" in source
    assert "PLAYBACK_BLOCK_SIZE  = 2048" in source
    # Fila/prefill/buffer de reprodução foram reajustados depois (v15x); só o formato PCM é contrato.
    assert 'mime_type=f"audio/pcm;rate={SEND_SAMPLE_RATE}"' in source
    assert "audio=types.Blob" in source


def test_live_findings_record_the_model_specific_contract():
    path = ROOT.parent / "gemini_live_1007_findings.md"
    if not path.exists():
        pytest.skip("relatório gemini_live_1007_findings.md não veio junto com o v164")
    findings = path.read_text(encoding="utf-8")
    assert "send_realtime_input(text=...)" in findings
    assert "audio/pcm;rate=16000" in findings
    assert "não usar o parâmetro genérico `media`" in findings


def test_first_invalid_live_text_is_routed_to_local_backend():
    source = runtime_source(ROOT)
    command_router = source.split("def _on_text_command", 1)[1].split("def set_speaking", 1)[0]
    assert "self._live_compat_mode = True" in command_router
    assert "vou responder este mesmo comando pelo modo local" in command_router
    assert "asyncio.run_coroutine_threadsafe(\n                            self._answer_local_text(text)," in command_router


def test_live_invalidation_marks_compatibility_before_cleanup_finishes():
    source = runtime_source(ROOT)
    invalidation = source.split("async def _invalidate_live_session", 1)[1].split("def _on_text_command", 1)[0]
    assert "self._live_compat_mode = True" in invalidation
    assert "stop_event.set()" in invalidation


def test_live_receive_handles_goaway_before_disconnect():
    source = runtime_source(ROOT)
    receive = source.split("async def _receive_audio", 1)[1].split("async def _play_audio", 1)[0]
    assert "getattr(response, \"go_away\", None)" in receive
    # GoAway é troca planejada: marca "draining" e segue recebendo, sem parar a sessão
    # (parar aqui abortava _play_audio e cortava frases).
    goaway = receive.split("getattr(response, \"go_away\", None)", 1)[1].split("_audio_parts", 1)[0]
    assert 'self._live_transport_state = "draining"' in goaway
    assert "continue" in goaway
    assert "stop_event.set()" not in goaway


def test_goaway_marks_transport_and_releases_vision_state():
    source = runtime_source(ROOT)
    handler = source.split("def _mark_live_draining", 1)[1].split("def _on_text_command", 1)[0]
    assert 'self._live_transport_state = "draining"' in handler
    assert "self._session_stop_event" in handler
    assert "self._pending_vision = None" in handler
    assert "self._vision_busy = False" in handler


def test_commands_do_not_use_live_while_transport_is_not_connected():
    source = runtime_source(ROOT)
    router = source.split("def _on_text_command", 1)[1].split("def set_speaking", 1)[0]
    assert 'self._live_transport_state != "connected"' in router
    assert "self._answer_local_text(text)" in router


def test_screen_request_is_handled_by_screen_vision_not_refused():
    # Antes havia uma recusa fixa ("sessão multimodal indisponível"); agora o pedido de tela
    # captura e descreve pelo screen_vision (ver tests/test_screen_vision.py).
    source = runtime_source(ROOT)
    deterministic = source.split("def _deterministic_local_reply", 1)[1].split("async def _keep_local_loop", 1)[0]
    assert "sessão multimodal" not in deterministic
    assert "if _is_screen_request(text):" in source and "await self._answer_screen_request(text)" in source


def test_1008_send_error_routes_same_command_to_local():
    source = runtime_source(ROOT)
    router = source.split("def _on_text_command", 1)[1].split("def set_speaking", 1)[0]
    assert "_is_terminal_live_error(err_text)" in router
    assert 'self._live_transport_state = "unavailable"' in router
    assert "vou responder este mesmo comando pelo modo local" not in router or "este comando usará o modo local" in router


def test_1008_cleanup_does_not_change_protected_audio_contract():
    source = runtime_source(ROOT)
    assert "SEND_SAMPLE_RATE    = 16000" in source
    assert "RECEIVE_SAMPLE_RATE = 24000" in source
    assert "CHUNK_SIZE          = 512" in source
    assert "PLAYBACK_BLOCK_SIZE  = 2048" in source
    assert "audio=types.Blob" in source


def test_1008_documented_findings_exist():
    path = ROOT.parent / "gemini_live_1008_findings.md"
    if not path.exists():
        pytest.skip("relatório gemini_live_1008_findings.md não veio junto com o v164")
    findings = path.read_text(encoding="utf-8")
    assert "GoAway" in findings
    assert "10 minutos" in findings
    assert "send_realtime_input(text=...)" in findings
    assert "não deve alterar os parâmetros do microfone" in findings
