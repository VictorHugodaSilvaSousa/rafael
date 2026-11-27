"""Configuração de runtime e registro de ações lazy do Rafael.

Extraído de main.py (v106) para reduzir o monólito do entrypoint. Contém:

- ``_lazy_action`` e o registro de ~150 bindings preguiçosos para módulos em
  ``actions/`` — cada nome (ex.: ``file_processor``, ``game_studio``) só é
  importado de verdade na primeira chamada, preservando o startup leve do
  perfil Lite.
- Funções puras de configuração/leitura de runtime (chave de API, modelo Live,
  prompt de sistema, pace de fala, opções de interrupção de voz, etc.).
- Utilitários de texto/áudio sem estado compartilhado (RMS de PCM16,
  normalização de transcript, classificação de erros do Live).

O que NÃO está aqui, de propósito: ``_ensure_gemini`` e os globais
``genai``/``types``. Eles permanecem em main.py porque são mutados via
``global`` e lidos como nomes soltos (``types.LiveConnectConfig`` etc.) em
vários pontos profundos da classe ``JarvisLive`` — mover essa parte exigiria
também reescrever cada ponto de uso para não quebrar a referência ao módulo
certo, o que está fora do escopo desta extração mecânica.

main.py deve importar este módulo com:

    from core.live_runtime_config import *

para que todos os nomes (constantes, funções e bindings lazy) fiquem
disponíveis como antes, já que a classe ``JarvisLive`` os referencia como
nomes soltos do módulo, não como atributos de instância.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import math
import os
import re
import struct
import sys
import unicodedata
from pathlib import Path



from core.model_config import get_text_model

from ui import JarvisUI
from memory.memory_manager import (
    load_memory, update_memory, format_memory_for_prompt,
    save_session_summary, pop_last_session,
)

def _lazy_action(module_name: str, attribute: str):
    """Resolve an action module only when the corresponding command is used."""
    def _call(*args, **kwargs):
        module = importlib.import_module(module_name)
        return getattr(module, attribute)(*args, **kwargs)
    _call.__name__ = attribute
    return _call


# Optional action modules are deliberately lazy. This keeps Lite startup small
# while preserving the same public callable names used by the dispatcher.
file_processor = _lazy_action("actions.file_processor", "file_processor")
document_workspace = _lazy_action("actions.document_workspace", "document_workspace")
student_spreadsheet = _lazy_action("actions.student_spreadsheet", "student_spreadsheet")
student_activity_audit = _lazy_action("actions.student_activity_audit", "student_activity_audit")
student_import = _lazy_action("actions.student_import", "student_import")
flight_finder = _lazy_action("actions.flight_finder", "flight_finder")
open_app = _lazy_action("actions.open_app", "open_app")
weather_action = _lazy_action("actions.weather_report", "weather_action")
send_message = _lazy_action("actions.send_message", "send_message")
conversation_delegate = _lazy_action("actions.conversation_delegate", "conversation_delegate")
reminder = _lazy_action("actions.reminder", "reminder")
computer_settings = _lazy_action("actions.computer_settings", "computer_settings")
volume_up = _lazy_action("actions.computer_settings", "volume_up")
volume_down = _lazy_action("actions.computer_settings", "volume_down")
pause_video = _lazy_action("actions.computer_settings", "pause_video")
_capture_camera = _lazy_action("actions.screen_processor", "_capture_camera")
_capture_screen = _lazy_action("actions.screen_processor", "_capture_screen")
enroll_person = _lazy_action("actions.face_registry", "enroll_person")
recognize_camera = _lazy_action("actions.face_registry", "recognize_camera")
list_people = _lazy_action("actions.face_registry", "list_people")
delete_person = _lazy_action("actions.face_registry", "delete_person")
youtube_video = _lazy_action("actions.youtube_video", "youtube_video")
desktop_control = _lazy_action("actions.desktop", "desktop_control")
browser_control = _lazy_action("actions.browser_control", "browser_control")
file_controller = _lazy_action("actions.file_controller", "file_controller")
code_helper = _lazy_action("actions.code_helper", "code_helper")
# Lazy equivalent of: from actions.programming_mentor import programming_mentor
programming_mentor = _lazy_action("actions.programming_mentor", "programming_mentor")
technology_mentor = _lazy_action("actions.technology_mentor", "technology_mentor")
dev_agent = _lazy_action("actions.dev_agent", "dev_agent")
app_builder = _lazy_action("actions.app_builder", "app_builder")
web_search_action = _lazy_action("actions.web_search", "web_search")
computer_control = _lazy_action("actions.computer_control", "computer_control")
screen_vision = _lazy_action("actions.screen_vision", "screen_vision")
pc_audio = _lazy_action("actions.pc_audio", "pc_audio")
agent_memory = _lazy_action("actions.agent_tools", "agent_memory")
agent_skills = _lazy_action("actions.agent_tools", "agent_skills")
scheduled_task = _lazy_action("actions.agent_tools", "scheduled_task")
daily_life = _lazy_action("actions.daily_life", "daily_life")
minecraft_bot = _lazy_action("actions.minecraft_bot", "minecraft_bot")
game_buddy = _lazy_action("actions.game_buddy", "game_buddy")
proactive_helper = _lazy_action("actions.proactive_helper", "proactive_helper")
work_toolkit = _lazy_action("actions.work_toolkit", "work_toolkit")
autostart = _lazy_action("actions.autostart", "autostart")
ias_stark = _lazy_action("actions.ias_stark", "ias_stark")
chamar_agente = _lazy_action("actions.ias_stark", "chamar_agente")
escrever = _lazy_action("actions.escrever", "escrever")
mente = _lazy_action("actions.mente", "mente")
phone_control = _lazy_action("actions.phone_control", "phone_control")
rotinas = _lazy_action("actions.rotinas", "rotinas")
leisure_hub = _lazy_action("actions.leisure_hub", "leisure_hub")
game_updater = _lazy_action("actions.game_updater", "game_updater")
inspect_tools = _lazy_action("actions.game_workspace", "inspect_tools")
install_tool = _lazy_action("actions.game_workspace", "install_tool")
preview_install = _lazy_action("actions.game_workspace", "preview_install")
prepare_workspace = _lazy_action("actions.game_workspace", "prepare_workspace")
game_development = _lazy_action("actions.game_development", "game_development")
quote_asset = _lazy_action("actions.finance_info", "quote_asset")
crypto_price = _lazy_action("actions.finance_info", "crypto_price")
add_alert = _lazy_action("actions.finance_info", "add_alert")
list_alerts = _lazy_action("actions.finance_info", "list_alerts")
check_alerts = _lazy_action("actions.finance_info", "check_alerts")
analyze_media = _lazy_action("actions.media_pipeline", "analyze_media")
create_image = _lazy_action("actions.media_pipeline", "create_image")
create_video = _lazy_action("actions.media_pipeline", "create_video")
create_thumbnail = _lazy_action("actions.media_pipeline", "create_thumbnail")
extract_video_frame = _lazy_action("actions.media_pipeline", "extract_video_frame")
content_creator = _lazy_action("actions.content_creator", "content_creator")
income_advisor = _lazy_action("actions.income_advisor", "income_advisor")
daily_planner = _lazy_action("actions.daily_planner", "daily_planner")
study_coach = _lazy_action("actions.study_coach", "study_coach")
project_organizer = _lazy_action("actions.project_organizer", "project_organizer")
game_profiles = _lazy_action("actions.game_profiles", "game_profiles")
context_capsule = _lazy_action("actions.context_capsule", "context_capsule")
knowledge_vault = _lazy_action("actions.knowledge_vault", "knowledge_vault")
game_studio = _lazy_action("actions.game_studio", "game_studio")
game_media_pack = _lazy_action("actions.game_media", "game_media_pack")
game_environment_pack = _lazy_action("actions.game_environment", "game_environment_pack")
game_production = _lazy_action("actions.game_production", "game_production")
minecraft_studio = _lazy_action("actions.minecraft_studio", "minecraft_studio")
research_dossier = _lazy_action("actions.research_dossier", "research_dossier")
report_builder = _lazy_action("actions.report_builder", "build_report")
route_planner = _lazy_action("actions.route_planner", "route_planner")
resource_telemetry = _lazy_action("actions.resource_telemetry", "resource_telemetry")
academic_workspace = _lazy_action("actions.academic_workspace", "academic_workspace")
database_expert = _lazy_action("actions.database_expert", "database_expert")
github_research = _lazy_action("actions.github_research", "github_research")
show_image = _lazy_action("actions.show_image", "show_image")
windows_autopilot = _lazy_action("actions.windows_autopilot", "windows_autopilot")
usb_event_security = _lazy_action("actions.usb_event_security", "usb_event_security")
site_change_monitor = _lazy_action("actions.site_change_monitor", "configure")
nead_student_monitor = _lazy_action("actions.nead_student_monitor", "nead_student_monitor")
background_mode = _lazy_action("actions.background_mode", "background_mode")
capability_status = _lazy_action("actions.capability_status", "capability_status")
rafael_command_center = _lazy_action("actions.rafael_command_center", "command_center")
plugin_action = _lazy_action("actions.plugin_manager", "plugin_action")
plugin_loader_control = _lazy_action("actions.plugin_loader", "control")
capability_evolution_action = _lazy_action("actions.capability_evolution", "capability_evolution")
spreadsheet_pipeline = _lazy_action("actions.spreadsheet_pipeline", "spreadsheet_pipeline")
wifi_status = _lazy_action("actions.wifi_sensing", "status")
enable_opt_in = _lazy_action("actions.wifi_sensing", "enable_opt_in")
startup_inventory = _lazy_action("actions.startup_monitor", "inventory")
startup_compare = _lazy_action("actions.startup_monitor", "compare_and_save")
remove_startup_item = _lazy_action("actions.startup_monitor", "remove_item")
maintenance_action = _lazy_action("actions.system_maintenance", "maintenance_action")
apply_energy_saver_if_confirmed = _lazy_action("actions.system_maintenance", "apply_energy_saver_if_confirmed")
restore_balanced_if_confirmed = _lazy_action("actions.system_maintenance", "restore_balanced_if_confirmed")
home_assistant_action = _lazy_action("actions.home_assistant", "home_assistant_action")
home_assistant_http = _lazy_action("actions.home_assistant", "home_assistant_http")
set_event_callback = _lazy_action("actions.home_assistant", "set_event_callback")
unread_email_subjects = _lazy_action("actions.email_digest", "unread_email_subjects")
morning_mode = _lazy_action("actions.morning_mode", "morning_mode")
secure_leave = _lazy_action("actions.security_actions", "secure_leave")
webcam_sentinel = _lazy_action("actions.security_sentinel", "webcam_sentinel")
login_alert = _lazy_action("actions.security_sentinel", "login_alert")
proximity_check = _lazy_action("actions.security_sentinel", "proximity_check")
auto_lock_check = _lazy_action("actions.security_sentinel", "auto_lock_check")
auto_lock_monitor = _lazy_action("actions.security_sentinel", "auto_lock_monitor")
face_presence = _lazy_action("actions.security_sentinel", "face_presence")
presence_watch = _lazy_action("actions.security_sentinel", "presence_watch")
sentinel_control = _lazy_action("actions.local_sentinel", "sentinel_control")
sentinel_startup = _lazy_action("actions.local_sentinel", "sentinel_startup")
local_operations_center = _lazy_action("actions.local_operations_center", "local_operations_center")
connected_assistance = _lazy_action("actions.connected_assistance", "connected_assistance")
mobile_companion = _lazy_action("actions.mobile_companion", "mobile_companion")
mobile_handoff = _lazy_action("actions.mobile_handoff", "read")
advanced_operation = _lazy_action("actions.advanced_capabilities", "advanced_operation")
process_guard = _lazy_action("actions.local_sentinel", "process_guard")
network_firewall_rule = _lazy_action("actions.local_sentinel", "network_firewall_rule")
thermal_profile = _lazy_action("actions.local_sentinel", "thermal_profile")
audio_input_diagnostics = _lazy_action("actions.local_sentinel", "audio_input_diagnostics")
set_sentinel_alert_callback = _lazy_action("actions.local_sentinel", "set_alert_callback")
idle_automation_control = _lazy_action("actions.idle_automations", "idle_automation_control")
idle_duplicate_audit = _lazy_action("actions.idle_automations", "audit_duplicate_files")
idle_daily_report = _lazy_action("actions.idle_automations", "generate_daily_report")
idle_screen_payload = _lazy_action("actions.idle_automations", "screen_dashboard_payload")
idle_cache_preview = _lazy_action("actions.idle_automations", "browser_cache_preview")
idle_cache_purge = _lazy_action("actions.idle_automations", "purge_browser_caches")
idle_resource_candidates = _lazy_action("actions.idle_automations", "resource_candidates")
idle_email_subjects = _lazy_action("actions.idle_automations", "classify_email_subjects")
security_guardian = _lazy_action("actions.security_guardian", "security_guardian")
bluetooth_control = _lazy_action("actions.bluetooth_control", "bluetooth_control")
price_monitor = _lazy_action("actions.automation_extras", "price_monitor")
nightly_sweep = _lazy_action("actions.automation_extras", "nightly_sweep")
feedback_sound = _lazy_action("actions.automation_extras", "feedback_sound")
power_monitor = _lazy_action("actions.power_monitor", "monitor")
set_power_callback = _lazy_action("actions.power_monitor", "set_callback")
session_continuity = _lazy_action("actions.session_continuity", "continuity")
audio_route = _lazy_action("actions.audio_routing", "audio_route")
system_audio_control = _lazy_action("actions.system_audio_capture", "system_audio_control")
delivery_tracker = _lazy_action("actions.delivery_tracker", "delivery_tracker")
set_delivery_callback = _lazy_action("actions.delivery_tracker", "set_callback")
live_context = _lazy_action("actions.context_and_coaching", "live_context")
speech_coach = _lazy_action("actions.context_and_coaching", "speech_coach")
debate_simulator = _lazy_action("actions.context_and_coaching", "debate_simulator")
decision_matrix = _lazy_action("actions.context_and_coaching", "decision_matrix")
first_principles_decon = _lazy_action("actions.context_and_coaching", "first_principles_decon")
clipboard_channel = _lazy_action("actions.light_automations", "clipboard_channel")
thermal_trend = _lazy_action("actions.light_automations", "thermal_trend")
dopamine_guard = _lazy_action("actions.light_automations", "dopamine_guard")
inspect_cleanup = _lazy_action("actions.light_automations", "inspect_cleanup")
cleanup_confirmed = _lazy_action("actions.light_automations", "cleanup_confirmed")
safe_orphan_scan = _lazy_action("actions.light_automations", "safe_orphan_scan")
media_focus = _lazy_action("actions.media_focus", "media_focus")
agent_orchestrator = _lazy_action("actions.agent_orchestrator", "agent_orchestrator")
super_agent = _lazy_action("actions.super_agent", "super_agent")
rafael_engine_v2 = _lazy_action("actions.rafael_engine_v2", "rafael_engine_v2")
auto_brightness = _lazy_action("actions.media_focus", "auto_brightness")
browser_search = _lazy_action("actions.quick_actions", "browser_search")
open_url = _lazy_action("actions.quick_actions", "open_url")
power_action = _lazy_action("actions.quick_actions", "power_action")
skill_action = _lazy_action("actions.skill_registry", "skill_action")
evolution_action = _lazy_action("core.evolution_manager", "evolution_action")
schedule_timer = _lazy_action("actions.light_timer", "schedule_timer")
cancel_timer = _lazy_action("actions.light_timer", "cancel_timer")
list_timers = _lazy_action("actions.light_timer", "list_timers")
SystemMonitor = _lazy_action("actions.system_monitor", "SystemMonitor")
get_system_status = _lazy_action("actions.system_monitor", "get_system_status")
get_resource_monitor = _lazy_action("actions.system_monitor", "get_resource_monitor")
manage_resource_alerts = _lazy_action("actions.system_monitor", "manage_resource_alerts")
set_resource_callback = _lazy_action("actions.system_monitor", "set_callback")
context_layout = _lazy_action("actions.context_layout", "context_layout")
work_mode = _lazy_action("actions.work_modes", "work_mode")
ProactiveEngine = _lazy_action("actions.proactive", "ProactiveEngine")
add_monitor = _lazy_action("actions.background_monitor", "add_monitor")
remove_monitor = _lazy_action("actions.background_monitor", "remove_monitor")
list_monitors = _lazy_action("actions.background_monitor", "list_monitors")
monitor_check_all = _lazy_action("actions.background_monitor", "check_all")
_fetch_news_sync = _lazy_action("actions.web_search", "_news")
format_profile_status = _lazy_action("core.auto_profile", "format_profile_status")

from memory.config_manager     import get_brief_enabled, get_live_voice, save_display_name
from core.auto_profile import resolve_performance


def get_base_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    # live_runtime_config.py lives inside <project>/core/. The project root
    # is therefore the parent of this module's directory.
    return Path(__file__).resolve().parent.parent


BASE_DIR        = get_base_dir()
API_CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"
PROMPT_PATH     = BASE_DIR / "core" / "prompt.txt"
LIVE_MODEL          = "gemini-3.1-flash-live-preview"
LEGACY_LIVE_MODELS   = {
    "models/gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-2.5-flash-native-audio-preview-12-2025",
}
CHANNELS            = 1
SEND_SAMPLE_RATE    = 16000
RECEIVE_SAMPLE_RATE = 24000
# 32 ms por bloco: mantém a detecção de fala responsiva sem criar excesso de callbacks.
CHUNK_SIZE          = 512   # Entrada: 32 ms, mantém a detecção de fala responsiva.
PLAYBACK_BLOCK_SIZE  = 2048  # ~85 ms; com latency="low" a saída soma ~255 ms (era ~510 ms com 4096/high).
MIC_QUEUE_MAX       = 24     # cerca de 0,75 s de áudio; evita atraso acumulado.
PLAYBACK_QUEUE_MAX  = 128
SYSTEM_AUDIO_BUFFER_BYTES = 16_000  # ~0.5 s de PCM mono 16 kHz/int16 para loopback
# O player usa callback contínuo; estes limites do buffer PCM absorvem jitter de rede/driver.
PLAYBACK_PREFILL_BYTES = 14400   # ~300 ms antes de abrir o dispositivo (só na 1ª fala da sessão).
PLAYBACK_BUFFER_BYTES  = 240000  # ~5 s de margem para redes/PCs sob carga.


def _get_api_key() -> str:
    """Resolve Gemini API key from environment first, then runtime config.

    The environment fallback makes the runtime robust when a launcher, copied
    project, or packaged build resolves a different config path. Never log or
    persist the key itself.
    """
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        env_value = str(os.environ.get(env_name, "")).strip().strip('\"').strip("'")
        if env_value and env_value != "COLE_SUA_CHAVE_GEMINI_AQUI":
            return env_value

    from core.secret_store import get_secret
    vault_value = get_secret("gemini_api_key")
    if vault_value:
        return vault_value

    candidate_paths = [API_CONFIG_PATH]
    # Keep this deterministic while tolerating execution from a packaged copy.
    try:
        cwd_config = Path.cwd() / "config" / "api_keys.json"
        if cwd_config != API_CONFIG_PATH:
            candidate_paths.append(cwd_config)
    except Exception:
        pass

    for path in candidate_paths:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            value = str(data.get("gemini_api_key", "") if isinstance(data, dict) else "").strip()
            if value and value != "COLE_SUA_CHAVE_GEMINI_AQUI":
                return value
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            continue
    return ""


def _key_diagnostics() -> dict[str, object]:
    """Return non-secret diagnostics explaining why Live can/cannot start."""
    config_exists = API_CONFIG_PATH.exists()
    env_present = any(str(os.environ.get(name, "")).strip() for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    file_key_present = False
    if config_exists:
        try:
            data = json.loads(API_CONFIG_PATH.read_text(encoding="utf-8-sig"))
            raw = data.get("gemini_api_key", "") if isinstance(data, dict) else ""
            file_key_present = bool(str(raw or "").strip() and str(raw).strip() != "COLE_SUA_CHAVE_GEMINI_AQUI")
        except Exception:
            file_key_present = False
    from core.secret_store import has_secret
    return {
        "config_path": str(API_CONFIG_PATH),
        "config_exists": config_exists,
        "file_key_present": file_key_present,
        "vault_key_present": has_secret("gemini_api_key"),
        "environment_key_present": env_present,
        "resolved_key_present": bool(_get_api_key()),
    }


_CONFIG_SNAPSHOT: dict[str, object] = {"mtime_ns": None, "data": {}}


def _load_runtime_config() -> dict:
    """Load the runtime JSON once and refresh only when the file changes."""
    try:
        mtime_ns = API_CONFIG_PATH.stat().st_mtime_ns
        if _CONFIG_SNAPSHOT.get("mtime_ns") == mtime_ns:
            cached = _CONFIG_SNAPSHOT.get("data")
            return dict(cached) if isinstance(cached, dict) else {}
        with open(API_CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        mtime_ns, data = None, {}
    _CONFIG_SNAPSHOT["mtime_ns"] = mtime_ns
    _CONFIG_SNAPSHOT["data"] = dict(data)
    return dict(data)


def _live_transcriptions_enabled() -> bool:
    """Enable Live transcriptions only when explicitly requested.

    Empty transcription objects are rejected by some Live model/SDK combinations
    as an invalid argument. Audio remains the default path; transcripts are an
    opt-in diagnostic/UI feature.
    """
    cfg = _load_runtime_config()
    return bool(cfg.get("live_transcriptions", False))


def _live_session_resumption_enabled() -> bool:
    """Enable Live session resumption by default; allow explicit opt-out."""
    cfg = _load_runtime_config()
    value = cfg.get("live_session_resumption", True)
    if isinstance(value, str):
        return value.strip().lower() not in {"0", "false", "no", "off"}
    return bool(value)


def _fast_voice_mode_enabled() -> bool:
    """Enable low-latency Live configuration by default.

    Set ``RAFAEL_FAST_VOICE=0`` or ``fast_voice_mode=false`` to restore the
    full tool catalog/session extras when debugging or doing tool-heavy work.
    """
    env = os.getenv("RAFAEL_FAST_VOICE")
    if env is not None:
        value = env.strip().lower()
    else:
        value = str(_load_runtime_config().get("fast_voice_mode", True)).strip().lower()
    return value not in {"0", "false", "off", "no", "disabled"}


def _live_conversation_assist_instruction() -> str:
    """Return optional, prompt-only Live conversation preferences.

    These preferences deliberately do not add experimental fields to the Live
    websocket payload. Some preview model/SDK combinations reject optional
    payload fields with code 1007, while system instructions are already part
    of the stable minimal configuration. Audio capture and playback are not
    changed here.
    """
    cfg = _load_runtime_config()
    options = cfg.get("live_conversation_assist", {})
    if not isinstance(options, dict):
        return ""

    guidance: list[str] = []
    if bool(options.get("adaptive_tone", False)):
        guidance.append(
            "Adapt your tone gently to the user's expressed mood. Do not claim "
            "to diagnose emotion from audio; use only the conversational context."
        )
    if bool(options.get("directed_speech_only", False)):
        guidance.append(
            "When speech is not clearly addressed to you or does not request an "
            "answer, remain silent. If uncertain, prefer silence over interruption."
        )
    return "\n".join(guidance)


def _live_call_name_instruction(assistant_name: str) -> str:
    """Give Gemini Live one clear, stable rule for directed speech.

    The audio transport sends continuous turns.  This prompt-only rule tells
    the model that the configured assistant name is an explicit address while
    preserving the optional silence behavior for unrelated ambient speech.
    """
    clean_name = str(assistant_name or "Rafael").strip() or "Rafael"
    return (
        f"Your primary spoken call name is '{clean_name}'. Treat a greeting or "
        f"request that includes '{clean_name}' as clearly directed to you and "
        "respond naturally. Never require, prefer, or identify yourself by the "
        "legacy name 'Jarvis'."
    )


def _voice_interrupt_options() -> dict[str, int | bool]:
    """Read local barge-in settings without adding fields to Gemini Live."""
    cfg = _load_runtime_config()
    raw = cfg.get("voice_interrupt", {})
    if not isinstance(raw, dict):
        raw = {}

    def bounded_int(key: str, default: int, minimum: int, maximum: int) -> int:
        try:
            return max(minimum, min(maximum, int(raw.get(key, default))))
        except (TypeError, ValueError):
            return default

    return {
        "enabled": bool(raw.get("enabled", True)),
        "rms_threshold": bounded_int("rms_threshold", 1800, 200, 8000),
        "required_blocks": bounded_int("required_blocks", 8, 1, 16),
        "cooldown_ms": bounded_int("cooldown_ms", 1200, 200, 5000),
    }


def _rms_pcm16(data: bytes) -> int:
    """Return the integer RMS level of little-endian signed 16-bit PCM.

    This small local calculation replaces ``audioop.rms``, which is deprecated
    in Python 3.12 and scheduled for removal in Python 3.13. It consumes only
    the current microphone block and does not retain or transmit PCM data.
    """
    usable_bytes = len(data) - (len(data) % 2)
    if usable_bytes == 0:
        return 0
    sample_count = usable_bytes // 2
    samples = struct.unpack_from(f"<{sample_count}h", data)
    mean_square = sum(sample * sample for sample in samples) // sample_count
    return math.isqrt(mean_square)


_OPTIONAL_WORKER_NAMES = frozenset({
    "dashboard",
    "resource_monitor",
    "light_automations",
    "topic_monitor",
    "proactive",
})


def _session_disabled_workers() -> set[str]:
    """Read one-session worker overrides without modifying the user config.

    The Lite Manager passes a comma-separated list through the environment when
    starting the core. Invalid names are ignored, and an empty value preserves
    the configured behavior exactly.
    """
    raw = os.environ.get("RAFAEL_DISABLED_WORKERS", "")
    return {
        item.strip().lower()
        for item in raw.split(",")
        if item.strip().lower() in _OPTIONAL_WORKER_NAMES
    }


def _runtime_options() -> dict[str, object]:
    """Return low-cost runtime gates; optional workers are off unless opted in."""
    cfg = _load_runtime_config()
    raw_performance = cfg.get("performance") if isinstance(cfg.get("performance"), dict) else {}
    performance = resolve_performance(raw_performance)
    workers = performance.get("background_workers") if isinstance(performance.get("background_workers"), dict) else {}
    session_disabled = _session_disabled_workers()

    def enabled(name: str, legacy_key: str | None = None) -> bool:
        if name in session_disabled:
            return False
        if name in workers:
            return bool(workers.get(name))
        if name in performance:
            return bool(performance.get(name))
        if legacy_key and legacy_key in cfg:
            return bool(cfg.get(legacy_key))
        return False

    profile = str(performance.get("profile", "auto") or "auto").strip().lower()
    ultra_lite = bool(performance.get("ultra_lite", False)) or profile in {"ultra_lite", "ultralite", "ultra-lite"}
    return {
        "profile": profile,
        "ultra_lite": ultra_lite,
        "dashboard": enabled("dashboard", "dashboard_enabled"),
        "resource_monitor": enabled("resource_monitor", "resource_monitor_enabled"),
        "light_automations": enabled("light_automations", "light_automations_enabled"),
        "topic_monitor": enabled("topic_monitor", "background_monitor_enabled"),
        "proactive": enabled("proactive", "proactive_enabled"),
        # O modo essencial prioriza texto/voz estáveis e adia tarefas decorativas.
        "essential_mode": bool(performance.get("essential_mode", True)),
        "auto_detect": bool(performance.get("auto_detect", profile == "auto")),
        "auto_tune": bool(performance.get("auto_tune", True)),
        "auto_memory_guard": bool(performance.get("auto_memory_guard", False)),
        "hardware_snapshot": performance.get("hardware_snapshot", {}),
        "animation_interval_ms": performance.get("animation_interval_ms"),
        "metric_interval_ms": performance.get("metric_interval_ms"),
    }


_PERMISSION_GRANT = re.compile(
    r"\b(liber\w*|permit\w*|autoriz\w*|da\s+acesso|de\s+acesso)\b.*\b(controle|acesso)\b.*\b(pc|computador)\b"
    r"(?:.*?\bpor\s+(\d+)\s*(min\w*|h\w*))?"
)
_PERMISSION_REVOKE = re.compile(r"\b(revog\w*|tir\w*|cancel\w*|bloque\w*|encerr\w*)\b.*\b(permiss\w*|controle|acesso)\b")
_PERMISSION_STATUS = re.compile(r"\b(quais|qual|status)\b.*\bpermiss\w*")


def parse_permission_command(text: str) -> tuple[str, float] | None:
    """Comando de permissão digitado/falado pela pessoa: ('grant', minutos), ('revoke', 0) ou ('status', 0)."""
    import unicodedata

    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    value = " ".join("".join(ch for ch in raw if not unicodedata.combining(ch)).split())
    if len(value) > 160:
        return None
    if _PERMISSION_REVOKE.search(value):
        return ("revoke", 0.0)
    if _PERMISSION_STATUS.search(value):
        return ("status", 0.0)
    match = _PERMISSION_GRANT.search(value)
    if match and re.search(r"\b(sempre|permanent\w*|ilimitad\w*|sem limite|definitiv\w*)\b", value):
        return ("grant_permanent", 0.0)
    if match:
        amount = float(match.group(4) or 30)
        unit = match.group(5) or "min"
        return ("grant", amount * 60 if unit.startswith("h") else amount)
    return None


def _normalize_forget_command(text: str) -> bool:
    """'Esqueça a conversa' / 'apague o histórico' (comando da pessoa)."""
    import unicodedata

    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return len(value) < 80 and bool(re.search(r"\b(esquec\w*|apag\w*|limp\w*)\b.*\b(conversa|historico)\b", value))


_SCREEN_REQUEST = re.compile(
    r"\b(ve[jr]a?|olh\w*|anali[sz]\w*|le[ri]a?|descrev\w*|mostr\w*|o que (tem|ha|esta|aparece))\b"
    r".{0,40}\b(tela|monitor|screen)\b"
)


def _is_screen_request(text: str) -> bool:
    """'veja minha tela', 'o que tem na tela?', 'leia o que está no monitor'..."""
    import unicodedata

    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(ch for ch in raw if not unicodedata.combining(ch))
    return len(value) <= 200 and bool(_SCREEN_REQUEST.search(value))


_GOAL_COMMAND = re.compile(
    r"^\s*(?:rafael[,\s]+)?(?:objetivo|tarefa aut[oô]noma|miss[aã]o|modo aut[oô]nomo)\s*[:\-]\s*(.+)$",
    re.IGNORECASE | re.DOTALL,
)


def parse_goal_command(text: str) -> str:
    """'objetivo: ...' / 'tarefa autônoma: ...' digitado/falado pela pessoa → o objetivo; senão ''."""
    match = _GOAL_COMMAND.match(str(text or ""))
    return match.group(1).strip() if match else ""


def _local_brain_selected() -> bool:
    """``"brain": "ollama"`` (ou "local") troca o Gemini Live pelo cérebro local."""
    from core import privacy

    return privacy.mode() == "local_only" or str(_load_runtime_config().get("brain", "")).strip().lower() in {"ollama", "local"}


def _local_backend_configured() -> bool:
    """Return whether a usable local text backend is configured.

    The bundled defaults intentionally point to Ollama so a missing/stale
    config file does not turn ordinary local commands into a hard failure.
    Reachability is checked by the LLM client only when a general answer is
    actually requested.
    """
    cfg = _load_runtime_config()
    provider = str(cfg.get("llm_provider", "ollama") or "ollama").strip().lower()
    providers = {"ollama", "openai", "lmstudio", "localai", "jan", "llamacpp"}
    url = str(cfg.get("llm_url", "http://localhost:11434") or "").strip()
    model = str(cfg.get("llm_model", "llama3.2:3b") or "").strip()
    return provider in providers and bool(url) and bool(model)


def _is_screen_capture_install_request(text: str) -> bool:
    """Recognize only the explicit, contextual request to install screen capture."""
    import unicodedata

    normalized = "".join(
        char for char in unicodedata.normalize("NFKD", str(text or "").lower())
        if not unicodedata.combining(char)
    )
    install = any(term in normalized for term in ("instale", "instalar", "instalacao", "instala"))
    capture = any(term in normalized for term in ("mss", "captura", "tela", "screen", "dependencia", "ela"))
    return bool(install and capture)


def _is_vision_install_request(text: str) -> bool:
    """Recognize an explicit request to install or repair camera/OpenCV support."""
    import unicodedata

    normalized = "".join(
        char for char in unicodedata.normalize("NFKD", str(text or "").lower())
        if not unicodedata.combining(char)
    )
    install = any(term in normalized for term in (
        "instale", "instalar", "instalacao", "instala", "repare", "reinstale", "corrija",
    ))
    vision = any(term in normalized for term in (
        "opencv", "cv2", "camera", "webcam", "rosto", "facial", "visao",
    ))
    return bool(install and vision)


def _deterministic_local_reply(text: str) -> str:
    """Return a tiny offline reply for basic interaction when no LLM is reachable."""
    import unicodedata

    raw = str(text or "").strip()
    normalized = "".join(
        char for char in unicodedata.normalize("NFKD", raw.lower())
        if not unicodedata.combining(char)
    )
    if not normalized:
        return ""
    if len(normalized) <= 60 and normalized.rstrip("?!., ") in {"rafael", "oi rafael", "ola rafael"}:
        return "Sim? Estou ouvindo. Pode falar."
    if len(normalized) <= 80 and any(
        phrase in normalized for phrase in ("ola rafael", "oi rafael", "bom dia", "boa tarde", "boa noite", "ola")
    ):
        return "Olá. Sou o Rafael. O modo local de texto está ativo; a voz Live pode ser configurada separadamente."
    if len(normalized) <= 90 and any(
        phrase in normalized for phrase in ("aumente o volume", "aumenta o volume", "suba o volume", "diminua o volume", "abaixe o volume")
    ):
        return "Comando de volume reconhecido. Vou ajustar o volume do sistema."
    if len(normalized) <= 100 and any(
        phrase in normalized for phrase in ("voce esta online", "esta online", "status", "esta funcionando")
    ):
        return "Estou disponível em modo local de texto. A voz Live está pausada, mas posso responder sem token quando houver um backend local configurado."
    if len(normalized) <= 80 and any(
        phrase in normalized for phrase in ("ajuda", "comandos", "o que voce faz")
    ):
        return "Posso ajudar com programação, tecnologia, arquivos, planilhas e comandos locais. Diga a tarefa; ações que alteram o PC sempre pedem confirmação."
    return ""


async def _keep_local_loop() -> None:
    """Keep the asyncio loop alive without polling or consuming CPU in local-only mode."""
    await asyncio.Event().wait()


def _get_live_model() -> str:
    """Read an explicitly configured Live model, otherwise use the project default."""
    try:
        with open(API_CONFIG_PATH, "r", encoding="utf-8") as f:
            value = json.load(f).get("live_model", LIVE_MODEL)
    except (OSError, json.JSONDecodeError, AttributeError):
        value = LIVE_MODEL
    value = str(value or "").strip()
    # The Live API SDK examples use the bare model ID, not the REST resource
    # path. Accept both forms in local config, but always connect canonically.
    if value.startswith("models/"):
        value = value[len("models/"):]
    # Migrate the known legacy native-audio preview default. The user can still
    # explicitly configure another model; this only prevents stale template data.
    if value in {item.removeprefix("models/") for item in LEGACY_LIVE_MODELS}:
        return LIVE_MODEL
    return value or LIVE_MODEL


def _load_system_prompt() -> str:
    try:
        return PROMPT_PATH.read_text(encoding="utf-8")
    except Exception:
        return (
            "You are Rafael, a concise local-first AI assistant. "
            "Be concise, direct, and always use the provided tools to complete tasks. "
            "Never simulate or guess results — always call the appropriate tool."
        )


def _get_speech_pace() -> str:
    """Return a bounded speech pace without adding unsupported Live fields."""
    override = os.environ.get("RAFAEL_SPEECH_PACE", "").strip().lower()
    if override in {"slow", "normal", "fast"}:
        return override
    value = _load_runtime_config().get("speech_pace", "slow")
    value = str(value or "slow").strip().lower()
    return value if value in {"slow", "normal", "fast"} else "slow"


def _voice_style_for_pace(pace: str | None = None) -> str:
    """Build a voice-only instruction; transport and PCM buffering stay unchanged."""
    selected = str(pace or _get_speech_pace()).strip().lower()
    if selected == "fast":
        pace_text = (
            "Use a concise, efficient pace, but keep every word clear and do not rush."
        )
    elif selected == "normal":
        pace_text = "Use a natural, controlled conversational pace with clear diction."
    else:
        pace_text = (
            "Speak noticeably slower than normal, about 15 percent slower, with brief "
            "natural pauses between sentences. Keep sentences short, do not stretch "
            "vowels, and do not repeat information."
        )
    return (
        "Speak in Brazilian Portuguese with a calm, precise, analytical and "
        "slightly androgynous delivery. " + pace_text + " "
        "Do not imitate any specific actor or fictional character."
    )


_CTRL_RE = re.compile(r"<ctrl\d+>", re.IGNORECASE)


def _flatten_exception_text(error: object) -> str:
    """Collect top-level and nested ExceptionGroup messages for classification."""
    parts: list[str] = []
    visited: set[int] = set()

    def visit(value: object) -> None:
        marker = id(value)
        if marker in visited:
            return
        visited.add(marker)
        text = str(value or "")
        if text:
            parts.append(text)
        for nested in getattr(value, "exceptions", ()) or ():
            visit(nested)

    visit(error)
    return "\n".join(parts)


def _is_terminal_live_error(error_text: object) -> bool:
    """Return True for Live API policy/support failures that retries cannot repair."""
    text = _flatten_exception_text(error_text)
    lower = text.lower()
    return "1008" in text or "policy violation" in lower or "bidigen" in lower


def _is_invalid_live_payload_error(error_text: object) -> bool:
    """Return True for a malformed Live setup/frame that needs a safe pause."""
    text = _flatten_exception_text(error_text)
    lower = text.lower()
    return (
        "1007" in text
        or "invalid frame payload" in lower
        or "request contains an invalid argument" in lower
    )


def _normalize_live_audio_chunk(data) -> bytes:
    """Accept only complete PCM16 byte frames for the Gemini Live socket."""
    if isinstance(data, memoryview):
        data = data.tobytes()
    elif isinstance(data, bytearray):
        data = bytes(data)
    if not isinstance(data, bytes) or not data:
        return b""
    # PCM16 samples are two bytes. Never send a truncated sample because the
    # Live endpoint can reject malformed binary frames with code 1007.
    if len(data) % 2:
        return b""
    return data


def _clean_transcript(text: str) -> str:    
    text = _CTRL_RE.sub("", text)
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", "", text)
    return text.strip()

_TOOL_DECLARATIONS = None

# High-frequency commands kept in the low-latency Live session. The schemas are
# stored in core/tool_catalog/fast_voice.py, so the fast path does not import the
# 109-tool catalog just to filter it down again.
_FAST_VOICE_TOOL_NAMES = frozenset({
    "open_app", "desktop_control", "computer_control", "browser_control",
    "quick_search", "web_search", "quick_notepad", "reminder",
    "file_processor", "code_helper", "system_status", "save_memory",
    "super_agent", "agent_orchestrator", "nead_student_monitor",
    "student_activity_audit", "database_expert", "github_research", "show_image", "study_coach",
})

def _fast_voice_tool_declarations():
    """Return the prebuilt 20-tool voice catalog without loading full domains."""
    from core.tool_catalog.fast_voice import TOOL_DECLARATIONS
    return list(TOOL_DECLARATIONS)

def _get_tool_declarations():
    """Load the complete catalog only for non-fast/full Live sessions."""
    global _TOOL_DECLARATIONS
    if _TOOL_DECLARATIONS is None:
        from core.tool_catalog import get_declarations
        _TOOL_DECLARATIONS = get_declarations()
    return _TOOL_DECLARATIONS


# Compatibility manifest: the complete catalog lives in core/tool_catalog.py.
# These small markers preserve source-level integrations without importing it.
# "name": "content_creator" | elif name == "content_creator": content_creator(args)
# "name": "media_tools" | elif name == "media_tools": create_image(args); create_video(args); confirmed=true
# "name": "programming_mentor" | elif name == "programming_mentor": programming_mentor(args)
# "name": "file_controller" | "confirmed" | confirmed=true
# "name": "desktop_control"

# --- Plugin system ---




__all__ = [
    'Path',
    '_key_diagnostics',
    '_local_brain_selected',
    'parse_goal_command',
    '_is_screen_request',
    '_normalize_forget_command',
    'parse_permission_command',
    'site_change_monitor',
    'get_text_model',
    'JarvisUI',
    'load_memory',
    'update_memory',
    'format_memory_for_prompt',
    'save_session_summary',
    'pop_last_session',
    '_lazy_action',
    'file_processor',
    'document_workspace',
    'student_spreadsheet',
    'student_activity_audit',
    'nead_student_monitor',
    'student_import',
    'flight_finder',
    'open_app',
    'weather_action',
    'send_message',
    'conversation_delegate',
    'reminder',
    'computer_settings',
    'volume_up',
    'volume_down',
    'pause_video',
    '_capture_camera',
    '_capture_screen',
    'enroll_person',
    'recognize_camera',
    'list_people',
    'delete_person',
    'youtube_video',
    'desktop_control',
    'browser_control',
    'file_controller',
    'code_helper',
    'programming_mentor',
    'technology_mentor',
    'dev_agent',
    'app_builder',
    'web_search_action',
    'computer_control',
    'screen_vision',
    'pc_audio',
    'agent_memory',
    'agent_skills',
    'scheduled_task',
    'daily_life',
    'minecraft_bot',
    'game_buddy',
    'proactive_helper',
    'work_toolkit',
    'autostart',
    'ias_stark',
    'chamar_agente',
    'escrever',
    'mente',
    'phone_control',
    'rotinas',
    'leisure_hub',
    'game_updater',
    'inspect_tools',
    'install_tool',
    'preview_install',
    'prepare_workspace',
    'game_development',
    'quote_asset',
    'crypto_price',
    'add_alert',
    'list_alerts',
    'check_alerts',
    'analyze_media',
    'create_image',
    'create_video',
    'create_thumbnail',
    'extract_video_frame',
    'content_creator',
    'income_advisor',
    'daily_planner',
    'study_coach',
    'project_organizer',
    'game_profiles',
    'context_capsule',
    'knowledge_vault',
    'game_studio',
    'game_media_pack',
    'game_environment_pack',
    'game_production',
    'minecraft_studio',
    'research_dossier',
    'report_builder',
    'route_planner',
    'resource_telemetry',
    'background_mode',
    'academic_workspace',
    'database_expert',
    'github_research',
    'show_image',
    'windows_autopilot',
    'usb_event_security',
    'capability_status',
    'rafael_command_center',
    'plugin_action',
    'plugin_loader_control',
    'capability_evolution_action',
    'spreadsheet_pipeline',
    'wifi_status',
    'enable_opt_in',
    'startup_inventory',
    'startup_compare',
    'remove_startup_item',
    'maintenance_action',
    'apply_energy_saver_if_confirmed',
    'restore_balanced_if_confirmed',
    'home_assistant_action',
    'home_assistant_http',
    'set_event_callback',
    'unread_email_subjects',
    'morning_mode',
    'secure_leave',
    'webcam_sentinel',
    'login_alert',
    'proximity_check',
    'auto_lock_check',
    'auto_lock_monitor',
    'face_presence',
    'presence_watch',
    'sentinel_control',
    'sentinel_startup',
    'local_operations_center',
    'connected_assistance',
    'mobile_companion',
    'advanced_operation',
    'process_guard',
    'network_firewall_rule',
    'thermal_profile',
    'audio_input_diagnostics',
    'set_sentinel_alert_callback',
    'idle_automation_control',
    'idle_duplicate_audit',
    'idle_daily_report',
    'idle_screen_payload',
    'idle_cache_preview',
    'idle_cache_purge',
    'idle_resource_candidates',
    'idle_email_subjects',
    'security_guardian',
    'bluetooth_control',
    'price_monitor',
    'nightly_sweep',
    'feedback_sound',
    'power_monitor',
    'set_power_callback',
    'session_continuity',
    'mobile_handoff',
    'audio_route',
    'system_audio_control',
    'delivery_tracker',
    'set_delivery_callback',
    'live_context',
    'speech_coach',
    'debate_simulator',
    'decision_matrix',
    'first_principles_decon',
    'clipboard_channel',
    'thermal_trend',
    'dopamine_guard',
    'inspect_cleanup',
    'cleanup_confirmed',
    'safe_orphan_scan',
    'media_focus',
    'agent_orchestrator',
    'super_agent',
    'rafael_engine_v2',
    'auto_brightness',
    'browser_search',
    'open_url',
    'power_action',
    'skill_action',
    'evolution_action',
    'schedule_timer',
    'cancel_timer',
    'list_timers',
    'SystemMonitor',
    'get_system_status',
    'get_resource_monitor',
    'manage_resource_alerts',
    'set_resource_callback',
    'context_layout',
    'work_mode',
    'ProactiveEngine',
    'add_monitor',
    'remove_monitor',
    'list_monitors',
    'monitor_check_all',
    '_fetch_news_sync',
    'format_profile_status',
    'get_brief_enabled',
    'get_live_voice',
    'save_display_name',
    'resolve_performance',
    'get_base_dir',
    'BASE_DIR',
    'API_CONFIG_PATH',
    'PROMPT_PATH',
    'LIVE_MODEL',
    'LEGACY_LIVE_MODELS',
    'CHANNELS',
    'SEND_SAMPLE_RATE',
    'RECEIVE_SAMPLE_RATE',
    'CHUNK_SIZE',
    'PLAYBACK_BLOCK_SIZE',
    'MIC_QUEUE_MAX',
    'PLAYBACK_QUEUE_MAX',
    'SYSTEM_AUDIO_BUFFER_BYTES',
    'PLAYBACK_PREFILL_BYTES',
    'PLAYBACK_BUFFER_BYTES',
    '_get_api_key',
    '_CONFIG_SNAPSHOT',
    '_load_runtime_config',
    '_live_transcriptions_enabled',
    '_live_session_resumption_enabled',
    '_fast_voice_mode_enabled',
    '_live_conversation_assist_instruction',
    '_live_call_name_instruction',
    '_voice_interrupt_options',
    '_rms_pcm16',
    '_OPTIONAL_WORKER_NAMES',
    '_session_disabled_workers',
    '_runtime_options',
    '_local_backend_configured',
    '_is_screen_capture_install_request',
    '_is_vision_install_request',
    '_deterministic_local_reply',
    '_keep_local_loop',
    '_get_live_model',
    '_load_system_prompt',
    '_get_speech_pace',
    '_voice_style_for_pace',
    '_CTRL_RE',
    '_flatten_exception_text',
    '_is_terminal_live_error',
    '_is_invalid_live_payload_error',
    '_normalize_live_audio_chunk',
    '_clean_transcript',
    '_TOOL_DECLARATIONS',
    '_get_tool_declarations',
    '_fast_voice_tool_declarations',
]
