"""Read-only IMAP digest of unread email subjects.

Credentials stay in the local configuration. The module fetches headers only,
never message bodies, attachments, or passwords beyond the configured session.
"""
from __future__ import annotations

import imaplib
import json
import re
from email import message_from_bytes
from typing import Any

from memory.config_manager import load_api_keys


def unread_email_subjects(max_items: int = 10) -> dict[str, Any]:
    cfg = load_api_keys().get("email", {})
    if not cfg.get("enabled", False):
        return {"ok": False, "configured": False, "message": "Resumo de e-mails desativado na configuração local."}
    host = str(cfg.get("host", "")).strip()
    username = str(cfg.get("username", "")).strip()
    password = str(cfg.get("password", ""))
    if not host or not username or not password:
        return {"ok": False, "configured": False, "message": "Configure host, usuário e senha IMAP localmente."}
    port = int(cfg.get("port", 993))
    mailbox = str(cfg.get("mailbox", "INBOX")) or "INBOX"
    limit = max(1, min(int(max_items or 10), 30))
    client = None
    try:
        use_ssl = bool(cfg.get("ssl", True))
        client = imaplib.IMAP4_SSL(host, port, timeout=8) if use_ssl else imaplib.IMAP4(host, port, timeout=8)
        client.login(username, password)
        status, _ = client.select(mailbox, readonly=True)
        if status != "OK":
            return {"ok": False, "message": "Não foi possível abrir a caixa de entrada em modo somente leitura."}
        status, data = client.search(None, "UNSEEN")
        if status != "OK" or not data or not data[0]:
            return {"ok": True, "count": 0, "subjects": [], "message": "Não há e-mails não lidos."}
        ids = data[0].split()[-limit:]
        subjects: list[str] = []
        for msg_id in reversed(ids):
            status, fetched = client.fetch(msg_id, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
            if status != "OK":
                continue
            raw = b"".join(part[1] for part in fetched if isinstance(part, tuple) and len(part) > 1)
            subject = str(message_from_bytes(raw).get("Subject", "")).strip()
            subject = re.sub(r"\s+", " ", subject) or "(sem assunto)"
            subjects.append(subject[:200])
        return {"ok": True, "count": len(subjects), "subjects": subjects, "read_only": True}
    except (OSError, imaplib.IMAP4.error, ValueError) as exc:
        return {"ok": False, "message": f"Falha controlada ao consultar e-mails: {exc}"}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception:
                pass
            try:
                client.logout()
            except Exception:
                pass


if __name__ == "__main__":
    print(json.dumps(unread_email_subjects(), ensure_ascii=False, indent=2))
