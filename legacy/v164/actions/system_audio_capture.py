"""Windows system-audio loopback capture for Rafael.

Opt-in only: captures the active Windows playback endpoint (e.g. browser,
YouTube, Spotify, games) for live understanding. No audio is written to disk.
Uses python-sounddevice/PortAudio WASAPI loopback when available and falls back
to a Stereo Mix-style input device when the driver exposes one.
"""
from __future__ import annotations

import platform
import threading
import time
from typing import Callable, Optional

try:
    import numpy as np
except Exception:  # pragma: no cover - optional at import time
    np = None

try:
    import sounddevice as sd
except Exception:  # pragma: no cover
    sd = None

_OS = platform.system()
_LOCK = threading.RLock()
_THREAD: Optional[threading.Thread] = None
_STOP = threading.Event()
_CALLBACK: Optional[Callable[[bytes], None]] = None
_STATE: dict = {
    "active": False,
    "supported": _OS == "Windows",
    "device": None,
    "device_name": "",
    "backend": "",
    "error": "",
    "started_at": None,
}
_TARGET_RATE = 16_000
_BLOCKSIZE = 1024


def _hostapi_name(index: int) -> str:
    try:
        return str(sd.query_hostapis(index).get("name", "")) if sd else ""
    except Exception:
        return ""


def _devices() -> list[dict]:
    if sd is None:
        return []
    items: list[dict] = []
    try:
        for idx, info in enumerate(sd.query_devices()):
            host = _hostapi_name(int(info.get("hostapi", -1)))
            if "WASAPI" not in host.upper():
                continue
            out_channels = int(info.get("max_output_channels", 0))
            in_channels = int(info.get("max_input_channels", 0))
            if out_channels <= 0 and in_channels <= 0:
                continue
            items.append({
                "index": idx,
                "name": str(info.get("name", "")),
                "hostapi": host,
                "input_channels": in_channels,
                "output_channels": out_channels,
                "samplerate": float(info.get("default_samplerate", _TARGET_RATE) or _TARGET_RATE),
            })
    except Exception:
        return []
    return items


def _find_output(device: str = "") -> Optional[dict]:
    candidates = _devices()
    if not candidates:
        return None
    wanted = str(device or "").strip().lower()
    if wanted:
        for item in candidates:
            if wanted == str(item["index"]).lower() or wanted == item["name"].lower():
                return item
        for item in candidates:
            if wanted in item["name"].lower():
                return item
        return None
    try:
        default_out = sd.default.device[1] if isinstance(sd.default.device, (tuple, list)) else sd.default.device
        default_out = int(default_out)
        for item in candidates:
            if int(item["index"]) == default_out:
                return item
    except Exception:
        pass
    # Prefer a real render endpoint over synthetic loopback-looking names.
    for item in candidates:
        if item["output_channels"] > 0:
            return item
    return candidates[0]


def _find_stereo_mix() -> Optional[dict]:
    if sd is None:
        return None
    try:
        for idx, info in enumerate(sd.query_devices()):
            name = str(info.get("name", "")).lower()
            host = _hostapi_name(int(info.get("hostapi", -1))).lower()
            if "stereo mix" in name or "mixagem estereo" in name or "what u hear" in name:
                if int(info.get("max_input_channels", 0)) > 0:
                    return {
                        "index": idx,
                        "name": str(info.get("name", "")),
                        "hostapi": host,
                        "input_channels": int(info.get("max_input_channels", 1)),
                        "output_channels": int(info.get("max_output_channels", 0)),
                        "samplerate": float(info.get("default_samplerate", _TARGET_RATE) or _TARGET_RATE),
                    }
    except Exception:
        pass
    return None


def _to_pcm16_mono_16k(indata, sample_rate: float) -> bytes:
    if np is None:
        return bytes(indata)
    arr = np.asarray(indata)
    if arr.ndim == 2 and arr.shape[1] > 1:
        arr = arr.astype(np.float32, copy=False).mean(axis=1)
    else:
        arr = arr.reshape(-1)

    # sounddevice can return int16 directly; avoid unnecessary copies.
    if arr.dtype == np.int16 and int(sample_rate) == _TARGET_RATE:
        return arr.tobytes()

    arr = arr.astype(np.float32, copy=False)
    if arr.size == 0:
        return b""
    if np.issubdtype(arr.dtype, np.integer):
        arr = arr / 32768.0

    src_rate = max(1.0, float(sample_rate))
    if abs(src_rate - _TARGET_RATE) > 1.0 and arr.size > 1:
        target_n = max(1, int(round(arr.size * _TARGET_RATE / src_rate)))
        x_old = np.linspace(0.0, 1.0, num=arr.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=target_n, endpoint=False)
        arr = np.interp(x_new, x_old, arr).astype(np.float32)
    arr = np.clip(arr, -1.0, 1.0)
    return (arr * 32767.0).astype(np.int16).tobytes()


