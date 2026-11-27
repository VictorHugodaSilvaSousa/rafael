"""Composição da aplicação: cria os serviços e registra os componentes no lifecycle.

Não há estado global de usuário: tudo vive no ``AppContext`` criado aqui.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlsplit

from rafael import __version__
from rafael.config.settings import Settings, is_loopback
from rafael.core.clock import Clock, SystemClock
from rafael.core.errors import ConfigError, RafaelError
from rafael.core.events import EventBus
from rafael.core.lifecycle import Lifecycle
from rafael.core.logging import configure_logging, get_logger
from rafael.core.metrics import Metrics
from rafael.core.supervisor import TaskSupervisor
from rafael.llm.base import LLMProvider
from rafael.llm.mock_provider import MockProvider
from rafael.llm.openai_compatible import OpenAICompatibleProvider
from rafael.llm.router import LLMRouter
from rafael.memory.context import MemoryContext
from rafael.memory.repository import ChatHistoryRepository, MemoryRepository
from rafael.memory.retention import RetentionJob
from rafael.messaging.gateway import MessageGateway
from rafael.security.paths import PathGuard
from rafael.security.redaction import Redactor
from rafael.security.sessions import SessionService
from rafael.services.chat import ChatService
from rafael.services.reminder_scheduler import ReminderScheduler
from rafael.storage.database import Database
from rafael.storage.migrations import migrate
from rafael.system.actions import SystemActions, SystemBackend, WindowsBackend
from rafael.tools.approvals import ApprovalService
from rafael.tools.audit import AuditLog
from rafael.tools.catalog import build_default_registry
from rafael.tools.executor import ToolExecutor
from rafael.tools.permissions import PermissionPolicy
from rafael.tools.registry import RuntimeInfo, ToolRegistry, ToolServices
from rafael.voice.base import SpeechToText
from rafael.voice.profiles import VoiceProfileRepository
from rafael.voice.service import VoiceService
from rafael.voice.stt_whisper import WhisperSTT
from rafael.voice.voicestudio import VoiceStudioClient

log = get_logger(__name__)


class _MigrationRunner:
    name = "migrations"

    def __init__(self, db: Database) -> None:
        self._db = db

    async def start(self) -> None:
        await migrate(self._db)

    async def stop(self) -> None:
        return None


@dataclass(frozen=True, slots=True)
class AppContext:
    settings: Settings
    clock: Clock
    redactor: Redactor
    lifecycle: Lifecycle
    db: Database
    supervisor: TaskSupervisor
    sessions: SessionService
    audit: AuditLog
    approvals: ApprovalService
    policy: PermissionPolicy
    registry: ToolRegistry
    executor: ToolExecutor
    events: EventBus
    metrics: Metrics
    chat: ChatService
    reminders: ReminderScheduler
    llm: LLMRouter
    memory: MemoryRepository
    chat_history: ChatHistoryRepository
    services: ToolServices
    voice: VoiceService | None


def provider_is_remote(settings: Settings) -> bool:
    """O texto sai desta máquina? (decide se a memória pode ir junto)."""
    if settings.llm_provider == "mock":
        return False
    host = urlsplit(settings.effective_llm_base_url or "").hostname or ""
    return not is_loopback(host)


def build_provider(settings: Settings, clock: Clock) -> LLMRouter:
    if settings.llm_provider == "mock":
        return LLMRouter([MockProvider(clock)])
    base_url = settings.effective_llm_base_url
    model = settings.effective_llm_model
    if not base_url or not model:
        raise ConfigError(
            "llm_base_url/llm_model ausentes",
            public_message="Para RAFAEL_LLM_PROVIDER=openai_compatible defina "
            "RAFAEL_LLM_BASE_URL e RAFAEL_LLM_MODEL.",
        )
    providers: list[LLMProvider] = [OpenAICompatibleProvider(
        base_url=base_url,
        model=model,
        api_key=settings.llm_api_key,
        timeout_seconds=settings.llm_request_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )]
    if settings.llm_fallback == "mock":
        providers.append(MockProvider(clock))
    return LLMRouter(providers)


def build_redactor(settings: Settings) -> Redactor:
    redactor = Redactor()
    redactor.register_secret(settings.llm_api_key)
    redactor.register_secret(settings.smtp_password)
    redactor.register_secret(settings.telegram_bot_token)
    for webhook in settings.discord_webhooks.values():
        redactor.register_secret(webhook)
    return redactor


def build_services(settings: Settings, clock: Clock,
                   system_backend: SystemBackend | None = None) -> ToolServices:
    if not settings.sensitive_actions_enabled:
        return ToolServices()
    return ToolServices(
        system=SystemActions(system_backend or WindowsBackend(), clock,
                             shutdown_delay_seconds=settings.shutdown_delay_seconds),
        messaging=MessageGateway(settings, clock),
    )


def build_path_guard(settings: Settings) -> PathGuard | None:
    if not settings.file_roots:
        return None
    try:
        return PathGuard(settings.file_roots)
    except (OSError, ValueError) as exc:
        raise ConfigError(
            f"RAFAEL_FILE_ROOTS inválido: {type(exc).__name__}",
            public_message="Uma das pastas em RAFAEL_FILE_ROOTS não existe ou não é diretório.",
        ) from exc


class _VoiceWarmup:
    """Carrega o modelo de fala em segundo plano ao iniciar (falha não derruba o Rafael)."""

    name = "voice_warmup"

    def __init__(self, voice: VoiceService, supervisor: TaskSupervisor) -> None:
        self._voice = voice
        self._supervisor = supervisor

    async def start(self) -> None:
        async def warm() -> None:
            try:
                await self._voice.warmup()
            except RafaelError as exc:
                log.warning("voice_warmup_failed", error_code=exc.code)

        self._supervisor.spawn(self.name, warm)

    async def stop(self) -> None:
        return None


def build_voice(settings: Settings, clock: Clock, db: Database, chat: ChatService,
                metrics: Metrics, stt: SpeechToText | None = None) -> VoiceService | None:
    if not settings.voice_enabled:
        return None
    if stt is None and WhisperSTT.installed():
        stt = WhisperSTT(model_size=settings.stt_model, language=settings.stt_language,
                         cpu_threads=settings.stt_threads)
    return VoiceService(stt=stt, chat=chat, profiles=VoiceProfileRepository(db, clock),
                        voicestudio=VoiceStudioClient(settings.voicestudio_url),
                        metrics=metrics)


def build_context(
    settings: Settings, *, clock: Clock | None = None, configure_logs: bool = True,
    system_backend: SystemBackend | None = None, stt: SpeechToText | None = None,
) -> AppContext:
    clock = clock or SystemClock()
    redactor = build_redactor(settings)
    if configure_logs:
        configure_logging(level=settings.log_level, redactor=redactor)

    db = Database(settings.database_path)
    supervisor = TaskSupervisor()
    audit = AuditLog(db, clock, redactor)
    lifecycle = Lifecycle()
    lifecycle.add(db)
    lifecycle.add(_MigrationRunner(db))
    lifecycle.add(supervisor)

    approvals = ApprovalService(db, clock, audit, timedelta(seconds=settings.approval_ttl_seconds))
    policy = PermissionPolicy(settings.permission_profile,
                              allow_destructive=settings.sensitive_actions_enabled)
    registry = build_default_registry(sensitive_actions=settings.sensitive_actions_enabled)
    services = build_services(settings, clock, system_backend)
    executor = ToolExecutor(
        registry=registry,
        policy=policy,
        approvals=approvals,
        audit=audit,
        db=db,
        clock=clock,
        runtime=RuntimeInfo(__version__, clock.now(), settings.data_dir),
        paths=build_path_guard(settings),
        services=services,
    )
    events = EventBus(clock)
    llm = build_provider(settings, clock)
    memory = MemoryRepository(db, clock)
    chat_history = ChatHistoryRepository(db, clock)
    chat = ChatService(
        provider=llm,
        executor=executor,
        registry=registry,
        events=events,
        clock=clock,
        max_steps=settings.chat_max_steps,
        llm_timeout_seconds=settings.llm_timeout_seconds,
        memory=MemoryContext(memory, provider_is_remote=provider_is_remote(settings)),
        history=chat_history,
    )
    reminders = ReminderScheduler(db=db, clock=clock, events=events, supervisor=supervisor)
    lifecycle.add(reminders)
    lifecycle.add(RetentionJob(db=db, clock=clock, supervisor=supervisor,
                               chat_retention_days=settings.chat_retention_days))
    metrics = Metrics()
    voice = build_voice(settings, clock, db, chat, metrics, stt)
    if voice is not None and settings.stt_preload:
        lifecycle.add(_VoiceWarmup(voice, supervisor))

    return AppContext(
        settings=settings,
        clock=clock,
        redactor=redactor,
        lifecycle=lifecycle,
        db=db,
        supervisor=supervisor,
        sessions=SessionService(db, clock, timedelta(minutes=settings.session_ttl_minutes)),
        audit=audit,
        approvals=approvals,
        policy=policy,
        registry=registry,
        executor=executor,
        events=events,
        metrics=metrics,
        chat=chat,
        reminders=reminders,
        llm=llm,
        memory=memory,
        chat_history=chat_history,
        services=services,
        voice=voice,
    )
