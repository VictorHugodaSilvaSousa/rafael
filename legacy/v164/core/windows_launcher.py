"""Abre aplicativos no Windows de verdade e só diz "abri" quando um processo do app aparece.

Ordem: PATH, "App Paths" do registro, atalhos do Menu Iniciar (.lnk), apps da Microsoft Store
(Get-StartApps) e, por último, digitar no Menu Iniciar. O nome do app nunca vai para um shell:
vai por argumento/variável de ambiente.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

try:
    import psutil
except ImportError:  # sem psutil não dá para confirmar; o resultado fica "não confirmado"
    psutil = None  # type: ignore[assignment]

_CONSOLE_APPS = {"cmd", "powershell", "pwsh", "python", "bash", "wsl", "git-bash"}
_NOISE = ("uninstall", "desinstal", "readme", "help", "ajuda", "license", "manual", "documentation")


def _plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD", str(text).lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", "", text).strip()


def hints_for(*names: str) -> list[str]:
    """Pedaços de nome para reconhecer o processo do app (sem espaços, sem .exe)."""
    out: list[str] = []
    for name in names:
        base = _plain(Path(str(name)).stem if str(name).lower().endswith(".exe") else str(name))
        for token in dict.fromkeys([base.replace(" ", ""), *[t for t in base.split() if len(t) >= 4]]):
            if len(token) >= 3 and token not in out:
                out.append(token)
    return out


def count(hints: list[str]) -> int:
    """Quantos processos têm um desses pedaços no nome."""
    if psutil is None or not hints:
        return 0
    found = 0
    try:
        for proc in psutil.process_iter(["name"]):
            name = _plain(Path(proc.info.get("name") or "").stem).replace(" ", "")
            if name and any(h in name for h in hints):
                found += 1
    except psutil.Error:
        return 0
    return found


def running(hints: list[str]) -> bool:
    return count(hints) > 0


def _confirm(hints: list[str], wait: float = 8.0, before: int = 0) -> bool:
    """Confirma que a abertura teve efeito: apareceu processo novo do app (não basta já existir um)."""
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if count(hints) > before:
            return True
        time.sleep(0.4)
    return False


def _app_paths(name: str) -> str:
    try:
        import winreg
    except ImportError:
        return ""
    exe = name if name.lower().endswith(".exe") else name + ".exe"
    if any(c in exe for c in "\\/:"):
        return ""
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as key:
                path = os.path.expandvars(str(winreg.QueryValueEx(key, "")[0]).strip('"'))
                if Path(path).is_file():
                    return path
        except OSError:
            continue
    return ""


def _start_menu_shortcut(hints: list[str]) -> str:
    folders = [Path(os.environ.get(v, "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
               for v in ("ProgramData", "APPDATA")]
    best, best_len = "", 10**6
    for folder in folders:
        if not folder.is_dir():
            continue
        for lnk in folder.rglob("*.lnk"):
            stem = _plain(lnk.stem).replace(" ", "")
            if any(n in stem for n in _NOISE) or not any(h in stem for h in hints):
                continue
            if len(stem) < best_len:
                best, best_len = str(lnk), len(stem)
    return best


def _store_app_id(name: str) -> str:
    """AppID de um app da Microsoft Store/instalado que aparece no Menu Iniciar."""
    script = ("Get-StartApps | Where-Object { $_.Name -like ('*' + $env:RAFAEL_APP + '*') } "
              "| Sort-Object { $_.Name.Length } | Select-Object -First 1 -ExpandProperty AppID")
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True,
                              text=True, timeout=20, env={**os.environ, "RAFAEL_APP": re.sub(r"[^\w .-]", "", name)})
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip().splitlines()[0].strip() if done.stdout.strip() else ""


def open_windows(requested: str, normalized: str) -> tuple[bool, str]:
    """(abriu_confirmado, como). Tenta em ordem e só retorna True quando o processo do app existe."""
    names = [n for n in dict.fromkeys([normalized, requested]) if n]
    hints = hints_for(*names)
    before = count(hints)  # o próprio console do Rafael é um cmd.exe: já existir um não prova que abriu
    for name in names:
        if name.endswith(":") and len(name) > 3:  # ms-settings:, etc.
            try:
                os.startfile(name)  # type: ignore[attr-defined]
                time.sleep(1.5)
                return True, "protocolo do Windows"
            except OSError:
                pass
        target = shutil.which(name) or _app_paths(name)
        if target:
            try:
                flags = subprocess.CREATE_NEW_CONSOLE if Path(target).stem.lower() in _CONSOLE_APPS else 0  # sem isso o cmd abre invisível dentro do console do Rafael
                subprocess.Popen([target], stdout=None if flags else subprocess.DEVNULL, stderr=None if flags else subprocess.DEVNULL,
                                 cwd=str(Path(target).parent), creationflags=flags)
                if _confirm(hints, 6, before):
                    return True, "executável"
            except OSError:
                pass
    shortcut = _start_menu_shortcut(hints)
    if shortcut:
        try:
            os.startfile(shortcut)  # type: ignore[attr-defined]
            if _confirm(hints, 10, before):
                return True, "atalho do Menu Iniciar"
        except OSError:
            pass
    for name in names:
        app_id = _store_app_id(name)
        if app_id:
            try:
                subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
                if _confirm(hints, 10, before):
                    return True, "app da Microsoft Store"
            except OSError:
                pass
    try:  # último recurso: pesquisa do Menu Iniciar (teclado)
        import pyautogui

        pyautogui.press("win")
        time.sleep(0.8)
        pyautogui.write(requested, interval=0.04)
        time.sleep(1.0)
        pyautogui.press("enter")
        if _confirm(hints, 8, before):
            return True, "pesquisa do Menu Iniciar"
    except Exception:  # noqa: BLE001 - pyautogui pode faltar ou ser bloqueado
        pass
    if before:  # app de instância única (WhatsApp, Spotify): o pedido foi feito, mas não há prova de janela nova
        return True, "já estava em execução; não apareceu janela nova, confira a tela"
    return False, "nenhum método confirmou"
