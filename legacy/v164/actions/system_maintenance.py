"""Safe, lightweight Windows maintenance helpers.

All destructive operations are opt-in and require explicit confirmation.
This module deliberately does not change CPU/GPU clocks: generic underclocking
is hardware/driver-specific and can cause instability. It reports idle state and
can suggest the Windows power saver plan instead.
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Any


def _windows() -> bool:
    return platform.system().lower() == "windows"


def _run(command: list[str], timeout: int = 20) -> tuple[int, str, str]:
    try:
        p = subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as exc:
        return 1, "", str(exc)


def idle_status(idle_minutes: int = 5) -> dict[str, Any]:
    """Return idle state without changing clocks or power settings."""
    if not _windows():
        return {"ok": False, "supported": False, "message": "Disponível apenas no Windows."}
    try:
        import ctypes
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            raise OSError("GetLastInputInfo falhou")
        tick = ctypes.windll.kernel32.GetTickCount()
        idle_seconds = max(0, (tick - info.dwTime) / 1000.0)
        return {"ok": True, "supported": True, "idle": idle_seconds >= idle_minutes * 60,
                "idle_seconds": round(idle_seconds, 1), "threshold_minutes": idle_minutes,
                "action": "diagnostic_only"}
    except Exception as exc:
        return {"ok": False, "supported": True, "message": f"Não foi possível medir ocioso: {exc}"}


def power_status() -> dict[str, Any]:
    if not _windows():
        return {"ok": False, "supported": False, "message": "Disponível apenas no Windows."}
    code, out, err = _run(["powercfg", "/getactivescheme"])
    return {"ok": code == 0, "active_plan": out or err,
            "safe_recommendation": "Usar Economia de energia do Windows com confirmação; não alterar clocks diretamente."}


def _candidate_roots() -> list[Path]:
    if not _windows():
        return []
    roots = []
    for raw in (os.environ.get("APPDATA"), os.environ.get("PROGRAMDATA"), os.environ.get("LOCALAPPDATA")):
        if raw:
            roots.append(Path(raw))
    return roots


def scan_orphans(max_items: int = 200) -> dict[str, Any]:
    """Conservative scan: report empty/known leftover-looking dirs, never delete."""
    results: list[dict[str, Any]] = []
    known_markers = ("uninstall", "uninstalled", "cache", "crash", "logs")
    for root in _candidate_roots():
        if not root.exists():
            continue
        try:
            for child in root.iterdir():
                if len(results) >= max_items:
                    break
                if not child.is_dir() or child.name.startswith("."):
                    continue
                name = child.name.lower()
                if any(marker in name for marker in known_markers):
                    try:
                        size = sum(p.stat().st_size for p in child.rglob("*") if p.is_file())
                    except Exception:
                        size = 0
                    results.append({"path": str(child), "size_bytes": size, "reason": "review_candidate"})
        except (PermissionError, OSError):
            continue
    return {"ok": True, "automatic_delete": False, "candidates": results,
            "message": "Candidatos apenas; confirme cada caminho antes de remover."}


def scan_crash_logs(max_items: int = 200) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    roots = [Path(raw) for raw in (
        os.environ.get("LOCALAPPDATA"), os.environ.get("PROGRAMDATA")
    ) if raw]
    patterns = ("CrashDumps", "WER", "crash", "errorreport", "minidump")
    for root in roots:
        if not root or not root.exists():
            continue
        try:
            for p in root.rglob("*"):
                if len(candidates) >= max_items:
                    break
                if p.is_dir() and any(x in str(p).lower() for x in patterns):
                    candidates.append({"path": str(p), "kind": "possible_crash_log_dir"})
        except (PermissionError, OSError):
            continue
    return {"ok": True, "automatic_delete": False, "candidates": candidates,
            "message": "Relatórios encontrados para revisão; nada foi apagado."}


def cleanup(paths: list[str], confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True,
                "message": "Confirmação explícita necessária para remover os caminhos informados."}
    removed, failed = [], []
    for raw in paths[:50]:
        p = Path(raw)
        try:
            if not p.exists() or not p.is_dir():
                failed.append({"path": raw, "reason": "not_a_directory_or_missing"})
                continue
            # Never remove symlinks, roots, or paths outside known user-data roots.
            if p.is_symlink():
                failed.append({"path": raw, "reason": "symlink_not_allowed"})
                continue
            resolved = p.resolve()
            allowed = False
            for root in _candidate_roots():
                try:
                    resolved.relative_to(root.resolve())
                    allowed = resolved != root.resolve()
                    if allowed:
                        break
                except ValueError:
                    continue
            if not allowed or len(resolved.parts) < 4 or resolved.name.lower() in {"appdata", "programdata", "windows"}:
                failed.append({"path": raw, "reason": "unsafe_path"})
                continue
            import shutil
            shutil.rmtree(p)
            removed.append(raw)
        except Exception as exc:
            failed.append({"path": raw, "reason": str(exc)})
    return {"ok": not failed, "removed": removed, "failed": failed,
            "message": "Remoção concluída apenas nos caminhos confirmados."}


def maintenance_action(action: str, confirmed: bool = False, paths: list[str] | None = None) -> dict[str, Any]:
    action = (action or "status").lower()
    if action in {"idle", "idle_status"}:
        return idle_status()
    if action in {"power", "energy"}:
        return power_status()
    if action in {"orphans", "scan_orphans"}:
        return scan_orphans()
    if action in {"crash_logs", "scan_crash_logs"}:
        return scan_crash_logs()
    if action in {"cleanup", "remove"}:
        return cleanup(paths or [], confirmed)
    if action == "status":
        return {"idle": idle_status(), "power": power_status()}
    return {"ok": False, "message": f"Ação desconhecida: {action}"}


if __name__ == "__main__":
    print(json.dumps(maintenance_action("status"), ensure_ascii=False, indent=2))


def apply_energy_saver_if_confirmed(confirmed: bool = False) -> dict[str, Any]:
    """Optional reversible Windows power-plan switch; no clock manipulation."""
    if not confirmed:
        return {"ok": False, "requires_confirmation": True}
    if not _windows():
        return {"ok": False, "supported": False, "message": "Disponível apenas no Windows."}
    code, out, err = _run(["powercfg", "/setactive", "a1841308-3541-4fab-bc81-f71556f20b4a"])
    return {"ok": code == 0, "output": out or err,
            "message": "Plano Economia de energia solicitado; clocks não foram alterados."}


def restore_balanced_if_confirmed(confirmed: bool = False) -> dict[str, Any]:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True}
    if not _windows():
        return {"ok": False, "supported": False, "message": "Disponível apenas no Windows."}
    code, out, err = _run(["powercfg", "/setactive", "381b4222-f694-41f0-9685-ff5bb260df2e"])
    return {"ok": code == 0, "output": out or err,
            "message": "Plano Equilibrado solicitado; clocks não foram alterados."}
