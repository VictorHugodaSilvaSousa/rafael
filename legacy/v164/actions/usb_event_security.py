from __future__ import annotations

import ctypes
import os
import platform
import subprocess
from pathlib import Path
from typing import Any

DANGEROUS_EXTS = {".vbs", ".vbe", ".js", ".jse", ".wsf", ".bat", ".cmd", ".ps1", ".scr", ".lnk", ".exe"}


def removable_drives() -> set[str]:
    if platform.system() != "Windows":
        return set()
    drives: set[str] = set()
    for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        try:
            dtype = ctypes.windll.kernel32.GetDriveTypeW(root)
            if dtype == 2:  # DRIVE_REMOVABLE
                drives.add(root)
        except Exception:
            pass
    return drives


def _scan_drive(root: str, max_files: int = 300) -> dict[str, Any]:
    suspicious = []
    autorun = []
    try:
        for current, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in {"system volume information", "$recycle.bin"}][:80]
            for name in files:
                p = Path(current) / name
                if name.lower() == "autorun.inf":
                    autorun.append(str(p))
                elif p.suffix.lower() in DANGEROUS_EXTS:
                    suspicious.append(str(p))
                if len(suspicious) + len(autorun) >= max_files:
                    return {"autorun": autorun, "suspicious_files": suspicious, "truncated": True}
    except Exception as exc:
        return {"autorun": autorun, "suspicious_files": suspicious, "truncated": False, "error": str(exc)}
    return {"autorun": autorun, "suspicious_files": suspicious, "truncated": False}


def usb_event_security(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    params = dict(parameters or {})
    root = str(params.get("drive") or params.get("root") or "").strip()
    if not root:
        return {"ok": True, "drives": sorted(removable_drives())}
    scan = _scan_drive(root)
    result = {"ok": True, "drive": root, "scan": scan, "executed_script": None, "requires_confirmation": False}

    script = str(params.get("security_script") or "").strip()
    if script:
        base = Path(__file__).resolve().parent.parent / "memory" / "usb_scripts"
        target = (base / Path(script).name).resolve()
        if not target.is_file() or base.resolve() not in target.parents:
            result["requires_confirmation"] = True
            result["script_blocked"] = "Script não está no diretório allowlist memory/usb_scripts."
        elif not bool(params.get("confirmed", False)):
            result["requires_confirmation"] = True
            result["script_ready"] = str(target)
        else:
            try:
                completed = subprocess.run([str(target)], capture_output=True, text=True, timeout=30)
                result["executed_script"] = {"path": str(target), "returncode": completed.returncode,
                                             "stdout": completed.stdout[-1500:], "stderr": completed.stderr[-1500:]}
            except Exception as exc:
                result["executed_script"] = {"path": str(target), "error": str(exc)}
    if player:
        try:
            player.write_log(f"[USB] {root} -> {len(scan.get('suspicious_files', []))} arquivos suspeitos")
        except Exception:
            pass
    return result
