"""Read-only Windows startup inventory with explicit removal confirmation."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

STATE_PATH = Path(__file__).resolve().parent.parent / "memory" / "startup_inventory.json"


def _registry_items() -> list[dict]:
    if sys.platform != "win32":
        return []
    items = []
    for hive, key in (("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Run"), ("HKLM", r"Software\Microsoft\Windows\CurrentVersion\Run")):
        try:
            out = subprocess.run(["reg", "query", f"{hive}\\{key}"], capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            for line in out.splitlines():
                match = re.match(r"\s+([^\s]+)\s+REG_\w+\s+(.*)$", line)
                if match:
                    items.append({"source": "registry", "hive": hive, "name": match.group(1), "command": match.group(2).strip()})
        except Exception:
            continue
    return items


def _startup_folder_items() -> list[dict]:
    paths = []
    appdata = os.environ.get("APPDATA")
    program_data = os.environ.get("PROGRAMDATA")
    if appdata:
        paths.append(Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup")
    if program_data:
        paths.append(Path(program_data) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup")
    items = []
    for folder in paths:
        if folder.is_dir():
            items.extend({"source": "startup_folder", "name": p.name, "command": str(p)} for p in folder.iterdir())
    return items


def inventory() -> dict:
    items = _registry_items() + _startup_folder_items()
    return {"ok": True, "checked_at": int(time.time()), "items": items, "platform": sys.platform}


def compare_and_save() -> dict:
    current = inventory()
    previous = []
    try:
        previous = json.loads(STATE_PATH.read_text(encoding="utf-8")).get("items", [])
    except Exception:
        pass
    old_keys = {(i.get("source"), i.get("hive"), i.get("name"), i.get("command")) for i in previous}
    new_items = [i for i in current["items"] if (i.get("source"), i.get("hive"), i.get("name"), i.get("command")) not in old_keys]
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**current, "new_items": new_items, "message": "A comparação identifica novos itens, mas não mede causalmente o atraso do boot sem dados do sistema."}


def remove_item(name: str, confirmed: bool = False) -> dict:
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Remover um item da inicialização altera o Windows e exige confirmação explícita."}
    if sys.platform != "win32":
        return {"ok": False, "message": "A remoção assistida está disponível apenas no Windows."}
    target = (name or "").strip()
    for item in _registry_items():
        if item["name"].lower() == target.lower():
            try:
                proc = subprocess.run(["reg", "delete", f"{item['hive']}\\Software\\Microsoft\\Windows\\CurrentVersion\\Run", "/v", item["name"], "/f"], capture_output=True, text=True, timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                return {"ok": proc.returncode == 0, "name": item["name"], "output": (proc.stdout or proc.stderr).strip()}
            except Exception as exc:
                return {"ok": False, "message": str(exc)}
    return {"ok": False, "message": f"Item não encontrado na inicialização: {target}"}
