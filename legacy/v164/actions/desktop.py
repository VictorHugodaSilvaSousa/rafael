#desktop.py
import ast
import io
import os
import sys

import json
import shutil
import subprocess
import tempfile
import platform
from pathlib import Path
from datetime import datetime

from core.model_config import get_text_model

try:
    import pyautogui
    _PYAUTOGUI = True
except Exception:
    _PYAUTOGUI = False

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"


def _get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

def _get_api_key() -> str:
    from core.secret_store import gemini_api_key
    return gemini_api_key(_get_base_dir() / "config" / "api_keys.json")
    
def _get_desktop() -> Path:
    if _OS == "Linux":
        xdg = os.environ.get("XDG_DESKTOP_DIR", "")
        if xdg and Path(xdg).exists():
            return Path(xdg)
    return Path.home() / "Desktop"

class _SafePath:
    """Small read-only Path facade for generated desktop automation code."""

    def __init__(self, value="."):
        self._path = Path(value).expanduser().resolve()

    @classmethod
    def home(cls):
        return cls(Path.home())

    def __truediv__(self, other):
        return type(self)(self._path / str(other))

    def __fspath__(self):
        return str(self._path)

    def __str__(self):
        return str(self._path)

    def __repr__(self):
        return f"_SafePath({self._path!s})"

    @property
    def name(self):
        return self._path.name

    @property
    def suffix(self):
        return self._path.suffix

    @property
    def stem(self):
        return self._path.stem

    @property
    def parent(self):
        return type(self)(self._path.parent)

    def exists(self):
        return self._path.exists()

    def is_file(self):
        return self._path.is_file()

    def is_dir(self):
        return self._path.is_dir()

    def resolve(self):
        return type(self)(self._path)

    def expanduser(self):
        return type(self)(self._path)

    def stat(self):
        return self._path.stat()

    def iterdir(self):
        return (type(self)(item) for item in self._path.iterdir())

    def read_text(self, encoding="utf-8"):
        return self._path.read_text(encoding=encoding)

    def read_bytes(self):
        return self._path.read_bytes()


def _build_sandbox() -> dict:

    import time

    safe_builtins = {
        "print": print,
        "len": len, "str": str, "int": int, "float": float,
        "bool": bool, "list": list, "dict": dict, "tuple": tuple,
        "range": range, "enumerate": enumerate, "sorted": sorted,
        "isinstance": isinstance, "hasattr": hasattr, "getattr": getattr,
        "max": max, "min": min, "sum": sum, "abs": abs,
        "zip": zip, "map": map, "filter": filter,
    }

    sandbox = {
        "__builtins__": safe_builtins,
        "Path": _SafePath,

        "time": time,
        "shutil": type("shutil", (), {
            "copy2":      shutil.copy2,
            "copytree":   shutil.copytree,
            "disk_usage": shutil.disk_usage,
        })(),
        "os_path": os.path,  
    }

    if _PYAUTOGUI:
        sandbox["pyautogui"] = pyautogui

    if _OS == "Windows":
        try:
            import winreg
            # Expose only read-only registry primitives. Do not expose ctypes:
            # the full ctypes module could call arbitrary native APIs and would
            # violate the desktop sandbox contract.
            sandbox["winreg"] = type("winreg", (), {
                "OpenKey":      winreg.OpenKey,
                "QueryValueEx": winreg.QueryValueEx,
                "HKEY_CURRENT_USER": winreg.HKEY_CURRENT_USER,
            })()
        except ImportError:
            pass

    return sandbox


def _validate_generated_code(code: str) -> str | None:
    """Validador legado mantido para compatibilidade; código nunca é executado."""
    blocked_names = {"__import__", "eval", "exec", "compile", "open", "input", "globals", "locals", "vars", "getattr", "setattr", "delattr"}
    blocked_nodes = (ast.Import, ast.ImportFrom, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.With, ast.AsyncWith, ast.Try, ast.Raise, ast.Delete)
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return f"Código gerado inválido: {exc.msg}."
    for node in ast.walk(tree):
        if isinstance(node, blocked_nodes):
            return f"Ação bloqueada: construção {type(node).__name__} não permitida."
        if isinstance(node, ast.Name) and node.id in blocked_names:
            return f"Ação bloqueada: nome {node.id} não permitido."
        if isinstance(node, ast.Attribute) and node.attr.startswith("_"):
            return "Ação bloqueada: acesso a atributo privado não permitido."
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in blocked_names:
            return f"Ação bloqueada: chamada {node.func.id} não permitida."
    return None


