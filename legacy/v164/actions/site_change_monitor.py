"""Lightweight recurring website change monitor.

The default target is the IFB Campus Brasília page. It fingerprints the public
news list (title, URL, date and short summary) instead of storing whole HTML.
Only the allow-listed HTTPS host is accepted by default. No login/cookie data is
used and no page actions are performed.
"""
from __future__ import annotations

import hashlib
import json
import re
import socket
import ssl
import threading
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

try:
    import requests
except Exception:  # pragma: no cover - optional/runtime dependency
    requests = None

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None

BASE = Path(__file__).resolve().parent.parent
STATE_DIR = BASE / "memory" / "site_monitor"
STATE_FILE = STATE_DIR / "ifb_brasilia.json"
DEFAULT_URL = "https://www.ifb.edu.br/brasilia"
ALLOWED_HOST = "www.ifb.edu.br"
DEFAULT_INTERVAL_MIN = 60

_LOCK = threading.RLock()
_STOP = threading.Event()
_THREAD: threading.Thread | None = None


def _load_state() -> dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_state(state: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(STATE_FILE)


def _validate_url(url: str) -> str:
    value = str(url or DEFAULT_URL).strip()
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.hostname != ALLOWED_HOST or parsed.username or parsed.password:
        raise ValueError("Somente https://www.ifb.edu.br/brasilia é permitido nesta skill.")
    return value


def _fetch(url: str) -> str:
    if requests is None:
        raise RuntimeError("requests não está instalado.")
    response = requests.get(
        url,
        timeout=(5, 15),
        headers={"User-Agent": "Rafael-IFB-Monitor/1.0"},
    )
    response.raise_for_status()
    if len(response.content) > 4_000_000:
        raise RuntimeError("Resposta do site excedeu 4 MB.")
    return response.text


def _extract_items(html: str) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    if BeautifulSoup is None:
        # Conservative fallback: fingerprint the visible title area without
        # attempting arbitrary DOM automation.
        cleaned = " ".join(html.split())
        return [{"title": cleaned[:1200], "url": DEFAULT_URL, "date": "", "summary": ""}]

    soup = BeautifulSoup(html, "html.parser")
    seen: set[tuple[str, str]] = set()
    for heading in soup.select("h2, h3"):
        link = heading.find("a", href=True)
        if not link:
            continue
        title = " ".join(link.get_text(" ", strip=True).split())
        href = str(link.get("href", "")).strip()
        if not title or not href:
            continue
        if href.startswith("/"):
            href = f"https://www.ifb.edu.br{href}"
        if not href.startswith("https://www.ifb.edu.br/"):
            continue
        date = ""
        summary = ""
        node = heading.parent
        if node:
            text = " ".join(node.get_text(" ", strip=True).split())
            summary = text.replace(title, "", 1).strip()[:500]
            import re
            match = re.search(r"\b\d{1,2}/\d{2}/\d{2}\b|\b\d{1,2}/\d{2}/\d{4}\b", text)
            if match:
                date = match.group(0)
        key = (title.lower(), href)
        if key in seen:
            continue
        seen.add(key)
        items.append({"title": title[:300], "url": href[:500], "date": date, "summary": summary})
        if len(items) >= 80:
            break
    return items


def _certificate_info(host: str = ALLOWED_HOST) -> dict[str, Any]:
    """Validate the server certificate using the OS trust store."""
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=5) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as ssock:
                cert = ssock.getpeercert()
                not_after = cert.get("notAfter", "")
                return {"valid": True, "subject": str(cert.get("subject", ""))[:300], "issuer": str(cert.get("issuer", ""))[:300], "not_after": not_after}
    except Exception as exc:
        return {"valid": False, "error": f"{type(exc).__name__}: {exc}"}


def _script_integrity(html: str) -> dict[str, Any]:
    """Hash script tags and flag abrupt third-party script changes."""
    scripts=[]
    if BeautifulSoup is not None:
        soup=BeautifulSoup(html,"html.parser")
        for tag in soup.find_all("script")[:120]:
            src=str(tag.get("src","") or "").strip()
            inline=tag.get_text(" ", strip=True)
            if src:
                scripts.append({"src":src[:500],"sha256":hashlib.sha256(src.encode()).hexdigest()})
            elif inline:
                scripts.append({"src":"inline","sha256":hashlib.sha256(inline.encode()).hexdigest()})
    else:
        for src in re.findall(r'<script[^>]+src=["\']([^"\']+)', html, flags=re.I)[:120]:
            scripts.append({"src":src[:500],"sha256":hashlib.sha256(src.encode()).hexdigest()})
    return {"count":len(scripts),"scripts":scripts}


