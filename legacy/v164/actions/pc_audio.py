"""Skill pc_audio: o Rafael ouve o que está tocando no PC e conta o que foi dito.

Transcrição offline (Vosk) do loopback do alto-falante; só texto em memória, dos últimos
10 minutos. Ligar exige confirmação (aprovação humana): pode haver chamadas e conversas
de outras pessoas no áudio.
"""
from __future__ import annotations

from typing import Any

from core.local_ears import PcAudioListener

_LISTENER: PcAudioListener | None = None


def _listener() -> PcAudioListener:
    global _LISTENER
    if _LISTENER is None:
        _LISTENER = PcAudioListener()
    return _LISTENER


def set_listener(listener: PcAudioListener | None) -> None:
    """Troca o ouvinte (testes)."""
    global _LISTENER
    _LISTENER = listener


def pc_audio(parameters: dict | None = None, player=None) -> dict[str, Any]:
    p = parameters or {}
    action = str(p.get("action") or "transcript").strip().lower()
    listener = _listener()
    if action == "status":
        return {"ok": True, "listening": listener.active, "error": listener.error}
    if action == "start":
        if not bool(p.get("confirmed", False)):
            return {"ok": False, "requires_confirmation": True,
                    "message": "Vou transcrever o áudio que sai do PC (vídeos, chamadas). Confirme para ligar."}
        listener.start()
        if player:
            player.write_log("SYS: ouvindo o áudio do PC (offline; só texto, nada gravado).")
        return {"ok": True, "listening": True,
                "message": "Ouvindo o áudio do PC. Pergunte depois: o que eu estou ouvindo?"}
    if action == "stop":
        listener.stop()
        listener.clear()
        return {"ok": True, "listening": False, "message": "Parei de ouvir e apaguei a transcrição."}
    if action == "transcript":
        if not listener.active and not listener.transcript(600):
            return {"ok": False, "listening": False,
                    "message": "Não estou ouvindo o áudio do PC. Peça action=start primeiro."}
        text = listener.transcript(float(p.get("seconds", 120) or 120))
        return {"ok": True, "listening": listener.active,
                "transcript": text or "(nenhuma fala reconhecida nesse intervalo)", "error": listener.error}
    return {"ok": False, "message": "Use start, stop, status ou transcript."}
