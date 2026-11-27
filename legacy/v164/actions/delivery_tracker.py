"""Rastreamento de entregas com fallback seguro para a página oficial.

A API Rastro dos Correios pode exigir contrato/credenciais e vínculo do objeto.
Sem endpoint configurado, o módulo apenas prepara o link oficial e informa que
é necessária consulta manual; não faz scraping nem tenta contornar controles.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

try:
    import requests
except Exception:  # pragma: no cover
    requests = None

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "delivery_tracker.json"
_CODE = re.compile(r"^[A-Z]{2}\d{9}[A-Z]{2}$")
_WORKER: threading.Thread | None = None
_STOP = threading.Event()
_CALLBACK: Callable[[dict[str, Any]], None] | None = None


def _load() -> dict[str, Any]:
    try:
        data = json.loads(_STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {"items": {}}


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    _STATE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _normalize(code: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", str(code or "")).upper()


def _official_url(code: str) -> str:
    return "https://rastreamento.correios.com.br/app/index.php" + "?objeto=" + quote(code)


def _configured_api() -> tuple[str, str]:
    cfg = _ROOT / "config" / "api_keys.json"
    try:
        data = json.loads(cfg.read_text(encoding="utf-8"))
        section = data.get("correios", {})
        return str(section.get("api_url", "")).strip(), str(section.get("token", "")).strip()
    except Exception:
        return "", ""


def _classify(payload: Any) -> str:
    text = json.dumps(payload, ensure_ascii=False).lower() if not isinstance(payload, str) else payload.lower()
    if any(x in text for x in ("saiu para entrega", "em rota de entrega", "objeto saiu")):
        return "out_for_delivery"
    if any(x in text for x in ("entregue", "objeto entregue")):
        return "delivered"
    return "updated"


def check_code(code: str) -> dict[str, Any]:
    code = _normalize(code)
    if not _CODE.fullmatch(code):
        return {"ok": False, "message": "Código inválido. Use o formato de 13 caracteres, por exemplo AA123456789BR."}
    api_url, token = _configured_api()
    if not api_url:
        return {"ok": True, "code": code, "status": "manual_required", "official_url": _official_url(code), "message": "A API oficial não está configurada. O link oficial foi preparado; não foi feito scraping."}
    if requests is None:
        return {"ok": False, "message": "A biblioteca HTTP não está disponível."}
    try:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = requests.get(api_url, params={"objetos": code}, headers=headers, timeout=15)
        response.raise_for_status()
        payload = response.json()
        return {"ok": True, "code": code, "status": _classify(payload), "raw": payload, "official_url": _official_url(code)}
    except Exception as exc:
        return {"ok": False, "code": code, "official_url": _official_url(code), "message": f"Consulta oficial falhou: {exc}"}


def set_callback(callback: Callable[[dict[str, Any]], None] | None) -> None:
    global _CALLBACK
    _CALLBACK = callback


def delivery_tracker(action: str = "list", code: str = "", confirmed: bool = False) -> dict[str, Any]:
    global _WORKER
    action = str(action or "list").lower().strip()
    code = _normalize(code)
    if action == "add":
        if not _CODE.fullmatch(code):
            return {"ok": False, "message": "Código de rastreio inválido."}
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de salvar o código localmente."}
        data = _load(); data.setdefault("items", {})[code] = {"official_url": _official_url(code)}; _save(data)
        return {"ok": True, "code": code, "official_url": _official_url(code)}
    if action == "remove":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True}
        data = _load(); data.setdefault("items", {}).pop(code, None); _save(data)
        return {"ok": True, "code": code}
    if action == "list":
        return {"ok": True, "items": _load().get("items", {})}
    if action == "check":
        return check_code(code)
    if action == "start":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de iniciar consultas periódicas."}
        if _WORKER and _WORKER.is_alive():
            return {"ok": True, "running": True}
        _STOP.clear()
        def run() -> None:
            notified: dict[str, str] = {}
            first_cycle = True
            while True:
                if not first_cycle and _STOP.wait(900):
                    break
                first_cycle = False
                if _STOP.is_set():
                    break
                codes = list(_load().get("items", {}).keys())
                for item in codes:
                    result = check_code(item)
                    status = str(result.get("status", "unknown"))
                    if status == "out_for_delivery" and notified.get(item) != status and _CALLBACK:
                        try:
                            _CALLBACK(result)
                            notified[item] = status
                        except Exception:
                            pass
                    elif status != "out_for_delivery":
                        notified.pop(item, None)
        _WORKER = threading.Thread(target=run, daemon=True, name="rafael-delivery-tracker")
        _WORKER.start()
        return {"ok": True, "running": True, "interval_seconds": 900}
    if action == "stop":
        _STOP.set()
        return {"ok": True, "running": False}
    return {"ok": False, "message": f"Ação de entrega desconhecida: {action}"}
