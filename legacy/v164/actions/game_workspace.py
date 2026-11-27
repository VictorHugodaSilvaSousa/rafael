"""Safe local helpers for game-development and modding workspaces.

Inventory is read-only. Installation requires an explicit confirmed=True flag
and uses winget without shell execution on Windows.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = {
    "godot": {"label": "Godot Engine", "commands": ["godot", "godot4"], "winget": "GodotEngine.GodotEngine"},
    "unity": {"label": "Unity Hub", "commands": ["UnityHub.exe", "unityhub"], "winget": "Unity.UnityHub"},
    "unreal": {"label": "Unreal Engine", "commands": ["UnrealEditor.exe"], "winget": None},
    "blender": {"label": "Blender", "commands": ["blender"], "winget": "BlenderFoundation.Blender"},
    "vscode": {"label": "Visual Studio Code", "commands": ["code"], "winget": "Microsoft.VisualStudioCode"},
    "git": {"label": "Git", "commands": ["git"], "winget": "Git.Git"},
    "sevenzip": {"label": "7-Zip", "commands": ["7z"], "winget": "7zip.7zip"},
}


def _windows_candidates(command: str) -> list[Path]:
    roots = [Path(os.environ.get("ProgramFiles", "C:/Program Files")), Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))]
    return [root / command for root in roots]


def inspect_tools() -> dict:
    found = []
    missing = []
    for key, spec in TOOLS.items():
        location = None
        for command in spec["commands"]:
            location = shutil.which(command)
            if location:
                break
            if sys.platform == "win32":
                candidates = _windows_candidates(command)
                location = next((str(p) for p in candidates if p.exists()), None)
                if location:
                    break
        item = {"id": key, "label": spec["label"], "installed": bool(location), "location": location}
        (found if location else missing).append(item)
    return {"installed": found, "missing": missing}


def preview_install(tool_id: str) -> dict:
    key = (tool_id or "").strip().lower()
    if key not in TOOLS:
        return {"ok": False, "message": f"Ferramenta não reconhecida: {tool_id}"}
    spec = TOOLS[key]
    package = spec.get("winget")
    return {
        "ok": True,
        "preview_only": True,
        "tool": key,
        "label": spec["label"],
        "source": "winget" if package else "manual_oficial",
        "package": package,
        "confirmed_required": True,
        "message": (
            f"A instalação de {spec['label']} usará a fonte allowlistada {package}. "
            "Revise a prévia e confirme explicitamente antes de executar."
            if package else
            f"{spec['label']} não tem pacote allowlistado para instalação automática; use o instalador oficial."
        ),
    }


def install_tool(tool_id: str, confirmed: bool = False) -> dict:
    key = (tool_id or "").strip().lower()
    if key not in TOOLS:
        return {"ok": False, "message": f"Ferramenta não reconhecida: {tool_id}"}
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": f"A instalação de {TOOLS[key]['label']} precisa de confirmação explícita."}
    if sys.platform != "win32":
        return {"ok": False, "message": "A instalação assistida por winget está disponível apenas no Windows."}
    package = TOOLS[key].get("winget")
    if not package:
        return {"ok": False, "message": f"{TOOLS[key]['label']} precisa ser instalado pelo instalador oficial; não vou baixar executáveis sem uma fonte aprovada."}
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["winget", "install", "--id", package, "--exact", "--accept-source-agreements", "--accept-package-agreements"],
            capture_output=True, text=True, timeout=900, creationflags=flags,
        )
        output = (proc.stdout or proc.stderr or "").strip()[-1200:]
        return {"ok": proc.returncode == 0, "tool": key, "output": output}
    except FileNotFoundError:
        return {"ok": False, "message": "winget não está disponível neste Windows."}
    except Exception as exc:
        return {"ok": False, "message": f"Falha na instalação: {exc}"}


def prepare_workspace(game_name: str, workspace_path: str = "") -> dict:
    name = (game_name or "").strip()
    if not name:
        return {"ok": False, "message": "Informe o nome do jogo."}
    root = Path(workspace_path).expanduser() if workspace_path else Path.home() / "Documents" / "RafaelGameWorkspaces" / name
    root.mkdir(parents=True, exist_ok=True)
    for folder in ("source", "mods", "assets", "builds", "backups", "notes"):
        (root / folder).mkdir(exist_ok=True)
    return {"ok": True, "path": str(root), "message": f"Workspace criado em {root}"}


__all__ = ["TOOLS", "inspect_tools", "preview_install", "install_tool", "prepare_workspace"]
