"""Lightweight intelligent screen recorder for Rafael.

Captures desktop video plus microphone and Windows playback audio into a local
recording. After stopping, creates a compact timeline using audio-energy peaks
and visual scene changes. No cloud upload is performed by default.

The existing Rafael microphone/Live pipeline is never touched; this feature
uses separate recording streams and runs only when explicitly started.
"""
from __future__ import annotations

import json
import math
import os
import platform
import shutil
import subprocess
import threading
import collections
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

try:
    import cv2
except Exception:  # pragma: no cover
    cv2 = None

try:
    import mss
except Exception:  # pragma: no cover
    mss = None

try:
    import sounddevice as sd
except Exception:  # pragma: no cover
    sd = None

BASE_DIR = Path(__file__).resolve().parent.parent
RECORDINGS_DIR = BASE_DIR / "memory" / "recordings"
RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

_LOCK = threading.RLock()
_STATE: dict[str, Any] = {
    "active": False,
    "started_at": None,
    "session_dir": "",
    "video_path": "",
    "mic_path": "",
    "system_audio_path": "",
    "output_path": "",
    "analysis_path": "",
    "report_path": "",
    "error": "",
    "fps": 5,
    "width": 960,
    "height": 540,
}
_STOP = threading.Event()
_VIDEO_THREAD: threading.Thread | None = None
_MIC_THREAD: threading.Thread | None = None
_SYS_THREAD: threading.Thread | None = None

_DEFAULT_RATE = 16000
_AUDIO_BLOCK = 2048
# Recorder defaults are intentionally conservative. The Live microphone path is separate.
_DEFAULT_REC_FPS = 5
_DEFAULT_REC_WIDTH = 960
_DEFAULT_REC_HEIGHT = 540


def _safe_name(value: str, default: str = "gravacao") -> str:
    raw = " ".join(str(value or "").strip().split())
    allowed = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
    out = "".join(ch if ch in allowed else "_" for ch in raw)[:60].strip("_")
    return out or default


def _find_default_output() -> dict | None:
    if sd is None or platform.system() != "Windows":
        return None
    try:
        devices = sd.query_devices()
        default_out = sd.default.device[1] if isinstance(sd.default.device, (tuple, list)) else sd.default.device
        try:
            default_out = int(default_out)
        except Exception:
            default_out = None
        candidates = []
        for idx, info in enumerate(devices):
            hostapi = str(sd.query_hostapis(int(info.get("hostapi", -1))).get("name", ""))
            if "WASAPI" not in hostapi.upper():
                continue
            if int(info.get("max_output_channels", 0) or 0) <= 0:
                continue
            candidates.append((idx, info))
        for idx, info in candidates:
            if default_out is not None and idx == default_out:
                return {"index": idx, "name": str(info.get("name", "")), "rate": float(info.get("default_samplerate", _DEFAULT_RATE) or _DEFAULT_RATE)}
        if candidates:
            idx, info = candidates[0]
            return {"index": idx, "name": str(info.get("name", "")), "rate": float(info.get("default_samplerate", _DEFAULT_RATE) or _DEFAULT_RATE)}
    except Exception:
        pass
    return None


def _write_wav(path: Path, channels: int = 1, rate: int = _DEFAULT_RATE) -> wave.Wave_write:
    wf = wave.open(str(path), "wb")
    wf.setnchannels(channels)
    wf.setsampwidth(2)
    wf.setframerate(rate)
    return wf


def _audio_rms(pcm: bytes) -> float:
    if not pcm:
        return 0.0
    if np is None:
        try:
            vals = memoryview(pcm).cast("h")
            if not vals:
                return 0.0
            return float(math.sqrt(sum(v * v for v in vals) / len(vals)))
        except Exception:
            return 0.0
    try:
        arr = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(arr * arr))) if arr.size else 0.0
    except Exception:
        return 0.0


