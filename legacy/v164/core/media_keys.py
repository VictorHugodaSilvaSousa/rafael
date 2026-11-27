"""Controle de música e vídeo pelas teclas de mídia do Windows (play/pause, parar, próxima, anterior, volume).

Funciona com qualquer player que escute as teclas de mídia (Spotify, YouTube no navegador, VLC...), como o teclado do
notebook. Não lê o que está tocando e não abre nada: só envia a tecla. Fora do Windows devolve ``ok: False``.
"""
from __future__ import annotations

import sys
from typing import Callable

KEYS = {"playpause": 0xB3, "stop": 0xB2, "next": 0xB0, "prev": 0xB1, "mute": 0xAD, "vol_down": 0xAE, "vol_up": 0xAF}
LABELS = {"playpause": "play/pausa", "stop": "parar", "next": "próxima", "prev": "anterior", "mute": "mudo",
          "vol_down": "volume menos", "vol_up": "volume mais"}
ALIASES = {"play": "playpause", "pause": "playpause", "pausar": "playpause", "tocar": "playpause", "parar": "stop",
           "proxima": "next", "próxima": "next", "anterior": "prev", "mudo": "mute", "mais": "vol_up", "menos": "vol_down"}


def _press_windows(vk: int) -> None:
    import ctypes

    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, 1, 0)  # KEYEVENTF_EXTENDEDKEY
    user32.keybd_event(vk, 0, 1 | 2, 0)  # ... | KEYEVENTF_KEYUP


def act(action: str) -> dict:
    """O que um botão de mídia faz. Voltar, pular e ±10 s usam o controle de mídia do Windows (a tecla "anterior" não faz nada num
    vídeo único e só mostra a barra de volume); se o player não suportar, cai na tecla de mídia ou avisa. Bloqueia ~1 s: chame fora da tela."""
    from core import now_playing

    if action in now_playing.CONTROL_ACTIONS:
        result = now_playing.control(action)
        if result["ok"]:
            return {"ok": True, "message": result["how"].capitalize() + "."}
        if action in ("prev", "next"):
            sent = press(action)  # sem controle de mídia: tenta a tecla (funciona em playlists)
            if sent["ok"]:
                return {"ok": True, "message": "Enviei a tecla " + LABELS[action] + " (o player pode ignorar)."}
        if "nada" in result["how"]:
            return {"ok": False, "message": "Nada tocando agora."}
        verb = "voltar" if action in ("prev", "seek_back") else "avançar"
        return {"ok": False, "message": f"Este player não deixa {verb}."}
    return press(action)


def press(action: str, sender: Callable[[int], None] | None = None) -> dict:
    """Envia a tecla de mídia. ``sender`` existe para teste."""
    key = ALIASES.get(str(action).strip().lower(), str(action).strip().lower())
    if key not in KEYS:
        return {"ok": False, "message": "Ação de mídia: " + ", ".join(KEYS)}
    send = sender or (_press_windows if sys.platform == "win32" else None)
    if send is None:
        return {"ok": False, "message": "Controle de mídia só no Windows."}
    try:
        send(KEYS[key])
    except Exception as exc:  # noqa: BLE001 - qualquer falha do sistema vira mensagem
        return {"ok": False, "message": f"Não consegui enviar a tecla de mídia ({exc.__class__.__name__})."}
    return {"ok": True, "action": key, "message": f"Enviei {LABELS[key]}."}
