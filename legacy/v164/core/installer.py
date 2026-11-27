"""
MARK XL — Dependency auto-installer.

Called automatically on first launch and after engine reconfiguration.
Installs only the packages that are actually missing, then exits cleanly.
"""
from __future__ import annotations

import importlib.util
import platform
import subprocess
import sys
from typing import Callable

# ── Package lists ─────────────────────────────────────────────────────────
# Each entry: (import_name, pip_package_name)

_CORE: list[tuple[str, str]] = [
    ("PyQt6", "PyQt6"),
    ("psutil", "psutil"),
    ("PIL", "pillow"),
    ("sounddevice", "sounddevice"),
    ("numpy", "numpy"),
    ("requests", "requests"),
    ("google.genai", "google-genai>=2.22.0,<2.23"),
]

# Dependências opcionais de visão, captura e importação multimídia.
# Nunca são instaladas no perfil Lite sem pedido explícito.
_VISION: list[tuple[str, str]] = [
    ("pygetwindow",        "pygetwindow"),
    ("mss",                "mss"),
    ("cv2",                "opencv-python"),
    ("mediapipe",          "mediapipe"),
    ("soundfile",          "soundfile"),
    ("miniaudio",          "miniaudio"),
    ("pptx",               "python-pptx"),
    ("youtube_transcript_api", "youtube-transcript-api"),
]

# Instalações opcionais acionadas somente por comando explícito do usuário.
# A allowlist evita transformar uma frase natural em pip arbitrário.
_ON_DEMAND: dict[str, tuple[str, str]] = {
    "screen_capture": ("mss", "mss"),
    "rar_support": ("rarfile", "rarfile"),
    "gemini_live_support": ("google.genai", "google-genai>=2.22.0,<2.23"),
    # Vision remains opt-in. This key repairs broken/conflicting cv2 wheels
    # instead of treating a partial import as a valid installation.
    "vision_support": ("cv2", "opencv-python"),
}


# Windows-only (pywinauto, pycaw, win10toast, comtypes)
_WINDOWS: list[tuple[str, str]] = [
    ("comtypes",   "comtypes"),
    ("pycaw",      "pycaw"),
    ("win10toast", "win10toast"),
    ("pywinauto",  "pywinauto"),
]

# STT engine packages
_STT: dict[str, list[tuple[str, str]]] = {
    "whisper": [("faster_whisper", "faster-whisper")],
    "vosk":    [("vosk",           "vosk")],
}

# TTS engine packages
_TTS: dict[str, list[tuple[str, str]]] = {
    "edgetts":    [("edge_tts", "edge-tts")],
    # kokoro>=0.9 dropped AlbertModel/AutoModel from transformers — version pin is critical
    "kokoro":     [("kokoro",   "kokoro>=0.9"), ("soundfile", "soundfile")],
    "elevenlabs": [],   # uses only requests, already in core
}




# Pacotes opcionais agrupados por capacidade. O núcleo não puxa estas
# dependências apenas porque o Rafael possui a funcionalidade.
_OPTIONAL_GROUPS: dict[str, list[tuple[str, str]]] = {
    "web": [
        ("bs4", "beautifulsoup4"),
        ("duckduckgo_search", "duckduckgo-search"),
    ],
    "browser": [
        ("playwright", "playwright"),
    ],
    "documents": [
        ("openpyxl", "openpyxl"), ("odf", "odfpy"), ("pypdf", "pypdf"),
        ("pandas", "pandas"), ("pdfplumber", "pdfplumber"),
        ("docx", "python-docx"), ("pptx", "python-pptx"),
        ("reportlab", "reportlab"), ("rarfile", "rarfile"),
        ("youtube_transcript_api", "youtube-transcript-api"),
    ],
    "automation": [
        ("pyautogui", "pyautogui"), ("pyperclip", "pyperclip"),
        ("pygetwindow", "pygetwindow"), ("send2trash", "send2trash"),
        ("serial", "pyserial"), ("paho.mqtt", "paho-mqtt"),
    ],
    # Projetos open source: sqlglot (MIT), ruff (MIT), trafilatura (Apache-2.0).
    "dev": [
        ("sqlglot", "sqlglot"), ("ruff", "ruff"), ("trafilatura", "trafilatura"),
        ("vosk", "vosk"),  # ativação por palavra offline (Apache-2.0)
    ],
    "dashboard": [
        ("fastapi", "fastapi"), ("uvicorn", "uvicorn[standard]"),
        ("cryptography", "cryptography"), ("multipart", "python-multipart"),
        ("qrcode", "qrcode[pil]"),
    ],
}

