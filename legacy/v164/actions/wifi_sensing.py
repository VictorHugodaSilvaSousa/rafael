"""Opt-in Wi-Fi sensing capability probe.

Regular Windows Wi-Fi adapters generally expose connection status/RSSI, not CSI
(channel-state information). This module never injects packets, captures
payloads, scans neighbors, or claims that RSSI alone can reliably identify a
fall or a person. It reports capability and can sample the local adapter RSSI
when the user explicitly enables it.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STATE_PATH = Path(__file__).resolve().parent.parent / "memory" / "wifi_sensing_state.json"


def _run_netsh() -> str:
    if sys.platform != "win32":
        return ""
    try:
        result = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return result.stdout or ""
    except Exception:
        return ""


def _is_enabled() -> bool:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        return bool(data.get("enabled"))
    except Exception:
        return False


def status() -> dict:
    output = _run_netsh()
    if not output:
        return {"ok": True, "enabled": False, "supported": False, "can_enable": False, "reason": "Não encontrei um adaptador Wi-Fi ativo no Windows. O sensoriamento CSI não pode ser habilitado agora.", "alternative": "Posso apenas verificar o estado da conexão local; isso não detecta pessoas ou quedas."}
    state = {"ssid": None, "signal_percent": None, "radio": None}
    for line in output.splitlines():
        lower = line.lower()
        if "ssid" in lower and "bssid" not in lower:
            state["ssid"] = line.split(":", 1)[-1].strip()
        elif "signal" in lower:
            match = re.search(r"(\d+)%", line)
            if match:
                state["signal_percent"] = int(match.group(1))
        elif "radio type" in lower:
            state["radio"] = line.split(":", 1)[-1].strip()
    return {"ok": True, "enabled": _is_enabled(), "supported": False, "can_enable": False, "capability": "rssi_only", "connection": state, "reason": "O adaptador expõe apenas intensidade de sinal/RSSI e não confirmou CSI.", "alternative": "Posso monitorar apenas a conectividade e a intensidade do sinal. Para detectar movimento sem câmera seria necessário um adaptador e driver que exponham CSI; não vou simular essa capacidade."}


def enable_opt_in(confirmed: bool = False) -> dict:
    info = status()
    if not info.get("supported"):
        return {"ok": False, "can_enable": False, "status": info, "message": "Este adaptador/driver não expõe CSI. Não há nada para habilitar por software; posso apenas monitorar conectividade/RSSI, sem inferir pessoas ou quedas."}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "can_enable": True, "status": info, "message": "O Wi-Fi Sensing experimental está disponível, mas precisa de confirmação explícita. Ele não captura conteúdo de rede."}
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps({"enabled": True, "enabled_at": int(time.time())}), encoding="utf-8")
    return {"ok": True, "message": "Wi-Fi Sensing ativado com o recurso CSI disponível no driver."}
