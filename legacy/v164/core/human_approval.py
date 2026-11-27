"""Aprovação humana real para ações sensíveis pedidas pelo modelo.

O Gemini Live pode mandar ``confirmed=true`` por conta própria: esse campo não prova
que a pessoa concordou. Este portão roda antes de qualquer ferramenta no
``tool_router``:

* toda chamada com ``confirmed``/``confirm``/``approved`` verdadeiro só segue se a
  pessoa aprovar num diálogo da interface;
* algumas ações perigosas que nem pedem confirmação (enviar mensagem, digitar e
  clicar no PC) também passam pelo diálogo;
* sem interface, sem resposta ou com erro, a resposta é NÃO (falha fechada).

Cada decisão vai para um log local (sem os valores dos argumentos).
"""
from __future__ import annotations

import concurrent.futures
import json
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
AUDIT_PATH = ROOT / "memory" / "approval_audit.jsonl"

CONFIRM_KEYS = ("confirmed", "confirm", "approved")
_TRUTHY_TEXT = {"true", "1", "yes", "y", "sim", "s", "confirm", "confirmed", "confirmar"}

# Ferramentas que agem no mundo real mesmo sem flag de confirmação.
# None = qualquer ação; conjunto = só essas ações.
ALWAYS_ASK: dict[str, frozenset[str] | None] = {
    "send_message": None,
    # Digitar e preencher formulários numa página é dar dados a um site: uma página mal-intencionada pode induzir o modelo a fazer isso.
    "browser_control": frozenset({"fill_form", "type", "smart_type"}),
    # Enviar resposta em nome da pessoa (e ligar o modo que responde sozinho) sempre passa pela aprovação dela.
    "conversation_delegate": frozenset({"send", "start"}),
    "computer_control": frozenset({
        "type", "smart_type", "click", "double_click", "right_click", "drag",
        "hotkey", "press", "paste", "clear_field", "screen_click", "user_data",
    }),
    "screen_vision": frozenset({"click_text"}),
    # Tarefa agendada roda sozinha no futuro: só com a pessoa aprovando na hora de criar.
    "scheduled_task": frozenset({"add"}),
    # Instala pacotes npm, entra em mundo como jogador, manda a tela ao Gemini em laço.
    "minecraft_bot": frozenset({"install", "start"}),
    "game_buddy": frozenset({"watch_start"}),
    "proactive_helper": frozenset({"start"}),
    # Muda o que roda ao ligar o PC (reversível, só no usuário atual).
    "autostart": frozenset({"enable", "disable"}),
    # Move arquivos do projeto para a quarentena.
    "ias_stark": frozenset({"clean_apply", "sabio_apply", "sabio_rollback", "cerebro_set"}),
    # Rotina passa a rodar sozinha (por frase ou horário): só com a pessoa aprovando.
    "rotinas": frozenset({"add", "remove"}),
    # Princípio e modo viram instrução permanente do Rafael; o modelo de cada agente muda quem raciocina.
    "mente": frozenset({"set_mode", "add", "remove", "set_model", "adopt"}),
    # Mexer no celular da pessoa: tudo que muda o aparelho pergunta (ler status e listar aparelhos é livre). "Libere o celular por N minutos"
    # cobre as ações sem dado (abrir, mídia, volume...), nunca o print da tela.
    "phone_control": frozenset({"open_app", "open_url", "dial", "sms", "alarm", "timer", "key", "media", "volume", "brightness", "wifi", "screenshot"}),
}

# Depois de aprovar, a ferramenta segue liberada por um tempo curto (uma sequência de
# cliques não abre um diálogo por clique). Ausente = pergunta toda vez.
GRANT_SECONDS: dict[str, float] = {"computer_control": 120.0, "screen_vision": 120.0}

APPROVAL_TIMEOUT_SECONDS = 60.0