def _security_alert(integrity: dict[str, Any], previous: dict[str, Any]) -> dict[str, Any]:
    old={x.get("src"):x.get("sha256") for x in (previous.get("scripts") or []) if isinstance(x,dict)}
    changed=[]; third_party=[]
    for item in integrity.get("scripts",[]):
        src=item.get("src","")
        if src != "inline" and "ifb.edu.br" not in src and not src.startswith("/"):
            third_party.append(src)
        if src in old and old[src] != item.get("sha256"):
            changed.append(src)
    abrupt = bool(changed and third_party) or len(changed) >= 2 or (len(third_party) >= 4 and not old)
    return {"high_priority":abrupt,"changed_scripts":changed[:20],"third_party_scripts":third_party[:20],"message":"Alteração abrupta em scripts críticos/terceiros; navegação preventiva deve ser tratada como potencialmente suspeita." if abrupt else "Nenhuma alteração abrupta relevante detectada."}


def _fingerprint(items: list[dict[str, str]]) -> str:
    payload = json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def check(url: str = DEFAULT_URL) -> dict[str, Any]:
    target = _validate_url(url)
    started = time.monotonic()
    html = _fetch(target)
    items = _extract_items(html)
    fingerprint = _fingerprint(items)
    state = _load_state()
    cert = _certificate_info(ALLOWED_HOST)
    integrity = _script_integrity(html)
    security = _security_alert(integrity, state.get("script_integrity", {}))
    previous_items = state.get("items") or []
    previous_fingerprint = str(state.get("fingerprint", ""))
    old_map = {(x.get("title", ""), x.get("url", "")): x for x in previous_items if isinstance(x, dict)}
    new_items = [x for x in items if (x.get("title", ""), x.get("url", "")) not in old_map]
    first_run = not bool(previous_fingerprint)
    changed = bool(previous_fingerprint and fingerprint != previous_fingerprint)
    now = time.time()
    state.update({
        "url": target,
        "fingerprint": fingerprint,
        "items": items,
        "last_checked": now,
        "last_duration": round(time.monotonic() - started, 3),
        "last_changed": changed,
        "certificate": cert,
        "script_integrity": integrity,
        "security_alert": security,
    })
    if changed:
        state["last_new_items"] = new_items[:20]
        state["last_change_at"] = now
    elif first_run:
        state["last_new_items"] = []
    _save_state(state)
    return {
        "ok": True,
        "url": target,
        "first_run": first_run,
        "changed": changed,
        "new_items": new_items[:20],
        "items_seen": len(items),
        "checked_at": now,
        "elapsed": round(time.monotonic() - started, 3),
        "certificate": cert,
        "security_alert": security,
    }


def status() -> dict[str, Any]:
    with _LOCK:
        running = bool(_THREAD and _THREAD.is_alive())
        state = _load_state()
        return {
            "ok": True,
            "running": running,
            "url": state.get("url", DEFAULT_URL),
            "interval_minutes": state.get("interval_minutes", DEFAULT_INTERVAL_MIN),
            "last_checked": state.get("last_checked"),
            "last_changed": bool(state.get("last_changed", False)),
            "last_new_items": state.get("last_new_items", [])[:10],
        }


def _worker(interval_minutes: float) -> None:
    interval = max(5.0, min(float(interval_minutes) * 60.0, 7 * 24 * 3600))
    while not _STOP.wait(interval):
        try:
            result = check(DEFAULT_URL)
            if result.get("changed"):
                print(f"[IFB Monitor] Novidade detectada: {len(result.get('new_items', []))} item(ns).")
        except Exception as exc:
            print(f"[IFB Monitor] falha de verificação: {type(exc).__name__}: {exc}")


def start(interval_minutes: float = DEFAULT_INTERVAL_MIN, confirmed: bool = False) -> dict[str, Any]:
    global _THREAD
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ativar o monitoramento contínuo do site."}
    with _LOCK:
        if _THREAD and _THREAD.is_alive():
            return {"ok": True, "running": True, "message": "Monitor do IFB já está ativo."}
        interval = max(5.0, min(float(interval_minutes), 24 * 60.0))
        state = _load_state()
        state.update({"url": DEFAULT_URL, "interval_minutes": interval})
        _save_state(state)
        _STOP.clear()
        _THREAD = threading.Thread(target=_worker, args=(interval,), daemon=True, name="rafael-ifb-monitor")
        _THREAD.start()
        return {"ok": True, "running": True, "url": DEFAULT_URL, "interval_minutes": interval}


def stop() -> dict[str, Any]:
    global _THREAD
    with _LOCK:
        _STOP.set()
        thread = _THREAD
        _THREAD = None
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=1.0)
    return {"ok": True, "running": False}


def configure(action: str = "status", interval_minutes: float = DEFAULT_INTERVAL_MIN, confirmed: bool = False) -> dict[str, Any]:
    action = str(action or "status").strip().lower()
    if action == "status":
        return status()
    if action == "check":
        try:
            return check(DEFAULT_URL)
        except Exception as exc:
            return {"ok": False, "error": f"Falha ao verificar o IFB: {exc}"}
    if action in {"start", "configure"}:
        return start(interval_minutes, confirmed=confirmed)
    if action == "stop":
        return stop()
    return {"ok": False, "error": "Use status, check, configure/start ou stop."}