def _desktop_root() -> Path:
    return _get_desktop().expanduser().resolve()


def _safe_desktop_path(value: str, *, must_exist: bool = False) -> Path | None:
    """Resolve somente caminhos dentro da Área de Trabalho configurada."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        path = Path(value).expanduser().resolve()
        root = _desktop_root()
        if path != root and root not in path.parents:
            return None
        if must_exist and not path.exists():
            return None
        return path
    except (OSError, RuntimeError, TypeError):
        return None


def _execute_generated_plan(payload: str, *, confirmed: bool = False, player=None) -> str:
    """Executa somente operações declarativas e allowlisted; não interpreta Python."""
    if not payload or payload.strip().upper() == "UNSAFE":
        return "Essa tarefa não pode ser executada com segurança."
    text = payload.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1]).strip()
    try:
        plan = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return "Ação bloqueada: o modelo deve retornar um plano JSON declarativo, não código."
    if not isinstance(plan, dict) or not isinstance(plan.get("steps"), list):
        return "Ação bloqueada: plano inválido."
    steps = plan["steps"]
    if not steps or len(steps) > 8:
        return "Ação bloqueada: o plano deve conter entre 1 e 8 etapas."

    results = []
    for step in steps:
        if not isinstance(step, dict):
            return "Ação bloqueada: etapa inválida."
        operation = str(step.get("op", "")).lower().strip()
        if operation == "list_desktop":
            results.append(list_desktop())
        elif operation == "stats":
            results.append(get_desktop_stats())
        elif operation in {"copy_file", "copy_tree"}:
            if not confirmed:
                return "Confirmação explícita necessária para copiar arquivos."
            source = _safe_desktop_path(step.get("source", ""), must_exist=True)
            destination = _safe_desktop_path(step.get("destination", ""))
            if source is None or destination is None:
                return "Ação bloqueada: origem e destino devem estar dentro da Área de Trabalho."
            if operation == "copy_file" and not source.is_file():
                return "Ação bloqueada: a origem não é um arquivo."
            if operation == "copy_tree" and not source.is_dir():
                return "Ação bloqueada: a origem não é uma pasta."
            if destination.exists() and not bool(step.get("overwrite", False)):
                return "Ação bloqueada: o destino já existe; informe overwrite=true após revisar."
            destination.parent.mkdir(parents=True, exist_ok=True)
            if operation == "copy_file":
                shutil.copy2(source, destination)
            else:
                shutil.copytree(source, destination, dirs_exist_ok=bool(step.get("overwrite", False)))
            results.append(f"Copiado: {source.name} -> {destination}")
        else:
            return f"Ação bloqueada: operação '{operation}' não permitida."
    return "\n\n".join(results) if results else "Nenhuma etapa executada."


def _execute_generated_code(code: str, player=None, confirmed: bool = False) -> str:
    """Compatibilidade de API: recebe o texto do modelo, mas só aceita plano JSON."""
    return _execute_generated_plan(code, confirmed=confirmed, player=player)


def _ask_gemini_for_desktop_action(task: str) -> str:

    from google import genai as _genai
    _client = _genai.Client(api_key=_get_api_key())

    desktop = str(_get_desktop())

    prompt = f"""You are a desktop automation planner.
Current OS: {_OS}
Desktop path: {desktop}

Create a small declarative JSON plan for the task below. Never output Python, shell commands or markdown.
Allowed operations only:
- {{"op":"list_desktop"}}
- {{"op":"stats"}}
- {{"op":"copy_file","source":"...","destination":"...","overwrite":false}}
- {{"op":"copy_tree","source":"...","destination":"...","overwrite":false}}

Paths must remain inside the configured Desktop directory. Do not delete, move, rename, open applications, click, type, use a browser, access credentials or run code.
If the task cannot be completed using the operations above, output exactly: UNSAFE

Output only JSON in this shape:
{{"steps":[{{"op":"list_desktop"}}]}}