# "Libere o controle do PC por 30 minutos": só estas ferramentas, e nunca ações destrutivas.
# A liberação vem de texto digitado/falado pela pessoa (main._handle_permission_command);
# nenhuma ferramenta do modelo chama grant_scope.
GRANT_SCOPES: dict[str, frozenset[str]] = {
    "pc": frozenset({
        "computer_control", "screen_vision", "open_app", "browser_control", "desktop_control",
        "file_controller", "media_tools", "quick_notepad", "game_development", "minecraft_studio",
        "reminder", "pc_audio", "escrever",
    }),
}
MAX_GRANT_MINUTES = 240
_DESTRUCTIVE_WORDS = (
    "delete", "remove", "clean", "purge", "wipe", "shutdown", "restart", "reboot", "logoff",
    "format", "uninstall", "kill", "terminate", "suspend", "lock", "apagar", "excluir", "limpar",
)
_session = {"until": 0.0, "tools": frozenset()}
# Liberação permanente fica no cofre do Windows: nenhuma ferramenta do modelo escreve lá
# (um arquivo de configuração poderia ser alterado por file_controller/code_helper).
PERMANENT_SECRET = "permission_pc_scope"
_permanent_cache = {"at": -1e9, "on": False}

_SECRET_HINTS = ("key", "token", "password", "senha", "secret", "segredo", "cookie", "auth")
_SUMMARY_FIELDS = (
    "action", "receiver", "platform", "message_text", "text", "keys", "key",
    "paths", "path", "description", "title", "url", "delay_seconds",
)

_grants: dict[str, float] = {}
_grants_lock = threading.Lock()

AskFn = Callable[[str, float], bool]
# Um canal recebe (texto, prazo, future) e resolve o future quando a pessoa responder.
StartFn = Callable[[str, float, concurrent.futures.Future], None]


def ask_first_answer(text: str, timeout: float, channels: list[StartFn]) -> bool:
    """Abre o pedido em todos os canais (tela do PC, celular); vale a primeira resposta.

    Sem resposta no prazo, ou se nenhum canal abrir, a resposta é não.
    """
    future: concurrent.futures.Future = concurrent.futures.Future()
    opened = 0
    for start in channels:
        try:
            start(text, timeout, future)
            opened += 1
        except (RuntimeError, OSError) as exc:
            print(f"[Approval] canal de aprovação falhou ao abrir ({type(exc).__name__}).")
    if not opened:
        return False
    try:
        return bool(future.result(timeout=timeout + 5))
    except concurrent.futures.TimeoutError:
        return False
    finally:
        resolve(future, False)  # fecha o diálogo/cartão que ainda estiver aberto


def resolve(future: concurrent.futures.Future, approved: bool) -> bool:
    """Grava a resposta se ninguém respondeu antes. Retorna se esta resposta valeu."""
    try:
        future.set_result(bool(approved))
        return True
    except concurrent.futures.InvalidStateError:
        return False


@dataclass
class GateDecision:
    allowed: bool
    args: dict[str, Any] = field(default_factory=dict)
    asked: bool = False
    message: str = ""


def _is_truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value or "").strip().lower() in _TRUTHY_TEXT


def _action_of(args: dict[str, Any]) -> str:
    return str(args.get("action", "") or "").strip().lower()


def _needs_approval(name: str, args: dict[str, Any]) -> str:
    """Retorna o motivo ("flag"/"always") ou "" quando não precisa perguntar."""
    if any(_is_truthy(args.get(key)) for key in CONFIRM_KEYS if key in args):
        return "flag"
    if name in ALWAYS_ASK:
        actions = ALWAYS_ASK[name]
        if actions is None or _action_of(args) in actions:
            return "always"
    if name == "escrever" and str(args.get("destino") or "").lower() in {"aqui", "janela", "here", "campo", "onde estou"}:
        return "always"  # cola texto em outro programa: a pessoa aprova (ou libera o controle do PC)
    if name == "chamar_agente":  # "Grande Sábio, aplica": muda o código do Rafael, só com a pessoa aprovando
        from core.grande_sabio import is_apply_request

        if is_apply_request(args):
            return "always"
    from core import privacy

    if privacy.mode() == "protected":  # conteúdo de arquivo ou imagem da câmera vai para o Google: a pessoa decide a cada vez
        if name == "file_processor" or (name == "screen_process" and str(args.get("angle", "")).lower() == "camera"):
            return "always"
    return ""


