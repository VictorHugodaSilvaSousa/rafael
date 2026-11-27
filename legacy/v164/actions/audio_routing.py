"""Roteamento de áudio local por dispositivo/ambiente.

A descoberta é consultiva. A alteração do endpoint exige confirmação e só é
realizada quando uma biblioteca/backend local compatível estiver disponível.
"""
from __future__ import annotations

import platform
from typing import Any

try:
    import sounddevice as sd
except Exception:  # pragma: no cover
    sd = None

_TARGET = ""
_ROOM_MAP: dict[str, str] = {}


def _devices() -> list[dict[str, Any]]:
    if sd is None:
        return []
    try:
        result = []
        for idx, item in enumerate(sd.query_devices()):
            if int(item.get("max_output_channels", 0)) > 0:
                result.append({"index": idx, "name": str(item.get("name", "")), "hostapi": int(item.get("hostapi", -1)), "outputs": int(item.get("max_output_channels", 0))})
        return result
    except Exception:
        return []


def audio_route(action: str = "status", target: str = "", room: str = "", confirmed: bool = False) -> dict[str, Any]:
    global _TARGET
    action = str(action or "status").lower().strip()
    if action in {"status", "list", "discover"}:
        devices = _devices()
        return {"ok": True, "supported": bool(devices), "platform": platform.system(), "current_target": _TARGET, "devices": devices, "room_map": dict(_ROOM_MAP), "message": "A descoberta não altera o dispositivo de saída." if devices else "Nenhum backend local de saída foi detectado."}
    if action in {"set", "route", "set_target"}:
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar a saída de áudio."}
        target = str(target or "").strip()
        candidates = _devices()
        match = next((d for d in candidates if d["name"].lower() == target.lower() or str(d["index"]) == target), None)
        if not match:
            return {"ok": False, "message": "Dispositivo de saída não encontrado; nada foi alterado."}
        # sounddevice selects output per stream, but does not safely change the
        # global Windows endpoint. Keep this explicit rather than pretending.
        _TARGET = match["name"]
        return {"ok": True, "target": _TARGET, "applies_to": "novos streams compatíveis", "message": "Destino salvo para novos streams; o endpoint global não foi alterado automaticamente."}
    if action == "map_room":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True}
        room = str(room or "").strip()[:80]
        target = str(target or "").strip()[:160]
        if not room or not target:
            return {"ok": False, "message": "Informe room e target."}
        _ROOM_MAP[room] = target
        return {"ok": True, "room": room, "target": target}
    if action == "route_room":
        room = str(room or "").strip()
        target = _ROOM_MAP.get(room)
        if not target:
            return {"ok": False, "message": "Nenhum destino configurado para esse cômodo."}
        return audio_route("set", target, room, confirmed)
    return {"ok": False, "message": f"Ação de áudio desconhecida: {action}"}
