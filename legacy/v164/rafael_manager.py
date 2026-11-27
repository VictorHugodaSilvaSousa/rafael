from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "memory" / "rafael_manager_state.json"
PID_PATH = ROOT / "memory" / "rafael_core.pid"
MAIN_PATH = ROOT / "main.py"
DESKTOP_SHORTCUT_NAME = "Rafael - Iniciar.lnk"
OPTIONAL_MODULES = (
    "dashboard",
    "resource_monitor",
    "light_automations",
    "topic_monitor",
    "proactive",
)
_OPTIONAL_MODULES = frozenset(OPTIONAL_MODULES)


def _default_state() -> dict[str, Any]:
    return {"disabled_workers": []}


def load_state(path: Path = STATE_PATH) -> dict[str, Any]:
    """Load only manager state; never reads or rewrites api_keys.json."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return _default_state()
    if not isinstance(payload, dict):
        return _default_state()
    disabled = payload.get("disabled_workers", [])
    if not isinstance(disabled, list):
        disabled = []
    normalized = sorted({
        str(item).strip().lower()
        for item in disabled
        if str(item).strip().lower() in _OPTIONAL_MODULES
    })
    return {"disabled_workers": normalized}


def save_state(state: dict[str, Any], path: Path = STATE_PATH) -> dict[str, Any]:
    """Persist a small, validated module preference atomically."""
    disabled = state.get("disabled_workers", []) if isinstance(state, dict) else []
    normalized = sorted({
        str(item).strip().lower()
        for item in disabled
        if str(item).strip().lower() in _OPTIONAL_MODULES
    })
    clean = {"disabled_workers": normalized}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(clean, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    return clean


def build_core_environment(state: dict[str, Any] | None = None) -> dict[str, str]:
    """Build a per-session environment without changing persistent config."""
    clean = state if state is not None else load_state()
    disabled = clean.get("disabled_workers", []) if isinstance(clean, dict) else []
    names = sorted({
        str(item).strip().lower()
        for item in disabled
        if str(item).strip().lower() in _OPTIONAL_MODULES
    })
    environment = os.environ.copy()
    environment["RAFAEL_MANAGER_ACTIVE"] = "1"
    environment["RAFAEL_DISABLED_WORKERS"] = ",".join(names)
    return environment


def _read_pid(path: Path = PID_PATH) -> int | None:
    try:
        pid = int(path.read_text(encoding="utf-8").strip())
        return pid if pid > 0 else None
    except (OSError, ValueError):
        return None


def _process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (OSError, ProcessLookupError):
        return False
    return True


def _clear_pid(path: Path = PID_PATH) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def status(path: Path = PID_PATH, state_path: Path = STATE_PATH) -> str:
    pid = _read_pid(path)
    state = load_state(state_path)
    disabled = state["disabled_workers"]
    disabled_text = ", ".join(disabled) if disabled else "nenhum override; configuração normal"
    if pid is not None and _process_exists(pid):
        return f"Rafael ativo (PID {pid}). Workers desativados nesta sessão: {disabled_text}."
    if pid is not None:
        _clear_pid(path)
    return f"Rafael parado. Workers desativados na próxima sessão: {disabled_text}."


def start(
    *,
    state_path: Path = STATE_PATH,
    pid_path: Path = PID_PATH,
    main_path: Path = MAIN_PATH,
) -> tuple[bool, str]:
    current = _read_pid(pid_path)
    if current is not None and _process_exists(current):
        return False, f"Rafael já está ativo (PID {current})."
    _clear_pid(pid_path)
    state = load_state(state_path)
    environment = build_core_environment(state)
    flags = 0
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    process = subprocess.Popen(
        [sys.executable, str(main_path)],
        cwd=str(ROOT),
        env=environment,
        stdin=subprocess.DEVNULL,
        creationflags=flags,
    )
    pid_path.parent.mkdir(parents=True, exist_ok=True)
    pid_path.write_text(str(process.pid) + "\n", encoding="utf-8")
    return True, f"Rafael iniciado (PID {process.pid})."


def stop(*, pid_path: Path = PID_PATH) -> tuple[bool, str]:
    pid = _read_pid(pid_path)
    if pid is None:
        return False, "Rafael já está parado."
    if not _process_exists(pid):
        _clear_pid(pid_path)
        return False, "Rafael já estava parado; registro antigo removido."

    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        )
    else:
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline and _process_exists(pid):
            time.sleep(0.05)
        if _process_exists(pid):
            os.kill(pid, signal.SIGKILL)
    _clear_pid(pid_path)
    return True, f"Rafael encerrado (PID {pid})."


def set_module(module: str, disabled: bool, *, state_path: Path = STATE_PATH) -> tuple[bool, str]:
    normalized = module.strip().lower()
    if normalized not in _OPTIONAL_MODULES:
        available = ", ".join(OPTIONAL_MODULES)
        return False, f"Módulo inválido. Opções: {available}."
    state = load_state(state_path)
    current = set(state["disabled_workers"])
    if disabled:
        current.add(normalized)
        action = "desativado"
    else:
        current.discard(normalized)
        action = "reativado"
    save_state({"disabled_workers": sorted(current)}, state_path)
    return True, f"Worker {normalized} {action} para a próxima inicialização."


def _desktop_directory(home: Path | None = None) -> Path | None:
    """Return the common Windows Desktop location without creating folders."""
    base = home or Path.home()
    candidates = [base / "Desktop", base / "Área de Trabalho"]
    one_drive = os.environ.get("OneDrive")
    if one_drive:
        candidates.extend([Path(one_drive) / "Desktop", Path(one_drive) / "Área de Trabalho"])
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def desktop_status(*, home: Path | None = None) -> str:
    desktop = _desktop_directory(home)
    if desktop is None:
        return "Área de Trabalho não localizada; nenhum atalho foi alterado."
    shortcut = desktop / DESKTOP_SHORTCUT_NAME
    if shortcut.is_file():
        return f"Atalho do Rafael presente em: {shortcut}"
    return "Atalho do Rafael ainda não foi criado na Área de Trabalho."


def add_desktop_shortcut(*, confirmed: bool = False, home: Path | None = None) -> tuple[bool, str]:
    """Create only the Rafael shortcut after explicit confirmation."""
    if not confirmed:
        return False, "requires_confirmation: confirme para criar o atalho na Área de Trabalho."
    if os.name != "nt":
        return False, "A criação do atalho está disponível apenas no Windows."
    target = ROOT / "Rafael_Manager.bat"
    if not target.is_file():
        return False, f"Launcher não encontrado: {target}"
    desktop = _desktop_directory(home)
    if desktop is None:
        return False, "Área de Trabalho não localizada; nenhum arquivo foi criado."
    shortcut = desktop / DESKTOP_SHORTCUT_NAME
    environment = os.environ.copy()
    environment.update({
        "RAFAEL_SHORTCUT_TARGET": str(target),
        "RAFAEL_SHORTCUT_PATH": str(shortcut),
        "RAFAEL_SHORTCUT_WORKDIR": str(ROOT),
    })
    script = (
        "$target=$env:RAFAEL_SHORTCUT_TARGET; "
        "$path=$env:RAFAEL_SHORTCUT_PATH; "
        "$workdir=$env:RAFAEL_SHORTCUT_WORKDIR; "
        "$shell=New-Object -ComObject WScript.Shell; "
        "$link=$shell.CreateShortcut($path); "
        "$link.TargetPath=$env:ComSpec; "
        "$link.Arguments=\"/d /c `\"$target`\" start\"; "
        "$link.WorkingDirectory=$workdir; "
        "$link.Description='Iniciar o Gerenciador Rafael Lite'; "
        "$link.WindowStyle=1; "
        "$link.Save()"
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            check=False,
            capture_output=True,
            text=True,
            env=environment,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except OSError as exc:
        return False, f"Não foi possível criar o atalho: {exc}"
    if result.returncode != 0 or not shortcut.is_file():
        detail = (result.stderr or result.stdout or "erro desconhecido").strip()
        return False, f"Não foi possível criar o atalho: {detail[:300]}"
    return True, f"Atalho criado na Área de Trabalho: {shortcut}"


def remove_desktop_shortcut(*, confirmed: bool = False, home: Path | None = None) -> tuple[bool, str]:
    """Remove only the exact shortcut created by this manager."""
    if not confirmed:
        return False, "requires_confirmation: confirme para remover o atalho da Área de Trabalho."
    desktop = _desktop_directory(home)
    if desktop is None:
        return False, "Área de Trabalho não localizada; nenhum arquivo foi removido."
    shortcut = desktop / DESKTOP_SHORTCUT_NAME
    try:
        shortcut.unlink()
    except FileNotFoundError:
        return False, "O atalho do Rafael não estava presente."
    except OSError as exc:
        return False, f"Não foi possível remover o atalho: {exc}"
    return True, "Atalho do Rafael removido da Área de Trabalho."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Gerenciador Rafael Lite: inicia o núcleo e controla workers opcionais."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="mostra o estado do núcleo e dos workers")
    sub.add_parser("start", help="inicia o núcleo sem alterar a configuração")
    sub.add_parser("stop", help="encerra o núcleo ativo")
    sub.add_parser("restart", help="encerra e inicia novamente o núcleo")
    sub.add_parser("reset", help="remove overrides temporários de workers")
    modules = sub.add_parser("modules", help="lista workers controláveis")
    modules.add_argument("--all", action="store_true", help="inclui a descrição dos nomes")
    enable = sub.add_parser("enable", help="reativa um worker na próxima sessão")
    enable.add_argument("module", choices=OPTIONAL_MODULES)
    disable = sub.add_parser("disable", help="desativa um worker na próxima sessão")
    disable.add_argument("module", choices=OPTIONAL_MODULES)
    desktop = sub.add_parser("desktop", help="controla o atalho da Área de Trabalho")
    desktop.add_argument("action", choices=("add", "remove", "status"))
    desktop.add_argument("--confirm", action="store_true", help="confirma criação ou remoção do atalho")
    return parser


def cli(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "status":
        print(status())
        return 0
    if args.command == "start":
        _, message = start()
        print(message)
        return 0
    if args.command == "stop":
        _, message = stop()
        print(message)
        return 0
    if args.command == "restart":
        stop()
        _, message = start()
        print(message)
        return 0
    if args.command == "reset":
        save_state(_default_state())
        print("Overrides temporários removidos; a configuração normal será usada na próxima sessão.")
        return 0
    if args.command == "modules":
        print("Workers opcionais controláveis: " + ", ".join(OPTIONAL_MODULES))
        return 0
    if args.command == "enable":
        _, message = set_module(args.module, False)
        print(message)
        return 0
    if args.command == "disable":
        _, message = set_module(args.module, True)
        print(message)
        return 0
    if args.command == "desktop":
        if args.action == "status":
            print(desktop_status())
            return 0
        if args.action == "add":
            ok, message = add_desktop_shortcut(confirmed=args.confirm)
        else:
            ok, message = remove_desktop_shortcut(confirmed=args.confirm)
        print(message)
        return 0 if ok else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(cli())