def _capture_microphone(path: Path, metrics: list[dict]) -> None:
    if sd is None:
        raise RuntimeError("sounddevice não está disponível")
    wf = _write_wav(path)
    audio_q = collections.deque(maxlen=64)
    q_lock = threading.Lock()
    started = time.monotonic()
    try:
        def cb(indata, frames, _time_info, status):
            if _STOP.is_set():
                return
            data = np.asarray(indata, dtype=np.int16) if np is not None else indata
            pcm = data.reshape(-1).tobytes() if np is not None else bytes(indata)
            with q_lock:
                audio_q.append(pcm)
            if len(metrics) == 0 or (time.monotonic() - started) - float(metrics[-1].get("t", -999)) >= 1.0:
                metrics.append({"t": round(time.monotonic() - started, 2), "mic_rms": round(_audio_rms(pcm), 1)})

        stream = sd.InputStream(samplerate=_DEFAULT_RATE, channels=1, dtype="int16", blocksize=_AUDIO_BLOCK, latency="high", callback=cb)
        with stream:
            stream.start()
            while not _STOP.wait(0.05):
                with q_lock:
                    chunks = list(audio_q)
                    audio_q.clear()
                for chunk in chunks:
                    wf.writeframes(chunk)
            with q_lock:
                chunks = list(audio_q)
                audio_q.clear()
            for chunk in chunks:
                wf.writeframes(chunk)
    finally:
        wf.close()


def _capture_system_audio(path: Path, metrics: list[dict]) -> None:
    if sd is None or platform.system() != "Windows":
        raise RuntimeError("captura de áudio do sistema requer Windows + sounddevice")
    endpoint = _find_default_output()
    if not endpoint or not hasattr(sd, "WasapiSettings"):
        raise RuntimeError("endpoint WASAPI de saída não encontrado")
    wf = _write_wav(path)
    audio_q = collections.deque(maxlen=64)
    q_lock = threading.Lock()
    started = time.monotonic()
    settings = sd.WasapiSettings(auto_convert=True, loopback=True)

    def cb(indata, frames, _time_info, status):
        if _STOP.is_set():
            return
        arr = np.asarray(indata, dtype=np.int16) if np is not None else indata
        if np is not None and arr.ndim == 2 and arr.shape[1] > 1:
            arr = arr.mean(axis=1).astype(np.int16)
        pcm = arr.reshape(-1).tobytes() if np is not None else bytes(indata)
        with q_lock:
            audio_q.append(pcm)
        if len(metrics) == 0 or (time.monotonic() - started) - float(metrics[-1].get("t", -999)) >= 1.0:
            metrics.append({"t": round(time.monotonic() - started, 2), "system_rms": round(_audio_rms(pcm), 1)})

    stream = None
    try:
        try:
            stream = sd.InputStream(device=int(endpoint["index"]), samplerate=_DEFAULT_RATE, channels=2, dtype="int16", blocksize=_AUDIO_BLOCK, latency="high", extra_settings=settings, callback=cb)
        except Exception:
            stream = sd.InputStream(device=int(endpoint["index"]), samplerate=float(endpoint["rate"]), channels=2, dtype="int16", blocksize=_AUDIO_BLOCK, latency="high", extra_settings=settings, callback=cb)
        with stream:
            stream.start()
            while not _STOP.wait(0.05):
                with q_lock:
                    chunks = list(audio_q)
                    audio_q.clear()
                for chunk in chunks:
                    wf.writeframes(chunk)
            with q_lock:
                chunks = list(audio_q)
                audio_q.clear()
            for chunk in chunks:
                wf.writeframes(chunk)
    finally:
        wf.close()


def _capture_screen(path: Path, width: int, height: int, fps: int, metrics: list[dict]) -> None:
    if mss is None:
        raise RuntimeError("mss não está disponível")
    if cv2 is None:
        raise RuntimeError("OpenCV não está disponível; instale o suporte de visão")
    with mss.mss() as grabber:
        monitors = grabber.monitors
        monitor = monitors[1] if len(monitors) > 1 else monitors[0]
        src_w = int(monitor["width"])
        src_h = int(monitor["height"])
        scale = min(1.0, width / max(1, src_w), height / max(1, src_h))
        out_w = max(320, int(src_w * scale))
        out_h = max(240, int(src_h * scale))
        out_w -= out_w % 2
        out_h -= out_h % 2
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), float(fps), (out_w, out_h))
        if not writer.isOpened():
            raise RuntimeError("não foi possível iniciar o gravador de vídeo")
        previous = None
        start = time.monotonic()
        frame_interval = 1.0 / max(1, fps)
        scene_counter = 0
        next_frame = start
        try:
            while not _STOP.is_set():
                now = time.monotonic()
                if now < next_frame:
                    _STOP.wait(min(next_frame - now, 0.05))
                    continue
                shot = grabber.grab(monitor)
                frame = np.asarray(shot) if np is not None else None
                if frame is None:
                    continue
                frame = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
                if (frame.shape[1], frame.shape[0]) != (out_w, out_h):
                    frame = cv2.resize(frame, (out_w, out_h), interpolation=cv2.INTER_AREA)
                writer.write(frame)
                # Very cheap scene-change score on a small grayscale thumbnail.
                scene = 0.0
                scene_counter += 1
                if scene_counter % 5 == 0:
                    thumb = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA)
                    if previous is not None:
                        scene = float(np.mean(cv2.absdiff(thumb, previous))) / 255.0 if np is not None else 0.0
                    previous = thumb
                metrics.append({"t": round(now - start, 2), "scene": round(scene, 4)})
                next_frame += frame_interval
                if next_frame < now:
                    next_frame = now + frame_interval
        finally:
            writer.release()


