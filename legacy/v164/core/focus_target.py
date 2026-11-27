"""Descobre onde a pessoa está escrevendo e cola o texto lá ("escreve aqui").

O Rafael vigia qual janela estava na frente (exceto as dele). Quando você diz "escreve aqui", ele traz essa janela de
volta à frente, confere que não é tela de senha/login e cola o texto (área de transferência + Ctrl+V, que aceita
acentos e texto longo). Depois restaura o que havia na área de transferência.

Limites: só Windows; só cola onde o cursor de texto já está (clique no campo antes); não digita em janela de login,
senha, pagamento ou cofre. Quem aprova é a pessoa (``human_approval``), esta parte só executa.
"""
from __future__ import annotations

import ctypes
import os
import re
import threading
import time
from typing import Any, Callable

BLOCKED_TITLE = re.compile(r"senha|password|login|entrar|sign in|iniciar sess|pagamento|checkout|cart[aã]o|cofre|bitwarden|"
                           r"keepass|1password|lastpass|credential|credencia", re.I)
SKIP_CLASSES = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "NotifyIconOverflowWindow"}
SKIP_TITLE_PREFIX = ("MARK L",)  # console do Rafael (as janelas dele já saem pelo PID)
MAX_TYPED_CHARS = 8000
MAX_AGE_S = 900  # janela vista há mais de 15 min não vale

_last: dict[str, Any] = {}
_lock = threading.Lock()
_started = False


def _user32():
    return ctypes.windll.user32  # type: ignore[attr-defined]


def foreground_info() -> dict[str, Any] | None:
    """Janela que está na frente agora: hwnd, título, programa. None se não der para ler (ou não é Windows)."""
    try:
        user32 = _user32()
        hwnd = int(user32.GetForegroundWindow())
        if not hwnd:
            return None
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    except (AttributeError, OSError):
        return None
    exe = ""
    try:
        import psutil

        exe = psutil.Process(pid.value).name()
    except Exception:  # noqa: BLE001 - processo sumiu ou sem permissão: só não sabemos o programa
        pass
    return {"hwnd": hwnd, "title": buf.value, "exe": exe, "pid": int(pid.value), "class": cls.value, "at": time.time()}


def _is_external(info: dict[str, Any] | None) -> bool:
    if not info or info["pid"] == os.getpid() or info["class"] in SKIP_CLASSES or not info["title"]:
        return False
    return not info["title"].startswith(SKIP_TITLE_PREFIX)


def remember_current() -> None:
    info = foreground_info()
    if _is_external(info):
        with _lock:
            _last.clear()
            _last.update(info or {})


def start_tracking(interval: float = 0.5) -> None:
    """Vigia a janela da frente em segundo plano (leve: uma chamada do Windows a cada meio segundo)."""
    global _started
    if _started:
        return
    _started = True

    def loop() -> None:
        while True:
            remember_current()
            time.sleep(interval)

    threading.Thread(target=loop, daemon=True, name="focus-target").start()


def current_target() -> dict[str, Any] | None:
    """Onde o texto vai cair: a janela da frente se não for do Rafael; senão a última que você estava usando."""
    now = foreground_info()
    if _is_external(now):
        return now
    with _lock:
        last = dict(_last)
    if last and time.time() - last.get("at", 0) <= MAX_AGE_S:
        return last
    return None


def describe(target: dict[str, Any] | None) -> str:
    if not target:
        return "nenhuma janela de escrita conhecida"
    return f"{target['title'][:70]} ({target['exe'] or 'programa'})"


def _bring_to_front(hwnd: int) -> bool:
    try:
        user32 = _user32()
        if int(user32.GetForegroundWindow()) == hwnd:
            return True
        user32.keybd_event(0x12, 0, 0, 0)  # Alt apertado e solto: o Windows deixa trocar o foco
        user32.keybd_event(0x12, 0, 2, 0)
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # restaurar
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.25)
        return int(user32.GetForegroundWindow()) == hwnd
    except (AttributeError, OSError):
        return False


def type_here(text: str, paste: Callable[[str], None] | None = None, target: dict[str, Any] | None = None) -> dict[str, Any]:
    """Cola ``text`` na janela de escrita. Devolve ok/message dizendo exatamente onde foi."""
    text = str(text or "").replace("\x00", "")[:MAX_TYPED_CHARS]
    if not text.strip():
        return {"ok": False, "message": "Não tenho texto para escrever."}
    target = target or current_target()
    if target is None:
        return {"ok": False, "message": "Não sei onde você está escrevendo. Clique no campo de texto e peça de novo."}
    if BLOCKED_TITLE.search(target["title"]):
        return {"ok": False, "message": f"Não escrevo em tela de login, senha ou pagamento ({describe(target)})."}
    if not _bring_to_front(target["hwnd"]):
        return {"ok": False, "message": f"Não consegui voltar para {describe(target)}. Clique nela e peça de novo."}
    try:
        (paste or _paste)(text)
    except Exception as exc:  # noqa: BLE001 - pyautogui/pyperclip ausentes ou bloqueados
        return {"ok": False, "message": f"Não consegui colar ({type(exc).__name__}). Falta pyautogui/pyperclip?"}
    return {"ok": True, "window": describe(target), "chars": len(text),
            "message": f"Colei {len(text.split())} palavras em {describe(target)}. Confira na tela."}


def _paste(text: str) -> None:
    import pyautogui
    import pyperclip

    try:
        before = pyperclip.paste()
    except Exception:  # noqa: BLE001
        before = None
    pyperclip.copy(text)
    time.sleep(0.1)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.3)
    if before is not None:
        pyperclip.copy(before)