Task: {task}"""

    try:
        response = _client.models.generate_content(model=get_text_model(), contents=prompt)

        plan = (getattr(response, "text", "") or "").strip()

        if plan.startswith("```"):
            lines = plan.splitlines()
            plan = "\n".join(lines[1:-1]).strip()
        return plan

    except Exception as e:
        return f"ERROR: {e}"

def set_wallpaper(image_path: str) -> str:
    path = Path(image_path).expanduser().resolve()
    if not path.exists():
        return f"Image not found: {image_path}"
    if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
        return f"Unsupported format: {path.suffix}. Use jpg, png, bmp or webp."

    try:
        if _OS == "Windows":
            import ctypes
            if path.suffix.lower() in {".webp", ".png"}:
                try:
                    from PIL import Image
                    with tempfile.NamedTemporaryFile(suffix=".bmp", delete=False) as handle:
                        bmp_path = Path(handle.name)

                    Image.open(path).convert("RGB").save(bmp_path, "BMP")
                    path = bmp_path
                except ImportError:
                    pass 
            ctypes.windll.user32.SystemParametersInfoW(20, 0, str(path), 3)
            return f"Wallpaper set: {path.name}"

        elif _OS == "Darwin":
            script = (
                f'tell application "System Events" to tell every desktop to '
                f'set picture to POSIX file "{path}"'
            )
            subprocess.run(["osascript", "-e", script], capture_output=True)
            return f"Wallpaper set: {path.name}"

        else:
            desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
            uri = f"file://{path}"

            if "gnome" in desktop_env or "unity" in desktop_env:
                subprocess.run([
                    "gsettings", "set", "org.gnome.desktop.background",
                    "picture-uri", uri
                ], capture_output=True)
                subprocess.run([
                    "gsettings", "set", "org.gnome.desktop.background",
                    "picture-uri-dark", uri
                ], capture_output=True)

            elif "kde" in desktop_env:
                # KDE Plasma
                script = f"""