def _merge_metrics(metrics: list[dict], duration: float) -> list[dict]:
    buckets: dict[int, dict] = {}
    for item in metrics:
        sec = int(float(item.get("t", 0)))
        bucket = buckets.setdefault(sec, {"second": sec, "mic_rms": 0.0, "system_rms": 0.0, "scene": 0.0})
        bucket["mic_rms"] = max(bucket["mic_rms"], float(item.get("mic_rms", 0.0) or 0.0))
        bucket["system_rms"] = max(bucket["system_rms"], float(item.get("system_rms", 0.0) or 0.0))
        bucket["scene"] = max(bucket["scene"], float(item.get("scene", 0.0) or 0.0))
    rows = list(buckets.values())
    if not rows and duration > 0:
        rows = [{"second": 0, "mic_rms": 0.0, "system_rms": 0.0, "scene": 0.0}]
    max_mic = max([r["mic_rms"] for r in rows] or [1.0])
    max_sys = max([r["system_rms"] for r in rows] or [1.0])
    max_scene = max([r["scene"] for r in rows] or [1.0])
    for r in rows:
        r["score"] = round(
            0.45 * (r["mic_rms"] / max(1.0, max_mic))
            + 0.35 * (r["system_rms"] / max(1.0, max_sys))
            + 0.20 * (r["scene"] / max(0.0001, max_scene)),
            4,
        )
    rows.sort(key=lambda r: (r["score"], r["second"]), reverse=True)
    selected: list[dict] = []
    for row in rows:
        if all(abs(row["second"] - x["second"]) >= 8 for x in selected):
            selected.append(row)
        if len(selected) >= 12:
            break
    selected.sort(key=lambda r: r["second"])
    highlights = []
    for r in selected:
        start = max(0, int(r["second"]) - 4)
        end = min(max(0, int(duration)), int(r["second"]) + 6)
        highlights.append({
            "start_seconds": start,
            "end_seconds": end,
            "score": r["score"],
            "reasons": [
                label for label, ok in (
                    ("atividade de microfone", r["mic_rms"] >= max_mic * 0.55),
                    ("áudio do computador", r["system_rms"] >= max_sys * 0.55),
                    ("mudança visual", r["scene"] >= max_scene * 0.45),
                ) if ok
            ],
        })
    return highlights


def _audio_rows(path: Path, key: str) -> list[dict]:
    rows: list[dict] = []
    if not path.exists():
        return rows
    try:
        with wave.open(str(path), "rb") as wf:
            rate = max(1, wf.getframerate())
            channels = max(1, wf.getnchannels())
            width = wf.getsampwidth()
            if width != 2:
                return rows
            frames_per_bucket = rate
            second = 0
            while True:
                raw = wf.readframes(frames_per_bucket)
                if not raw:
                    break
                mono = raw
                if channels > 1 and np is not None:
                    arr = np.frombuffer(raw, dtype=np.int16).reshape(-1, channels).mean(axis=1).astype(np.int16)
                    mono = arr.tobytes()
                rows.append({"t": second, key: round(_audio_rms(mono), 1)})
                second += 1
    except Exception:
        return rows
    return rows


