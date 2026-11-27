"""Iniciar o Rafael com o Windows, escondido na bandeja (modo segundo plano).

Usa só a chave do usuário atual (HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run): sem admin,
sem tarefa agendada, e desfaz com ``disable``. Liga e desliga exigem aprovação humana.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "RafaelAssistente"


def _fail(message: str) -> dict[str, Any]:
    return {"ok": False, "message": message}


def build_command() -> str | None:
    """pythonw do venv (sem janela de console) + main.py --background."""
    pythonw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    main = ROOT / "main.py"
    if not pythonw.is_file() or not main.is_file():
        return None
    return f'"{pythonw}" "{main}" --background'


def _winreg():
    if sys.platform != "win32":
        return None
    import winreg

    return winreg


def _current(reg) -> str | None:
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return str(reg.QueryValueEx(key, VALUE_NAME)[0])
    except FileNotFoundError:
        return None


def autostart(parameters: dict[str, Any] | None = None, player: Any = None) -> dict[str, Any]:
    action = str((parameters or {}).get("action") or "status").strip().lower()
    reg = _winreg()
    if reg is None:
        return _fail("Início automático só existe no Windows.")
    try:
        current = _current(reg)
        if action == "status":
            return {"ok": True, "enabled": current is not None, "command": current,
                    "message": "Inicia com o Windows (escondido na bandeja)." if current else "Não inicia com o Windows."}
        if action == "enable":
            command = build_command()
            if command is None:
                return _fail("Não achei .venv\\Scripts\\pythonw.exe ou main.py nesta pasta.")
            with reg.CreateKey(reg.HKEY_CURRENT_USER, RUN_KEY) as key:
                reg.SetValueEx(key, VALUE_NAME, 0, reg.REG_SZ, command)
            return {"ok": True, "enabled": True, "message": "Pronto. O Rafael abre escondido na bandeja ao ligar o PC."}
        if action == "disable":
            if current is None:
                return {"ok": True, "enabled": False, "message": "Já estava desligado."}
            with reg.OpenKey(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE) as key:
                reg.DeleteValue(key, VALUE_NAME)
            return {"ok": True, "enabled": False, "message": "Removido: não inicia mais com o Windows."}
    except OSError as exc:
        return _fail(f"Registro do Windows recusou: {type(exc).__name__}")
    return _fail("Ação inválida. Use status, enable ou disable.")


DECLARATION = {
    "name": "autostart",
    "description": "Inicia o Rafael junto com o Windows, escondido na bandeja (modo segundo plano). action: status | "
                   "enable | disable. Só mexe na chave de inicialização do usuário atual; enable e disable pedem "
                   "aprovação.",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "description": "status | enable | disable"}}, "required": []},
}
