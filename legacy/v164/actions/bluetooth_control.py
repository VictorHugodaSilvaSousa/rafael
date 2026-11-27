"""Safe Bluetooth helpers for Rafael.

Pairing may require the operating system UI and a PIN. The assistant never
bypasses that UI. Linux actions use bluetoothctl with fixed argument lists;
Windows reports devices and opens the official settings page.
"""
from __future__ import annotations

import platform
import re
import shutil
import subprocess
from typing import Any

from actions.open_app import open_app

_MAC = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def _valid(address: str) -> bool:
    return bool(_MAC.fullmatch(str(address or "").strip()))


def _run_linux(*args: str, timeout: float = 12.0) -> dict[str, Any]:
    if not shutil.which("bluetoothctl"):
        return {"ok": False, "supported": False, "message": "bluetoothctl não está instalado."}
    try:
        result = subprocess.run(["bluetoothctl", *args], capture_output=True, text=True, timeout=timeout)
        return {"ok": result.returncode == 0, "supported": True, "output": result.stdout.strip(), "error": result.stderr.strip(), "returncode": result.returncode}
    except Exception as exc:
        return {"ok": False, "supported": True, "message": f"Falha no Bluetooth: {exc}"}


def bluetooth_control(action: str = "status", address: str = "", confirmed: bool = False) -> dict[str, Any]:
    action = str(action).lower().strip()
    address = str(address or "").strip()
    system = platform.system()
    if action in {"pair", "connect", "trust", "disconnect", "remove"} and not _valid(address):
        return {"ok": False, "message": "Informe um endereço Bluetooth válido no formato AA:BB:CC:DD:EE:FF."}
    if action in {"pair", "connect", "trust", "disconnect", "remove"} and not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de alterar conexões Bluetooth."}
    if system == "Linux":
        if action == "status":
            return _run_linux("show")
        if action == "discover":
            return _run_linux("devices", timeout=8)
        if action == "info":
            return _run_linux("info", address)
        if action in {"pair", "connect", "trust", "disconnect", "remove"}:
            return _run_linux(action, address)
    if system == "Windows":
        if action == "settings":
            try:
                subprocess.Popen(["explorer.exe", "ms-settings:bluetooth"], close_fds=True)
                return {"ok": True, "message": "Configurações Bluetooth abertas; conclua o pareamento no Windows."}
            except Exception as exc:
                return {"ok": False, "message": f"Não foi possível abrir as configurações: {exc}"}
        if action in {"status", "discover", "info"}:
            script = "Get-PnpDevice -Class Bluetooth -Status OK | Select-Object FriendlyName,InstanceId,Status | ConvertTo-Json -Compress"
            try:
                result = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=10)
                return {"ok": result.returncode == 0, "supported": True, "output": result.stdout.strip(), "message": "No Windows, o pareamento/conexão final é concluído pelo painel oficial Bluetooth."}
            except Exception as exc:
                return {"ok": False, "supported": True, "message": f"Falha ao listar Bluetooth: {exc}"}
        return {"ok": False, "supported": True, "message": "No Windows, use bluetooth_control(action=\"settings\") para parear sem burlar PIN ou confirmação do sistema."}
    if system == "Darwin" and action == "settings":
        return open_app("bluetooth")
    return {"ok": False, "supported": False, "message": "Bluetooth não suportado neste sistema."}