def _scene_rows(path: Path) -> list[dict]:
    rows: list[dict] = []
    if cv2 is None or not path.exists():
        return rows
    try:
        cap = cv2.VideoCapture(str(path))
        fps = cap.get(cv2.CAP_PROP_FPS) or 10.0
        every = max(1, int(round(fps)))
        prev = None
        second = 0
        frame_no = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frame_no += 1
            if frame_no % every != 0:
                continue
            thumb = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (96, 54), interpolation=cv2.INTER_AREA)
            score = float(np.mean(cv2.absdiff(thumb, prev))) / 255.0 if prev is not None and np is not None else 0.0
            rows.append({"t": second, "scene": round(score, 4)})
            prev = thumb
            second += 1
            if second > 21600:  # hard cap: 6h analysis loop
                break
        cap.release()
    except Exception:
        return rows
    return rows


def _seconds_combined_rows(*sets: list[dict]) -> list[dict]:
    merged: dict[int, dict] = {}
    for group in sets:
        for item in group:
            sec = int(float(item.get("t", 0)))
            row = merged.setdefault(sec, {"second": sec, "mic_rms": 0.0, "system_rms": 0.0, "scene": 0.0})
            row["mic_rms"] = max(row["mic_rms"], float(item.get("mic_rms", 0.0) or 0.0))
            row["system_rms"] = max(row["system_rms"], float(item.get("system_rms", 0.0) or 0.0))
            row["scene"] = max(row["scene"], float(item.get("scene", 0.0) or 0.0))
    return list(merged.values())


def _rank_highlights(rows: list[dict], duration: float) -> list[dict]:
    if not rows:
        return []
    max_mic = max([r.get("mic_rms", 0.0) for r in rows] or [1.0])
    max_sys = max([r.get("system_rms", 0.0) for r in rows] or [1.0])
    max_scene = max([r.get("scene", 0.0) for r in rows] or [0.0001])
    ranked = []
    for r in rows:
        score = (
            0.45 * (float(r.get("mic_rms", 0.0)) / max(1.0, max_mic))
            + 0.35 * (float(r.get("system_rms", 0.0)) / max(1.0, max_sys))
            + 0.20 * (float(r.get("scene", 0.0)) / max(0.0001, max_scene))
        )
        row = dict(r)
        row["score"] = round(score, 4)
        ranked.append(row)
    ranked.sort(key=lambda x: x["score"], reverse=True)
    selected: list[dict] = []
    for row in ranked:
        if all(abs(int(row["second"]) - int(x["second"])) >= 8 for x in selected):
            selected.append(row)
        if len(selected) >= 12:
            break
    selected.sort(key=lambda x: x["second"])
    out = []
    for r in selected:
        reasons = []
        if r.get("mic_rms", 0) >= max_mic * 0.55:
            reasons.append("atividade de microfone")
        if r.get("system_rms", 0) >= max_sys * 0.55:
            reasons.append("áudio do computador")
        if r.get("scene", 0) >= max_scene * 0.45:
            reasons.append("mudança visual")
        out.append({"start_seconds": max(0, int(r["second"]) - 4), "end_seconds": min(max(0, int(duration)), int(r["second"]) + 6), "score": r["score"], "reasons": reasons or ["atividade relevante"]})
    return out


def _duration_seconds(path: Path) -> float:
    if not path.exists():
        return 0.0
    try:
        if cv2 is not None:
            cap = cv2.VideoCapture(str(path))
            fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
            frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
            cap.release()
            if fps > 0:
                return frames / fps
    except Exception:
        pass
    return 0.0


def _ffmpeg_mux(video: Path, mic: Path, system: Path, output: Path) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"ok": False, "error": "ffmpeg não encontrado; vídeo e áudios permanecem separados", "output": ""}
    inputs = []
    maps = ["-map", "0:v:0"]
    filter_parts = []
    idx = 1
    if mic.exists() and mic.stat().st_size > 44:
        inputs += ["-i", str(mic)]
        filter_parts.append(f"[{idx}:a]volume=1.0[mic]")
        idx += 1
    if system.exists() and system.stat().st_size > 44:
        inputs += ["-i", str(system)]
        filter_parts.append(f"[{idx}:a]volume=0.8[sys]")
        idx += 1
    audio_map = None
    if filter_parts:
        if len(filter_parts) == 2:
            filt = ";".join(filter_parts) + ";[mic][sys]amix=inputs=2:duration=longest:dropout_transition=0[aout]"
        elif mic.exists() and mic.stat().st_size > 44:
            filt = filter_parts[0] + ";[mic]anull[aout]"
        else:
            filt = filter_parts[0] + ";[sys]anull[aout]"
        audio_map = "[aout]"
    else:
        filt = ""
    if audio_map:
        maps += ["-map", audio_map]
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(video), *inputs]
    if filt:
        cmd += ["-filter_complex", filt]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "28", "-pix_fmt", "yuv420p"]
    if audio_map:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    else:
        cmd += ["-an"]
    cmd += maps + [str(output)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if proc.returncode != 0:
            return {"ok": False, "error": proc.stderr[-1600:] or "ffmpeg falhou"}
        return {"ok": True, "output": str(output)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:600]}