# ── Helpers ───────────────────────────────────────────────────────────────

def _available(module: str) -> bool:
    """Return True if the module can be imported (no actual import)."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, AttributeError, ValueError):
        return False


def _opencv_surface_usable() -> bool:
    """Check the small cv2 API required by camera/face features."""
    if not _available("cv2"):
        return False
    try:
        import cv2
        return all(callable(getattr(cv2, name, None)) for name in (
            "CascadeClassifier", "VideoCapture", "cvtColor", "resize", "equalizeHist",
        ))
    except Exception:
        return False


def _repair_opencv(log: Callable | None = None) -> bool:
    """Remove conflicting wheels and force-reinstall the regular camera wheel."""
    for package in (
        "opencv-python-headless",
        "opencv-contrib-python-headless",
        "opencv-contrib-python",
    ):
        subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", "-y", package],
            capture_output=True,
        )
    if log:
        log("SYS: pip install --force-reinstall --no-cache-dir opencv-python …")
    result = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--force-reinstall",
            "--no-cache-dir", "opencv-python", "--quiet",
            "--disable-pip-version-check",
        ],
        capture_output=True,
    )
    if result.returncode != 0 and log:
        stderr = result.stderr.decode(errors="replace").strip()
        log(f"ERR: opencv-python repair failed — {stderr[:180]}")
    return result.returncode == 0


def _pip(package: str, log: Callable | None = None) -> bool:
    if log:
        log(f"SYS: pip install {package} …")
    result = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", package,
            "--quiet", "--disable-pip-version-check",
        ],
        capture_output=True,
    )
    ok = result.returncode == 0
    if not ok and log:
        stderr = result.stderr.decode(errors="replace").strip()
        log(f"ERR: {package} install failed — {stderr[:140]}")
    return ok


def install_optional_group(group: str, log: Callable | None = None) -> dict:
    """Instala apenas um conjunto explícito de dependências opcionais."""
    key = str(group or "").strip().lower()
    specs = _OPTIONAL_GROUPS.get(key)
    if specs is None:
        return {"ok": False, "group": key, "error": "grupo opcional não permitido"}
    missing = [(mod, pkg) for mod, pkg in specs if not _available(mod)]
    if not missing:
        return {"ok": True, "group": key, "installed": [], "already_installed": True}
    installed = []
    failed = []
    for mod, pkg in missing:
        if _pip(pkg, log):
            importlib.invalidate_caches()
            if _available(mod):
                installed.append(pkg)
            else:
                failed.append(pkg)
        else:
            failed.append(pkg)
    return {"ok": not failed, "group": key, "installed": installed, "failed": failed}

# ── Public API ────────────────────────────────────────────────────────────

def install_optional_dependency(feature: str, log: Callable | None = None) -> dict:
    """Install one small, explicitly requested optional feature.

    Only features in ``_ON_DEMAND`` are accepted.  This function is intentionally
    separate from startup installation: the Lite profile never installs vision
    packages just because the assistant started.
    """
    key = str(feature or "").strip().lower()
    spec = _ON_DEMAND.get(key)
    if spec is None:
        return {"ok": False, "feature": key, "error": "recurso opcional não permitido"}

    module, package = spec
    if key == "vision_support":
        if _opencv_surface_usable():
            if log:
                log("SYS: OpenCV está instalado e disponibiliza a API de câmera necessária.")
            return {"ok": True, "feature": key, "package": package, "already_installed": True}
        if log:
            log("SYS: OpenCV está ausente ou incompleto; removendo variantes conflitantes e reparando opencv-python…")
        ok = _repair_opencv(log)
        importlib.invalidate_caches()
        return {
            "ok": bool(ok),
            "feature": key,
            "package": package,
            "already_installed": False,
            "restart_required": True,
            "error": "reinicie o Rafael para recarregar o cv2" if not ok else "",
        }

    if _available(module) and key != "gemini_live_support":
        if log:
            log(f"SYS: dependência {package} já está instalada.")
        return {"ok": True, "feature": key, "package": package, "already_installed": True}

    if log:
        log(f"SYS: instalando dependência opcional {package}…")
    ok = _pip(package, log)
    importlib.invalidate_caches()
    available = _available(module)
    if ok and available:
        if log:
            log(f"SYS: dependência {package} instalada; reinicie a captura se necessário.")
        return {"ok": True, "feature": key, "package": package, "already_installed": False}
    return {
        "ok": False,
        "feature": key,
        "package": package,
        "error": "a instalação terminou sem disponibilizar o módulo",
    }


def install_for_config(config: dict, log: Callable | None = None) -> None:
    """
    Install all missing packages required by *config*.

    Blocking — always call from a background thread.
    Progress is reported via the optional *log* callback (receives a str).
    """
    stt = str(config.get("stt_engine", "whisper") or "whisper").lower()
    tts = str(config.get("tts_engine", "edgetts") or "edgetts").lower()
    profile = str(config.get("profile", config.get("mark_profile", "lite")) or "lite").lower()
    full_profile = profile in {"full", "f", "vision"} or bool(config.get("vision_enabled"))
    browser_enabled = bool(config.get("browser_enabled") or config.get("playwright_enabled"))

    needed: list[tuple[str, str]] = list(_CORE)

    # O perfil Lite instala só o núcleo. Capacidades opcionais entram quando
    # explicitamente configuradas; isso evita uma instalação pesada por padrão.
    optional_groups = config.get("optional_groups", [])
    if isinstance(optional_groups, str):
        optional_groups = [x.strip() for x in optional_groups.split(",") if x.strip()]
    if full_profile:
        needed += _VISION
        if platform.system() == "Windows":
            needed += _WINDOWS
        optional_groups = list(optional_groups) + ["web", "documents", "automation", "dashboard"]
    for group in optional_groups if isinstance(optional_groups, (list, tuple, set)) else []:
        needed += _OPTIONAL_GROUPS.get(str(group).strip().lower(), [])

    needed += _STT.get(stt, [])
    needed += _TTS.get(tts, [])
    if browser_enabled:
        needed += _OPTIONAL_GROUPS["browser"]

    # Deduplicate (preserve order, key = pip name)
    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for mod, pkg in needed:
        if pkg not in seen:
            seen.add(pkg)
            unique.append((mod, pkg))

    missing = [(mod, pkg) for mod, pkg in unique if not _available(mod)]

    if not missing:
        if log:
            log("SYS: All dependencies already installed ✓")
        return

    pkg_names = ", ".join(p for _, p in missing)
    if log:
        log(f"SYS: Installing {len(missing)} package(s): {pkg_names}")

    for _mod, pkg in missing:
        _pip(pkg, log)

    # Playwright só é instalado quando o recurso de navegador foi solicitado.
    # O pacote já pode ter sido tentado no loop acima; nunca repetimos o pip.
    if browser_enabled:
        playwright_was_requested = any(pkg == "playwright" for _, pkg in missing)
        if not _available("playwright") and playwright_was_requested:
            if log:
                log("ERR: Playwright não ficou disponível após a instalação; Chromium não será baixado.")
        elif not _available("playwright"):
            _pip("playwright", log)
        if _available("playwright"):
            if log:
                log("SYS: Baixando o navegador Playwright Chromium (~150 MB, uma vez)…")
            result = subprocess.run(
                [sys.executable, "-m", "playwright", "install", "chromium"],
                capture_output=True,
            )
            if result.returncode != 0 and log:
                log("ERR: falha ao instalar o navegador Playwright; o pacote Python foi mantido.")
            elif log:
                log("SYS: Navegador Playwright pronto.")

    if log:
        log("SYS: All dependencies ready ✓")