def _capture_loop(device: str, callback: Callable[[bytes], None], duration_seconds: float = 0.0) -> None:
    if sd is None:
        raise RuntimeError("sounddevice/PortAudio não está disponível")
    if _OS != "Windows":
        raise RuntimeError("A captura de áudio do sistema desta versão usa WASAPI no Windows")

    if not device:
        try:
            from core.local_ears import loopback_blocks
            import soundcard  # noqa: F401  (só confere se está instalado)
        except ImportError:
            loopback_blocks = None
        if loopback_blocks is not None:
            with _LOCK:
                _STATE.update({"active": True, "device": None, "device_name": "alto-falante padrão",
                               "backend": "WASAPI loopback (soundcard)", "error": "", "started_at": time.time()})
            started = time.monotonic()
            for pcm in loopback_blocks(_STOP):
                callback(pcm)
                if duration_seconds > 0 and time.monotonic() - started >= duration_seconds:
                    break
            return

    endpoint = _find_output(device)
    stereo = None
    stream = None
    backend = ""
    last_error: Optional[Exception] = None

    if endpoint is not None and hasattr(sd, "WasapiSettings"):
        native_rate = float(endpoint.get("samplerate") or _TARGET_RATE)
        # Preferred path: direct WASAPI loopback, no extra virtual cable.
        try:
            settings = sd.WasapiSettings(auto_convert=True, loopback=True)
            channels = max(1, min(2, int(endpoint.get("output_channels", 2) or 2)))
            try:
                stream = sd.InputStream(
                    device=int(endpoint["index"]), samplerate=_TARGET_RATE,
                    channels=channels, dtype="int16", blocksize=_BLOCKSIZE,
                    latency="low", extra_settings=settings,
                    callback=lambda indata, frames, time_info, status: callback(
                        _to_pcm16_mono_16k(indata, _TARGET_RATE)
                    ),
                )
            except Exception:
                stream = sd.InputStream(
                    device=int(endpoint["index"]), samplerate=native_rate,
                    channels=channels, dtype="int16", blocksize=_BLOCKSIZE,
                    latency="high", extra_settings=settings,
                    callback=lambda indata, frames, time_info, status: callback(
                        _to_pcm16_mono_16k(indata, native_rate)
                    ),
                )
            backend = "WASAPI loopback"
        except Exception as exc:
            last_error = exc
            stream = None

    if stream is None:
        stereo = _find_stereo_mix()
        if stereo is not None:
            native_rate = float(stereo.get("samplerate") or _TARGET_RATE)
            channels = max(1, min(2, int(stereo.get("input_channels", 2) or 2)))
            try:
                stream = sd.InputStream(
                    device=int(stereo["index"]), samplerate=native_rate,
                    channels=channels, dtype="int16", blocksize=_BLOCKSIZE,
                    latency="high",
                    callback=lambda indata, frames, time_info, status: callback(
                        _to_pcm16_mono_16k(indata, native_rate)
                    ),
                )
                backend = "Stereo Mix"
                endpoint = stereo
            except Exception as exc:
                last_error = exc
                stream = None

    if stream is None:
        detail = f" ({last_error})" if last_error else ""
        raise RuntimeError(
            "Não foi possível capturar o áudio do sistema. "
            "Verifique o dispositivo de saída do Windows ou habilite Mixagem Estéreo." + detail
        )

    started = time.monotonic()
    with stream:
        stream.start()
        with _LOCK:
            _STATE.update({
                "active": True,
                "device": int(endpoint["index"]) if endpoint else None,
                "device_name": str(endpoint.get("name", "")) if endpoint else "",
                "backend": backend,
                "error": "",
                "started_at": time.time(),
            })
        try:
            while not _STOP.is_set():
                if duration_seconds > 0 and time.monotonic() - started >= duration_seconds:
                    break
                _STOP.wait(0.10)
        finally:
            try:
                stream.stop()
            except Exception:
                pass


def _worker(device: str, duration_seconds: float) -> None:
    global _THREAD
    try:
        cb = _CALLBACK
        if cb is None:
            raise RuntimeError("Nenhum destino de áudio foi configurado")
        _capture_loop(device, cb, duration_seconds)
    except Exception as exc:
        with _LOCK:
            _STATE["error"] = str(exc)
    finally:
        with _LOCK:
            _STATE["active"] = False
            _STATE["started_at"] = None
        _THREAD = None


def system_audio_control(
    action: str = "status",
    confirmed: bool = False,
    callback: Optional[Callable[[bytes], None]] = None,
    device: str = "",
    duration_seconds: float = 0.0,
) -> dict:
    """Start/stop/query computer-audio loopback. Never writes audio to disk."""
    global _THREAD, _CALLBACK
    action = str(action or "status").strip().lower()
    if action in {"devices", "discover", "list"}:
        return {
            "ok": True,
            "supported": _OS == "Windows" and sd is not None,
            "devices": _devices(),
            "message": "Dispositivos de saída WASAPI disponíveis para captura.",
        }
    if action == "status":
        with _LOCK:
            return {"ok": True, **dict(_STATE)}
    if action == "start":
        if not confirmed:
            return {
                "ok": False,
                "requires_confirmation": True,
                "message": "A captura vai ouvir o áudio que sai do computador. Confirme explicitamente para iniciar.",
            }
        if sd is None or _OS != "Windows":
            return {"ok": False, "message": "A captura de áudio do sistema está implementada para Windows/WASAPI nesta versão."}
        with _LOCK:
            if _THREAD and _THREAD.is_alive():
                return {"ok": True, "active": True, **dict(_STATE)}
            if callback is not None:
                _CALLBACK = callback
            elif _CALLBACK is None:
                return {"ok": False, "message": "Nenhum destino de áudio foi configurado."}
            _STOP.clear()
            _STATE["error"] = ""
            _THREAD = threading.Thread(
                target=_worker,
                args=(str(device or ""), max(0.0, float(duration_seconds or 0.0))),
                daemon=True,
                name="rafael-system-audio",
            )
            _THREAD.start()
        return {"ok": True, "starting": True, "message": "Captura do áudio do computador iniciando; nenhum arquivo será salvo."}
    if action == "stop":
        if not confirmed:
            return {"ok": False, "requires_confirmation": True, "message": "Confirme antes de parar a captura de áudio do computador."}
        _STOP.set()
        return {"ok": True, "stopping": True}
    return {"ok": False, "message": f"Ação inválida: {action}"}


__all__ = ["system_audio_control"]