def _build_report(session_dir: Path, output_path: Path, highlights: list[dict], duration: float, warnings: list[str]) -> tuple[Path, Path]:
    analysis = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "duration_seconds": round(duration, 2),
        "highlights": highlights,
        "warnings": warnings,
        "privacy": "local_only_by_default",
        "semantic_transcription": "not_performed",
    }
    json_path = session_dir / "analysis.json"
    md_path = session_dir / "relatorio_inteligente.md"
    json_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# Relatório de gravação inteligente — Rafael",
        "",
        f"Duração aproximada: **{duration:.1f} s**",
        f"Trechos candidatos a destaque: **{len(highlights)}**",
        "",
        "## Destaques detectados",
    ]
    if highlights:
        for index, item in enumerate(highlights, 1):
            reasons = ", ".join(item.get("reasons") or ["atividade relevante"]) or "atividade relevante"
            lines.append(f"{index}. **{item['start_seconds']}s → {item['end_seconds']}s** — score {item['score']:.3f} — {reasons}")
    else:
        lines.append("Nenhum destaque objetivo foi detectado automaticamente.")
    lines += [
        "",
        "## Observações",
        "O resumo acima é baseado em picos de áudio e mudanças visuais. A versão atual não envia o vídeo para a nuvem e não realiza transcrição sem uma etapa explícita de IA/transcrição.",
    ]
    if warnings:
        lines += ["", "## Avisos"] + [f"- {w}" for w in warnings]
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return json_path, md_path


def start(name: str = "", duration_seconds: float = 0, fps: int = _DEFAULT_REC_FPS, width: int = _DEFAULT_REC_WIDTH, height: int = _DEFAULT_REC_HEIGHT, confirmed: bool = False, path: str = "") -> dict:
    global _VIDEO_THREAD, _MIC_THREAD, _SYS_THREAD
    if not confirmed:
        return {"ok": False, "requires_confirmation": True, "message": "Confirme explicitamente antes de iniciar a gravação da tela, microfone e áudio do computador."}
    with _LOCK:
        if _STATE["active"]:
            return {"ok": False, "message": "Já existe uma gravação em andamento.", "state": dict(_STATE)}
        _STOP.clear()
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = RECORDINGS_DIR / f"{stamp}_{_safe_name(name)}"
        session_dir.mkdir(parents=True, exist_ok=True)
        video_path = session_dir / "tela.avi"
        mic_path = session_dir / "microfone.wav"
        system_path = session_dir / "audio_pc.wav"
        output_path = session_dir / "gravacao.mp4"
        _STATE.update({
            "active": True, "started_at": time.time(), "session_dir": str(session_dir),
            "video_path": str(video_path), "mic_path": str(mic_path), "system_audio_path": str(system_path),
            "output_path": str(output_path), "analysis_path": "", "report_path": "", "error": "",
            "fps": max(3, min(10, int(fps))), "width": max(640, min(1280, int(width))), "height": max(360, min(720, int(height))),
        })
    metrics: list[dict] = []
    warnings: list[str] = []

    def run_video():
        try:
            _capture_screen(video_path, _STATE["width"], _STATE["height"], _STATE["fps"], metrics)
        except Exception as exc:
            warnings.append(f"Vídeo: {str(exc)[:300]}")
            _STOP.set()

    def run_mic():
        try:
            _capture_microphone(mic_path, metrics)
        except Exception as exc:
            warnings.append(f"Microfone da gravação: {str(exc)[:300]}")

    def run_sys():
        try:
            _capture_system_audio(system_path, metrics)
        except Exception as exc:
            warnings.append(f"Áudio do computador: {str(exc)[:300]}")

    _VIDEO_THREAD = threading.Thread(target=run_video, name="RafaelRecorderVideo", daemon=True)
    _MIC_THREAD = threading.Thread(target=run_mic, name="RafaelRecorderMic", daemon=True)
    _SYS_THREAD = threading.Thread(target=run_sys, name="RafaelRecorderSystemAudio", daemon=True)
    _VIDEO_THREAD.start(); _MIC_THREAD.start(); _SYS_THREAD.start()

    def timed_stop():
        if duration_seconds > 0:
            if _STOP.wait(max(0.1, float(duration_seconds))):
                return
            stop(confirmed=True)
    if duration_seconds > 0:
        threading.Thread(target=timed_stop, name="RafaelRecorderTimer", daemon=True).start()

    return {"ok": True, "active": True, "session_dir": str(session_dir), "message": "Gravação inteligente iniciada. O vídeo, microfone e áudio do PC são processados localmente."}


