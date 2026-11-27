"""Optional local automations: price watch, nightly report and feedback tones."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import time
import zipfile
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import requests
except Exception:
    requests = None

_STATE_DIR = Path(__file__).resolve().parents[1] / "memory"
_PRICE_FILE = _STATE_DIR / "product_prices.json"
_NIGHTLY_FILE = _STATE_DIR / "nightly_report.json"
_LOCK = threading.RLock()


def _load(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default


def _save(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.stem + "_", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass


def _safe_url(url: str) -> bool:
    parsed = urlparse(str(url or "").strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc) and len(url) < 2000


def _extract_price(text: str) -> float | None:
    patterns = [
        r'"price"\s*:\s*"?([0-9]+(?:[.,][0-9]{1,2})?)',
        r'itemprop=["\']price["\'][^>]*content=["\']([0-9]+(?:[.,][0-9]{1,2})?)',
        r'property=["\']product:price:amount["\'][^>]*content=["\']([0-9]+(?:[.,][0-9]{1,2})?)',
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            try:
                return float(match.group(1).replace(",", "."))
            except ValueError:
                pass
    return None


def _fetch_price(url: str) -> dict[str, Any]:
    if requests is None:
        return {"ok": False, "message": "requests não está disponível."}
    try:
        response = requests.get(url, headers={"User-Agent": "RafaelPriceMonitor/1.0"}, timeout=8, allow_redirects=True)
        response.raise_for_status()
        price = _extract_price(response.text[:2_000_000])
        return {"ok": price is not None, "price": price, "final_url": response.url, "message": "Preço não encontrado nos metadados públicos." if price is None else ""}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao consultar produto: {exc}"}


def price_monitor(action: str = "list", url: str = "", label: str = "", target_price: float = 0.0, confirmed: bool = False) -> dict[str, Any]:
    action = str(action).lower().strip()
    with _LOCK:
        items = _load(_PRICE_FILE, {})
        if not isinstance(items, dict):
            items = {}
        if action == "list":
            return {"ok": True, "items": list(items.values())}
        if action == "add":
            if not _safe_url(url):
                return {"ok": False, "message": "Informe uma URL HTTP/HTTPS válida."}
            if float(target_price or 0) <= 0:
                return {"ok": False, "message": "Informe um preço-alvo maior que zero."}
            key = url.strip()
            items[key] = {"url": key, "label": (label or key)[:100], "target_price": float(target_price), "last_price": None, "last_checked": None}
            _save(_PRICE_FILE, items)
            return {"ok": True, "item": items[key]}
        if action == "remove":
            if not confirmed:
                return {"ok": False, "requires_confirmation": True}
            removed = items.pop(url.strip(), None)
            _save(_PRICE_FILE, items)
            return {"ok": True, "removed": bool(removed)}
        if action == "check":
            if not _safe_url(url) or url.strip() not in items:
                return {"ok": False, "message": "URL não cadastrada; adicione-a primeiro."}
            result = _fetch_price(url.strip())
            item = items[url.strip()]
            item["last_checked"] = datetime.now().isoformat(timespec="seconds")
            if result.get("price") is not None:
                item["last_price"] = result["price"]
            _save(_PRICE_FILE, items)
            result["alert"] = bool(result.get("price") is not None and result["price"] <= item["target_price"])
            result["item"] = item
            return result
    return {"ok": False, "message": "Ação inválida: use list, add, remove ou check."}


def feedback_sound(action: str = "status", enabled: bool | None = None, confirmed: bool = False) -> dict[str, Any]:
    path = _STATE_DIR / "feedback_sound.json"
    state = _load(path, {"enabled": False})
    if action == "status":
        return {"ok": True, "enabled": bool(state.get("enabled", False)), "local_only": True}
    if action == "set":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True}
        state["enabled"] = bool(enabled)
        _save(path, state)
        return {"ok": True, "enabled": state["enabled"]}
    if action == "beep":
        if not state.get("enabled"):
            return {"ok": True, "played": False, "message": "Feedback sonoro desativado."}
        try:
            if platform.system() == "Windows":
                import winsound
                winsound.Beep(660, 70)
            else:
                print("\a", end="", flush=True)
            return {"ok": True, "played": True, "local_only": True}
        except Exception as exc:
            return {"ok": False, "message": str(exc)}
    return {"ok": False, "message": "Ação inválida: use status, set ou beep."}


def _git_status(repo: Path) -> dict[str, Any]:
    if not (repo / ".git").exists():
        return {"path": str(repo), "git": False}
    try:
        status = subprocess.run(["git", "status", "--short"], cwd=repo, capture_output=True, text=True, timeout=8)
        return {"path": str(repo), "git": True, "changes": len([x for x in status.stdout.splitlines() if x.strip()])}
    except Exception as exc:
        return {"path": str(repo), "git": True, "error": str(exc)}


def nightly_sweep(action: str = "status", confirmed: bool = False, backup_path: str = "") -> dict[str, Any]:
    """Run a bounded dry-run report; backup and git pull/push are never implicit."""
    action = str(action).lower().strip()
    if action == "status":
        return {"ok": True, "report": _load(_NIGHTLY_FILE, {})}
    if action != "run":
        return {"ok": False, "message": "Ação inválida: use status ou run."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme a varredura noturna; backup e atualização Git são separados."}
    root = Path(__file__).resolve().parents[1]
    temp_roots = [root / "__pycache__", root / ".pytest_cache"]
    removed = []
    for candidate in temp_roots:
        if candidate.exists() and candidate.is_dir():
            shutil.rmtree(candidate, ignore_errors=True)
            removed.append(str(candidate))
    report = {"time": datetime.now().isoformat(timespec="seconds"), "removed_caches": removed, "git": _git_status(root), "backup": "not_run", "warning": "Nenhum git pull/push ou backup foi executado automaticamente."}
    if backup_path:
        report["backup"] = "not_run: use a função de backup explícita e revise o destino antes de copiar dados."
    _save(_NIGHTLY_FILE, report)
    return {"ok": True, "report": report}