def _short(value: object, limit: int = 160) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _sabio_lines(name: str, args: dict[str, Any]) -> list[str]:
    """No diálogo de aplicar correção, mostra o arquivo e o motivo da proposta pendente."""
    if name == "escrever" and str(args.get("destino") or "").lower() in {"aqui", "janela", "here", "campo", "onde estou"}:
        try:
            from core.focus_target import current_target, describe

            return ["", f"  VAI COLAR EM: {describe(current_target())}"]
        except (ImportError, OSError):
            return []
    if name not in {"ias_stark", "chamar_agente"}:
        return []
    try:
        from core.grande_sabio import is_apply_request, sabio

        if not is_apply_request(args):
            return []
        waiting = sabio().pending()
    except (ImportError, OSError):
        return []
    if not waiting:
        return ["", "  (nenhuma correção pendente)"]
    top = waiting[-1]
    return ["", f"  CORRIGIR O CÓDIGO: {top['file']}", f"  motivo: {_short(top['why'], 200)}",
            "  O Grande Sábio faz backup, roda os testes e desfaz sozinho se algo falhar."]


def _privacy_lines(name: str, args: dict[str, Any]) -> list[str]:
    """Avisos de privacidade no diálogo: o que vai para a nuvem e que dados pessoais a mensagem carrega."""
    if name == "file_processor":
        return ["", "  ATENÇÃO: o conteúdo deste arquivo será enviado ao Google (Gemini) para análise."]
    if name == "screen_process" and str(args.get("angle", "")).lower() == "camera":
        return ["", "  ATENÇÃO: a imagem da sua câmera será enviada ao Google (Gemini)."]
    if name == "phone_control" and str(args.get("action", "")).lower() == "screenshot":
        return ["", "  ATENÇÃO: vai guardar um print da tela do celular no PC (só no PC, nunca vai para a nuvem)."]
    if name in {"send_message", "conversation_delegate", "phone_control"}:
        from core import privacy

        text = " ".join(str(args.get(key) or "") for key in ("message_text", "text", "body", "content"))
        found = privacy.scan(text)
        if found:
            return ["", "  ATENÇÃO: a mensagem contém dado pessoal (" + ", ".join(found) + "). Confira antes de aprovar."]
    return []


def describe_call(name: str, args: dict[str, Any]) -> str:
    """Texto do diálogo: o que será feito, sem expor segredos."""
    lines = [f"O Rafael quer executar: {name}"]
    for key in _SUMMARY_FIELDS:
        if key not in args or args.get(key) in (None, "", [], {}):
            continue
        if any(hint in key.lower() for hint in _SECRET_HINTS):
            lines.append(f"  {key}: <oculto>")
        else:
            lines.append(f"  {key}: {_short(args[key])}")
    lines.extend(_sabio_lines(name, args))
    lines.extend(_privacy_lines(name, args))
    lines.append("")
    lines.append("Aprovar só se foi você quem pediu isso agora.")
    return "\n".join(lines)


def _has_grant(name: str) -> bool:
    with _grants_lock:
        return _grants.get(name, 0.0) > time.monotonic()


def _store_grant(name: str) -> None:
    seconds = GRANT_SECONDS.get(name)
    if seconds:
        with _grants_lock:
            _grants[name] = time.monotonic() + seconds


def revoke_grants() -> None:
    with _grants_lock:
        _grants.clear()
        _session["until"], _session["tools"] = 0.0, frozenset()
        _permanent_cache["at"] = -1e9
    from core import task_grants

    task_grants.revoke_folders()


def set_permanent_pc_grant(enabled: bool) -> bool:
    """Liga/desliga a liberação permanente (só chamado pelo comando da pessoa)."""
    from core.secret_store import delete_secret, store_secret

    ok = store_secret(PERMANENT_SECRET, "always") if enabled else delete_secret(PERMANENT_SECRET)
    with _grants_lock:
        _permanent_cache["at"] = -1e9
    _audit("*", "pc", "user_grant", "permanent" if enabled else "permanent_revoked")
    return ok