def stop(confirmed: bool = True) -> dict:
    global _VIDEO_THREAD, _MIC_THREAD, _SYS_THREAD
    with _LOCK:
        if not _STATE["active"]:
            return {"ok": False, "message": "Não há gravação ativa."}
        session_dir = Path(_STATE["session_dir"])
        video = Path(_STATE["video_path"])
        mic = Path(_STATE["mic_path"])
        system = Path(_STATE["system_audio_path"])
        output = Path(_STATE["output_path"])
        _STOP.set()
    for thread in (_VIDEO_THREAD, _MIC_THREAD, _SYS_THREAD):
        if thread and thread.is_alive():
            thread.join(timeout=8)

    warnings: list[str] = []
    mux = _ffmpeg_mux(video, mic, system, output)
    if not mux.get("ok"):
        warnings.append(str(mux.get("error", "falha ao juntar mídia")))
    duration = _duration_seconds(video)
    try:
        mic_rows = _audio_rows(mic, "mic_rms")
        system_rows = _audio_rows(system, "system_rms")
        scene_rows = _scene_rows(video)
        combined = _seconds_combined_rows(mic_rows, system_rows, scene_rows)
        highlights = _rank_highlights(combined, duration)
    except Exception as exc:
        highlights = []
        warnings.append(f"análise inteligente: {str(exc)[:240]}")
    json_path, md_path = _build_report(session_dir, output, highlights, duration, warnings)

    with _LOCK:
        _STATE.update({"active": False, "started_at": None, "analysis_path": str(json_path), "report_path": str(md_path), "error": "; ".join(warnings)})
    return {
        "ok": True,
        "active": False,
        "output": str(output) if output.exists() else "",
        "video": str(video) if video.exists() else "",
        "microphone": str(mic) if mic.exists() else "",
        "system_audio": str(system) if system.exists() else "",
        "analysis": str(json_path),
        "report": str(md_path),
        "highlights": highlights,
        "warnings": warnings,
        "message": "Gravação encerrada e analisada localmente."
    }


def analyze(path: str = "") -> dict:
    target = Path(path).expanduser().resolve() if path else None
    if target and not target.exists():
        return {"ok": False, "error": "arquivo não encontrado"}
    if not target:
        candidates = sorted(RECORDINGS_DIR.glob("*/gravacao.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
        target = candidates[0] if candidates else None
    if target is None:
        return {"ok": False, "message": "Nenhuma gravação encontrada."}
    duration = _duration_seconds(target)
    return {"ok": True, "video": str(target), "duration_seconds": round(duration, 2), "message": "Para gerar/atualizar o relatório inteligente, use a gravação produzida pelo Rafael; a análise local não faz upload automático."}


def status() -> dict:
    with _LOCK:
        result = dict(_STATE)
    return result


def control(action: str, **kwargs) -> dict:
    action = str(action or "status").strip().lower()
    if action in {"start", "record", "gravar"}:
        return start(**kwargs)
    if action in {"stop", "parar", "finalizar"}:
        return stop(bool(kwargs.get("confirmed", True)))
    if action in {"analyze", "analisar", "analisar_ultima"}:
        return analyze(str(kwargs.get("path", "")))
    return status()