var allDesktops = desktops();
for (var i = 0; i < allDesktops.length; i++) {{
    d = allDesktops[i];
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", "file://{path}");
}}
"""
                subprocess.run(
                    ["qdbus", "org.kde.plasmashell", "/PlasmaShell",
                     "org.kde.PlasmaShell.evaluateScript", script],
                    capture_output=True
                )

            elif "xfce" in desktop_env:
                subprocess.run([
                    "xfconf-query", "-c", "xfce4-desktop",
                    "-p", "/backdrop/screen0/monitor0/workspace0/last-image",
                    "-s", str(path)
                ], capture_output=True)

            else:
                result = subprocess.run(
                    ["feh", "--bg-scale", str(path)],
                    capture_output=True
                )
                if result.returncode != 0:
                    return (
                        f"Could not set wallpaper automatically on {desktop_env}. "
                        f"Try manually or install 'feh'."
                    )

            return f"Wallpaper set: {path.name}"

    except Exception as e:
        return f"Could not set wallpaper: {e}"


def set_wallpaper_from_url(url: str) -> str:
    """Baixa somente uma imagem HTTP(S) pequena e válida para o papel de parede."""
    tmp = None
    try:
        from urllib.parse import urlparse
        import ipaddress
        import socket
        import urllib.request

        parsed = urlparse(str(url).strip())
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or not parsed.hostname:
            return "URL bloqueada: use apenas http:// ou https:// com um host válido."

        try:
            resolved = socket.getaddrinfo(parsed.hostname, None)
            addresses = {item[4][0] for item in resolved}
            if any(
                ipaddress.ip_address(address).is_private
                or ipaddress.ip_address(address).is_loopback
                or ipaddress.ip_address(address).is_link_local
                or ipaddress.ip_address(address).is_reserved
                for address in addresses
            ):
                return "URL bloqueada: hosts locais ou redes privadas não são permitidos."
        except (OSError, ValueError):
            return "URL bloqueada: não foi possível validar o host."

        request = urllib.request.Request(
            str(url), headers={"User-Agent": "Rafael/1.0"}
        )

        class _NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        opener = urllib.request.build_opener(_NoRedirect)
        with opener.open(request, timeout=15) as response:
            content_type = (response.headers.get_content_type() or "").lower()
            if content_type and not content_type.startswith("image/"):
                return "Download bloqueado: o endereço não retornou uma imagem."
            data = response.read(10 * 1024 * 1024 + 1)
            if len(data) > 10 * 1024 * 1024:
                return "Download bloqueado: a imagem excede o limite de 10 MB."

        suffix = Path(parsed.path).suffix.lower()
        if suffix not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
            suffix = ".jpg"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
            tmp = Path(handle.name)
            tmp.write_bytes(data)

        try:
            from PIL import Image
            with Image.open(tmp) as image:
                image.verify()
        except Exception:
            return "Download bloqueado: o conteúdo não é uma imagem válida."
        return set_wallpaper(str(tmp))
    except Exception as e:
        return f"Could not download wallpaper: {e}"
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except Exception:
                pass


def get_current_wallpaper() -> str:
    try:
        if _OS == "Windows":
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop"
            )
            val, _ = winreg.QueryValueEx(key, "Wallpaper")
            winreg.CloseKey(key)
            return f"Current wallpaper: {val}"

        elif _OS == "Darwin":
            script = (
                'tell application "System Events" to get picture of desktop 1'
            )
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True
            )
            return f"Current wallpaper: {result.stdout.strip()}"

        else:
            desktop_env = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
            if "gnome" in desktop_env or "unity" in desktop_env:
                result = subprocess.run(
                    ["gsettings", "get", "org.gnome.desktop.background", "picture-uri"],
                    capture_output=True, text=True
                )
                return f"Current wallpaper: {result.stdout.strip()}"
            return "Wallpaper path retrieval not supported for this desktop environment."

    except Exception as e:
        return f"Could not get wallpaper: {e}"

FILE_TYPE_MAP = {
    "Images":      {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".heic"},
    "Documents":   {".pdf", ".doc", ".docx", ".txt", ".xls", ".xlsx",
                    ".ppt", ".pptx", ".csv", ".odt", ".ods", ".odp"},
    "Videos":      {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm", ".m4v"},
    "Music":       {".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a"},
    "Archives":    {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "Code":        {".py", ".js", ".ts", ".html", ".css", ".json", ".xml",
                    ".cpp", ".java", ".cs", ".go", ".rs", ".sh", ".php"},
    "Executables": {".exe", ".msi", ".bat", ".cmd", ".sh", ".appimage", ".deb", ".rpm"},
}

_SKIP_EXTENSIONS = {
    "Windows": {".lnk", ".url"},
    "Darwin":  {".webloc"},
    "Linux":   {".desktop"},
}


def organize_desktop(mode: str = "by_type") -> str:
    desktop       = _get_desktop()
    skip_exts     = _SKIP_EXTENSIONS.get(_OS, set())
    moved, skipped = [], []

    for item in desktop.iterdir():
        if item.is_dir() or item.name.startswith("."):
            continue
        if item.suffix.lower() in skip_exts:
            continue

        if mode == "by_date":
            mtime       = datetime.fromtimestamp(item.stat().st_mtime)
            folder_name = mtime.strftime("%Y-%m")
        else:
            ext         = item.suffix.lower()
            folder_name = "Others"
            for folder, exts in FILE_TYPE_MAP.items():
                if ext in exts:
                    folder_name = folder
                    break

        target_dir = desktop / folder_name
        target_dir.mkdir(exist_ok=True)
        new_path = target_dir / item.name

        if new_path.exists():
            skipped.append(item.name)
            continue

        shutil.move(str(item), str(new_path))
        moved.append(f"{item.name} → {folder_name}/")

    result = f"Desktop organized ({mode}): {len(moved)} files moved."
    if moved:
        result += "\n" + "\n".join(moved[:8])
        if len(moved) > 8:
            result += f"\n... and {len(moved) - 8} more."
    if skipped:
        result += f"\n{len(skipped)} file(s) skipped (name conflict)."
    return result


def list_desktop() -> str:
    desktop = _get_desktop()
    items   = []
    for item in sorted(desktop.iterdir()):
        if item.name.startswith("."):
            continue
        if item.is_dir():
            try:
                count = len(list(item.iterdir()))
            except PermissionError:
                count = "?"
            items.append(f"📁 {item.name}/ ({count} items)")
        else:
            size     = item.stat().st_size
            size_str = (
                f"{size / 1024:.1f} KB" if size < 1024 * 1024
                else f"{size / 1024 / 1024:.1f} MB"
            )
            items.append(f"📄 {item.name} ({size_str})")

    if not items:
        return "Desktop is empty."
    return f"Desktop ({len(items)} items):\n" + "\n".join(items)


def clean_desktop() -> str:
    desktop     = _get_desktop()
    skip_exts   = _SKIP_EXTENSIONS.get(_OS, set())
    today       = datetime.now().strftime("%Y-%m-%d")
    archive_dir = desktop / f"Desktop Archive {today}"
    archive_dir.mkdir(exist_ok=True)

    moved = 0
    for item in desktop.iterdir():
        if item.is_dir() or item.name.startswith("."):
            continue
        if item.suffix.lower() in skip_exts:
            continue
        new_path = archive_dir / item.name
        if not new_path.exists():
            shutil.move(str(item), str(new_path))
            moved += 1

    return f"Desktop cleaned: {moved} files archived to '{archive_dir.name}'."


def get_desktop_stats() -> str:
    desktop    = _get_desktop()
    files      = [i for i in desktop.iterdir() if i.is_file()]
    folders    = [i for i in desktop.iterdir() if i.is_dir()]
    total_size = sum(f.stat().st_size for f in files if f.exists())
    size_str   = (
        f"{total_size / 1024:.1f} KB" if total_size < 1024 * 1024
        else f"{total_size / 1024 / 1024:.1f} MB"
    )
    return (
        f"Desktop stats ({_OS}):\n"
        f"  Files   : {len(files)}\n"
        f"  Folders : {len(folders)}\n"
        f"  Size    : {size_str}\n"
        f"  Path    : {desktop}"
    )

def desktop_control(
    parameters: dict = None,
    response=None,
    player=None,
    session_memory=None,
) -> str:
    """
    parameters:
        action : wallpaper | wallpaper_url | current_wallpaper |
                 organize  | clean | list | stats |
                 task (AI-powered)
        path   : image path for 'wallpaper'
        url    : image URL for 'wallpaper_url'
        mode   : 'by_type' or 'by_date' for 'organize'
        task   : natural language description for AI-powered actions
    """
    params = parameters or {}
    action = params.get("action", "").lower().strip()
    task   = params.get("task", "").strip()

    if player:
        player.write_log(f"[desktop] {action or task[:40]}")

    try:
        if action == "wallpaper":
            path = params.get("path", "")
            return set_wallpaper(path) if path else "No image path provided."

        elif action == "wallpaper_url":
            if not bool(params.get("confirmed", False)):
                return "Confirmação explícita necessária para baixar uma imagem da Internet."
            url = params.get("url", "")
            return set_wallpaper_from_url(url) if url else "No URL provided."

        elif action == "current_wallpaper":
            return get_current_wallpaper()

        elif action == "organize":
            if not bool(params.get("confirmed", False)):
                return "Confirmação explícita necessária para organizar arquivos da Área de Trabalho."
            return organize_desktop(params.get("mode", "by_type"))

        elif action == "clean":
            if not bool(params.get("confirmed", False)):
                return "Confirmação explícita necessária para arquivar arquivos da Área de Trabalho."
            return clean_desktop()

        elif action == "list":
            return list_desktop()

        elif action == "stats":
            return get_desktop_stats()

        elif action == "task" or task:
            if not bool(params.get("confirmed", False)):
                return "Confirmação explícita necessária para executar uma tarefa desktop gerada pelo modelo."
            actual_task = task or params.get("description", "")

            if not actual_task:
                return "Please describe what you want to do on the desktop."

            print(f"[Desktop] Asking Gemini: {actual_task}")
            if player:
                player.write_log("[Desktop] Generating action...")

            plan = _ask_gemini_for_desktop_action(actual_task)
            return _execute_generated_plan(plan, confirmed=True, player=player)

        else:
            if action:
                plan = _ask_gemini_for_desktop_action(action)
                return _execute_generated_plan(plan, confirmed=bool(params.get("confirmed", False)), player=player)

            return "No action or task specified."

    except Exception as e:
        print(f"[Desktop] Error: {e}")
        return f"Desktop control error: {e}"