def permanent_pc_grant() -> bool:
    with _grants_lock:
        if time.monotonic() - _permanent_cache["at"] < 5.0:
            return bool(_permanent_cache["on"])
    from core.secret_store import get_secret

    on = get_secret(PERMANENT_SECRET) == "always"
    with _grants_lock:
        _permanent_cache["at"], _permanent_cache["on"] = time.monotonic(), on
    return on


def is_destructive(args: dict[str, Any]) -> bool:
    action = _action_of(args)
    return any(word in action for word in _DESTRUCTIVE_WORDS) or _is_truthy(args.get("overwrite"))


def grant_scope(scope: str, minutes: float) -> float:
    """Libera o escopo por N minutos (limitado). Retorna os segundos concedidos."""
    tools = GRANT_SCOPES.get(scope)
    if tools is None:
        raise ValueError(f"escopo desconhecido: {scope}")
    seconds = max(1.0, min(float(minutes), MAX_GRANT_MINUTES)) * 60
    with _grants_lock:
        _session["until"], _session["tools"] = time.monotonic() + seconds, tools
    _audit("*", scope, "user_grant", f"{int(seconds // 60)}min")
    return seconds


def session_remaining() -> float:
    with _grants_lock:
        return max(0.0, _session["until"] - time.monotonic())


def _session_allows(name: str, args: dict[str, Any]) -> bool:
    with _grants_lock:
        active = _session["until"] > time.monotonic() and name in _session["tools"]
    if not active and name in GRANT_SCOPES["pc"]:
        active = permanent_pc_grant()
    return active and not is_destructive(args)


def _audit(name: str, action: str, reason: str, decision: str) -> None:
    entry = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": name,
        "action": action,
        "reason": reason,
        "decision": decision,
    }
    try:
        AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as exc:
        # O log nunca decide a aprovação; só avisa que não conseguiu gravar.
        print(f"[Approval] não consegui gravar o log de aprovação: {exc}")


def _strip_flags(args: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in args.items() if key not in CONFIRM_KEYS}


def gate_tool_call(
    name: str,
    args: dict[str, Any],
    ask: AskFn | None,
    notify: Callable[[str], None] | None = None,
    timeout: float = APPROVAL_TIMEOUT_SECONDS,
) -> GateDecision:
    """Decide se a chamada segue. Bloqueante: chamar fora do loop asyncio."""
    reason = _needs_approval(name, args)
    if not reason:
        return GateDecision(allowed=True, args=args)

    action = _action_of(args)
    if _session_allows(name, args):
        _audit(name, action, reason, "session_grant")
        return GateDecision(allowed=True, args=args)
    if reason == "always" and _has_grant(name):
        _audit(name, action, reason, "grant")
        return GateDecision(allowed=True, args=args)
    from core import task_grants  # liberação por pasta (criada só pela frase da pessoa)

    if task_grants.folder_allows(name, args):
        _audit(name, action, reason, "folder_grant")
        return GateDecision(allowed=True, args=args)
    if name == "phone_control":
        from core import phone

        if phone.grant_allows(args):
            _audit(name, action, reason, "phone_grant")
            return GateDecision(allowed=True, args=args)

    if ask is None:
        _audit(name, action, reason, "no_ui")
        return GateDecision(
            allowed=False,
            args=_strip_flags(args),
            message=(
                "Ação NÃO executada: precisa de aprovação humana na tela do Rafael e não há "
                "interface disponível para pedir."
            ),
        )

    if notify is not None:
        notify(f"SYS: aguardando sua aprovação na tela para {name} {action}".rstrip() + ".")
    try:
        approved = bool(ask(describe_call(name, args), timeout))
    except (RuntimeError, OSError, TimeoutError) as exc:
        print(f"[Approval] diálogo falhou ({type(exc).__name__}); tratado como negado.")
        approved = False

    if approved:
        _audit(name, action, reason, "approved")
        _store_grant(name)
        return GateDecision(allowed=True, args=args, asked=True)

    _audit(name, action, reason, "denied")
    return GateDecision(
        allowed=False,
        args=_strip_flags(args),
        asked=True,
        message=(
            "Ação NÃO executada: o usuário negou ou não respondeu à aprovação. "
            "Não tente de novo nem diga que foi feito; só repita se o usuário pedir outra vez."
        ),
    )
