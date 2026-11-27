"""Instalação leve do Rafael.

Padrão: somente o núcleo (requirements-lite.txt).
Use ``python setup.py --full`` para instalar todas as capacidades Python.
Use ``python setup.py --full --playwright`` para também baixar o navegador.
"""
from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def _run(label: str, args: list[str]) -> None:
    print(f"\n▶ {label}")
    subprocess.run(args, check=True, cwd=str(ROOT))

def install_requirements(full: bool = False) -> None:
    filename = "requirements-full.txt" if full else "requirements-lite.txt"
    _run(
        f"Instalando {'todas as capacidades' if full else 'núcleo Lite'}…",
        [sys.executable, "-m", "pip", "install", "-r", str(ROOT / filename)],
    )

def install_playwright() -> None:
    _run("Baixando Chromium do Playwright (opcional)…",
         [sys.executable, "-m", "playwright", "install", "chromium"])

def check_windows_postinstall() -> None:
    if platform.system() != "Windows":
        return
    try:
        import win32com.client  # noqa: F401
    except ImportError:
        print("ℹ️ pywin32 não está instalado; recursos Windows avançados permanecem opcionais.")

def main() -> int:
    parser = argparse.ArgumentParser(description="Instalador leve do Rafael")
    parser.add_argument("--full", action="store_true", help="instala requirements-full.txt")
    parser.add_argument("--playwright", action="store_true", help="baixa Chromium; implica --full")
    args = parser.parse_args()
    full = bool(args.full or args.playwright)
    install_requirements(full=full)
    if args.playwright:
        install_playwright()
    check_windows_postinstall()
    print("\n✅ Setup concluído.")
    print("   Rafael Lite: python main.py")
    if not full:
        print("   Recursos opcionais: use requirements-*.txt ou --full quando necessário.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
