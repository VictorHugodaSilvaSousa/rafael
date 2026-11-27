"""Safe local security actions."""
from __future__ import annotations

import platform
import subprocess


def secure_leave(confirmed: bool = False) -> dict:
    """Turn displays off when possible and lock the current OS session."""
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de apagar as telas e trancar a sessão."}
    system = platform.system()
    steps = []
    try:
        if system == "Windows":
            # Fixed system calls; no user text reaches a shell.
            import ctypes
            from ctypes import wintypes
            HWND_BROADCAST = 0xFFFF
            WM_SYSCOMMAND = 0x0112
            SC_MONITORPOWER = 0xF170
            SMTO_ABORTIFHUNG = 0x0002
            # SendMessageW em broadcast espera TODAS as janelas responderem e trava para
            # sempre se alguma estiver congelada. Com timeout, desiste em 2 s.
            result = wintypes.DWORD()
            if ctypes.windll.user32.SendMessageTimeoutW(
                    HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2,
                    SMTO_ABORTIFHUNG, 2000, ctypes.byref(result)):
                steps.append("display_off")
            locked = bool(ctypes.windll.user32.LockWorkStation())
            steps.append("lock_workstation" if locked else "lock_requested")
            return {"ok": locked, "steps": steps, "message": "Telas desligadas e sessão do Windows trancada." if locked else "Bloqueio do Windows solicitado."}
        if system == "Linux":
            if subprocess.run(["loginctl", "lock-session"], capture_output=True, timeout=5).returncode == 0:
                steps.append("lock_session")
            if subprocess.run(["xset", "dpms", "force", "off"], capture_output=True, timeout=5).returncode == 0:
                steps.append("display_off")
        elif system == "Darwin":
            if subprocess.run(["pmset", "displaysleepnow"], capture_output=True, timeout=5).returncode == 0:
                steps.append("display_off")
            if subprocess.run(["osascript", "-e", "tell application \"System Events\" to keystroke \"q\" using {control down, command down}"], capture_output=True, timeout=5).returncode == 0:
                steps.append("lock_requested")
        return {"ok": bool(steps), "steps": steps, "message": "Saída segura executada." if steps else "O sistema não ofereceu os comandos de bloqueio/tela disponíveis."}
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "steps": steps, "message": f"Saída segura parcialmente indisponível: {exc}"}
