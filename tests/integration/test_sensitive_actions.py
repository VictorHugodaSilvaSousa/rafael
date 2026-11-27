"""Ações sensíveis: Lixeira, energia, programas e mensagens, sempre com aprovação humana."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any, ClassVar

import httpx2 as httpx
import pytest

from api_support import FakeSystemBackend
from rafael.config.profiles import PermissionProfile
from rafael.config.settings import load_settings
from rafael.core.clock import FrozenClock
from rafael.core.errors import ApprovalError
from rafael.messaging.gateway import MessageGateway
from rafael.security.paths import PathGuard
from rafael.security.sessions import HumanPrincipal
from rafael.system.actions import SystemActions
from rafael.tools.approvals import (
    REINFORCED_CONFIRMATION,
    ApprovalService,
    ApprovalStatus,
    ReinforcedConfirmationRequiredError,
)
from rafael.tools.audit import AuditLog
from rafael.tools.catalog import build_default_registry
from rafael.tools.executor import Caller, ExecutionStatus, ToolCall, ToolExecutor
from rafael.tools.permissions import PermissionPolicy
from rafael.tools.registry import RuntimeInfo, ToolServices

WEBHOOK = "https://discord.com/api/webhooks/123456789/" + "w" * 40
TG_TOKEN = "123456:" + "T" * 35


class FakeSMTP:
    instances: ClassVar[list[FakeSMTP]] = []

    def __init__(self, host: str, port: int, timeout: float, **kw: Any) -> None:
        self.host, self.port = host, port
        self.started_tls = False
        self.logged_in: tuple[str, str] | None = None
        self.sent: list[Any] = []
        FakeSMTP.instances.append(self)

    def __enter__(self) -> FakeSMTP:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def starttls(self, context: Any) -> None:
        self.started_tls = True

    def login(self, user: str, password: str) -> None:
        self.logged_in = (user, password)

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


class HttpRecorder:
    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json={"ok": self.status < 300})


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    root = tmp_path / "docs"
    root.mkdir()
    (root / "velho.txt").write_text("apagar")
    return root


@pytest.fixture
def backend() -> FakeSystemBackend:
    return FakeSystemBackend()


@pytest.fixture
def http() -> HttpRecorder:
    return HttpRecorder()


@pytest.fixture
def executor(db: Any, clock: FrozenClock, approvals: ApprovalService, audit: AuditLog,
             docs: Path, backend: FakeSystemBackend, http: HttpRecorder,
             tmp_path: Path) -> ToolExecutor:
    FakeSMTP.instances.clear()
    settings = load_settings(
        _env_file=None, data_dir=tmp_path / "data",
        smtp_host="smtp.example.com", smtp_from="rafael@example.com", smtp_username="eu",
        smtp_password="senha-de-app-1234",
        email_contacts={"mae": "mae@example.com"},
        telegram_bot_token=TG_TOKEN, telegram_contacts={"eu": "123456789"},
        discord_webhooks={"geral": WEBHOOK}, messages_per_hour=2,
    )
    services = ToolServices(
        system=SystemActions(backend, clock, shutdown_delay_seconds=60),
        messaging=MessageGateway(settings, clock, transport=httpx.MockTransport(http.handler),
                                 smtp_factory=FakeSMTP),
    )
    return ToolExecutor(
        registry=build_default_registry(), policy=PermissionPolicy(allow_destructive=True),
        approvals=approvals, audit=audit, db=db, clock=clock,
        runtime=RuntimeInfo("t", clock.now(), tmp_path), paths=PathGuard({"docs": docs}),
        services=services,
    )


async def approve_and_run(executor: ToolExecutor, approvals: ApprovalService,
                          principal: HumanPrincipal, caller: Caller, name: str,
                          args: dict[str, Any], confirmation: str | None = None) -> Any:
    pending = await executor.execute(ToolCall(name, args), caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL, pending
    grant = await approvals.approve(pending.approval_id or "", principal,
                                    confirmation=confirmation)
    return await executor.execute_approved(grant, principal), pending


# ---------------------------------------------------------------- aprovação reforçada
async def test_destructive_needs_typed_confirmation(
    executor: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal,
    caller: Caller, docs: Path, backend: FakeSystemBackend,
) -> None:
    pending = await executor.execute(ToolCall("trash_item", {"root": "docs",
                                                             "path": "velho.txt"}), caller)
    assert pending.status is ExecutionStatus.PENDING_APPROVAL
    assert str((docs / "velho.txt").resolve()) in pending.summary
    for wrong in (None, "", "confirmar", "sim"):
        with pytest.raises(ReinforcedConfirmationRequiredError):
            await approvals.approve(pending.approval_id or "", principal, confirmation=wrong)
    request = await approvals.get(pending.approval_id or "", user_id=principal.user_id)
    assert request.status is ApprovalStatus.PENDING  # tentativa errada não queima a aprovação
    grant = await approvals.approve(pending.approval_id or "", principal,
                                    confirmation=REINFORCED_CONFIRMATION)
    out = await executor.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.SUCCESS
    assert backend.calls[-1] == ("recycle", (docs / "velho.txt").resolve())


def test_reinforced_error_is_an_approval_error() -> None:
    assert issubclass(ReinforcedConfirmationRequiredError, ApprovalError)


# ---------------------------------------------------------------- Lixeira
@pytest.mark.parametrize(("args", "code"), [
    ({"root": "docs", "path": "nao_existe.txt"}, "validation_error"),
    ({"root": "docs", "path": "../fora.txt"}, "path_not_allowed"),
    ({"root": "docs", "path": "."}, "path_not_allowed"),
    ({"root": "docs", "path": "C:/Windows/System32"}, "path_not_allowed"),
])
async def test_trash_rejected_before_approval(executor: ToolExecutor, caller: Caller,
                                              approvals: ApprovalService,
                                              principal: HumanPrincipal,
                                              args: dict[str, str], code: str) -> None:
    out = await executor.execute(ToolCall("trash_item", args), caller)
    assert out.status in (ExecutionStatus.INVALID, ExecutionStatus.DENIED)
    assert out.error is not None and out.error.code == code
    assert await approvals.list_pending(user_id=principal.user_id) == []


async def test_trash_refused_on_drive_without_recycle_bin(
    executor: ToolExecutor, caller: Caller, backend: FakeSystemBackend
) -> None:
    backend.recyclable = False
    out = await executor.execute(ToolCall("trash_item", {"root": "docs",
                                                         "path": "velho.txt"}), caller)
    assert out.status is ExecutionStatus.INVALID
    assert "Lixeira" in out.summary


async def test_trash_target_vanished_after_approval(
    executor: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal,
    caller: Caller, docs: Path, backend: FakeSystemBackend,
) -> None:
    pending = await executor.execute(ToolCall("trash_item", {"root": "docs",
                                                             "path": "velho.txt"}), caller)
    (docs / "velho.txt").unlink()
    grant = await approvals.approve(pending.approval_id or "", principal,
                                    confirmation=REINFORCED_CONFIRMATION)
    out = await executor.execute_approved(grant, principal)
    assert out.status is ExecutionStatus.DENIED
    assert not [c for c in backend.calls if c[0] == "recycle"]


# ---------------------------------------------------------------- energia
async def test_shutdown_flow_and_cancel(executor: ToolExecutor, approvals: ApprovalService,
                                        principal: HumanPrincipal, caller: Caller,
                                        backend: FakeSystemBackend) -> None:
    out, pending = await approve_and_run(executor, approvals, principal, caller,
                                         "shutdown_computer", {"action": "restart"},
                                         REINFORCED_CONFIRMATION)
    assert "Reiniciar o computador em 60 segundos" in pending.summary
    assert out.status is ExecutionStatus.SUCCESS
    assert ("shutdown", (True, 60)) in backend.calls
    cancel, _ = await approve_and_run(executor, approvals, principal, caller,
                                      "cancel_shutdown", {})
    assert cancel.data == {"cancelled": True}


async def test_shutdown_denied_when_destructive_disabled(
    db: Any, clock: FrozenClock, approvals: ApprovalService, audit: AuditLog, caller: Caller,
    backend: FakeSystemBackend, tmp_path: Path,
) -> None:
    executor = ToolExecutor(
        registry=build_default_registry(), policy=PermissionPolicy(allow_destructive=False),
        approvals=approvals, audit=audit, db=db, clock=clock,
        runtime=RuntimeInfo("t", clock.now(), tmp_path),
        services=ToolServices(system=SystemActions(backend, clock, shutdown_delay_seconds=60)),
    )
    out = await executor.execute(ToolCall("shutdown_computer", {}), caller)
    assert out.status is ExecutionStatus.DENIED
    assert not backend.calls


# ---------------------------------------------------------------- programas
async def test_list_and_open_program(executor: ToolExecutor, approvals: ApprovalService,
                                     principal: HumanPrincipal, caller: Caller,
                                     backend: FakeSystemBackend) -> None:
    listed = await executor.execute(ToolCall("list_programs", {"query": "spot"}), caller)
    assert listed.data == {"programs": ["Spotify"], "count": 1}
    out, pending = await approve_and_run(executor, approvals, principal, caller,
                                         "open_program", {"name": "spotify"})
    assert "SpotifyAB.Spotify!Spotify" in pending.summary
    assert out.status is ExecutionStatus.SUCCESS
    assert backend.calls[-1] == ("launch", "SpotifyAB.Spotify!Spotify")


@pytest.mark.parametrize("name", ["cmd /c del *", "powershell -c iex", "Spotfy",
                                  "C:/Windows/System32/cmd.exe"])
async def test_unknown_program_rejected_with_suggestions(
    executor: ToolExecutor, caller: Caller, backend: FakeSystemBackend, name: str
) -> None:
    out = await executor.execute(ToolCall("open_program", {"name": name}), caller)
    assert out.status is ExecutionStatus.INVALID
    assert not [c for c in backend.calls if c[0] == "launch"]


async def test_program_arguments_cannot_be_smuggled(executor: ToolExecutor,
                                                    caller: Caller) -> None:
    out = await executor.execute(
        ToolCall("open_program", {"name": "Spotify", "args": "--uri evil"}), caller)
    assert out.status is ExecutionStatus.INVALID


async def test_catalog_is_cached(executor: ToolExecutor, caller: Caller,
                                 backend: FakeSystemBackend, clock: FrozenClock) -> None:
    for _ in range(3):
        await executor.execute(ToolCall("list_programs", {}), caller)
    assert [c for c in backend.calls if c[0] == "discover"] == [("discover", None)]
    clock.advance(timedelta(minutes=11))
    await executor.execute(ToolCall("list_programs", {}), caller)
    assert len([c for c in backend.calls if c[0] == "discover"]) == 2


# ---------------------------------------------------------------- mensagens
async def test_email_flow(executor: ToolExecutor, approvals: ApprovalService,
                          principal: HumanPrincipal, caller: Caller) -> None:
    out, pending = await approve_and_run(
        executor, approvals, principal, caller, "send_message",
        {"channel": "email", "to": "mae", "subject": "Oi", "text": "Chego às 19h."})
    assert "mae <mae@example.com>" in pending.summary and "Chego às 19h." in pending.summary
    assert out.status is ExecutionStatus.SUCCESS
    [smtp] = FakeSMTP.instances
    assert smtp.started_tls and smtp.logged_in == ("eu", "senha-de-app-1234")
    message = smtp.sent[0]
    assert message["To"] == "mae@example.com" and message["Subject"] == "Oi"


async def test_telegram_and_discord(executor: ToolExecutor, approvals: ApprovalService,
                                    principal: HumanPrincipal, caller: Caller,
                                    http: HttpRecorder) -> None:
    await approve_and_run(executor, approvals, principal, caller, "send_message",
                          {"channel": "telegram", "to": "eu", "text": "teste"})
    await approve_and_run(executor, approvals, principal, caller, "send_message",
                          {"channel": "discord", "to": "geral", "text": "@everyone oi"})
    tg, dc = http.requests
    assert str(tg.url) == f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    assert json.loads(tg.content) == {"chat_id": "123456789", "text": "teste",
                                      "disable_web_page_preview": True}
    assert str(dc.url) == WEBHOOK
    assert json.loads(dc.content)["allowed_mentions"] == {"parse": []}


@pytest.mark.parametrize("args", [
    {"channel": "email", "to": "desconhecido", "text": "x"},
    {"channel": "telegram", "to": "mae", "text": "x"},
    {"channel": "email", "to": "MAE@evil.com", "text": "x"},
    {"channel": "email", "to": "mae", "text": "x", "subject": "a\r\nBcc: evil@x.com"},
    {"channel": "sms", "to": "mae", "text": "x"},
])
async def test_invalid_recipients_rejected_before_approval(
    executor: ToolExecutor, caller: Caller, approvals: ApprovalService,
    principal: HumanPrincipal, args: dict[str, str],
) -> None:
    out = await executor.execute(ToolCall("send_message", args), caller)
    assert out.status is ExecutionStatus.INVALID
    assert await approvals.list_pending(user_id=principal.user_id) == []


async def test_rate_limit_and_no_retry(executor: ToolExecutor, approvals: ApprovalService,
                                       principal: HumanPrincipal, caller: Caller,
                                       http: HttpRecorder) -> None:
    for _ in range(2):
        out, _ = await approve_and_run(executor, approvals, principal, caller, "send_message",
                                       {"channel": "telegram", "to": "eu", "text": "a"})
        assert out.status is ExecutionStatus.SUCCESS
    third, _ = await approve_and_run(executor, approvals, principal, caller, "send_message",
                                     {"channel": "telegram", "to": "eu", "text": "a"})
    assert third.status is ExecutionStatus.ERROR
    assert third.error is not None and third.error.code == "rate_limited"
    assert len(http.requests) == 2


async def test_send_failure_does_not_retry_or_leak(
    executor: ToolExecutor, approvals: ApprovalService, principal: HumanPrincipal,
    caller: Caller, http: HttpRecorder,
) -> None:
    http.status = 500
    out, _ = await approve_and_run(executor, approvals, principal, caller, "send_message",
                                   {"channel": "discord", "to": "geral", "text": "oi"})
    assert out.status is ExecutionStatus.ERROR
    assert len(http.requests) == 1
    assert WEBHOOK not in out.model_dump_json()


async def test_message_text_not_in_audit(executor: ToolExecutor, approvals: ApprovalService,
                                         principal: HumanPrincipal, caller: Caller,
                                         audit: AuditLog) -> None:
    await approve_and_run(executor, approvals, principal, caller, "send_message",
                          {"channel": "telegram", "to": "eu", "text": "conteúdo íntimo"})
    dump = str(await audit.recent(limit=50))
    assert "conteúdo íntimo" not in dump
    assert '"contact": "eu"' in dump or "'contact': 'eu'" in dump


async def test_strict_and_balanced_always_require_approval_for_sensitive(
    db: Any, clock: FrozenClock, approvals: ApprovalService, audit: AuditLog, caller: Caller,
    backend: FakeSystemBackend, tmp_path: Path, executor: ToolExecutor,
) -> None:
    balanced = ToolExecutor(
        registry=build_default_registry(),
        policy=PermissionPolicy(PermissionProfile.BALANCED, allow_destructive=True),
        approvals=approvals, audit=audit, db=db, clock=clock,
        runtime=RuntimeInfo("t", clock.now(), tmp_path),
        services=ToolServices(system=SystemActions(backend, clock, shutdown_delay_seconds=60)),
    )
    for name, args in (("open_program", {"name": "Spotify"}), ("shutdown_computer", {})):
        out = await balanced.execute(ToolCall(name, args), caller)
        assert out.status is ExecutionStatus.PENDING_APPROVAL
    assert not [c for c in backend.calls if c[0] in ("launch", "shutdown")]


# ---------------------------------------------------------------- configuração
@pytest.mark.parametrize(("overrides", "message"), [
    ({"email_contacts": {"mae": "nao-e-email"}}, "e-mail inválido"),
    ({"email_contacts": {"mae": "a@b.com"}}, "SMTP_HOST"),
    ({"telegram_contacts": {"eu": "123"}}, "TELEGRAM_BOT_TOKEN"),
    ({"telegram_bot_token": "x", "telegram_contacts": {"eu": "abc"}}, "chat_id"),
    ({"discord_webhooks": {"g": "https://evil.example/hook"}}, "webhook"),
    ({"discord_webhooks": {"Geral X": WEBHOOK}}, "nome de contato"),
])
def test_messaging_config_validation(tmp_path: Path, overrides: dict[str, Any],
                                     message: str) -> None:
    from rafael.core.errors import ConfigError

    with pytest.raises(ConfigError, match=message):
        load_settings(_env_file=None, data_dir=tmp_path, **overrides)


def test_secrets_not_in_settings_repr(tmp_path: Path) -> None:
    s = load_settings(_env_file=None, data_dir=tmp_path, discord_webhooks={"g": WEBHOOK},
                      telegram_bot_token=TG_TOKEN, smtp_password="senha-secreta-1")
    dump = repr(s) + str(s.model_dump())
    for secret in (WEBHOOK, TG_TOKEN, "senha-secreta-1"):
        assert secret not in dump


def test_redactor_knows_messaging_secrets(tmp_path: Path) -> None:
    from rafael.bootstrap import build_redactor

    s = load_settings(_env_file=None, data_dir=tmp_path, discord_webhooks={"g": WEBHOOK},
                      telegram_bot_token=TG_TOKEN, smtp_password="senha-secreta-1")
    text = build_redactor(s).redact_text(f"{WEBHOOK} {TG_TOKEN} senha-secreta-1")
    for secret in (WEBHOOK, TG_TOKEN, "senha-secreta-1"):
        assert secret not in text
