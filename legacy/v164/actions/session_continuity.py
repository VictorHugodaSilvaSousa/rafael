"""Continuidade de sessão local-first.

A transferência entre máquinas usa um pacote JSON em pasta escolhida pelo
usuário. O módulo não envia dados pela internet, não executa arquivos e não
contorna autenticação da outra máquina.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
_STATE = _ROOT / "memory" / "session_continuity.json"
_MAX_FILES = 20
_MAX_FILE_BYTES = 2_000_000


def _safe_path(raw: str | Path) -> Path | None:
    if not raw:
        return None
    try:
        p = Path(raw).expanduser().resolve()
        if p == p.anchor:
            return None
        blocked = {Path("/etc"), Path("/usr"), Path("/bin"), Path("/sbin"), Path("/var/lib"), Path("/Windows")}
        if any(p == root or root in p.parents for root in blocked if root.exists()):
            return None
        return p
    except Exception:
        return None
    return None


def _history_paths() -> list[Path]:
    home = Path.home()
    names = [".bash_history", ".zsh_history", "AppData/Roaming/Microsoft/Windows/PowerShell/PSReadLine/ConsoleHost_history.txt"]
    return [home / n for n in names]


def _recent_files() -> list[str]:
    candidates: list[Path] = []
    for name in ("Desktop", "Documents", "Downloads"):
        root = Path.home() / name
        if root.exists():
            try:
                candidates.extend(p for p in root.iterdir() if p.is_file() and not p.is_symlink())
            except OSError:
                pass
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return [str(p) for p in candidates[:_MAX_FILES]]


def _load() -> dict[str, Any]:
    try:
        return json.loads(_STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"bundles": []}


def _save(data: dict[str, Any]) -> None:
    _STATE.parent.mkdir(parents=True, exist_ok=True)
    _STATE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def continuity(action: str = "status", bundle_path: str = "", urls: list[str] | None = None, confirmed: bool = False) -> dict[str, Any]:
    action = str(action or "status").lower().strip()
    if action == "status":
        data = _load()
        return {"ok": True, "platform": platform.system(), "bundle_count": len(data.get("bundles", [])), "local_only": True, "message": "A continuidade usa arquivos locais e não faz transferência remota automática."}
    if action == "export":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de exportar histórico, abas e arquivos recentes."}
        target = _safe_path(bundle_path) or (Path.home() / "Documents" / "RafaelSessionBundle.json")
        if target.exists() and target.is_dir():
            target = target / "RafaelSessionBundle.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        history: dict[str, list[str]] = {}
        for path in _history_paths():
            try:
                if path.exists():
                    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                    history[str(path)] = lines[-100:]
            except OSError:
                continue
        payload = {"schema": 1, "created_at": datetime.now(timezone.utc).isoformat(), "urls": [u for u in (urls or []) if isinstance(u, str) and u.startswith(("http://", "https://"))][:50], "terminal_history": history, "recent_files": _recent_files(), "local_only": True}
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        data = _load(); data.setdefault("bundles", []).append({"path": str(target), "created_at": payload["created_at"]}); data["bundles"] = data["bundles"][-10:]; _save(data)
        return {"ok": True, "bundle_path": str(target), "file_count": len(payload["recent_files"]), "url_count": len(payload["urls"]), "message": "Pacote local criado. Copie-o manualmente para a outra máquina e importe-o lá."}
    if action == "import":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de ler o pacote de continuidade."}
        source = _safe_path(bundle_path)
        if not source or not source.is_file() or source.stat().st_size > _MAX_FILE_BYTES:
            return {"ok": False, "message": "Pacote inválido, ausente ou maior que o limite seguro."}
        try:
            payload = json.loads(source.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"ok": False, "message": f"Pacote JSON inválido: {exc}"}
        if payload.get("schema") != 1:
            return {"ok": False, "message": "Versão de pacote não reconhecida."}
        urls = [u for u in payload.get("urls", []) if isinstance(u, str) and u.startswith(("http://", "https://"))][:50]
        recent = [p for p in payload.get("recent_files", []) if isinstance(p, str)][:20]
        return {"ok": True, "imported": True, "urls": urls, "recent_files": recent, "terminal_history_entries": sum(len(v) for v in payload.get("terminal_history", {}).values() if isinstance(v, list)), "message": "Sessão lida com segurança. Arquivos e comandos não foram executados automaticamente."}
    return {"ok": False, "message": f"Ação de continuidade desconhecida: {action}"}
