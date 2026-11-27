"""Assistência conectada com prévias locais e consentimento explícito.

Este módulo não inicia navegador, lê caixas de e-mail, coleta páginas, preenche
formulários, envia mensagens nem cria reuniões remotas por conta própria. Ele
prepara prévias locais e, somente após confirmação, pode abrir uma pesquisa ou
uma página HTTPS no navegador nativo, ou salvar rascunhos locais revisáveis.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlparse

from actions.browser_control import browser_control


_ACTIONS = {
    "status", "browse_preview", "open_search", "form_preview", "open_form",
    "meeting_preview", "meeting_save", "email_preview", "email_save", "email_send",
}
_PROVIDERS = {
    "google": "https://www.google.com/search?q=",
    "duckduckgo": "https://duckduckgo.com/?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
}
_SENSITIVE_FIELD_WORDS = ("password", "senha", "token", "secret", "chave", "key", "cpf", "card")
_DRAFT_ROOT = Path.home() / ".rafael_state" / "connected_drafts"


def _clean(value: Any, limit: int = 600) -> str:
    return " ".join(str(value or "").split())[:limit]


def _slug(value: str, fallback: str) -> str:
    cleaned = "".join(char.lower() if char.isalnum() else "-" for char in _clean(value, 80))
    return ("-".join(part for part in cleaned.split("-") if part) or fallback)[:64]


def _safe_https(url: Any) -> str:
    candidate = _clean(url, 2048)
    parsed = urlparse(candidate)
    if parsed.scheme != "https" or not parsed.netloc:
        return ""
    return candidate


def _masked_fields(fields: Any) -> list[dict[str, str]]:
    if not isinstance(fields, dict):
        return []
    preview: list[dict[str, str]] = []
    for raw_name, raw_value in list(fields.items())[:30]:
        name = _clean(raw_name, 80)
        lowered = name.lower()
        value = "[protegido]" if any(word in lowered for word in _SENSITIVE_FIELD_WORDS) else _clean(raw_value, 180)
        preview.append({"field": name, "value": value})
    return preview


def _attendees(value: Any) -> list[str]:
    if isinstance(value, list):
        return [_clean(item, 120) for item in value if _clean(item, 120)][:30]
    return [_clean(value, 120)] if _clean(value, 120) else []


def _meeting_payload(topic: Any, attendees: Any, duration_minutes: Any) -> dict[str, Any]:
    try:
        duration = min(180, max(15, int(duration_minutes)))
    except (TypeError, ValueError):
        duration = 30
    title = _clean(topic, 160) or "Reunião sem título"
    people = _attendees(attendees)
    return {
        "title": title,
        "attendees": people,
        "duration_minutes": duration,
        "agenda": [
            "Definir objetivo e resultado esperado.",
            "Revisar contexto, evidências e decisões pendentes.",
            "Registrar responsáveis, prazo e próxima revisão.",
        ],
        "external_event_created": False,
    }


def _draft_path(kind: str, label: str, suffix: str) -> Path:
    _DRAFT_ROOT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return _DRAFT_ROOT / f"{stamp}-{kind}-{_slug(label, kind)}{suffix}"


def _write_ics(meeting: dict[str, Any]) -> Path:
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    end = now + timedelta(minutes=int(meeting["duration_minutes"]))
    safe_title = str(meeting["title"]).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", " ")
    content = "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Rafael//Assistencia Local//PT-BR",
        "BEGIN:VEVENT", f"DTSTART:{now.strftime('%Y%m%dT%H%M%SZ')}",
        f"DTEND:{end.strftime('%Y%m%dT%H%M%SZ')}", f"SUMMARY:{safe_title}",
        "DESCRIPTION:Rascunho local criado pelo Rafael; revise antes de importar.", "END:VEVENT", "END:VCALENDAR", "",
    ])
    target = _draft_path("meeting", str(meeting["title"]), ".ics")
    target.write_text(content, encoding="utf-8", newline="")
    return target


def _write_email(subject: str, body: str, recipients: list[str]) -> Path:
    message = EmailMessage()
    message["Subject"] = subject or "Rascunho sem assunto"
    if recipients:
        message["To"] = ", ".join(recipients)
    message.set_content(body or "")
    target = _draft_path("email", subject or "rascunho", ".eml")
    target.write_bytes(message.as_bytes())
    return target


def connected_assistance(
    action: str = "status",
    confirmed: bool = False,
    query: str = "",
    provider: str = "google",
    url: str = "",
    fields: Any = None,
    topic: str = "",
    attendees: Any = None,
    duration_minutes: Any = 30,
    subject: str = "",
    body: str = "",
    recipients: Any = None,
) -> dict[str, Any]:
    """Prepare connected-work previews; external side effects are deliberately bounded."""
    selected = _clean(action, 80).lower()
    if selected not in _ACTIONS:
        return {"ok": False, "message": "Ação inválida. Use status, browse_preview, open_search, form_preview, open_form, meeting_preview, meeting_save, email_preview, email_save ou email_send."}

    if selected == "status":
        return {
            "ok": True,
            "browser_or_account_started": False,
            "remote_read": False,
            "remote_write": False,
            "local_drafts": str(_DRAFT_ROOT),
            "limits": "Pesquisas e páginas só abrem com confirmação. Formulários não são preenchidos nem submetidos. E-mails e reuniões remotos não são enviados nem criados.",
        }

    normalized_provider = _clean(provider, 40).lower() or "google"
    if selected in {"browse_preview", "open_search"}:
        text = _clean(query, 500)
        if not text:
            return {"ok": False, "message": "Informe uma pesquisa para preparar a prévia."}
        base = _PROVIDERS.get(normalized_provider, _PROVIDERS["google"])
        search_url = base + quote_plus(text)
        preview = {"ok": True, "query": text, "provider": normalized_provider if normalized_provider in _PROVIDERS else "google", "url": search_url, "network_used": False}
        if selected == "browse_preview":
            return {**preview, "action": "preview", "message": "Prévia local pronta. Confirme para abrir a pesquisa no navegador padrão."}
        if not confirmed:
            return {**preview, "requires_confirmation": True, "message": "Confirme antes de abrir uma pesquisa que enviará a consulta ao provedor escolhido."}
        return {**preview, "opened": True, "network_used": True, "result": browser_control({"action": "go_to", "url": search_url})}

    if selected in {"form_preview", "open_form"}:
        safe_url = _safe_https(url)
        if not safe_url:
            return {"ok": False, "message": "Informe uma URL HTTPS válida para o formulário."}
        preview = {"ok": True, "url": safe_url, "fields": _masked_fields(fields), "filled": False, "submitted": False}
        if selected == "form_preview":
            return {**preview, "action": "preview", "message": "Prévia criada. Campos sensíveis foram mascarados; nada foi digitado no navegador."}
        if not confirmed:
            return {**preview, "requires_confirmation": True, "message": "Confirme antes de abrir o formulário no navegador."}
        return {**preview, "opened": True, "network_used": True, "result": browser_control({"action": "go_to", "url": safe_url})}

    meeting = _meeting_payload(topic, attendees, duration_minutes)
    if selected == "meeting_preview":
        return {"ok": True, "action": "preview", "meeting": meeting, "message": "Roteiro local pronto; nenhum evento remoto foi criado."}
    if selected == "meeting_save":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "meeting": meeting, "message": "Confirme antes de salvar um arquivo ICS local para revisão e importação manual."}
        target = _write_ics(meeting)
        return {"ok": True, "meeting": meeting, "saved": str(target), "external_event_created": False}

    recipient_list = _attendees(recipients)
    email = {"recipients": recipient_list, "subject": _clean(subject, 180), "body": _clean(body, 8000), "sent": False}
    if selected == "email_preview":
        return {"ok": True, "action": "preview", "email": email, "message": "Rascunho local pronto; nenhum endereço foi contatado."}
    if selected == "email_save":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "email": email, "message": "Confirme antes de salvar o rascunho local em formato EML."}
        target = _write_email(email["subject"], email["body"], recipient_list)
        return {"ok": True, "email": email, "saved": str(target), "sent": False}
    return {"ok": False, "blocked": True, "email": email, "message": "O Rafael não envia e-mails. Uma futura integração de conta deve ser configurada separadamente e cada envio continuará exigindo confirmação explícita."}


__all__ = ["connected_assistance"]
