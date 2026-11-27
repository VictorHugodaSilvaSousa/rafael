"""Contexto de reunião: quando você entra numa chamada (Meet, Zoom, Teams), o Rafael pausa a música sozinho.

Só olha os TÍTULOS das janelas abertas (nada de áudio, tela ou conteúdo) e só envia a tecla de pausa do Windows. Não volta a
tocar sozinho (``resume=False``), a menos que você configure ``"meeting": {"resume": true}``. Desligue com
``"meeting": {"enabled": false}`` no config. Tem anti-oscilação: a reunião só "acaba" depois de 2 leituras seguidas sem ela.
"""
from __future__ import annotations

import re
import sys
import threading
from typing import Callable

MEETING = re.compile(r"(^Meet - [a-z]{3}-[a-z]{4}-[a-z]{3})|(Zoom Meeting)|(Zoom Workplace.*Meeting)|"
                     r"((Meeting|Reunião|Chamada|Call)\b.*\|\s*Microsoft Teams)|(\|\s*Microsoft Teams.*(Meeting|Reunião|Chamada))|"
                     r"(^Google Meet\b)|(Meet - .* - Google Chrome)", re.I)


def visible_titles() -> list[str]:
    """Títulos das janelas visíveis do Windows (vazio fora do Windows)."""
    if sys.platform != "win32":
        return []
    import ctypes

    user32, titles = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def collect(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                titles.append(buffer.value)
        return True

    user32.EnumWindows(collect, 0)
    return titles


def in_meeting(titles: list[str] | None = None) -> bool:
    return any(MEETING.search(t) for t in (visible_titles() if titles is None else titles))


class MeetingWatcher:
    def __init__(self, pause: Callable[[], object], is_playing: Callable[[], bool], titles: Callable[[], list[str]] = visible_titles,
                 on_change: Callable[[bool], None] | None = None, resume: bool = False, interval: float = 15.0):
        self._pause, self._playing, self._titles = pause, is_playing, titles
        self._on_change, self._resume, self._interval = on_change, resume, interval
        self.active = False
        self._paused_by_me = False
        self._misses = 0
        self._stop = threading.Event()

    def step(self) -> str:
        """Uma leitura. Devolve 'start', 'end' ou '' (nada mudou)."""
        meeting = in_meeting(self._titles())
        if meeting:
            self._misses = 0
            if not self.active:
                self.active = True
                if self._playing():
                    self._pause()
                    self._paused_by_me = True
                if self._on_change:
                    self._on_change(True)
                return "start"
            return ""
        if self.active:
            self._misses += 1
            if self._misses >= 2:
                self.active, self._misses = False, 0
                if self._resume and self._paused_by_me:
                    self._pause()  # a mesma tecla toca de novo
                self._paused_by_me = False
                if self._on_change:
                    self._on_change(False)
                return "end"
        return ""

    def start(self) -> None:
        def loop() -> None:
            while not self._stop.wait(self._interval):
                try:
                    self.step()
                except Exception:  # noqa: BLE001 - o vigia nunca derruba o Rafael
                    pass

        threading.Thread(target=loop, name="meeting-watch", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()


def default_watcher(config: dict | None = None, on_change: Callable[[bool], None] | None = None) -> MeetingWatcher | None:
    """Vigia pronto para o Rafael, ou None se estiver desligado no config."""
    cfg = (config or {}).get("meeting")
    cfg = cfg if isinstance(cfg, dict) else {}
    if cfg.get("enabled") is False:
        return None
    from core.media_keys import press
    from core.now_playing import current

    return MeetingWatcher(lambda: press("playpause"), lambda: bool(current().get("playing")), on_change=on_change,
                          resume=bool(cfg.get("resume", False)))
