"""Lightweight, explicit local actions for browser search and power control."""
from __future__ import annotations

import platform
import shutil
import subprocess
import urllib.parse
import webbrowser
from typing import Any
from urllib.parse import urlparse


def open_url(url: str) -> dict[str, Any]:
    value = str(url or "").strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
        return {"ok": False, "error": "invalid_safe_url"}
    try:
        opened = bool(webbrowser.open(value, new=2))
    except Exception as exc:
        return {"ok": False, "url": value, "error": str(exc)}
    return {"ok": opened, "url": value, "message": "URL aberta no navegador." if opened else "Não foi possível abrir a URL."}


def browser_search(query: str, target: str = "google") -> dict[str, Any]:
    """Open a Google or YouTube search in the user's default browser."""
    text = str(query or "").strip()
    site = str(target or "google").strip().lower()
    if not text:
        return {"ok": False, "error": "query_required"}
    if site in {"youtube", "yt"}:
        base = "https://www.youtube.com/results?search_query="
        site = "youtube"
    elif site in {"google", "google_search"}:
        base = "https://www.google.com/search?q="
        site = "google"
    else:
        return {"ok": False, "error": "unsupported_search_target", "allowed": ["google", "youtube"]}
    url = base + urllib.parse.quote_plus(text)
    try:
        opened = bool(webbrowser.open(url, new=2))
    except Exception as exc:
        return {"ok": False, "target": site, "url": url, "error": str(exc)}
    return {"ok": opened, "target": site, "query": text, "url": url,
            "message": f"Pesquisa aberta no {site.title()}." if opened else "Não foi possível abrir o navegador."}


def _run_power(args: list[str]) -> dict[str, Any]:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=10,
                                check=False)
        output = (result.stdout or result.stderr or "").strip()
        return {"ok": result.returncode == 0, "command": args[0],
                "returncode": result.returncode, "output": output[:500]}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "command": args[0], "error": str(exc)}


def power_action(action: str = "status", confirmed: bool = False,
                 delay_seconds: int = 30) -> dict[str, Any]:
    """Schedule/cancel power action; never runs without explicit confirmation."""
    action = str(action or "status").strip().lower()
    system = platform.system().lower()
    delay = max(0, min(int(delay_seconds or 30), 300))
    if action == "status":
        return {"ok": True, "system": system, "supported": system in {"windows", "linux", "darwin"},
                "message": "Nenhuma ação de energia foi executada por esta consulta."}
    if action in {"shutdown", "restart", "cancel"} and not confirmed:
        return {"ok": False, "requires_confirmation": True,
                "message": "Confirmação explícita necessária; nada foi executado."}
    if action == "cancel":
        if system == "windows":
            return _run_power(["shutdown", "/a"])
        if system == "linux" and shutil.which("shutdown"):
            return _run_power(["shutdown", "-c"])
        if system == "darwin" and shutil.which("killall"):
            return _run_power(["killall", "shutdown"])
        return {"ok": False, "supported": False, "message": "Cancelamento não suportado neste sistema."}
    if action not in {"shutdown", "restart"}:
        return {"ok": False, "error": "unsupported_power_action", "allowed": ["status", "shutdown", "restart", "cancel"]}
    if system == "windows":
        args = ["shutdown", "/s" if action == "shutdown" else "/r", "/t", str(delay), "/d", "p:0:0"]
    elif system == "linux" and shutil.which("shutdown"):
        args = ["shutdown", "-h" if action == "shutdown" else "-r", f"+{max(1, delay // 60)}"]
    elif system == "darwin" and shutil.which("shutdown"):
        args = ["shutdown", "-h" if action == "shutdown" else "-r", f"+{max(1, delay // 60)}"]
    else:
        return {"ok": False, "supported": False, "message": "Ação de energia não suportada neste sistema."}
    result = _run_power(args)
    result.update({"action": action, "delay_seconds": delay,
                   "message": "Ação agendada. Use power_control(action=\"cancel\", confirmed=true) para cancelar, se necessário."})
    return result


__all__ = ["browser_search", "open_url", "power_action"]
