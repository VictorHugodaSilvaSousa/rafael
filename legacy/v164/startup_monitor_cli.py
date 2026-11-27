from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from actions.startup_monitor import compare_and_save


def speak(text: str) -> None:
    if sys.platform != "win32":
        print(text)
        return
    safe = text.replace("'", "''")[:900]
    script = f"Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak('{safe}')"
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    result = compare_and_save()
    new_items = result.get("new_items", [])
    if new_items:
        names = ", ".join(str(item.get("name", "desconhecido")) for item in new_items[:5])
        text = f"Senhor, encontrei {len(new_items)} novo item na inicialização do Windows: {names}. Deseja revisar?"
        speak(text)
    else:
        print("Nenhum novo item de inicialização foi encontrado.")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
