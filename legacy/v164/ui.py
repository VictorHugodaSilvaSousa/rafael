from __future__ import annotations

import concurrent.futures
import json
import math
import os
import platform
# Qt may report a non-fatal access-denied DPI warning on Windows when another
# component has already selected the process DPI context. Keep the warning out
# of the user's startup console; Qt still uses its normal platform scaling.
if platform.system() == "Windows":
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.window=false")
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

if platform.system() == "Windows":
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _WIN_HIDE: dict = {}

from PyQt6.QtCore import (
    QEasingCurve, QEvent, QMimeData, QObject, QPointF, QRectF, QSize, Qt,
    QTimer, QUrl, pyqtSignal,
)

from PyQt6.QtGui import (
    QBrush, QColor, QConicalGradient, QDragEnterEvent, QDropEvent, QFont,
    QFontDatabase, QKeySequence, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QRadialGradient, QShortcut,
)
from core.auto_profile import resolve_performance
from core.runtime_optimizer import assess_resources, policy_intervals

from PyQt6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QStackedWidget, QTextEdit, QVBoxLayout, QWidget, QProgressBar,
)


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

BASE_DIR   = _base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"


def _read_full_config() -> dict:
    """Read api_keys.json config dict. Returns {} on any error."""
    try:
        data = json.loads(API_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _performance_config() -> dict:
    """Return low-overhead UI limits without importing optional features."""
    data = _read_full_config()
    raw = data.get("performance", {})
    return raw if isinstance(raw, dict) else {}


def _lite_mode() -> bool:
    profile = str(_performance_config().get("profile", "lite")).strip().lower()
    return profile not in {"balanced", "full", "high"}


_PERF = resolve_performance(_performance_config())
_LITE_MODE = str(_PERF.get("profile", "lite")).strip().lower() not in {"balanced", "full", "high"}
# Ultra Lite keeps every feature available but lowers visual sampling further.
# It is opt-in because the normal Lite profile already works well on most PCs.
_ULTRA_LITE = _LITE_MODE and bool(_PERF.get("ultra_lite", False))
_METRIC_INTERVAL_MS = max(8000 if _LITE_MODE else 2000, int(_PERF.get("metric_interval_ms", 12000 if _ULTRA_LITE else (8000 if _LITE_MODE else 2000))))
_METRIC_SAMPLE_SECONDS = max(5.0 if _LITE_MODE else 2.5, float(_PERF.get("metric_sample_seconds", 8.0 if _ULTRA_LITE else (5.0 if _LITE_MODE else 1.5))))
_ANIMATION_INTERVAL_MS = max(160 if _ULTRA_LITE else (100 if _LITE_MODE else 33), int(_PERF.get("animation_interval_ms", 160 if _ULTRA_LITE else (100 if _LITE_MODE else 33))))
_HUD_SPEAKING_INTERVAL_MS = 90 if _LITE_MODE else 55
_CAMERA_INTERVAL_S = max(0.12 if _ULTRA_LITE else (0.08 if _LITE_MODE else 0.033), float(_PERF.get("camera_interval_s", 0.15 if _ULTRA_LITE else (0.08 if _LITE_MODE else 0.033))))
_CAMERA_FACE_INTERVAL_S = max(1.5 if _ULTRA_LITE else (1.0 if _LITE_MODE else 0.33), float(_PERF.get("camera_face_interval_s", 2.0 if _ULTRA_LITE else (1.0 if _LITE_MODE else 0.33))))
_CAMERA_MAX_WIDTH = max(320, int(_PERF.get("camera_max_width", 480 if _ULTRA_LITE else (640 if _LITE_MODE else 1280))))
_HUD_ANTIALIAS = bool(_PERF.get("hud_antialias", not _LITE_MODE))
_HUD_GRID_STEP = max(96 if _ULTRA_LITE else (80 if _LITE_MODE else 32), int(_PERF.get("hud_grid_step", 112 if _ULTRA_LITE else (96 if _LITE_MODE else 48))))
_HUD_HALO_LAYERS = max(3 if _ULTRA_LITE else (4 if _LITE_MODE else 4), int(_PERF.get("hud_halo_layers", 3 if _ULTRA_LITE else (4 if _LITE_MODE else 10))))
_HUD_TICK_STEP = max(24 if _ULTRA_LITE else (20 if _LITE_MODE else 10), int(_PERF.get("hud_tick_step", 30 if _ULTRA_LITE else (24 if _LITE_MODE else 10))))
_HUD_WAVEFORM_COUNT = max(8 if _ULTRA_LITE else 12, int(_PERF.get("hud_waveform_count", 10 if _ULTRA_LITE else (16 if _LITE_MODE else 36))))
_METRIC_BACKGROUND = bool(_PERF.get("metrics_background", False))
# O modo essencial mantém a HUD disponível, mas reduz trabalho visual contínuo.
# Recursos opcionais continuam acessíveis quando solicitados explicitamente.
_ESSENTIAL_MODE = bool(_PERF.get("essential_mode", True))
if _ESSENTIAL_MODE:
    _METRIC_INTERVAL_MS = max(_METRIC_INTERVAL_MS, 20000)
    _ANIMATION_INTERVAL_MS = max(_ANIMATION_INTERVAL_MS, 120)
    _HUD_SPEAKING_INTERVAL_MS = max(_HUD_SPEAKING_INTERVAL_MS, 120)
    _HUD_GRID_STEP = max(_HUD_GRID_STEP, 112)
    _HUD_HALO_LAYERS = max(2, min(_HUD_HALO_LAYERS, 3))
    _HUD_TICK_STEP = max(_HUD_TICK_STEP, 28)
    _HUD_WAVEFORM_COUNT = max(8, min(_HUD_WAVEFORM_COUNT, 10))

# GPU probing is optional and can repeatedly import or initialise driver APIs.
# Keep the result cached for the lifetime of the process; this is visual-only.
_NVML_MODULE = None
_NVML_UNAVAILABLE = False


def _face_registry_functions():
    """Load OpenCV face support only when the camera preview is actually used."""
    from actions.face_registry import recognize_frame, list_people
    return recognize_frame, list_people


def _config_ready(data: dict) -> bool:
    """Return whether startup has a usable local or remote backend."""
    if not isinstance(data, dict) or not data.get("os_system"):
        return False
    provider = str(data.get("llm_provider", "ollama")).strip().lower()
    local_providers = {"ollama", "openai", "lmstudio", "localai", "jan", "llamacpp"}
    local_ready = provider in local_providers and bool(data.get("llm_url")) and bool(data.get("llm_model"))
    key = str(data.get("gemini_api_key", "")).strip()
    remote_ready = bool(key) and key != "COLE_SUA_CHAVE_GEMINI_AQUI"
    if not remote_ready and not local_ready:
        from core.secret_store import has_secret
        remote_ready = has_secret("gemini_api_key")  # chave já movida para o cofre do Windows
    return local_ready or remote_ready


def _merge_setup_config(existing: dict, key: str, os_name: str) -> dict:
    """Merge setup values without deleting feature flags or user preferences."""
    data = dict(existing) if isinstance(existing, dict) else {}
    data["os_system"] = os_name
    if key:
        data["gemini_api_key"] = key
    elif data.get("gemini_api_key") == "COLE_SUA_CHAVE_GEMINI_AQUI":
        data.pop("gemini_api_key", None)
    return data


_DEFAULT_W, _DEFAULT_H = 980, 700
_MIN_W,     _MIN_H     = 820, 580
_LEFT_W  = 148
_RIGHT_W = 340

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"


class C:
    BG        = "#00060a"
    PANEL     = "#010d14"
    PANEL2    = "#010f18"
    BORDER    = "#0d3347"
    BORDER_B  = "#1a5c7a"
    BORDER_A  = "#0f4060"
    PRI       = "#00d4ff"
    PRI_DIM   = "#007a99"
    PRI_GHO   = "#001f2e"
    ACC       = "#ff6b00"
    ACC2      = "#ffcc00"
    GREEN     = "#00ff88"
    GREEN_D   = "#00aa55"
    RED       = "#ff3355"
    MUTED_C   = "#ff3366"
    TEXT      = "#8ffcff"
    TEXT_DIM  = "#3a8a9a"
    TEXT_MED  = "#5ab8cc"
    WHITE     = "#d8f8ff"
    DARK      = "#000d14"
    BAR_BG    = "#011520"


# Ana renge (accent) bağlı anahtarlar — durum renkleri (ACC, GREEN, RED…) sabit kalır
_HUE_LINKED = (
    "BG", "PANEL", "PANEL2", "BORDER", "BORDER_B", "BORDER_A",
    "PRI", "PRI_DIM", "PRI_GHO", "TEXT", "TEXT_DIM", "TEXT_MED",
    "WHITE", "DARK", "BAR_BG",
)
_PALETTE_DEFAULTS: dict[str, str] = {k: getattr(C, k) for k in _HUE_LINKED}

DEFAULT_UI_COLOR = _PALETTE_DEFAULTS["PRI"]


def apply_ui_accent(accent_hex: str) -> bool:
    """
    Seçilen accent rengine göre tüm turkuaz-ailesi paleti yeniden türetir
    (hue kaydırma — parlaklık/doygunluk oranları korunur, tasarım bozulmaz).
    Boyanan öğeler (HUD, dalga formu, metrikler) bir sonraki karede yeni
    rengi alır; stylesheet tabanlı paneller yeniden kurulduklarında alır.
    """
    import colorsys

    accent_hex = (accent_hex or "").strip().lower()
    if not (accent_hex.startswith("#") and len(accent_hex) == 7):
        return False
    try:
        int(accent_hex[1:], 16)
    except ValueError:
        return False

    def _hsv(h: str) -> tuple[float, float, float]:
        r = int(h[1:3], 16) / 255
        g = int(h[3:5], 16) / 255
        b = int(h[5:7], 16) / 255
        return colorsys.rgb_to_hsv(r, g, b)

    base_h            = _hsv(_PALETTE_DEFAULTS["PRI"])[0]
    acc_h, acc_s, _av = _hsv(accent_hex)
    dh   = acc_h - base_h
    grey = acc_s < 0.08   # griye yakın accent → tüm tema desaturize edilir

    for key, hex0 in _PALETTE_DEFAULTS.items():
        h, s, v = _hsv(hex0)
        if grey:
            s *= 0.15
        r, g, b = colorsys.hsv_to_rgb((h + dh) % 1.0, s, v)
        setattr(C, key, "#{:02x}{:02x}{:02x}".format(
            int(r * 255 + 0.5), int(g * 255 + 0.5), int(b * 255 + 0.5)))
    return True


def current_palette() -> dict[str, str]:
    """C sınıfındaki accent'e bağlı renklerin anlık kopyası."""
    return {k: getattr(C, k) for k in _HUE_LINKED}


def retheme_all_widgets(old: dict[str, str], new: dict[str, str]) -> None:
    """
    CANLI tam tema değişimi. Uygulamadaki HER widget'ın stylesheet'inde eski
    palet renklerini yenileriyle değiştirir ve yeniden çizdirir. Böylece renk
    değişimi yalnızca boyanan öğelerde değil, panel/buton/kenarlık dahil tüm
    arayüzde ANINDA uygulanır — yeniden başlatma gerekmez.
    """
    mapping = {old[k].lower(): new[k].lower()
               for k in old if old[k].lower() != new.get(k, old[k]).lower()}
    if not mapping:
        return
    app = QApplication.instance()
    if app is None:
        return
    for w in app.allWidgets():
        try:
            ss = w.styleSheet()
            if ss:
                s2 = ss
                for o, n in mapping.items():
                    if o in s2:
                        s2 = s2.replace(o, n)
                if s2 != ss:
                    w.setStyleSheet(s2)
            w.update()
        except Exception:
            pass


def qcol(h: str, a: int = 255) -> QColor:
    c = QColor(h); c.setAlpha(a); return c


# ── Windows GPU via NVML DLL (no subprocess, no console window) ──────────────
_nvml_lib: object = None   # cached ctypes DLL
_nvml_ok:  object = None   # None=untested, True=works, False=unavailable


def _nvml_gpu_windows() -> float:
    """Return NVIDIA GPU utilisation % using nvml.dll directly — zero subprocess."""
    global _nvml_lib, _nvml_ok
    if _nvml_ok is False:
        return -1.0
    try:
        import ctypes

        class _Util(ctypes.Structure):
            _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

        if _nvml_lib is None:
            for dll_name in ("nvml", r"C:\Windows\System32\nvml.dll"):
                try:
                    lib = ctypes.WinDLL(dll_name)
                    lib.nvmlInit_v2()
                    _nvml_lib = lib
                    break
                except Exception:
                    continue

        if _nvml_lib is None:
            import pynvml  # type: ignore
            pynvml.nvmlInit()
            h = pynvml.nvmlDeviceGetHandleByIndex(0)
            _nvml_ok = True
            return float(pynvml.nvmlDeviceGetUtilizationRates(h).gpu)

        dev = ctypes.c_void_p()
        _nvml_lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
        util = _Util()
        _nvml_lib.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(util))
        _nvml_ok = True
        return float(util.gpu)
    except Exception:
        _nvml_ok = False
        return -1.0


class _SysMetrics:
    def __init__(self):
        self.cpu  = 0.0
        self.mem  = 0.0
        self.net  = 0.0   
        self.gpu  = -1.0  
        self.tmp  = -1.0  
        self._lock = threading.Lock()
        self._last_net   = psutil.net_io_counters()
        self._last_net_t = time.time()
        self._running = bool(_METRIC_BACKGROUND)
        self._sample_no = 0
        # GPU/temperature probes may wake WMI/NVML drivers; they are informational.
        self._slow_sensor_every = 16 if _ULTRA_LITE else (10 if _LITE_MODE else 1)
        self._last_fast_sample = 0.0
        self._last_update_at = 0.0
        self.process_cpu = 0.0
        try:
            self._process = psutil.Process(os.getpid())
            self._process.cpu_percent(interval=None)  # prime non-blocking sample
        except Exception:
            self._process = None

        if self._running:
            t = threading.Thread(target=self._loop, name="rafael-metrics", daemon=True)
            t.start()

    def _loop(self):
        while self._running:
            try:
                self._update()
            except Exception:
                pass
            time.sleep(_METRIC_SAMPLE_SECONDS)

    def _update(self, include_slow: bool = True):
        # interval=None is non-blocking; in Lite this runs from the existing UI
        # timer unless metrics_background=true was explicitly configured.
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent
        try:
            process_cpu = float(self._process.cpu_percent(interval=None)) if self._process is not None else 0.0
        except Exception:
            process_cpu = 0.0

        nc  = psutil.net_io_counters()
        now = time.time()
        dt  = now - self._last_net_t
        if dt > 0:
            sent = (nc.bytes_sent - self._last_net.bytes_sent) / dt
            recv = (nc.bytes_recv - self._last_net.bytes_recv) / dt
            net  = (sent + recv) / (1024 * 1024)
        else:
            net = 0.0
        self._last_net   = nc
        self._last_net_t = now

        self._sample_no += 1
        # GPU and temperature probes can load drivers/WMI on weak Windows PCs.
        # Keep CPU/RAM/network responsive, but refresh slow sensors less often in Lite.
        with self._lock:
            gpu = self.gpu
            tmp = self.tmp
        if include_slow and self._sample_no % self._slow_sensor_every == 0:
            gpu = self._get_gpu()
            tmp = self._get_temp()

        with self._lock:
            self.cpu = cpu
            self.process_cpu = max(0.0, process_cpu)
            self.mem = mem
            self.net = net
            self.gpu = gpu
            self.tmp = tmp
        self._last_update_at = time.monotonic()

    def _get_gpu(self) -> float:
        # pynvml — subprocess-free, works on all platforms if installed.
        # Import and initialisation are cached because this probe is informational.
        global _NVML_MODULE, _NVML_UNAVAILABLE
        if not _NVML_UNAVAILABLE:
            try:
                if _NVML_MODULE is None:
                    import pynvml  # type: ignore
                    pynvml.nvmlInit()
                    _NVML_MODULE = pynvml
                h = _NVML_MODULE.nvmlDeviceGetHandleByIndex(0)
                return float(_NVML_MODULE.nvmlDeviceGetUtilizationRates(h).gpu)
            except ImportError:
                _NVML_UNAVAILABLE = True
            except Exception:
                _NVML_UNAVAILABLE = True

        # Windows: nvml.dll via ctypes (already cached in _nvml_gpu_windows)
        if _OS == "Windows":
            return _nvml_gpu_windows()

        # Linux / macOS: libnvidia-ml shared lib via ctypes
        try:
            import ctypes
            _lib = "libnvidia-ml.so.1" if _OS == "Linux" else "libnvidia-ml.dylib"

            class _Util(ctypes.Structure):
                _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]

            nv = ctypes.CDLL(_lib)
            nv.nvmlInit_v2()
            dev = ctypes.c_void_p()
            nv.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev))
            u = _Util()
            nv.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(u))
            return float(u.gpu)
        except Exception:
            pass

        return -1.0   # N/A — zero subprocess on all platforms

    def _get_temp(self) -> float:
        # psutil — works on Linux; occasionally Windows with driver support
        try:
            temps = psutil.sensors_temperatures()
            for name in ["coretemp", "k10temp", "cpu_thermal", "acpitz",
                         "cpu-thermal", "zenpower", "it8688"]:
                if name in temps and temps[name]:
                    return temps[name][0].current
            for entries in temps.values():
                if entries:
                    return entries[0].current
        except Exception:
            pass

        # Windows: wmi module (pure Python COM, zero subprocess)
        if _OS == "Windows":
            try:
                import wmi  # type: ignore
                w = wmi.WMI(namespace="root/wmi")
                tz = w.MSAcpi_ThermalZoneTemperature()
                if tz:
                    return (tz[0].CurrentTemperature / 10.0) - 273.15
            except Exception:
                pass

        return -1.0   # N/A — zero subprocess on all platforms

    def stop(self) -> None:
        self._running = False

    def snapshot(self) -> dict:
        # The normal Lite path has no permanent metrics thread. The HUD timer
        # calls this at a low frequency, while explicit opt-in can keep the
        # background sampler for users who need continuous polling. The small
        # guard also prevents duplicate psutil calls when startup or a policy
        # change requests a second snapshot in the same event-loop turn.
        if not self._running and (time.monotonic() - self._last_update_at) >= 0.75:
            try:
                self._update(include_slow=False)
            except Exception:
                pass
        with self._lock:
            return {

                "cpu": self.cpu,
                "process_cpu": self.process_cpu,
                "mem": self.mem,
                "net": self.net,
                "gpu": self.gpu,
                "tmp": self.tmp,
            }


_metrics = _SysMetrics()

class HudCanvas(QWidget):
    """Rafael's original energy-core HUD.

    Visual direction: an original techno-mystic energy interface inspired by
    circular scanners, luminous cores and glyph-like telemetry. It deliberately
    does not copy a specific artwork, logo, text ring or layout.
    """

    _GLYPHS = "RAFAEL  CORE  ACTIVE  LINK  AURA  01  11  7F  AI  ∆  ◇  ⟡  ⊙"

    def __init__(self, face_path: str, assistant_name: str = "Rafael", parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted = False
        self.speaking = False
        self.state = "INITIALISING"
        self._assistant_name = assistant_name
        self.file_count = 0

        self._tick = 0
        self._phase = 0.0
        self._energy = 0.25
        self._target_energy = 0.25
        self._ring_a = 0.0
        self._ring_b = 145.0
        self._ring_c = 265.0
        self._last_t = time.time()
        self._particles: list[list[float]] = []
        self._face_px: QPixmap | None = None
        self._face_scaled_px: QPixmap | None = None
        self._face_scaled_size = 0
        self._load_face(face_path)

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(_ANIMATION_INTERVAL_MS)

    def _load_face(self, path: str):
        try:
            from PIL import Image, ImageDraw
            import io
            img = Image.open(path).convert("RGBA")
            sz = min(img.size)
            img = img.resize((sz, sz), Image.LANCZOS)
            mk = Image.new("L", (sz, sz), 0)
            ImageDraw.Draw(mk).ellipse((2, 2, sz - 2, sz - 2), fill=255)
            img.putalpha(mk)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            px = QPixmap()
            px.loadFromData(buf.getvalue())
            self._face_px = px
            self._face_scaled_px = None
            self._face_scaled_size = 0
        except Exception:
            self._face_px = None
            self._face_scaled_px = None
            self._face_scaled_size = 0

    def _step(self):
        self._tick += 1
        if not self.speaking and self.state in {"SLEEPING", "OFFLINE"}:
            divisor = 4 if _ULTRA_LITE else (2 if _LITE_MODE else 1)
            if divisor > 1 and self._tick % divisor:
                return
        if self.speaking and _LITE_MODE and self._tick % 2:
            return

        now = time.time()
        dt = min(0.25, max(0.01, now - self._last_t))
        self._last_t = now
        self._phase = (self._phase + dt * (1.6 if self.speaking else 0.55)) % (math.pi * 2)

        if self.speaking:
            self._target_energy = 1.0
        elif self.muted:
            self._target_energy = 0.08
        elif self.state in {"THINKING", "PROCESSING"}:
            self._target_energy = 0.68
        else:
            self._target_energy = 0.32
        self._energy += (self._target_energy - self._energy) * (0.32 if self.speaking else 0.14)

        speed = 2.0 if self.speaking else 0.65
        self._ring_a = (self._ring_a + speed) % 360
        self._ring_b = (self._ring_b - speed * 0.72) % 360
        self._ring_c = (self._ring_c + speed * 0.42) % 360

        fw = min(self.width(), self.height())
        if len(self._particles) < (16 if _LITE_MODE else 36) and random.random() < (0.10 if self.speaking else 0.035):
            ang = random.uniform(0, math.tau)
            radius = fw * random.uniform(0.20, 0.38)
            self._particles.append([
                self.width() / 2 + math.cos(ang) * radius,
                self.height() / 2 + math.sin(ang) * radius,
                math.cos(ang) * random.uniform(0.3, 1.1),
                math.sin(ang) * random.uniform(0.3, 1.1),
                1.0,
            ])
        self._particles = [
            [x + vx, y + vy, vx * 0.985, vy * 0.985, life - 0.035]
            for x, y, vx, vy, life in self._particles if life > 0.03
        ]
        self.update()

    @staticmethod
    def _rgba(hex_color: str, alpha: int) -> QColor:
        c = QColor(hex_color)
        c.setAlpha(max(0, min(255, alpha)))
        return c

    def _draw_ring(self, p: QPainter, cx: float, cy: float, radius: float,
                   angle: float, width: float, alpha: int, arc: int, gap: int,
                   color: str):
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(self._rgba(color, alpha), width))
        a = angle
        while a < angle + 360:
            p.drawArc(rect, int(a * 16), int(arc * 16))
            a += arc + gap

    def _draw_glyph_ring(self, p: QPainter, cx: float, cy: float, radius: float,
                         angle: float, alpha: int):
        if self.speaking and _LITE_MODE:
            return
        font = QFont("Segoe UI Symbol", max(7, int(min(self.width(), self.height()) * 0.019)))
        font.setWeight(QFont.Weight.Bold)
        p.setFont(font)
        chars = self._GLYPHS.replace("  ", " ")
        count = len(chars)
        for i, ch in enumerate(chars):
            a = math.radians(angle + (360.0 / count) * i)
            x = cx + math.cos(a) * radius
            y = cy + math.sin(a) * radius
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(a) + 90)
            col = self._rgba("#ffd45a", alpha if i % 3 else min(255, alpha + 25))
            p.setPen(QPen(col, 1))
            p.drawText(QRectF(-18, -9, 36, 18), Qt.AlignmentFlag.AlignCenter, ch)
            p.restore()

    def _draw_corner_telemetry(self, p: QPainter, W: int, H: int):
        p.setFont(QFont("Consolas", 7, QFont.Weight.Bold))
        p.setPen(self._rgba("#8bd9d0", 170))
        p.drawText(16, 22, f"RAFAEL // {self._assistant_name.upper()}")
        p.drawText(16, 36, "NEURAL ENERGY INTERFACE")
        p.setPen(self._rgba("#ffd45a", 190))
        p.drawText(W - 122, 22, f"FILES {self.file_count:02d}")
        p.drawText(W - 122, 36, f"CORE {int(self._energy * 100):02d}%")
        p.setPen(self._rgba("#7ab7b2", 120))
        p.drawText(16, H - 20, "LOCAL / PRIVATE / ADAPTIVE")
        state = "MIC MUTED" if self.muted else self.state
        p.drawText(W - 122, H - 20, state)

    def paintEvent(self, _):
        p = QPainter(self)
        if _HUD_ANTIALIAS:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)

        W, H = self.width(), self.height()
        cx, cy = W / 2, H / 2
        fw = min(W, H)

        # Deep teal/black base with a warm energy source in the center.
        p.fillRect(self.rect(), QColor("#020807"))
        bg = QRadialGradient(cx, cy, fw * 0.62)
        bg.setColorAt(0.0, QColor("#123b32"))
        bg.setColorAt(0.22, QColor("#09251f"))
        bg.setColorAt(0.58, QColor("#03120f"))
        bg.setColorAt(1.0, QColor("#010505"))
        p.fillRect(self.rect(), QBrush(bg))

        # Very sparse ambient particles. This keeps the new look alive without
        # introducing a heavy image/video background.
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(26 if not _ULTRA_LITE else 14):
            a = (i * 137.5 + self._tick * 0.12) % 360
            r = fw * (0.31 + (i % 5) * 0.075)
            x = cx + math.cos(math.radians(a)) * r
            y = cy + math.sin(math.radians(a * 0.83)) * r * 0.72
            alpha = 35 + (i % 4) * 10
            p.setBrush(self._rgba("#48c7a9", alpha))
            p.drawEllipse(QPointF(x, y), 1.2 + (i % 2), 1.2 + (i % 2))

        # Outer scanner and glyph telemetry.
        self._draw_ring(p, cx, cy, fw * 0.47, self._ring_a, 1.2, 105, 70, 42, "#4aaea1")
        self._draw_ring(p, cx, cy, fw * 0.43, self._ring_b, 1.0, 150, 32, 55, "#ffd45a")
        self._draw_ring(p, cx, cy, fw * 0.37, self._ring_c, 2.0, 145, 58, 88, "#f2a51b")
        self._draw_glyph_ring(p, cx, cy, fw * 0.405, -self._ring_b, 135)

        # Thin calibration ticks.
        if not self.speaking:
            p.setPen(QPen(self._rgba("#d9b64d", 115), 1))
            r0, r1 = fw * 0.455, fw * 0.48
            for deg in range(0, 360, _HUD_TICK_STEP):
                rad = math.radians(deg + self._ring_a * 0.08)
                p.drawLine(QPointF(cx + math.cos(rad) * r0, cy + math.sin(rad) * r0),
                           QPointF(cx + math.cos(rad) * r1, cy + math.sin(rad) * r1))

        # Core glow. The glow intensifies during speech/thinking.
        core_r = fw * (0.145 + 0.018 * math.sin(self._phase) * self._energy)
        glow = QRadialGradient(cx, cy, core_r * 2.8)
        glow.setColorAt(0.0, QColor(255, 247, 196, min(255, int(235 * self._energy + 35))))
        glow.setColorAt(0.18, QColor(255, 208, 76, min(230, int(190 * self._energy + 55))))
        glow.setColorAt(0.46, QColor(237, 133, 20, min(135, int(105 * self._energy + 30))))
        glow.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QRectF(cx - core_r * 2.8, cy - core_r * 2.8, core_r * 5.6, core_r * 5.6))

        # Core aperture: an original multi-ring energy lens.
        for frac, alpha, width, color in [
            (1.55, 90, 1.0, "#48c7a9"),
            (1.34, 165, 1.4, "#ffd45a"),
            (1.13, 220, 2.0, "#ffb52d"),
            (0.93, 255, 2.5, "#fff2a8"),
        ]:
            rr = core_r * frac
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(self._rgba(color, alpha), width))
            p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))

        # Four energy beams are deliberately geometric rather than copied from
        # the reference artwork.
        beam = self._rgba("#ffe28a", 85 if not self.speaking else 130)
        p.setPen(QPen(beam, 1.2))
        beam_r = core_r * 3.1
        for deg in (self._ring_a * 0.8, 90 + self._ring_b * 0.35):
            rad = math.radians(deg)
            p.drawLine(QPointF(cx - math.cos(rad) * beam_r, cy - math.sin(rad) * beam_r),
                       QPointF(cx + math.cos(rad) * beam_r, cy + math.sin(rad) * beam_r))

        # Optional face remains available, but the new HUD treats it as a small
        # identity token instead of making the entire interface depend on it.
        if self._face_px:
            fsz = int(fw * 0.25 * (1.0 + 0.035 * self._energy))
            if self._face_scaled_px is None or self._face_scaled_size != fsz:
                self._face_scaled_px = self._face_px.scaled(
                    fsz, fsz, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._face_scaled_size = fsz
            p.setOpacity(0.82 if not self.speaking else 0.95)
            p.drawPixmap(int(cx - fsz / 2), int(cy - fsz / 2), self._face_scaled_px)
            p.setOpacity(1.0)
        else:
            p.setPen(QPen(self._rgba("#fff0a0", 235), 1.4))
            p.setFont(QFont("Consolas", 12, QFont.Weight.Bold))
            p.drawText(QRectF(cx - 80, cy - 10, 160, 20), Qt.AlignmentFlag.AlignCenter,
                       self._assistant_name.upper())

        # Active particles are tiny and only numerous when the assistant speaks.
        for x, y, _vx, _vy, life in self._particles:
            p.setBrush(self._rgba("#ffd45a" if self.speaking else "#5fd2bd", int(190 * life)))
            p.drawEllipse(QPointF(x, y), 1.8 if _LITE_MODE else 2.3, 1.8 if _LITE_MODE else 2.3)

        # Bottom status capsule.
        if self.muted:
            status, color = "MICROPHONE MUTED", "#ff5577"
        elif self.speaking:
            status, color = "VOICE // SPEAKING", "#ffd45a"
        elif self.state in {"THINKING", "PROCESSING"}:
            status, color = "NEURAL PROCESSING", "#ffb52d"
        elif self.state == "LISTENING":
            status, color = "VOICE // LISTENING", "#4dd5b3"
        else:
            status, color = f"CORE // {self.state}", "#d9c46d"
        p.setPen(QPen(self._rgba(color, 220), 1))
        p.setFont(QFont("Consolas", 9, QFont.Weight.Bold))
        p.drawText(QRectF(cx - 160, cy + fw * 0.34, 320, 22),
                   Qt.AlignmentFlag.AlignCenter, f"◈  {status}  ◈")

        # Minimal waveform/energy trace beneath the status.
        N = _HUD_WAVEFORM_COUNT
        bw = max(3, min(7, int(fw / max(1, N * 2))))
        total = N * bw
        x0 = (W - total) / 2
        for i in range(N):
            if self.speaking:
                h = 3 + int((0.5 + 0.5 * math.sin(self._phase * 4 + i * 0.9)) * 15 * self._energy)
                col = "#ffd45a"
            else:
                h = 2 + int((0.5 + 0.5 * math.sin(self._phase + i * 0.65)) * 5)
                col = "#3e8177"
            p.fillRect(QRectF(x0 + i * bw, cy + fw * 0.39 - h, max(1, bw - 1), h),
                       self._rgba(col, 180))

        self._draw_corner_telemetry(p, W, H)

class MetricBar(QWidget):

    def __init__(self, label: str, color: str = C.PRI, parent=None):
        super().__init__(parent)
        self._label = label
        self._color = color
        self._value = 0.0       # 0–100
        self._text  = "--"
        self.setFixedHeight(38)
        self.setMinimumWidth(80)

    def set_value(self, pct: float, text: str):
        self._value = max(0.0, min(100.0, pct))
        self._text  = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()

        p.setBrush(QBrush(qcol(C.PANEL2)))
        p.setPen(QPen(qcol(C.BORDER_A), 1))
        p.drawRoundedRect(QRectF(1, 1, W - 2, H - 2), 4, 4)

        bar_h   = 4
        bar_y   = H - bar_h - 5
        bar_w   = W - 12
        bar_x   = 6
        fill_w  = int(bar_w * self._value / 100)

        p.setBrush(QBrush(qcol(C.BAR_BG)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 2, 2)

        if self._value > 85:
            bar_col = qcol(C.RED)
        elif self._value > 65:
            bar_col = qcol(C.ACC)
        else:
            bar_col = qcol(self._color)

        if fill_w > 0:
            p.setBrush(QBrush(bar_col))
            p.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 2, 2)

        p.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(8, 5, 50, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._label)

        p.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        p.setPen(QPen(bar_col if self._text != "--" else qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(0, 4, W - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._text)

class LogWidget(QTextEdit):
    _sig = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(QFont("Courier New", 9))
        self.setStyleSheet(f"""
            QTextEdit {{
                background: {C.PANEL};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 4px;
                padding: 6px;
                selection-background-color: {C.PRI_GHO};
            }}
            QScrollBar:vertical {{
                background: {C.BG};
                width: 8px;
                border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {C.BORDER_B};
                border-radius: 4px;
                min-height: 20px;
            }}
        """)
        # Cosmetic history must not grow without bound during all-day sessions.
        self.document().setMaximumBlockCount(500)
        self._queue: list[str] = []
        self._typing  = False
        self._speaking = False
        self._text    = ""
        self._pos     = 0
        self._tag     = "sys"
        self._ai_name_lc = "jarvis"   # updated when assistant name changes
        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._sig.connect(self._enqueue)

    def set_speaking(self, value: bool):
        """Disable per-character QTextEdit animation while voice playback is active."""
        value = bool(value)
        if value == self._speaking:
            return
        self._speaking = value
        if value:
            self._flush_typing_fast()

    def append_log(self, text: str):
        self._sig.emit(text)

    def _enqueue(self, text: str):
        # Voice playback has priority over cosmetic text animation. Insert the
        # complete line in one QTextEdit operation instead of repainting every
        # few milliseconds while the audio callback is running.
        if self._speaking:
            self._append_full(text)
            return
        # Logs are cosmetic; retain the newest entries if an optional worker
        # emits a burst while the UI thread is busy.
        if len(self._queue) >= 64:
            del self._queue[:-63]
        self._queue.append(text)
        if not self._typing:
            self._next()

    def _append_full(self, text: str):
        cur = self.textCursor()
        fmt = cur.charFormat()
        tl = str(text).lower()
        _ai_pfx = f"{self._ai_name_lc}:"
        if tl.startswith("you:"):
            tag = "you"
        elif tl.startswith(_ai_pfx) or tl.startswith("jarvis:"):
            tag = "ai"
        elif tl.startswith("file:"):
            tag = "file"
        elif "err" in tl:
            tag = "err"
        else:
            tag = "sys"
        col = {
            "you": qcol(C.WHITE), "ai": qcol(C.PRI), "err": qcol(C.RED),
            "file": qcol(C.GREEN), "sys": qcol(C.ACC2),
        }.get(tag, qcol(C.TEXT))
        fmt.setForeground(QBrush(col))
        cur.movePosition(cur.MoveOperation.End)
        cur.insertText(str(text) + "\n", fmt)
        self.setTextCursor(cur)
        self.ensureCursorVisible()

    def _flush_typing_fast(self):
        """Finish any cosmetic animation in one UI update before speech continues."""
        if not self._typing and not self._queue:
            return
        self._tmr.stop()
        if self._typing and self._pos < len(self._text):
            self._append_full(self._text[self._pos:])
        elif self._typing:
            self._append_full("")
        self._typing = False
        self._text = ""
        self._pos = 0
        queued = self._queue
        self._queue = []
        for item in queued:
            self._append_full(item)

    def _next(self):
        if not self._queue:
            self._typing = False
            return
        self._typing = True
        self._text   = self._queue.pop(0)
        self._pos    = 0
        tl = self._text.lower()
        _ai_pfx = f"{self._ai_name_lc}:"
        if   tl.startswith("you:"):                              self._tag = "you"
        elif tl.startswith(_ai_pfx) or tl.startswith("jarvis:"): self._tag = "ai"
        elif tl.startswith("file:"):                             self._tag = "file"
        elif "err" in tl:                                        self._tag = "err"
        else:                                                    self._tag = "sys"
        self._tmr.start(_ANIMATION_INTERVAL_MS)

    def resizeEvent(self, event):
        self._static_bg = None
        self._glyph_layer = None
        self._static_bg_size = QSize()
        self._glyph_layer_size = 0
        super().resizeEvent(event)

    def _rebuild_static_bg(self):
        W, H = self.width(), self.height()
        if W <= 0 or H <= 0:
            return
        key = QSize(W, H)
        if self._static_bg is not None and self._static_bg_size == key:
            return
        pix = QPixmap(W, H)
        pix.fill(QColor("#020807"))
        p = QPainter(pix)
        if _HUD_ANTIALIAS:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        cx, cy = W / 2, H / 2
        fw = min(W, H)
        bg = QRadialGradient(cx, cy, fw * 0.62)
        bg.setColorAt(0.0, QColor("#123b32"))
        bg.setColorAt(0.22, QColor("#09251f"))
        bg.setColorAt(0.58, QColor("#03120f"))
        bg.setColorAt(1.0, QColor("#010505"))
        p.fillRect(QRectF(0, 0, W, H), QBrush(bg))
        p.setPen(Qt.PenStyle.NoPen)
        ambient_count = 8 if _ULTRA_LITE else (12 if _LITE_MODE else 20)
        for i in range(ambient_count):
            a = (i * 137.5) % 360
            r = fw * (0.31 + (i % 5) * 0.075)
            x = cx + math.cos(math.radians(a)) * r
            y = cy + math.sin(math.radians(a * 0.83)) * r * 0.72
            alpha = 30 + (i % 4) * 9
            p.setBrush(self._rgba("#48c7a9", alpha))
            p.drawEllipse(QPointF(x, y), 1.1 + (i % 2) * 0.4, 1.1 + (i % 2) * 0.4)
        p.end()
        self._static_bg = pix
        self._static_bg_size = key

    def _rebuild_glyph_layer(self):
        fw = min(self.width(), self.height())
        size = max(180, int(fw * 0.82))
        if self._glyph_layer is not None and self._glyph_layer_size == size:
            return
        pix = QPixmap(size, size)
        pix.fill(Qt.GlobalColor.transparent)
        p = QPainter(pix)
        if _HUD_ANTIALIAS:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Segoe UI Symbol", max(7, int(fw * 0.019)), QFont.Weight.Bold)
        p.setFont(font)
        chars = self._GLYPHS.replace("  ", " ")
        count = len(chars)
        cx = cy = size / 2
        radius = fw * 0.405
        for i, ch in enumerate(chars):
            a = math.radians((360.0 / count) * i)
            x = cx + math.cos(a) * radius
            y = cy + math.sin(a) * radius
            p.save()
            p.translate(x, y)
            p.rotate(math.degrees(a) + 90)
            p.setPen(self._rgba("#ffd45a", 170 if i % 3 else 195))
            p.drawText(QRectF(-18, -9, 36, 18), Qt.AlignmentFlag.AlignCenter, ch)
            p.restore()
        p.end()
        self._glyph_layer = pix
        self._glyph_layer_size = size

    def _step(self):
        if self._pos < len(self._text):
            # No perfil Lite, inserir pequenos grupos reduz o custo de repaint e
            # evita que respostas longas pareçam travadas por causa do efeito de digitação.
            step = 4 if _LITE_MODE else 1
            end = min(len(self._text), self._pos + step)
            cur = self.textCursor()
            fmt = cur.charFormat()
            col = {
                "you":  qcol(C.WHITE),
                "ai":   qcol(C.PRI),
                "err":  qcol(C.RED),
                "file": qcol(C.GREEN),
                "sys":  qcol(C.ACC2),
            }.get(self._tag, qcol(C.TEXT))
            fmt.setForeground(QBrush(col))
            cur.movePosition(cur.MoveOperation.End)
            cur.insertText(self._text[self._pos:end], fmt)
            self.setTextCursor(cur)
            self.ensureCursorVisible()
            self._pos = end
        else:
            self._tmr.stop()
            cur = self.textCursor()
            cur.movePosition(cur.MoveOperation.End)
            cur.insertText("\n")
            self.setTextCursor(cur)
            self.ensureCursorVisible()
            QTimer.singleShot(20, self._next)

_FILE_ICONS = {
    "image":   ("🖼", "#00d4ff"), "video":   ("🎬", "#ff6b00"),
    "audio":   ("🎵", "#cc44ff"), "pdf":     ("📄", "#ff4444"),
    "word":    ("📝", "#4488ff"), "excel":   ("📊", "#44bb44"),
    "code":    ("💻", "#ffcc00"), "archive": ("📦", "#ff8844"),
    "pptx":    ("📊", "#ff6622"), "text":    ("📃", "#aaaaaa"),
    "data":    ("🔧", "#88ddff"), "unknown": ("📎", "#888888"),
}
_EXT_TO_CAT = {
    **dict.fromkeys(["jpg","jpeg","png","gif","webp","bmp","tiff","svg","ico"], "image"),
    **dict.fromkeys(["mp4","avi","mov","mkv","wmv","flv","webm","m4v"],         "video"),
    **dict.fromkeys(["mp3","wav","ogg","m4a","aac","flac","wma","opus"],        "audio"),
    **dict.fromkeys(["pdf"],                                                     "pdf"),
    **dict.fromkeys(["doc","docx"],                                              "word"),
    **dict.fromkeys(["xls","xlsx","ods"],                                        "excel"),
    **dict.fromkeys(["ppt","pptx"],                                              "pptx"),
    **dict.fromkeys(["py","js","ts","jsx","tsx","html","css","java","c","cpp",
                     "cs","go","rs","rb","php","swift","kt","sh","sql","lua"],   "code"),
    **dict.fromkeys(["zip","rar","tar","gz","7z","bz2","xz"],                   "archive"),
    **dict.fromkeys(["txt","md","rst","log"],                                    "text"),
    **dict.fromkeys(["csv","tsv","json","xml"],                                  "data"),
}

def _file_category(path: Path) -> str:
    return _EXT_TO_CAT.get(path.suffix.lower().lstrip("."), "unknown")

def _fmt_size(size: int) -> str:
    if   size < 1024:    return f"{size} B"
    elif size < 1024**2: return f"{size/1024:.1f} KB"
    elif size < 1024**3: return f"{size/1024**2:.1f} MB"
    else:                return f"{size/1024**3:.1f} GB"


class FileDropZone(QWidget):
    file_selected = pyqtSignal(str)
    files_selected = pyqtSignal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(100)
        self._current_file: str | None = None
        self._current_files: list[str] = []
        self._hovering  = False
        self._drag_over = False
        self._dash_offset = 0.0
        self._anim_tmr = QTimer(self)
        self._anim_tmr.timeout.connect(self._animate)
        # A borda animada é apenas decorativa; não deve consumir CPU ociosa no Lite.
        if not _LITE_MODE:
            self._anim_tmr.start(80)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._canvas = _DropCanvas(self)
        layout.addWidget(self._canvas)

    def _animate(self):
        self._dash_offset = (self._dash_offset + 0.8) % 20
        self._canvas.update()

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._drag_over = True; self._canvas.update()

    def dragLeaveEvent(self, e):
        self._drag_over = False; self._canvas.update()

    def dropEvent(self, e: QDropEvent):
        self._drag_over = False
        urls = e.mimeData().urls()
        paths = [u.toLocalFile() for u in urls if u.toLocalFile() and Path(u.toLocalFile()).is_file()]
        if paths:
            self._set_files(paths)
        self._canvas.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._browse()

    def enterEvent(self, e):
        self._hovering = True; self._canvas.update()

    def leaveEvent(self, e):
        self._hovering = False; self._canvas.update()

    def current_file(self) -> str | None:
        return self._current_file

    def current_files(self) -> list[str]:
        return list(self._current_files)

    def clear_file(self):
        self._current_file = None; self._current_files = []; self._canvas.update()

    def _browse(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select files for Rafael", str(Path.home()),
            "All Files (*.*);;"
            "Images (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg);;"
            "Documents (*.pdf *.docx *.txt *.md *.pptx);;"
            "Data (*.csv *.xlsx *.json *.ods *.html *.htm *.xml);;"
            "Code (*.py *.js *.ts *.html *.css *.java *.cpp *.go);;"
            "Audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac);;"
            "Video (*.mp4 *.avi *.mov *.mkv *.wmv *.webm);;"
            "Archives (*.zip *.rar *.tar *.gz *.7z)",
        )
        if paths:
            self._set_files(paths)

    def _set_files(self, paths: list[str]):
        clean = []
        seen = set()
        for path in paths:
            path = str(Path(path).expanduser())
            if path in seen or not Path(path).is_file():
                continue
            seen.add(path); clean.append(path)
        if not clean:
            return
        self._current_file = clean[0]
        self._current_files = clean
        self._canvas.update()
        self.files_selected.emit(clean)
        self.file_selected.emit(clean[0])

    def _set_file(self, path: str):
        self._set_files([path])


class _DropCanvas(QWidget):
    def __init__(self, zone: FileDropZone):
        super().__init__(zone)
        self._z = zone

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        z    = self._z
        W, H = self.width(), self.height()
        pad  = 6
        rect = QRectF(pad, pad, W - pad * 2, H - pad * 2)

        bg_col = qcol("#001a24" if z._drag_over else ("#001218" if z._hovering else C.PANEL))
        p.setBrush(QBrush(bg_col)); p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        if z._current_file:   border_col = qcol(C.GREEN, 200)
        elif z._drag_over:    border_col = qcol(C.PRI, 230)
        elif z._hovering:     border_col = qcol(C.BORDER_B, 200)
        else:                 border_col = qcol(C.BORDER, 160)

        pen = QPen(border_col, 1.5, Qt.PenStyle.DashLine)
        pen.setDashOffset(z._dash_offset)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 6, 6)

        if z._current_file:   self._paint_file(p, W, H)
        elif z._drag_over:    self._paint_drag_over(p, W, H)
        else:                 self._paint_idle(p, W, H, z._hovering)

    def _paint_idle(self, p, W, H, hover):
        cx, cy = W / 2, H / 2
        col = qcol(C.PRI_DIM if not hover else C.PRI)
        p.setPen(QPen(col, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(cx, cy - 14), QPointF(cx, cy + 4))
        p.drawLine(QPointF(cx - 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx + 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx - 14, cy + 4), QPointF(cx + 14, cy + 4))
        p.setFont(QFont("Courier New", 8))
        p.setPen(QPen(qcol(C.PRI_DIM if not hover else C.TEXT), 1))
        p.drawText(QRectF(0, cy + 8, W, 16), Qt.AlignmentFlag.AlignCenter,
                   "Drop file here  or  Click to Browse")
        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol("#1a4a5a"), 1))
        p.drawText(QRectF(0, cy + 24, W, 14), Qt.AlignmentFlag.AlignCenter,
                   "Images · Video · Audio · PDF · Docs · Code · Data")

    def _paint_drag_over(self, p, W, H):
        cx, cy = W / 2, H / 2
        p.setFont(QFont("Courier New", 20))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy - 24, W, 32), Qt.AlignmentFlag.AlignCenter, "⬇")
        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy + 12, W, 16), Qt.AlignmentFlag.AlignCenter, "Release to load")

    def _paint_file(self, p, W, H):
        path = Path(self._z._current_file)
        cat  = _file_category(path)
        icon, icon_col = _FILE_ICONS.get(cat, _FILE_ICONS["unknown"])
        size_str = _fmt_size(path.stat().st_size)
        ext_str  = path.suffix.upper().lstrip(".") or "FILE"

        block_x, block_w = 10, 60
        p.setFont(QFont("Segoe UI Emoji", 22) if _OS == "Windows" else QFont("Arial", 22))
        p.setPen(QPen(qcol(icon_col), 1))
        p.drawText(QRectF(block_x, 0, block_w, H), Qt.AlignmentFlag.AlignCenter, icon)

        tx = block_x + block_w + 6
        tw = W - tx - 38

        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.WHITE), 1))
        name = path.name if len(path.name) <= 34 else path.name[:31] + "..."
        p.drawText(QRectF(tx, H * 0.18, tw, 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(tx, H * 0.18 + 18, tw, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{ext_str}  ·  {size_str}")

        p.setFont(QFont("Courier New", 6))
        p.setPen(QPen(qcol("#1e5c6a"), 1))
        par = str(path.parent)
        if len(par) > 42: par = "…" + par[-41:]
        p.drawText(QRectF(tx, H * 0.18 + 34, tw, 12),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, par)

        p.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.RED, 180), 1))
        p.drawText(QRectF(W - 34, 0, 28, H), Qt.AlignmentFlag.AlignCenter, "✕")

    def mousePressEvent(self, e):
        z = self._z
        if z._current_file and e.pos().x() > self.width() - 34:
            z.clear_file()
        else:
            z.mousePressEvent(e)


class _CameraPreview(QWidget):
    """Floating overlay that briefly shows what the camera captured."""

    _W, _H = 244, 188

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            _CameraPreview {{
                background: rgba(0, 6, 10, 242);
                border: 1px solid {C.PRI};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._W)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 5, 6, 6)
        lay.setSpacing(4)

        hdr = QHBoxLayout()
        title = QLabel("◈  VISUAL INPUT")
        title.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(16, 16)
        close_btn.setFont(QFont("Courier New", 8))
        close_btn.setStyleSheet(
            f"color: {C.TEXT_DIM}; background: transparent; border: none;"
        )
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        hdr.addWidget(close_btn)
        lay.addLayout(hdr)

        self._img_lbl = QLabel()
        self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_lbl.setStyleSheet("background: transparent;")
        lay.addWidget(self._img_lbl)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

        self.hide()

    def show_frame(self, img_bytes: bytes) -> None:
        px = QPixmap()
        px.loadFromData(img_bytes)
        if not px.isNull():
            max_w = self._W - 12
            scaled = px.scaled(
                max_w, 160,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._img_lbl.setPixmap(scaled)
            self._img_lbl.setFixedSize(scaled.width(), scaled.height())
            self.adjustSize()
        self.show()
        self.raise_()
        self._timer.start(6_000)   # auto-dismiss after 6 s


class SetupOverlay(QWidget):
    done = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            SetupOverlay {{
                background: rgba(0, 6, 10, 245);
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)

        detected = {"darwin": "mac", "windows": "windows"}.get(
            _OS.lower(), "linux"
        )
        self._sel_os = detected

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 22, 30, 22)
        layout.setSpacing(8)

        def _lbl(txt, font_size=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(QFont("Courier New", font_size,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        layout.addWidget(_lbl("◈  INITIALISATION REQUIRED", 13, True))
        layout.addWidget(_lbl("Configure Rafael before first boot.", 9, color=C.PRI_DIM))
        layout.addSpacing(6)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep)
        layout.addSpacing(4)

        layout.addWidget(_lbl("REMOTE GEMINI API KEY (OPTIONAL)", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        self._key_input = QLineEdit()
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setPlaceholderText("Optional — leave empty for local Ollama/OpenAI-compatible mode")
        self._key_input.setFont(QFont("Courier New", 10))
        self._key_input.setFixedHeight(32)
        self._key_input.setStyleSheet(f"""
            QLineEdit {{
                background: #000d12; color: {C.TEXT};
                border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px;
            }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        layout.addWidget(self._key_input)
        layout.addWidget(_lbl("Local mode uses llm_provider/llm_url/llm_model from config.", 7,
                               color=C.TEXT_DIM, align=Qt.AlignmentFlag.AlignLeft))
        layout.addSpacing(12)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep2)
        layout.addSpacing(4)

        layout.addWidget(_lbl("OPERATING SYSTEM", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        det_name = {"windows": "Windows", "mac": "macOS", "linux": "Linux"}[detected]
        layout.addWidget(_lbl(f"Auto-detected: {det_name}", 8, color=C.ACC2,
                               align=Qt.AlignmentFlag.AlignLeft))

        os_row = QHBoxLayout(); os_row.setSpacing(6)
        self._os_btns: dict[str, QPushButton] = {}
        for key, label in [("windows","⊞  Windows"),("mac","  macOS"),("linux","🐧  Linux")]:
            btn = QPushButton(label)
            btn.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._sel(k))
            os_row.addWidget(btn)
            self._os_btns[key] = btn
        layout.addLayout(os_row)
        self._sel(detected)
        layout.addSpacing(12)

        init_btn = QPushButton("▸  INITIALISE SYSTEMS")
        init_btn.setFont(QFont("Courier New", 10, QFont.Weight.Bold))
        init_btn.setFixedHeight(36)
        init_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        init_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px;
            }}
            QPushButton:hover {{
                background: {C.PRI_GHO}; border: 1px solid {C.PRI};
            }}
        """)
        init_btn.clicked.connect(self._submit)
        layout.addWidget(init_btn)

    def _sel(self, key: str):
        self._sel_os = key
        pal = {"windows":(C.PRI,"#001a22"),"mac":(C.ACC2,"#1a1400"),"linux":(C.GREEN,"#001a0d")}
        for k, btn in self._os_btns.items():
            if k == key:
                fg, bg = pal[k]
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {fg}; color: {bg};
                        border: none; border-radius: 3px; font-weight: bold;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: #000d12; color: {C.TEXT_DIM};
                        border: 1px solid {C.BORDER}; border-radius: 3px;
                    }}
                    QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
                """)

    def _submit(self):
        # Gemini is optional for local Ollama/OpenAI-compatible configuration.
        # The main runtime still reports clearly if its selected voice backend
        # requires a remote key; setup must not block local-first configurations.
        self.done.emit(self._key_input.text().strip(), self._sel_os)


class HueWheel(QWidget):
    """
    Dairesel renk seçici. Kullanıcı tutamacı (küçük beyaz daire) çarkın
    çevresinde sürükleyerek TÜM renk tonları arasından seçim yapar.
    Merkezdeki dolu daire seçilen rengin canlı önizlemesidir.
    """

    hue_picked    = pyqtSignal(str)   # sürükleme sırasında (canlı)
    hue_committed = pyqtSignal(str)   # tutamaç bırakıldığında

    _RING = 16   # halka kalınlığı (px)

    def __init__(self, initial_hex: str = DEFAULT_UI_COLOR, parent=None):
        super().__init__(parent)
        self.setFixedSize(148, 148)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hue  = 0.53
        self._drag = False
        self.set_color(initial_hex)

    # ── API ──────────────────────────────────────────────────────────────────
    def color(self) -> str:
        return QColor.fromHsvF(self._hue, 1.0, 1.0).name()

    def set_color(self, hex_str: str):
        c = QColor((hex_str or "").strip())
        if c.isValid() and c.hsvHueF() >= 0:
            self._hue = c.hsvHueF()
            self.update()

    # ── geometri yardımcıları ────────────────────────────────────────────────
    def _ring_rect(self) -> QRectF:
        m = self._RING / 2 + 3
        return QRectF(self.rect()).adjusted(m, m, -m, -m)

    def _hue_from_pos(self, pos: QPointF) -> float:
        c  = QRectF(self.rect()).center()
        dx = pos.x() - c.x()
        dy = c.y() - pos.y()          # ekran y'si aşağı — matematiksel eksene çevir
        ang = math.atan2(dy, dx)      # [-π, π], saat yönünün tersi
        return (ang / (2 * math.pi)) % 1.0

    # ── çizim ────────────────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect   = self._ring_rect()
        center = rect.center()

        grad = QConicalGradient(center, 0)
        for i in range(0, 361, 20):
            grad.setColorAt(i / 360.0, QColor.fromHsvF((i % 360) / 360.0, 1.0, 1.0))
        p.setPen(QPen(QBrush(grad), self._RING))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(rect)

        # merkez önizleme dairesi
        preview = QColor.fromHsvF(self._hue, 1.0, 1.0)
        inner   = rect.adjusted(30, 30, -30, -30)
        p.setPen(QPen(qcol(C.BORDER_B), 1))
        p.setBrush(QBrush(preview))
        p.drawEllipse(inner)

        # sürüklenen tutamaç
        r   = rect.width() / 2
        ang = self._hue * 2 * math.pi
        hx  = center.x() + r * math.cos(ang)
        hy  = center.y() - r * math.sin(ang)
        p.setPen(QPen(QColor("#00060a"), 2))
        p.setBrush(QBrush(QColor("#ffffff")))
        p.drawEllipse(QPointF(hx, hy), 7.5, 7.5)

    # ── fare ─────────────────────────────────────────────────────────────────
    def mousePressEvent(self, e):
        self._drag = True
        self._hue  = self._hue_from_pos(e.position())
        self.update()
        self.hue_picked.emit(self.color())

    def mouseMoveEvent(self, e):
        if self._drag:
            self._hue = self._hue_from_pos(e.position())
            self.update()
            self.hue_picked.emit(self.color())

    def mouseReleaseEvent(self, e):
        if self._drag:
            self._drag = False
            self.hue_committed.emit(self.color())


class CustomizeOverlay(QWidget):
    """Floating overlay — change assistant name, user name and UI colour."""

    saved = pyqtSignal(str, str, str)   # assistant_name, user_name, ui_color
    _OW, _OH = 400, 500

    def __init__(self, assistant_name="Rafael", user_name="Usuário",
                 ui_color=DEFAULT_UI_COLOR, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            CustomizeOverlay {{
                background: rgba(0, 6, 10, 245);
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 18, 24, 18)
        lay.setSpacing(8)

        def _lbl(txt, fs=9, bold=False, color=C.PRI, align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt); w.setAlignment(align)
            w.setFont(QFont("Courier New", fs,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        _fs = (f"QLineEdit {{ background: #000d12; color: {C.TEXT}; "
               f"border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 8px; }}"
               f"QLineEdit:focus {{ border: 1px solid {C.PRI}; }}")

        lay.addWidget(_lbl("⚙  CUSTOMISE ASSISTANT", 12, True))
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        lay.addWidget(_lbl("ASSISTANT NAME", 8, color=C.TEXT_DIM,
                            align=Qt.AlignmentFlag.AlignLeft))
        self._name_input = QLineEdit(assistant_name)
        self._name_input.setFont(QFont("Courier New", 10))
        self._name_input.setFixedHeight(32)
        self._name_input.setStyleSheet(_fs)
        lay.addWidget(self._name_input)

        lay.addSpacing(4)
        lay.addWidget(_lbl("YOUR NAME  (leave blank for default sir / efendim)", 8,
                            color=C.TEXT_DIM, align=Qt.AlignmentFlag.AlignLeft))
        self._user_input = QLineEdit(user_name)
        self._user_input.setPlaceholderText("e.g. O usuário")
        self._user_input.setFont(QFont("Courier New", 10))
        self._user_input.setFixedHeight(32)
        self._user_input.setStyleSheet(_fs)
        lay.addWidget(self._user_input)

        # ── UI colour — renk çarkı ───────────────────────────────────────────
        lay.addSpacing(4)
        clr_hdr = QHBoxLayout()
        clr_hdr.addWidget(_lbl("UI COLOUR  —  drag the handle", 8,
                               color=C.TEXT_DIM, align=Qt.AlignmentFlag.AlignLeft))
        clr_hdr.addStretch()
        df_btn = QPushButton("DEFAULT")
        df_btn.setFixedSize(64, 20)
        df_btn.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        df_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        df_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        df_btn.clicked.connect(lambda: self._set_color(DEFAULT_UI_COLOR))
        clr_hdr.addWidget(df_btn)
        lay.addLayout(clr_hdr)

        self._initial_color = (ui_color or DEFAULT_UI_COLOR).strip().lower()
        self._sel_color     = self._initial_color
        self.on_preview     = None   # callable(hex) — canlı önizleme; MainWindow bağlar

        self._wheel = HueWheel(self._sel_color)
        wheel_row = QHBoxLayout()
        wheel_row.addStretch(); wheel_row.addWidget(self._wheel); wheel_row.addStretch()
        lay.addLayout(wheel_row)
        self._wheel.hue_picked.connect(self._on_wheel_pick)
        self._wheel.hue_committed.connect(self._on_wheel_commit)

        self._hex_input = QLineEdit(self._sel_color)
        self._hex_input.setPlaceholderText("#00d4ff   (custom hex colour)")
        self._hex_input.setFont(QFont("Courier New", 10))
        self._hex_input.setFixedHeight(28)
        self._hex_input.setStyleSheet(_fs)
        self._hex_input.textEdited.connect(self._on_hex_edited)
        lay.addWidget(self._hex_input)

        lay.addSpacing(6)
        btn_row = QHBoxLayout(); btn_row.setSpacing(8)

        save_btn = QPushButton("▸  APPLY CHANGES")
        save_btn.setFixedHeight(34)
        save_btn.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(save_btn)

        cancel_btn = QPushButton("CANCEL")
        cancel_btn.setFixedHeight(34)
        cancel_btn.setFont(QFont("Courier New", 9))
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 3px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        cancel_btn.clicked.connect(self._cancel)
        btn_row.addWidget(cancel_btn)
        lay.addLayout(btn_row)

    # ── renk akışı ───────────────────────────────────────────────────────────
    def _set_color(self, hx: str, update_wheel: bool = True, preview: bool = True):
        """Seçili rengi günceller; hex kutusu + çark senkron kalır, tema canlı önizlenir."""
        self._sel_color = hx.strip().lower()
        self._hex_input.blockSignals(True)
        self._hex_input.setText(self._sel_color)
        self._hex_input.blockSignals(False)
        if update_wheel:
            self._wheel.set_color(self._sel_color)
        if preview and self.on_preview:
            self.on_preview(self._sel_color)

    def _on_wheel_pick(self, hx: str):
        # Sürükleme sırasında: hex kutusunu güncelle, temayı henüz uygulama
        self._sel_color = hx
        self._hex_input.blockSignals(True)
        self._hex_input.setText(hx)
        self._hex_input.blockSignals(False)

    def _on_wheel_commit(self, hx: str):
        # Tutamaç bırakıldı → tüm arayüzü canlı önizle
        self._set_color(hx, update_wheel=False)

    def _on_hex_edited(self, text: str):
        t = text.strip().lower()
        if t.startswith("#") and len(t) == 7:
            try:
                int(t[1:], 16)
            except ValueError:
                return
            self._set_color(t, update_wheel=True, preview=True)

    def _cancel(self):
        # Önizleme uygulandıysa açılıştaki renge geri dön
        if self.on_preview and self._sel_color != self._initial_color:
            self.on_preview(self._initial_color)
        self.hide()

    def _save(self):
        name = self._name_input.text().strip() or "Rafael"
        user = self._user_input.text().strip()
        self.saved.emit(name, user, self._sel_color or DEFAULT_UI_COLOR)
        self.hide()


class ClipboardPanel(QWidget):
    """Floating panel shown when text is copied — offers quick Jarvis actions."""

    action_requested = pyqtSignal(str)
    _W, _H = 326, 112

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            ClipboardPanel {{
                background: rgba(0, 8, 14, 248);
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)
        self.setFixedWidth(self._W)
        self._clip_text = ""

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 7)
        lay.setSpacing(4)

        hdr = QHBoxLayout(); hdr.setSpacing(4)
        icon_lbl = QLabel("◈  CLIPBOARD DETECTED")
        icon_lbl.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        icon_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent;")
        hdr.addWidget(icon_lbl); hdr.addStretch()
        x_btn = QPushButton("✕")
        x_btn.setFixedSize(16, 16)
        x_btn.setFont(QFont("Courier New", 8))
        x_btn.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        x_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        x_btn.clicked.connect(self.hide)
        hdr.addWidget(x_btn)
        lay.addLayout(hdr)

        self._preview = QLabel()
        self._preview.setFont(QFont("Courier New", 8))
        self._preview.setStyleSheet(f"""
            color: {C.TEXT}; background: {C.PANEL2};
            border: 1px solid {C.BORDER}; border-radius: 3px; padding: 4px 6px;
        """)
        self._preview.setWordWrap(False)
        self._preview.setFixedHeight(28)
        lay.addWidget(self._preview)

        btn_row = QHBoxLayout(); btn_row.setSpacing(4)
        _bs = (f"QPushButton {{ background: {C.PANEL2}; color: {C.TEXT_MED}; "
               f"border: 1px solid {C.BORDER}; border-radius: 2px; }}"
               f"QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}")
        for label, cmd_fmt in [
            ("TRANSLATE", "Translate this text to English: {text}"),
            ("SUMMARISE", "Summarise this: {text}"),
            ("EXPLAIN",   "Explain this: {text}"),
            ("FIX",       "Fix grammar and spelling: {text}"),
        ]:
            b = QPushButton(label)
            b.setFixedHeight(22)
            b.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(_bs)
            b.clicked.connect(lambda _, c=cmd_fmt: self._trigger(c))
            btn_row.addWidget(b)
        lay.addLayout(btn_row)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self.hide)
        self.hide()

    def _trigger(self, cmd_fmt: str):
        if self._clip_text:
            self.action_requested.emit(cmd_fmt.format(text=self._clip_text[:800]))
        self.hide()

    def show_clipboard(self, text: str):
        self._clip_text = text
        preview = text[:58].replace('\n', ' ')
        if len(text) > 58:
            preview += "…"
        self._preview.setText(f'"{preview}"')
        self.show(); self.raise_()
        self._dismiss_timer.start(8000)


class RemoteKeyOverlay(QWidget):
    """Floating overlay — QR code for instant phone pairing + manual key fallback."""

    closed = pyqtSignal()

    _OW, _OH = 400, 465

    def __init__(self, url: str, key: str, auto_login_url: str = "",
                 manual_url: str = "", expiry_secs: int = 600, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            RemoteKeyOverlay {{
                background: rgba(0, 4, 12, 0.95);
                border: 1px solid {C.BORDER_B};
                border-radius: 14px;
            }}
        """)
        self._expiry          = time.time() + expiry_secs
        self._on_new_key      = None
        self._auto_login_url  = auto_login_url
        self._manual_url      = manual_url or url

        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(5)

        def _lbl(txt, fs=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(QFont("Courier New", fs,
                            QFont.Weight.Bold if bold else QFont.Weight.Normal))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            w.setWordWrap(True)
            return w

        lay.addWidget(_lbl("◈  REMOTE ACCESS", 12, True))
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 1px 0;")
        lay.addWidget(sep)

        # ── QR code ───────────────────────────────────────────────────────────
        self._qr_label = QLabel()
        self._qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._qr_label.setFixedSize(176, 176)
        self._qr_label.setStyleSheet(
            "background: white; border-radius: 10px; padding: 4px;"
        )
        qr_row = QHBoxLayout()
        qr_row.addStretch()
        qr_row.addWidget(self._qr_label)
        qr_row.addStretch()
        lay.addLayout(qr_row)

        self._update_qr(auto_login_url)

        lay.addWidget(_lbl("Scan with phone camera to connect instantly", 8, color=C.TEXT_DIM))

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER}; margin: 1px 0;")
        lay.addWidget(sep2)

        lay.addWidget(_lbl("Or enter manually:", 7, color=C.TEXT_DIM,
                           align=Qt.AlignmentFlag.AlignLeft))

        self._url_lbl = QLabel(self._manual_url)
        self._url_lbl.setFont(QFont("Courier New", 8))
        self._url_lbl.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent;")
        self._url_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._url_lbl.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self._url_lbl)

        self._key_lbl = QLabel(key)
        self._key_lbl.setFont(QFont("Courier New", 28, QFont.Weight.Bold))
        self._key_lbl.setStyleSheet(f"""
            color: {C.ACC};
            background: {C.PANEL2};
            border: 1px solid {C.BORDER_B};
            border-radius: 8px;
            padding: 6px 4px;
            letter-spacing: 10px;
        """)
        self._key_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._key_lbl)

        self._timer_lbl = QLabel()
        self._timer_lbl.setFont(QFont("Courier New", 8))
        self._timer_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._timer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self._timer_lbl)

        btn_row = QHBoxLayout(); btn_row.setSpacing(8)
        new_btn = QPushButton("NEW KEY")
        new_btn.setFixedHeight(32)
        new_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_btn.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 5px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        new_btn.clicked.connect(self._refresh_key)
        btn_row.addWidget(new_btn)

        close_btn = QPushButton("DISMISS")
        close_btn.setFixedHeight(32)
        close_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; border-radius: 5px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
        """)
        close_btn.clicked.connect(self._do_close)
        btn_row.addWidget(close_btn)
        lay.addLayout(btn_row)

        self._ctimer = QTimer(self)
        self._ctimer.timeout.connect(self._tick)
        self._ctimer.start(1000)
        self._tick()

    def set_new_key_callback(self, fn) -> None:
        self._on_new_key = fn

    def _update_qr(self, url: str) -> None:
        if not url:
            self._qr_label.setText("—")
            return
        try:
            import qrcode as _qrmod
            from io import BytesIO
            qr = _qrmod.QRCode(
                box_size=5, border=2,
                error_correction=_qrmod.constants.ERROR_CORRECT_M,
            )
            qr.add_data(url)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = BytesIO()
            img.save(buf, format="PNG")
            px = QPixmap()
            px.loadFromData(buf.getvalue())
            self._qr_label.setPixmap(
                px.scaled(170, 170,
                          Qt.AspectRatioMode.KeepAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)
            )
        except ImportError:
            self._qr_label.setText("pip install\nqrcode[pil]")
            self._qr_label.setFont(QFont("Courier New", 8))
            self._qr_label.setStyleSheet(
                "color: #888; background: white; border-radius: 10px; padding: 4px;"
            )
        except Exception:
            self._qr_label.setText(url[:28])
            self._qr_label.setFont(QFont("Courier New", 7))
            self._qr_label.setStyleSheet(
                f"color: {C.PRI}; background: white; border-radius: 10px; padding: 4px;"
            )

    def _tick(self):
        remaining = max(0, int(self._expiry - time.time()))
        m, s = divmod(remaining, 60)
        self._timer_lbl.setText(f"Key expires in  {m:02d}:{s:02d}")
        if remaining == 0:
            self._do_close()

    def mark_connected(self) -> None:
        """Call from any thread when a phone successfully connects."""
        self._ctimer.stop()
        self._key_lbl.setText("CONNECTED")
        self._key_lbl.setStyleSheet(f"""
            color: {C.GREEN};
            background: rgba(34,197,94,0.08);
            border: 2px solid rgba(34,197,94,0.4);
            border-radius: 8px;
            padding: 6px 4px;
            letter-spacing: 4px;
        """)
        self._qr_label.setText("✓")
        self._qr_label.setFont(QFont("Courier New", 54, QFont.Weight.Bold))
        self._qr_label.setStyleSheet(
            "color: #00ff88; background: #001a0d; border-radius: 10px;"
        )
        self._timer_lbl.setText("Phone connected — Rafael ready")
        self._timer_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent;")

    def _refresh_key(self):
        if self._on_new_key:
            result = self._on_new_key()
            if result:
                url    = result[0]
                key    = result[1]
                auto   = result[2] if len(result) >= 3 else ""
                manual = result[3] if len(result) >= 4 else url
                self._manual_url     = manual or url
                self._url_lbl.setText(self._manual_url)
                self._key_lbl.setText(key)
                self._auto_login_url = auto
                self._update_qr(auto or url)
                self._expiry = time.time() + 600
                self._key_lbl.setStyleSheet(f"""
                    color: {C.ACC};
                    background: {C.PANEL2};
                    border: 1px solid {C.BORDER_B};
                    border-radius: 8px;
                    padding: 6px 4px;
                    letter-spacing: 10px;
                """)
                self._timer_lbl.setStyleSheet(
                    f"color: {C.TEXT_MED}; background: transparent;"
                )
                self._ctimer.start(1000)
                self._tick()

    def _do_close(self):
        self._ctimer.stop()
        self.hide()
        self.closed.emit()


def _btn_style_pri() -> str:
    """Estilo do botão primário (usado por várias janelas; recalculado p/ o tema)."""
    return f"""
    QPushButton {{
        background: #00091a; color: {C.PRI};
        border: 1px solid {C.PRI_DIM}; border-radius: 3px;
        text-align: left; padding: 0 8px;
    }}
    QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
    """


def _btn_style_dim() -> str:
    """Estilo do botão secundário."""
    return f"""
    QPushButton {{
        background: transparent; color: {C.TEXT_MED};
        border: 1px solid {C.BORDER}; border-radius: 3px;
        text-align: left; padding: 0 8px;
    }}
    QPushButton:hover {{ color: {C.PRI}; border-color: {C.BORDER_B}; }}
    """


class MainWindow(QMainWindow):
    _log_sig        = pyqtSignal(str)
    _state_sig      = pyqtSignal(str)
    _content_sig    = pyqtSignal(str, str)   # (title, text) — thread-safe content display
    _reconfig_sig   = pyqtSignal()           # trigger setup overlay from any thread
    _camera_sig     = pyqtSignal(bytes)      # show camera frame preview (small overlay)
    _cam_stream_sig = pyqtSignal(bool)       # True=start live stream, False=stop
    _cam_frame_sig  = pyqtSignal(bytes)      # live camera frame → HUD area
    _clipboard_sig  = pyqtSignal(str)        # clipboard text changed (thread-safe)
    _notepad_sig    = pyqtSignal(str, str)   # (action, optional text) from workers
    _route_map_sig  = pyqtSignal(str, str, str)  # (title, url, summary)
    _background_sig  = pyqtSignal(bool)        # thread-safe background mode
    _toast_sig       = pyqtSignal(str, str)    # aviso proativo (bandeja ou balão)
    _approval_sig    = pyqtSignal(str, int, object)  # (texto, timeout_ms, Future) aprovação humana

    def __init__(self, face_path: str):
        super().__init__()
        self._face_path = face_path

        # Load customization from config
        _cfg = _read_full_config()
        self._assistant_name: str = (_cfg.get("assistant_name") or "Rafael").strip()
        _display = self._assistant_name.upper()

        # Kayıtlı UI rengini panel/stylesheet'ler kurulmadan ÖNCE uygula
        _ui_color = (_cfg.get("ui_color") or "").strip()
        if _ui_color and _ui_color.lower() != DEFAULT_UI_COLOR:
            apply_ui_accent(_ui_color)
        from core import theme as _theme

        _look = _theme.load()
        if _look["preset"] != "lima" or _look["accent"]:  # só muda a HUD se você escolheu um tema ou uma cor em Ajustes
            apply_ui_accent(_theme.palette(_look)["accent"])
        self._prefs_listeners: list = []  # quem precisa saber quando o tema muda (a ilha, por exemplo)

        self.setWindowTitle(f"{_display} — MARK XLIX")
        self.setMinimumSize(_MIN_W, _MIN_H)
        self.resize(_DEFAULT_W, _DEFAULT_H)

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            (screen.width()  - _DEFAULT_W) // 2,
            (screen.height() - _DEFAULT_H) // 2,
        )

        self.on_text_command   = None
        self.on_remote_clicked = None   # callable: () -> (url, key) | None
        self.on_interrupt      = None   # callable: () -> None — stop Rafael mid-speech
        self._muted            = False
        self._current_file: str | None = None
        self._remote_overlay: RemoteKeyOverlay | None = None
        self._mobile_pairing_dialog: QDialog | None = None
        self._customize_overlay: CustomizeOverlay | None = None
        self._quick_notepad = None
        self._route_map_window = None
        self._background_mode = False
        self._tray = None
        self._background_restore_action = None
        self._boot_time_cache = None
        self._proc_count_cache = None
        self._proc_sample_at = 0.0
        # Runtime tuning is visual-only. Audio constants, queues, callbacks and
        # PortAudio latency are intentionally not exposed to this policy.
        self._runtime_policy: dict = {"level": "normal", "visual_factor": 1}
        self._runtime_policy_pending: dict | None = None
        self._runtime_policy_level = "normal"
        self._runtime_visual_paused = False
        self._runtime_camera_interval_s = _CAMERA_INTERVAL_S
        self._runtime_camera_face_interval_s = _CAMERA_FACE_INTERVAL_S
        self._runtime_animation_ms = _ANIMATION_INTERVAL_MS
        self._runtime_metric_ms = _METRIC_INTERVAL_MS

        central = QWidget()
        central.setStyleSheet(f"background: {C.BG};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())

        home = QWidget()  # tela atual do Rafael: vira a página "Início" do menu lateral (ui_shell)
        body = QHBoxLayout(home)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self._left_panel = self._build_left_panel()
        body.addWidget(self._left_panel, stretch=0)

        # Center column: HUD + resizable content panel via QSplitter
        self.hud = HudCanvas(face_path, _display)
        self.hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._content_panel = self._build_content_panel()

        # Live camera container — replaces HUD when camera stream is active
        _cam_cont = QWidget()
        _cam_cont.setStyleSheet("background: #000308;")
        _cam_v = QVBoxLayout(_cam_cont)
        _cam_v.setContentsMargins(0, 0, 0, 0)
        _cam_v.setSpacing(0)
        _cam_hdr = QHBoxLayout()
        _cam_hdr.setContentsMargins(8, 5, 8, 5)
        _cam_title = QLabel("◈  CAMERA FEED")
        _cam_title.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        _cam_title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        _cam_hdr.addWidget(_cam_title)
        _cam_hdr.addStretch()
        _cam_x = QPushButton("✕  CLOSE")
        _cam_x.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        _cam_x.setCursor(Qt.CursorShape.PointingHandCursor)
        _cam_x.setStyleSheet(f"""
            QPushButton {{
                color: {C.TEXT_DIM}; background: transparent;
                border: none; padding: 2px 6px;
            }}
            QPushButton:hover {{ color: {C.PRI}; }}
        """)
        _cam_x.clicked.connect(self.stop_camera_stream)
        _cam_hdr.addWidget(_cam_x)
        _cam_v.addLayout(_cam_hdr)
        self._cam_live_lbl = QLabel()
        self._cam_live_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._cam_live_lbl.setStyleSheet("background: transparent;")
        self._cam_live_lbl.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        _cam_v.addWidget(self._cam_live_lbl, stretch=1)

        # Stack: 0 = animated HUD, 1 = live camera
        self._hud_cam_stack = QStackedWidget()
        self._hud_cam_stack.addWidget(self.hud)
        self._hud_cam_stack.addWidget(_cam_cont)

        self._center_split = QSplitter(Qt.Orientation.Vertical)
        self._center_split.setStyleSheet(f"""
            QSplitter::handle {{
                background: {C.BORDER};
                height: 4px;
            }}
            QSplitter::handle:hover {{
                background: {C.PRI_DIM};
            }}
        """)
        self._center_split.addWidget(self._hud_cam_stack)
        self._center_split.addWidget(self._content_panel)
        self._center_split.setStretchFactor(0, 3)
        self._center_split.setStretchFactor(1, 1)
        self._center_split.setCollapsible(0, False)
        body.addWidget(self._center_split, stretch=5)

        self._right_panel = self._build_right_panel()
        body.addWidget(self._right_panel, stretch=0)

        from ui_shell import AppShell

        def _chat_send(text: str) -> None:
            if self.on_text_command:
                threading.Thread(target=self.on_text_command, args=(text,), daemon=True).start()

        self._shell = AppShell(home, self._assistant_name, on_home=lambda: self._input.setFocus(), on_send=_chat_send,
                               on_prefs=self._apply_prefs)
        self._log_sig.connect(self._shell.on_log)
        root.addWidget(self._shell, stretch=1)
        root.addWidget(self._build_footer())

        # Quick-access drawer (floating overlay, built after central widget layout is done)
        self._quick_drawer = self._build_quick_drawer()
        self._update_autostart_btn(self._check_autostart())
        from memory.config_manager import get_brief_enabled as _gbe
        self._update_brief_btn(_gbe())

        self._clock_tmr = QTimer(self)
        self._clock_tmr.timeout.connect(self._tick_clock)
        self._clock_tmr.start(1000)
        self._tick_clock()

        # Metrik güncelleme timer'ı
        self._metric_tmr = QTimer(self)
        self._metric_tmr.timeout.connect(self._update_metrics)
        self._metric_tmr.start(_METRIC_INTERVAL_MS)

        self._update_metrics()

        self._log_sig.connect(self._log.append_log)
        self._state_sig.connect(self._apply_state)
        self._content_sig.connect(self._show_content)
        self._reconfig_sig.connect(self._show_setup)
        self._approval_sig.connect(self._show_approval)
        self._camera_sig.connect(self._show_camera_frame)
        self._cam_stream_sig.connect(self._on_cam_stream)
        self._cam_frame_sig.connect(self._on_cam_frame)
        self._clipboard_sig.connect(self._show_clipboard_panel)
        self._notepad_sig.connect(self._handle_quick_notepad)
        self._route_map_sig.connect(self._show_route_map)
        self._background_sig.connect(self._apply_background_mode)
        self._toast_sig.connect(self._show_toast)
        self._cam_stop = threading.Event()
        self._cam_thread: threading.Thread | None = None

        # Camera preview overlay (child of central widget, positioned in resizeEvent)
        self._cam_preview = _CameraPreview(self.centralWidget())

        # Clipboard panel (child of central widget, bottom-center)
        self._clipboard_panel = ClipboardPanel(self.centralWidget())
        self._clipboard_panel.action_requested.connect(self._on_clipboard_action)
        QApplication.clipboard().dataChanged.connect(self._on_clipboard_changed)

        self._overlay: SetupOverlay | None = None
        self._ready = self._check_config()
        if not self._ready:
            self._show_setup()

        sc_mute = QShortcut(QKeySequence("F4"), self)
        sc_mute.activated.connect(self._toggle_mute)
        sc_full = QShortcut(QKeySequence("F11"), self)
        sc_full.activated.connect(self._toggle_fullscreen)
        sc_intr = QShortcut(QKeySequence("Escape"), self)
        sc_intr.activated.connect(self._do_interrupt)

    def _show_camera_frame(self, img_bytes: bytes):
        """Slot — display camera preview overlay (main thread)."""
        self._cam_preview.show_frame(img_bytes)
        cw = self.centralWidget()
        pw = _CameraPreview._W
        ph = self._cam_preview.height()
        self._cam_preview.setGeometry(
            cw.width() - _RIGHT_W - pw - 12,
            cw.height() - ph - 28,
            pw, ph,
        )

    # --- Live camera stream in HUD area ------------------------------------
    def _on_cam_stream(self, start: bool) -> None:
        if start:
            self._hud_cam_stack.setCurrentIndex(1)
        else:
            self._hud_cam_stack.setCurrentIndex(0)
            self._cam_live_lbl.clear()

    def _on_cam_frame(self, data: bytes) -> None:
        px = QPixmap()
        px.loadFromData(data)
        if not px.isNull():
            w, h = self._cam_live_lbl.width(), self._cam_live_lbl.height()
            if w > 1 and h > 1:
                self._cam_live_lbl.setPixmap(
                    px.scaled(w, h,
                              Qt.AspectRatioMode.KeepAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
                )

    def start_camera_stream(self) -> None:
        if self._cam_thread and self._cam_thread.is_alive():
            return
        self._cam_stop.clear()
        self._cam_stream_sig.emit(True)
        self._cam_thread = threading.Thread(
            target=self._cam_loop, daemon=True, name="cam-stream"
        )
        self._cam_thread.start()

    def _cam_loop(self) -> None:
        try:
            import cv2
            # Reuse camera index detected by screen_processor (cached in api_keys.json)
            cam_idx = 0
            try:
                import json as _j
                cfg = _j.loads((CONFIG_DIR / "api_keys.json").read_text())
                cam_idx = int(cfg.get("camera_index", 0))
            except Exception:
                pass
            try:
                backend = cv2.CAP_DSHOW if _OS == "Windows" else cv2.CAP_ANY
            except AttributeError:
                backend = 0
            cap = cv2.VideoCapture(cam_idx, backend)
            if not cap.isOpened():
                cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                return
            # Reduz a resolução capturada no perfil Lite; a janela já redimensiona a imagem.
            try:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, _CAMERA_MAX_WIDTH)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(_CAMERA_MAX_WIDTH * 0.75))
            except Exception:
                pass
            # warm-up frames
            for _ in range(3):
                cap.read()
            face_enabled = os.environ.get("MARK_FACE_RECOGNITION", "1") != "0"
            frame_no = 0
            last_face_at = 0.0
            last_matches = []
            while not self._cam_stop.wait(max(0.08, float(getattr(self, "_runtime_camera_interval_s", _CAMERA_INTERVAL_S)))) and cap.isOpened():
                ret, frame = cap.read()
                if ret and frame is not None:
                    frame_no += 1
                    now = time.monotonic()
                    # Reconhecimento é bem mais lento que o preview no modo Lite.
                    if face_enabled and now - last_face_at >= max(0.33, float(getattr(self, "_runtime_camera_face_interval_s", _CAMERA_FACE_INTERVAL_S))):
                        last_face_at = now
                        try:
                            # Re-read the small local registry periodically so a person
                            # enrolled while the stream is open is recognized immediately.
                            recognize_frame, list_people = _face_registry_functions()
                            face_enabled = bool(list_people().get("count"))
                            last_matches = recognize_frame(frame) if face_enabled else []
                        except Exception as face_error:
                            print(f"[Face] Recognition paused: {face_error}")
                            last_matches = []
                            face_enabled = False
                    if last_matches:
                        for match in last_matches:
                            x, y, w, h = match["box"]
                            label = f'{match["name"]} {match["confidence"]:.0%}'
                            color = (60, 220, 120) if match["name"] != "desconhecido" else (80, 150, 220)
                            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                            cv2.putText(frame, label, (x, max(20, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2, cv2.LINE_AA)
                    _, buf = cv2.imencode(
                        ".jpg", frame,
                        [cv2.IMWRITE_JPEG_QUALITY, 55 if _LITE_MODE else 65],
                    )
                    self._cam_frame_sig.emit(buf.tobytes())

            cap.release()
        except Exception as e:
            print(f"[Camera] Stream error: {e}")
        finally:
            self._cam_stream_sig.emit(False)

    def stop_camera_stream(self) -> None:
        self._cam_stop.set()

    # ------------------------------------------------------------------
    # Icon generation — arc-reactor style, rendered with Pillow
    # ------------------------------------------------------------------
    @staticmethod
    def _build_jarvis_icon(out_path: Path) -> bool:
        """
        Render a Rafael assistant icon at 4× resolution and downsample
        for crisp results at all sizes. Saves a multi-res .ico to out_path.
        Returns True on success.
        """
        try:
            import math
            import PIL.Image
            import PIL.ImageDraw
            import PIL.ImageFilter
        except ImportError:
            return False

        CYAN   = (0, 212, 255)
        DIM    = (0, 100, 140)
        DARK   = (0, 6, 10)
        GLOW   = (0, 160, 200)
        WHITE  = (220, 240, 255)

        def _render(sz: int) -> PIL.Image.Image:
            S  = sz * 4                     # draw at 4× then downscale
            img = PIL.Image.new("RGBA", (S, S), (0, 0, 0, 0))
            d   = PIL.ImageDraw.Draw(img)
            cx = cy = S // 2

            # ── filled background circle ──────────────────────────────────
            R = S // 2 - 2
            d.ellipse([cx-R, cy-R, cx+R, cy+R], fill=(*DARK, 255))

            # ── outer border ring ─────────────────────────────────────────
            lw = max(2, S // 40)
            d.ellipse([cx-R, cy-R, cx+R, cy+R],
                      outline=(*CYAN, 220), width=lw)

            # ── mid decorative ring ───────────────────────────────────────
            R2 = int(R * 0.72)
            d.ellipse([cx-R2, cy-R2, cx+R2, cy+R2],
                      outline=(*DIM, 180), width=max(1, lw // 2))

            # ── 6 radial spokes (hex bolt) ────────────────────────────────
            R_inner = int(R * 0.30)
            R_outer = int(R * 0.62)
            spoke_w = max(1, S // 80)
            for i in range(6):
                angle = math.radians(i * 60 - 30)
                x1 = cx + int(R_inner * math.cos(angle))
                y1 = cy + int(R_inner * math.sin(angle))
                x2 = cx + int(R_outer * math.cos(angle))
                y2 = cy + int(R_outer * math.sin(angle))
                d.line([x1, y1, x2, y2], fill=(*GLOW, 200), width=spoke_w)

            # ── 6 tick marks on outer ring ────────────────────────────────
            for i in range(6):
                angle = math.radians(i * 60)
                for dr in range(lw * 2):
                    rx = (R - lw - dr)
                    d.point(
                        [cx + int(rx * math.cos(angle)),
                         cy + int(rx * math.sin(angle))],
                        fill=(*WHITE, 220),
                    )

            # ── inner glowing ring ────────────────────────────────────────
            Ri = int(R * 0.26)
            d.ellipse([cx-Ri, cy-Ri, cx+Ri, cy+Ri],
                      outline=(*CYAN, 255), width=max(2, lw))

            # ── bright glow soft blur applied before core ─────────────────
            # (draw a slightly larger cyan circle on a separate layer)
            glow_layer = PIL.Image.new("RGBA", (S, S), (0, 0, 0, 0))
            gd = PIL.ImageDraw.Draw(glow_layer)
            Rc = int(R * 0.13)
            gd.ellipse([cx-Rc*2, cy-Rc*2, cx+Rc*2, cy+Rc*2],
                       fill=(*CYAN, 110))
            glow_layer = glow_layer.filter(PIL.ImageFilter.GaussianBlur(S // 14))
            img = PIL.Image.alpha_composite(img, glow_layer)
            d   = PIL.ImageDraw.Draw(img)

            # ── core dot ──────────────────────────────────────────────────
            d.ellipse([cx-Rc, cy-Rc, cx+Rc, cy+Rc], fill=(*WHITE, 255))

            # ── downscale to target size ──────────────────────────────────
            return img.resize((sz, sz), PIL.Image.LANCZOS)

        try:
            sizes  = [256, 128, 64, 48, 32, 16]
            frames = [_render(s) for s in sizes]
            frames[0].save(
                out_path,
                format="ICO",
                append_images=frames[1:],
                sizes=[(s, s) for s in sizes],
            )
            return True
        except Exception as e:
            print(f"[Shortcut] ⚠️  Icon generation failed: {e}")
            return False

    @staticmethod
    def _create_lnk_windows(lnk: str, target: str, args: str,
                             work_dir: str, icon_loc: str) -> None:
        """
        Create a Windows .lnk shortcut WITHOUT launching PowerShell or cmd.
        Tries win32com (pywin32) first; falls back to wscript.exe + VBScript.
        wscript.exe is a GUI-mode host — it never opens a console window.
        """
        # ── Option 1: pywin32 (pure Python COM, zero subprocess) ──────────
        try:
            from win32com.client import Dispatch   # type: ignore
            sh = Dispatch("WScript.Shell")
            sc = sh.CreateShortCut(lnk)
            sc.TargetPath       = target
            sc.Arguments        = f'"{args}"'
            sc.WorkingDirectory = work_dir
            sc.Description      = "Rafael AI Assistant"
            sc.IconLocation     = icon_loc
            sc.save()
            return
        except ImportError:
            pass

        # ── Option 2: wscript.exe + VBScript (always available on Windows,
        #    GUI-mode executable — never opens a console window) ────────────
        vbs = "\n".join([
            'Set ws = CreateObject("WScript.Shell")',
            f'Set sc = ws.CreateShortcut("{lnk}")',
            f'sc.TargetPath = "{target}"',
            f'sc.Arguments = Chr(34) & "{args}" & Chr(34)',
            f'sc.WorkingDirectory = "{work_dir}"',
            'sc.Description = "Rafael AI Assistant"',
            f'sc.IconLocation = "{icon_loc}"',
            'sc.Save',
        ])
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".vbs")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(vbs)
            proc = subprocess.Popen(
                ["wscript.exe", "/nologo", tmp],
                creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW,
            )
            proc.wait(timeout=10)
        finally:
            try:
                os.unlink(tmp)
            except Exception:
                pass

    @staticmethod
    def _get_desktop_dir() -> Path:
        """
        Resolve the user's REAL desktop directory instead of assuming
        ~/Desktop, which breaks when:
          • OneDrive "Known Folder Move" relocates the desktop
            (C:/Users/x/OneDrive/Desktop) — very common on Win 10/11;
          • the XDG desktop is localized on Linux (~/Masaüstü,
            ~/Schreibtisch, ~/Bureau, …).
        Falls back to ~/Desktop only as a last resort.
        """
        home = Path.home()
        _os = platform.system()

        if _os == "Windows":
            # ── 1) SHGetKnownFolderPath(FOLDERID_Desktop) — the canonical
            #       answer; follows OneDrive redirection. No dependencies. ──
            try:
                import ctypes
                from ctypes import wintypes

                class _GUID(ctypes.Structure):
                    _fields_ = [("Data1", wintypes.DWORD),
                                ("Data2", wintypes.WORD),
                                ("Data3", wintypes.WORD),
                                ("Data4", ctypes.c_ubyte * 8)]

                # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
                fid = _GUID(0xB4BFCC3A, 0xDB2C, 0x424C,
                            (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9,
                                                 0x9A, 0x87, 0xC6, 0x41))
                buf = ctypes.c_wchar_p()
                if ctypes.windll.shell32.SHGetKnownFolderPath(
                        ctypes.byref(fid), 0, None, ctypes.byref(buf)) == 0:
                    p = Path(buf.value)
                    ctypes.windll.ole32.CoTaskMemFree(buf)
                    if p.is_dir():
                        return p
            except Exception:
                pass

            # ── 2) Registry: User Shell Folders (may contain %VARS%) ──────
            try:
                import winreg
                with winreg.OpenKey(
                        winreg.HKEY_CURRENT_USER,
                        r"Software\Microsoft\Windows\CurrentVersion"
                        r"\Explorer\User Shell Folders") as key:
                    val, _t = winreg.QueryValueEx(key, "Desktop")
                p = Path(os.path.expandvars(val))
                if p.is_dir():
                    return p
            except Exception:
                pass

        elif _os == "Linux":
            # ── xdg-user-dir honours localized names (~/Masaüstü, …) ──────
            try:
                out = subprocess.run(["xdg-user-dir", "DESKTOP"],
                                     capture_output=True, text=True, timeout=5)
                p = Path(out.stdout.strip())
                if out.stdout.strip() and p != home and p.is_dir():
                    return p
            except Exception:
                pass
            try:
                cfg = home / ".config" / "user-dirs.dirs"
                for line in cfg.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line.startswith("XDG_DESKTOP_DIR"):
                        val = line.split("=", 1)[1].strip().strip('"')
                        p = Path(val.replace("$HOME", str(home)))
                        if p != home and p.is_dir():
                            return p
            except Exception:
                pass

        # macOS: ~/Desktop is always the real path (localization is
        # display-only). Everything else lands here as a last resort.
        return home / "Desktop"

    def _create_desktop_shortcut(self):
        """
        Create a desktop shortcut on Windows / macOS / Linux.
        Never opens a terminal, console, or PowerShell window on any platform.
        """
        import stat as _stat
        script  = Path(__file__).resolve().parent / "main.py"
        python  = Path(sys.executable)
        desktop = self._get_desktop_dir()

        # Arc-reactor icon (.ico — also exported as .png for Linux/macOS)
        ico_path = Path(__file__).resolve().parent / "config" / "jarvis.ico"
        if not ico_path.exists():
            self._build_jarvis_icon(ico_path)

        try:
            _os = platform.system()

            # ── Windows ───────────────────────────────────────────────────────
            if _os == "Windows":
                pythonw  = python.parent / "pythonw.exe"
                target   = str(pythonw if pythonw.exists() else python)
                lnk      = str(desktop / "J.A.R.V.I.S.lnk")
                icon_loc = str(ico_path) if ico_path.exists() else f"{target},0"
                self._create_lnk_windows(lnk, target, str(script),
                                         str(script.parent), icon_loc)

            # ── macOS — proper .app bundle (no Terminal window) ───────────────
            elif _os == "Darwin":
                app     = desktop / "J.A.R.V.I.S.app"
                mac_dir = app / "Contents" / "MacOS"
                res_dir = app / "Contents" / "Resources"
                mac_dir.mkdir(parents=True, exist_ok=True)
                res_dir.mkdir(exist_ok=True)

                # Launcher executable (bash — runs as background process,
                # macOS does NOT open Terminal for executables inside .app bundles)
                launcher = mac_dir / "JARVIS"
                launcher.write_text(
                    "#!/usr/bin/env bash\n"
                    f'cd "{script.parent}"\n'
                    f'exec "{python}" "{script}"\n'
                )
                launcher.chmod(launcher.stat().st_mode
                               | _stat.S_IEXEC | _stat.S_IXGRP | _stat.S_IXOTH)

                # Minimal Info.plist (required for .app recognition)
                (app / "Contents" / "Info.plist").write_text(
                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                    '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                    '<plist version="1.0"><dict>\n'
                    '  <key>CFBundleExecutable</key><string>JARVIS</string>\n'
                    '  <key>CFBundleIdentifier</key>'
                    '<string>com.jarvis.assistant</string>\n'
                    '  <key>CFBundleName</key><string>J.A.R.V.I.S</string>\n'
                    '  <key>CFBundlePackageType</key><string>APPL</string>\n'
                    '  <key>CFBundleVersion</key><string>1.0</string>\n'
                    '</dict></plist>\n'
                )

                # Optional: copy icon as .icns (skip silently if Pillow is missing)
                try:
                    import PIL.Image
                    icns = res_dir / "AppIcon.icns"
                    PIL.Image.open(ico_path).save(icns, format="ICNS")
                    # Inject icon reference into plist
                    plist = app / "Contents" / "Info.plist"
                    txt = plist.read_text()
                    plist.write_text(
                        txt.replace(
                            '</dict></plist>',
                            '  <key>CFBundleIconFile</key>'
                            '<string>AppIcon</string>\n</dict></plist>\n',
                        )
                    )
                except Exception:
                    pass  # icon is optional

            # ── Linux — .desktop file (Terminal=false, no console) ────────────
            else:
                # Export .ico → .png for better desktop integration
                png_path = ico_path.with_suffix(".png")
                if not png_path.exists() and ico_path.exists():
                    try:
                        import PIL.Image
                        PIL.Image.open(ico_path).resize(
                            (256, 256), PIL.Image.LANCZOS
                        ).save(png_path, format="PNG")
                    except Exception:
                        png_path = ico_path  # fallback to .ico

                icon_line = f"Icon={png_path}\n" if png_path.exists() else ""
                desk = desktop / "J.A.R.V.I.S.desktop"
                desk.write_text(
                    "[Desktop Entry]\n"
                    "Name=J.A.R.V.I.S\n"
                    f"Exec={python} {script}\n"
                    f"Path={script.parent}\n"
                    "Type=Application\n"
                    "Terminal=false\n"
                    "Categories=Utility;\n"
                    + icon_line
                )
                desk.chmod(desk.stat().st_mode | 0o755)

            self._log.append_log("SYS: Desktop shortcut created.")
        except Exception as e:
            self._log.append_log(f"ERR: Shortcut failed — {e}")

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def changeEvent(self, event):
        """Suspend only visual polling while the window is minimized."""
        super().changeEvent(event)
        if event.type() != QEvent.Type.WindowStateChange:
            return
        minimized = self.isMinimized()
        timers = (
            getattr(self, "_clock_tmr", None),
            getattr(self, "_metric_tmr", None),
            getattr(getattr(self, "hud", None), "_tmr", None),
            getattr(getattr(self, "_log", None), "_tmr", None),
        )
        for timer in timers:
            if timer is None:
                continue
            if minimized:
                timer.stop()
            elif not timer.isActive():
                if timer is self._clock_tmr:
                    timer.start(1000)
                elif timer is self._metric_tmr:
                    timer.start(_METRIC_INTERVAL_MS)
                else:
                    timer.start(_ANIMATION_INTERVAL_MS)
        if not minimized:
            self._update_metrics()

    def resizeEvent(self, event):

        super().resizeEvent(event)
        cw = self.centralWidget()
        if self._overlay and self._overlay.isVisible():
            ow, oh = 460, 390
            self._overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        if self._remote_overlay and self._remote_overlay.isVisible():
            ow, oh = RemoteKeyOverlay._OW, RemoteKeyOverlay._OH
            self._remote_overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        if self._customize_overlay and self._customize_overlay.isVisible():
            ow, oh = CustomizeOverlay._OW, CustomizeOverlay._OH
            self._customize_overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        # Camera preview — bottom-right corner of the center/HUD area
        pw = _CameraPreview._W
        ph = self._cam_preview.height() or _CameraPreview._H
        self._cam_preview.setGeometry(
            cw.width() - _RIGHT_W - pw - 12,
            cw.height() - ph - 28,
            pw, ph,
        )
        # Clipboard panel — bottom-center
        if hasattr(self, '_clipboard_panel') and self._clipboard_panel.isVisible():
            self._position_clipboard_panel()
        # Quick drawer — reposition if open
        if hasattr(self, '_quick_drawer') and self._quick_drawer.isVisible():
            self._position_quick_drawer()

    def _apply_runtime_policy(self, policy: dict) -> None:
        """Apply visual throttling only after speech has finished."""
        if self.hud.speaking:
            self._runtime_policy_pending = dict(policy)
            return
        scaled = policy_intervals(
            policy,
            animation_ms=_ANIMATION_INTERVAL_MS,
            metric_ms=_METRIC_INTERVAL_MS,
            camera_s=_CAMERA_INTERVAL_S,
            face_s=_CAMERA_FACE_INTERVAL_S,
        )
        previous = self._runtime_policy_level
        previous_paused = self._runtime_visual_paused
        animation_changed = self._runtime_animation_ms != scaled["animation_ms"]
        metric_changed = self._runtime_metric_ms != scaled["metric_ms"]
        self._runtime_policy = dict(policy)
        self._runtime_policy_level = str(scaled["level"])
        self._runtime_visual_paused = bool(policy.get("pause_hud", False))
        self._runtime_camera_interval_s = scaled["camera_s"]
        self._runtime_camera_face_interval_s = scaled["face_s"]
        self._runtime_animation_ms = scaled["animation_ms"]
        self._runtime_metric_ms = scaled["metric_ms"]

        metric_timer = getattr(self, "_metric_tmr", None)
        hud_timer = getattr(getattr(self, "hud", None), "_tmr", None)
        if not self.isMinimized() and not self.hud.speaking:
            if metric_timer is not None and metric_timer.isActive() and metric_changed:
                metric_timer.start(scaled["metric_ms"])
            if hud_timer is not None:
                if self._runtime_visual_paused:
                    if hud_timer.isActive():
                        hud_timer.stop()
                elif not hud_timer.isActive() or animation_changed or previous_paused:
                    # Critical visual pause is reversible; resume with the
                    # current interval once resources return to normal.
                    hud_timer.start(scaled["animation_ms"])
        if previous != self._runtime_policy_level:
            if self._runtime_policy_level == "normal":
                self._log.append_log("SYS: recursos normalizados; efeitos visuais restaurados.")
            else:
                self._log.append_log(
                    f"SYS: modo visual reduzido ({self._runtime_policy_level}); áudio preservado."
                )

    def _ensure_background_tray(self) -> None:
        if self._tray is not None:
            return
        try:
            from PyQt6.QtGui import QIcon, QAction
            from PyQt6.QtWidgets import QMenu, QSystemTrayIcon
            tray = QSystemTrayIcon(self)
            icon = QIcon(self._face_path) if self._face_path and Path(self._face_path).exists() else self.windowIcon()
            if not icon.isNull():
                tray.setIcon(icon)
            tray.setToolTip("Rafael — modo segundo plano")
            menu = QMenu()
            restore = QAction("Abrir Rafael", menu)
            restore.triggered.connect(lambda: self._apply_background_mode(False))
            menu.addAction(restore)
            tray.setContextMenu(menu)
            tray.activated.connect(lambda reason: self._apply_background_mode(False) if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
            tray.show()
            self._tray = tray
        except Exception as exc:
            self._log.append_log(f"SYS: bandeja do modo segundo plano indisponível — {type(exc).__name__}: {exc}")

    def _apply_background_mode(self, enabled: bool) -> dict:
        self._background_mode = bool(enabled)
        timers = (
            getattr(self, "_clock_tmr", None),
            getattr(self, "_metric_tmr", None),
            getattr(getattr(self, "hud", None), "_tmr", None),
            getattr(getattr(self, "_log", None), "_tmr", None),
        )
        try:
            from PyQt6.QtWidgets import QSystemTrayIcon
            if enabled:
                for timer in timers:
                    if timer is not None:
                        timer.stop()
                try:
                    self.stop_camera_stream()
                except Exception:
                    pass
                self.hide()
                mascot = getattr(self, "_mascot_ref", None)
                if mascot is not None:
                    mascot.hide()
                self._ensure_background_tray()
                if self._tray is not None:
                    self._tray.showMessage(
                        "Rafael",
                        "Modo segundo plano ativado. Áudio e microfone continuam disponíveis.",
                        QSystemTrayIcon.MessageIcon.Information,
                        2500,
                    )
            else:
                mascot = getattr(self, "_mascot_ref", None)
                if mascot is not None:
                    mascot.show()
                else:
                    self.showNormal()
                    self.raise_()
                    self.activateWindow()
                if self._clock_tmr is not None:
                    self._clock_tmr.start(1000)
                if self._metric_tmr is not None:
                    self._metric_tmr.start(_METRIC_INTERVAL_MS)
                hud_timer = getattr(getattr(self, "hud", None), "_tmr", None)
                if hud_timer is not None and not self._runtime_visual_paused:
                    hud_timer.start(_ANIMATION_INTERVAL_MS)
                log_timer = getattr(getattr(self, "_log", None), "_tmr", None)
                if log_timer is not None:
                    log_timer.start(_ANIMATION_INTERVAL_MS)
                self._update_metrics()
                if self._tray is not None:
                    self._tray.hide()
        except Exception as exc:
            self._log.append_log(f"ERR: modo segundo plano — {type(exc).__name__}: {exc}")
        return {"ok": True, "enabled": self._background_mode}

    def _show_toast(self, title: str, text: str) -> None:
        """Aviso proativo: balão do tray em segundo plano; senão a fala aparece no mascote/log."""
        tray = self._tray
        if self._background_mode and tray is not None:
            from PyQt6.QtWidgets import QSystemTrayIcon
            tray.showMessage(title, text, QSystemTrayIcon.MessageIcon.Information, 8000)
        else:
            self._log_sig.emit(f"{title}: {text}")

    def set_background_mode(self, enabled: bool) -> dict:
        """Thread-safe public API for the runtime/action layer."""
        self._background_sig.emit(bool(enabled))
        return {"ok": True, "enabled": bool(enabled)}

    def _update_metrics(self):
        snap = _metrics.snapshot()
        policy = assess_resources(
            snap.get("cpu", 0),
            snap.get("mem", 0),
            speaking=bool(getattr(self.hud, "speaking", False)),
        )
        self._apply_runtime_policy(policy)

        # CPU
        cpu = snap["cpu"]
        process_cpu = snap.get("process_cpu", 0.0)
        self._bar_cpu.set_value(cpu, f"{cpu:.0f}% R:{process_cpu:.0f}%")

        # MEM
        mem = snap["mem"]
        self._bar_mem.set_value(mem, f"{mem:.0f}%")

        # NET
        net = snap["net"]
        if net < 1.0:
            net_str = f"{net*1024:.0f}KB/s"
        else:
            net_str = f"{net:.1f}MB/s"
        net_pct = min(100, net * 10)  # 10 MB/s = %100
        self._bar_net.set_value(net_pct, net_str)

        # GPU
        gpu = snap["gpu"]
        if gpu >= 0:
            self._bar_gpu.set_value(gpu, f"{gpu:.0f}%")
        else:
            self._bar_gpu.set_value(0, "N/A")

        # TMP
        tmp = snap["tmp"]
        if tmp >= 0:
            tmp_pct = min(100, (tmp / 100) * 100)
            self._bar_tmp.set_value(tmp_pct, f"{tmp:.0f}°C")
        else:
            self._bar_tmp.set_value(0, "N/A")

        try:
            if self._boot_time_cache is None:
                self._boot_time_cache = psutil.boot_time()
            elapsed = time.time() - self._boot_time_cache
            h = int(elapsed // 3600)
            m = int((elapsed % 3600) // 60)
            self._uptime_lbl.setText(f"UP  {h:02d}:{m:02d}")
        except Exception:
            self._uptime_lbl.setText("UP  --:--")

        # A contagem de processos é informativa e não precisa ser recalculada
        # a cada atualização de métricas; psutil.pids() pode ser cara em Windows.
        now = time.monotonic()
        if self._proc_count_cache is None or now - self._proc_sample_at >= 15.0:
            try:
                self._proc_count_cache = len(psutil.pids())
                self._proc_sample_at = now
            except Exception:
                self._proc_count_cache = None
        if self._proc_count_cache is None:
            self._proc_lbl.setText("PROC  --")
        else:
            self._proc_lbl.setText(f"PROC  {self._proc_count_cache}")


    def _apply_prefs(self) -> None:
        """Mudou tema ou ajuste em Ajustes (ou por frase): a HUD acompanha a cor e os ouvintes (ilha) se refazem."""
        from core import theme as _theme

        look = _theme.load()
        if look["preset"] != "lima" or look["accent"]:
            apply_ui_accent(_theme.palette(look)["accent"])
        for listener in list(self._prefs_listeners):
            try:
                listener()
            except RuntimeError:  # janela já destruída
                pass

    def _build_header(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(54)
        w.setStyleSheet(f"background: {C.DARK}; border-bottom: 1px solid {C.BORDER_B};")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(16, 0, 16, 0)

        def _badge(txt, color=C.TEXT_MED):
            l = QLabel(txt)
            l.setFont(QFont("Courier New", 8))
            l.setStyleSheet(f"color: {color}; background: transparent;")
            return l

        lay.addWidget(_badge("MARK XLIX", C.PRI_DIM))
        lay.addSpacing(8)
        self._drawer_btn = QPushButton("⚙")
        self._drawer_btn.setFixedSize(26, 26)
        self._drawer_btn.setFont(QFont("Courier New", 11))
        self._drawer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._drawer_btn.setToolTip("Settings & Controls")
        self._drawer_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_DIM};
                border: 1px solid {C.BORDER}; border-radius: 4px;
            }}
            QPushButton:hover {{ color: {C.PRI}; border-color: {C.PRI_DIM}; }}
            QPushButton:checked {{ color: {C.PRI}; border-color: {C.PRI}; background: {C.PRI_GHO}; }}
        """)
        self._drawer_btn.setCheckable(True)
        self._drawer_btn.clicked.connect(self._toggle_drawer)
        lay.addWidget(self._drawer_btn)
        lay.addStretch()

        mid = QVBoxLayout(); mid.setSpacing(1)
        _disp = self._assistant_name.upper()
        self._title_lbl = QLabel(_disp)
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_lbl.setFont(QFont("Courier New", 17, QFont.Weight.Bold))
        self._title_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        mid.addWidget(self._title_lbl)
        _sub_text = ("Just A Rather Very Intelligent System"
                     if _disp in ("JARVIS", "J.A.R.V.I.S")
                     else "Personal AI Assistant")
        self._sub_lbl = QLabel(_sub_text)
        self._sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._sub_lbl.setFont(QFont("Courier New", 7))
        self._sub_lbl.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent;")
        mid.addWidget(self._sub_lbl)
        lay.addLayout(mid)
        lay.addStretch()

        right_col = QVBoxLayout(); right_col.setSpacing(2)
        self._clock_lbl = QLabel("00:00:00")
        self._clock_lbl.setFont(QFont("Courier New", 14, QFont.Weight.Bold))
        self._clock_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._clock_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._clock_lbl)
        self._date_lbl = QLabel("")
        self._date_lbl.setFont(QFont("Courier New", 7))
        self._date_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._date_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._date_lbl)
        lay.addLayout(right_col)
        return w

    def _tick_clock(self):
        self._clock_lbl.setText(time.strftime("%H:%M:%S"))
        self._date_lbl.setText(time.strftime("%a %d %b %Y"))

    def _build_left_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_LEFT_W)
        w.setStyleSheet(f"background: {C.DARK}; border-right: 1px solid {C.BORDER};")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(6)

        hdr = QLabel("◈ SYS MONITOR")
        hdr.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color: {C.PRI}; background: transparent; "
                          f"border-bottom: 1px solid {C.BORDER}; padding-bottom: 4px;")
        lay.addWidget(hdr)
        lay.addSpacing(2)

        self._bar_cpu = MetricBar("CPU", C.PRI)
        self._bar_mem = MetricBar("MEM", C.ACC2)
        self._bar_net = MetricBar("NET", C.GREEN)
        self._bar_gpu = MetricBar("GPU", C.ACC)
        self._bar_tmp = MetricBar("TMP", "#ff6688")

        for bar in [self._bar_cpu, self._bar_mem, self._bar_net,
                    self._bar_gpu, self._bar_tmp]:
            lay.addWidget(bar)

        lay.addSpacing(4)

        info_panel = QWidget()
        info_panel.setStyleSheet(
            f"background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 4px;"
        )
        ip_lay = QVBoxLayout(info_panel)
        ip_lay.setContentsMargins(6, 5, 6, 5)
        ip_lay.setSpacing(3)

        self._uptime_lbl = QLabel("UP  --:--")
        self._uptime_lbl.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._uptime_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; border: none;")
        ip_lay.addWidget(self._uptime_lbl)

        self._proc_lbl = QLabel("PROC  --")
        self._proc_lbl.setFont(QFont("Courier New", 8))
        self._proc_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        ip_lay.addWidget(self._proc_lbl)

        os_name = {"Windows": "WIN", "Darwin": "macOS", "Linux": "LINUX"}.get(_OS, _OS.upper())
        os_lbl = QLabel(f"OS  {os_name}")
        os_lbl.setFont(QFont("Courier New", 8))
        os_lbl.setStyleSheet(f"color: {C.ACC2}; background: transparent; border: none;")
        ip_lay.addWidget(os_lbl)

        lay.addWidget(info_panel)
        lay.addSpacing(4)

        lay.addStretch()

        for txt, col in [
            ("AI CORE\nACTIVE",  C.GREEN),
            ("SEC\nCLEARED",     C.PRI),
            ("PROTOCOL\nXLIX",   C.TEXT_DIM),
        ]:
            lbl = QLabel(txt)
            lbl.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(
                f"color: {col}; background: {C.PANEL2};"
                f"border: 1px solid {C.BORDER_A}; border-radius: 3px; padding: 4px;"
            )
            lay.addWidget(lbl)

        return w
    def _build_right_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_RIGHT_W)
        w.setStyleSheet(f"background: {C.DARK}; border-left: 1px solid {C.BORDER};")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        def _sec(txt):
            l = QLabel(f"▸ {txt}")
            l.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
            l.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
            return l

        lay.addWidget(_sec("CHAT / ACTIVITY"))
        self._log = LogWidget()
        lay.addWidget(self._log, stretch=1)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        lay.addWidget(_sec("FILES / ATTACHMENTS"))
        self._drop_zone = FileDropZone()
        self._drop_zone.files_selected.connect(self._on_files_selected)
        lay.addWidget(self._drop_zone)

        self._file_hint = QLabel("No file loaded — drop or click above to upload")
        self._file_hint.setFont(QFont("Courier New", 7))
        self._file_hint.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._file_hint.setWordWrap(True)
        lay.addWidget(self._file_hint)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep2)

        lay.addWidget(_sec("CHAT / COMMAND"))
        lay.addLayout(self._build_input_row())

        self._interrupt_btn = QPushButton("✋  INTERRUPT  [ESC]")
        self._interrupt_btn.setFixedHeight(34)
        self._interrupt_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._interrupt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._interrupt_btn.setStyleSheet(f"""
            QPushButton {{
                background: #140008; color: {C.MUTED_C};
                border: 1px solid {C.MUTED_C}; border-radius: 3px;
            }}
            QPushButton:hover {{
                background: #200010; border: 1px solid #ff6688;
            }}
            QPushButton:pressed {{
                background: #300018;
            }}
        """)
        self._interrupt_btn.clicked.connect(self._do_interrupt)
        lay.addWidget(self._interrupt_btn)

        self._mute_btn = QPushButton("🎙  MICROPHONE ACTIVE")
        self._mute_btn.setFixedHeight(30)
        self._mute_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._style_mute_btn()
        lay.addWidget(self._mute_btn)

        return w

    def _build_quick_drawer(self) -> QWidget:
        """Floating overlay panel shown when the ⚙ header button is toggled."""

        w = QWidget(self.centralWidget())
        w.setObjectName("QuickDrawer")
        w.setStyleSheet(f"""
            QWidget#QuickDrawer {{
                background: {C.DARK};
                border: 1px solid {C.BORDER_B};
                border-top: none;
                border-radius: 0 0 6px 6px;
            }}
        """)
        w.hide()

        lay = QVBoxLayout(w)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(5)

        hdr = QLabel("◈ CONTROLS")
        hdr.setFont(QFont("Courier New", 7, QFont.Weight.Bold))
        hdr.setStyleSheet(f"color: {C.PRI_DIM}; background: transparent; "
                          f"border-bottom: 1px solid {C.BORDER}; padding-bottom: 4px;")
        lay.addWidget(hdr)

        remote_btn = QPushButton("◉  REMOTE CONTROL")
        remote_btn.setFixedHeight(30)
        remote_btn.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        remote_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remote_btn.setStyleSheet(_btn_style_pri())
        remote_btn.clicked.connect(self._open_remote)
        lay.addWidget(remote_btn)

        mobile_btn = QPushButton("▣  ANDROID PAIRING QR")
        mobile_btn.setFixedHeight(26)
        mobile_btn.setFont(QFont("Courier New", 7))
        mobile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        mobile_btn.setStyleSheet(_btn_style_dim())
        mobile_btn.clicked.connect(self._open_mobile_pairing)
        lay.addWidget(mobile_btn)

        evolution_btn = QPushButton("✦  EVOLUTION LAB")
        evolution_btn.setFixedHeight(26)
        evolution_btn.setFont(QFont("Courier New", 7))
        evolution_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        evolution_btn.setStyleSheet(_btn_style_dim())
        evolution_btn.clicked.connect(self._open_evolution_lab)
        lay.addWidget(evolution_btn)

        plugin_btn = QPushButton("◈  PLUGIN MANAGER")
        plugin_btn.setFixedHeight(26)
        plugin_btn.setFont(QFont("Courier New", 7))
        plugin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        plugin_btn.setStyleSheet(_btn_style_dim())
        plugin_btn.clicked.connect(self._open_plugin_manager)
        lay.addWidget(plugin_btn)

        sentinel_btn = QPushButton("◉  LOCAL SENTINEL")
        sentinel_btn.setFixedHeight(26)
        sentinel_btn.setFont(QFont("Courier New", 7))
        sentinel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sentinel_btn.setStyleSheet(_btn_style_dim())
        sentinel_btn.clicked.connect(self._open_local_sentinel)
        lay.addWidget(sentinel_btn)

        fs_btn = QPushButton("⛶  FULLSCREEN  [F11]")
        fs_btn.setFixedHeight(26)
        fs_btn.setFont(QFont("Courier New", 7))
        fs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fs_btn.setStyleSheet(_btn_style_dim())
        fs_btn.clicked.connect(self._toggle_fullscreen)
        lay.addWidget(fs_btn)

        sc_btn = QPushButton("⊞  CREATE DESKTOP SHORTCUT")
        sc_btn.setFixedHeight(26)
        sc_btn.setFont(QFont("Courier New", 7))
        sc_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sc_btn.setStyleSheet(_btn_style_dim())
        sc_btn.clicked.connect(self._create_desktop_shortcut)
        lay.addWidget(sc_btn)

        self._autostart_btn = QPushButton("◉  AUTO-START: OFF")
        self._autostart_btn.setFixedHeight(26)
        self._autostart_btn.setFont(QFont("Courier New", 7))
        self._autostart_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._autostart_btn.clicked.connect(self._toggle_autostart)
        lay.addWidget(self._autostart_btn)

        cust_btn = QPushButton("⚙  CUSTOMISE ASSISTANT")
        cust_btn.setFixedHeight(26)
        cust_btn.setFont(QFont("Courier New", 7))
        cust_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cust_btn.setStyleSheet(_btn_style_dim())
        cust_btn.clicked.connect(self._open_customize)
        lay.addWidget(cust_btn)

        self._brief_btn = QPushButton()
        self._brief_btn.setFixedHeight(26)
        self._brief_btn.setFont(QFont("Courier New", 7))
        self._brief_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._brief_btn.clicked.connect(self._toggle_brief)
        lay.addWidget(self._brief_btn)

        w.adjustSize()
        return w

    def _open_local_sentinel(self):
        """Open opt-in controls for the lightweight local monitoring sentinel."""
        try:
            from actions.local_sentinel import recent_alerts, sentinel_control, sentinel_startup, sentinel_status
            from actions.idle_automations import idle_automation_control, load_state as idle_automation_state
        except Exception as exc:
            QMessageBox.warning(self, "Sentinela Local", f"Não foi possível abrir a Sentinela: {exc}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Sentinela Local")
        dialog.setMinimumSize(560, 390)
        dialog.setStyleSheet(f"background: {C.DARK}; color: {C.TEXT};")
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)

        status = sentinel_status()
        state = status.get("state", {}) if isinstance(status, dict) else {}
        enabled = bool(state.get("enabled", False))
        heading = QLabel("◉ SENTINELA LOCAL — ATIVA" if enabled else "○ SENTINELA LOCAL — DESLIGADA")
        heading.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {C.PRI if enabled else C.TEXT_MED};")
        outer.addWidget(heading)

        note = QLabel(
            "Monitora somente após ativação explícita: rede, portas locais, processos, temperatura compatível, área de transferência, "
            "USB, energia/tela e mudanças de dispositivos de áudio. O diagnóstico de áudio não grava nem transmite som e não altera o pipeline PCM. "
            "Bloquear IP, suspender processo, limpar a área de transferência, mudar energia e instalar/remover a inicialização exigem nova confirmação."
        )
        note.setWordWrap(True)
        note.setFont(QFont("Courier New", 8))
        note.setStyleSheet(f"color: {C.TEXT_MED};")
        outer.addWidget(note)

        active_names = [name for name, value in state.get("monitors", {}).items() if value]
        details = QLabel(
            f"Intervalo: {state.get('interval_seconds', 15)} s\n"
            f"Monitores ativos: {', '.join(active_names) if active_names else 'nenhum'}\n"
            f"Agente de inicialização: {'instalado' if status.get('startup', {}).get('installed') else 'não instalado'}"
        )
        details.setWordWrap(True)
        details.setFont(QFont("Courier New", 8))
        details.setStyleSheet(f"color: {C.TEXT}; background: {C.DARKER}; border: 1px solid {C.BORDER}; padding: 9px;")
        outer.addWidget(details)

        idle_state = idle_automation_state()
        idle_enabled = bool(idle_state.get("enabled", False))
        idle_note = QLabel(
            f"Automações em inatividade: {'ATIVADAS' if idle_enabled else 'desligadas'} · "
            f"limite: {idle_state.get('idle_threshold_seconds', 900)} s. "
            "Elas geram prévias de duplicados, caches, recursos e relatórios; não apagam arquivos nem encerram processos automaticamente."
        )
        idle_note.setWordWrap(True)
        idle_note.setFont(QFont("Courier New", 8))
        idle_note.setStyleSheet(f"color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; padding: 8px;")
        outer.addWidget(idle_note)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        profile_btn = QPushButton("ATIVAR ALERTAS")
        profile_btn.setStyleSheet(_btn_style_pri())
        stop_btn = QPushButton("PARAR")
        stop_btn.setStyleSheet(_btn_style_dim())
        buttons.addWidget(profile_btn)
        buttons.addWidget(stop_btn)
        outer.addLayout(buttons)

        idle_btn = QPushButton("ATIVAR AUTOMAÇÕES EM INATIVIDADE" if not idle_enabled else "PARAR AUTOMAÇÕES EM INATIVIDADE")
        idle_btn.setFixedHeight(28)
        idle_btn.setStyleSheet(_btn_style_dim())
        outer.addWidget(idle_btn)

        startup_btn = QPushButton("INSTALAR NA INICIALIZAÇÃO DO WINDOWS")
        startup_btn.setFixedHeight(28)
        startup_btn.setStyleSheet(_btn_style_dim())
        outer.addWidget(startup_btn)

        alert_box = QLabel()
        alerts = recent_alerts(5).get("alerts", [])
        if alerts:
            rows = [f"• {str(item.get('message', 'Alerta local'))}" for item in alerts]
            alert_box.setText("ÚLTIMOS ALERTAS\n" + "\n".join(rows))
        else:
            alert_box.setText("ÚLTIMOS ALERTAS\nNenhum alerta local registrado.")
        alert_box.setWordWrap(True)
        alert_box.setFont(QFont("Courier New", 8))
        alert_box.setStyleSheet(f"color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; padding: 8px;")
        outer.addWidget(alert_box)

        all_monitors = ["network", "ports", "processes", "thermal", "clipboard", "usb", "display", "audio_jack", "microphone", "watchdog"]

        def _activate():
            answer = QMessageBox.question(
                dialog, "Ativar Sentinela", "Deseja ativar os alertas locais? Ela não bloqueará nada automaticamente.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                outcome = sentinel_control("enable_monitors", True, all_monitors)
                if outcome.get("ok"):
                    outcome = sentinel_control("start", True)
                if not outcome.get("ok"):
                    QMessageBox.warning(dialog, "Sentinela Local", str(outcome.get("message", "Falha ao iniciar a Sentinela.")))
                    return
                dialog.done(QDialog.DialogCode.Accepted)
                QTimer.singleShot(0, self._open_local_sentinel)

        def _stop():
            answer = QMessageBox.question(
                dialog, "Parar Sentinela", "Deseja parar todos os monitores locais agora?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                outcome = sentinel_control("stop", True)
                if not outcome.get("ok"):
                    QMessageBox.warning(dialog, "Sentinela Local", str(outcome.get("message", "Falha ao parar a Sentinela.")))
                    return
                dialog.done(QDialog.DialogCode.Accepted)
                QTimer.singleShot(0, self._open_local_sentinel)

        def _install_startup():
            answer = QMessageBox.question(
                dialog, "Inicialização do Windows", "Deseja instalar o agente local da Sentinela para iniciar com sua sessão do Windows? Ele continuará desligado até ser ativado.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                outcome = sentinel_startup("install", True)
                if not outcome.get("ok"):
                    QMessageBox.warning(dialog, "Sentinela Local", str(outcome.get("message", "Falha ao instalar a inicialização.")))
                    return
                dialog.done(QDialog.DialogCode.Accepted)
                QTimer.singleShot(0, self._open_local_sentinel)

        def _toggle_idle_automations():
            if not enabled:
                QMessageBox.information(dialog, "Automações em inatividade", "Ative primeiro os alertas da Sentinela Local. As automações usam o mesmo supervisor leve.")
                return
            if idle_enabled:
                answer = QMessageBox.question(
                    dialog, "Parar automações", "Deseja parar as automações em inatividade?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    outcome = idle_automation_control("stop", True)
                else:
                    return
            else:
                answer = QMessageBox.question(
                    dialog, "Ativar automações", "Deseja ativar auditorias e relatórios somente enquanto o PC estiver ocioso? Nenhum arquivo será apagado e nenhum processo será encerrado automaticamente.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
                )
                if answer == QMessageBox.StandardButton.Yes:
                    outcome = idle_automation_control("start", True)
                else:
                    return
            if not outcome.get("ok"):
                QMessageBox.warning(dialog, "Automações em inatividade", str(outcome.get("message", "Falha ao alterar as automações.")))
                return
            dialog.done(QDialog.DialogCode.Accepted)
            QTimer.singleShot(0, self._open_local_sentinel)

        profile_btn.clicked.connect(_activate)
        stop_btn.clicked.connect(_stop)
        startup_btn.clicked.connect(_install_startup)
        idle_btn.clicked.connect(_toggle_idle_automations)
        dialog.exec()

    def _open_plugin_manager(self):
        """Open the opt-in plugin panel without loading any plugin code."""
        try:
            from actions.plugin_manager import discover_plugins, set_plugin_enabled
        except Exception as exc:
            QMessageBox.warning(self, "Gerenciador de Plugins", f"Não foi possível abrir o gerenciador: {exc}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Gerenciador de Plugins")
        dialog.setMinimumSize(540, 360)
        dialog.setStyleSheet(f"background: {C.DARK}; color: {C.TEXT};")
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)

        title = QLabel("◈ GERENCIADOR DE PLUGINS")
        title.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI};")
        outer.addWidget(title)
        note = QLabel("Plugins são validados sem executar código. Ativar altera somente a preferência local; a execução continua dependendo de confirmação explícita.")
        note.setWordWrap(True)
        note.setFont(QFont("Courier New", 8))
        note.setStyleSheet(f"color: {C.TEXT_MED};")
        outer.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)

        result = discover_plugins()
        plugins = result.get("plugins", []) if isinstance(result, dict) else []
        if not plugins:
            empty = QLabel("Nenhum plugin encontrado. Copie um arquivo .py baseado em plugins/_template.py para a pasta plugins.")
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; padding: 12px;")
            rows.addWidget(empty)

        for item in plugins:
            card = QFrame()
            card.setFrameShape(QFrame.Shape.StyledPanel)
            card.setStyleSheet(f"QFrame {{ border: 1px solid {C.BORDER}; border-radius: 4px; background: {C.DARKER}; }}")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            header = QHBoxLayout()
            name = QLabel(f"{item.get('name', item.get('id', 'plugin'))}  ·  {item.get('status', 'DESCONHECIDO')}")
            name.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
            is_broken = item.get("status") == "QUEBRADO"
            name.setStyleSheet(f"color: {C.ERROR if is_broken else C.PRI};")
            header.addWidget(name)
            header.addStretch(1)

            if not is_broken:
                enabled = bool(item.get("enabled", False))
                toggle = QPushButton("DESATIVAR" if enabled else "ATIVAR")
                toggle.setFixedHeight(25)
                toggle.setCursor(Qt.CursorShape.PointingHandCursor)
                toggle.setStyleSheet(f"background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 3px; padding: 0 8px;")

                def _toggle(_checked=False, plugin_id=item.get("id", ""), current=enabled):
                    action = "desativar" if current else "ativar"
                    answer = QMessageBox.question(
                        dialog,
                        "Confirmar alteração",
                        f"Deseja {action} permanentemente o plugin '{plugin_id}'?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if answer == QMessageBox.StandardButton.Yes:
                        outcome = set_plugin_enabled(plugin_id, not current, confirmed=True)
                        if not outcome.get("ok"):
                            QMessageBox.warning(dialog, "Gerenciador de Plugins", str(outcome.get("error", "Falha ao atualizar plugin.")))
                            return
                        dialog.done(QDialog.DialogCode.Accepted)
                        QTimer.singleShot(0, self._open_plugin_manager)

                toggle.clicked.connect(_toggle)
                header.addWidget(toggle)
            card_layout.addLayout(header)
            description = str(item.get("error") if is_broken else item.get("description", ""))
            details = QLabel(description or "Sem descrição fornecida.")
            details.setWordWrap(True)
            details.setFont(QFont("Courier New", 8))
            details.setStyleSheet(f"color: {C.ERROR if is_broken else C.TEXT_MED}; border: none;")
            card_layout.addWidget(details)
            tools = item.get("tools", [])
            if tools:
                declared = QLabel("Ferramentas: " + ", ".join(str(tool) for tool in tools))
                declared.setWordWrap(True)
                declared.setFont(QFont("Courier New", 7))
                declared.setStyleSheet(f"color: {C.PRI_DIM}; border: none;")
                card_layout.addWidget(declared)
            rows.addWidget(card)

        rows.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        close_btn = QPushButton("FECHAR")
        close_btn.setFixedHeight(28)
        close_btn.clicked.connect(dialog.accept)
        outer.addWidget(close_btn)
        dialog.exec()

    def _open_evolution_lab(self):
        """Show local proposals without generating or executing plugin code."""
        try:
            from actions.capability_evolution import capability_evolution
        except Exception as exc:
            QMessageBox.warning(self, "Laboratório de Evolução", f"Não foi possível abrir o laboratório: {exc}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Laboratório de Evolução")
        dialog.setMinimumSize(560, 420)
        dialog.setStyleSheet(f"background: {C.DARK}; color: {C.TEXT};")
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(10)
        heading = QLabel("✦ LABORATÓRIO DE EVOLUÇÃO SUPERVISIONADA")
        heading.setFont(QFont("Courier New", 10, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {C.PRI};")
        outer.addWidget(heading)
        note = QLabel("Propostas e rascunhos são locais. Não criam código, não executam plugins, não instalam nada e não acessam rede. Cada decisão pede confirmação.")
        note.setWordWrap(True)
        note.setFont(QFont("Courier New", 8))
        note.setStyleSheet(f"color: {C.TEXT_MED};")
        outer.addWidget(note)

        def _refresh():
            dialog.done(QDialog.DialogCode.Accepted)
            QTimer.singleShot(0, self._open_evolution_lab)

        def _new_proposal():
            prompt = QDialog(dialog)
            prompt.setWindowTitle("Nova proposta")
            prompt.setMinimumSize(430, 230)
            prompt.setStyleSheet(f"background: {C.DARK}; color: {C.TEXT};")
            layout = QVBoxLayout(prompt)
            layout.addWidget(QLabel("Nome da habilidade"))
            title_input = QLineEdit()
            title_input.setPlaceholderText("Ex.: Organizador de estudos")
            layout.addWidget(title_input)
            layout.addWidget(QLabel("O que ela deve ajudar a fazer?"))
            goal_input = QTextEdit()
            goal_input.setPlaceholderText("O Rafael criará apenas uma proposta local para sua revisão.")
            goal_input.setFixedHeight(84)
            layout.addWidget(goal_input)
            actions = QHBoxLayout(); actions.addStretch(1)
            cancel = QPushButton("CANCELAR")
            create = QPushButton("CRIAR PROPOSTA")
            create.setStyleSheet(_btn_style_pri())
            actions.addWidget(cancel); actions.addWidget(create)
            layout.addLayout(actions)
            cancel.clicked.connect(prompt.reject)

            def _create():
                outcome = capability_evolution("propose", {"title": title_input.text(), "goal": goal_input.toPlainText()})
                if not outcome.get("ok"):
                    QMessageBox.warning(prompt, "Laboratório de Evolução", str(outcome.get("error", "Não foi possível criar a proposta.")))
                    return
                prompt.accept()
                _refresh()

            create.clicked.connect(_create)
            prompt.exec()

        add_row = QHBoxLayout()
        add_btn = QPushButton("NOVA PROPOSTA")
        add_btn.setFixedHeight(28)
        add_btn.setStyleSheet(_btn_style_pri())
        add_btn.clicked.connect(_new_proposal)
        add_row.addWidget(add_btn); add_row.addStretch(1)
        outer.addLayout(add_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(8)
        outcome = capability_evolution("list", {})
        proposals = outcome.get("proposals", []) if isinstance(outcome, dict) else []
        if not proposals:
            empty = QLabel("Ainda não há propostas. Use NOVA PROPOSTA ou peça ao Rafael uma habilidade; ele só registrará o plano para sua revisão.")
            empty.setWordWrap(True)
            empty.setStyleSheet(f"color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; padding: 12px;")
            rows.addWidget(empty)

        for item in proposals:
            card = QFrame()
            card.setStyleSheet(f"QFrame {{ border: 1px solid {C.BORDER}; border-radius: 4px; background: {C.DARKER}; }}")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            status = str(item.get("status", "PROPOSTA"))
            label = QLabel(f"{item.get('title', 'Proposta')}  ·  {status}")
            label.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
            label.setStyleSheet(f"color: {C.PRI if status not in {'REJEITADA', 'DESCARTADA'} else C.TEXT_MED}; border: none;")
            card_layout.addWidget(label)
            goal = QLabel(str(item.get("goal", "")))
            goal.setWordWrap(True)
            goal.setFont(QFont("Courier New", 8))
            goal.setStyleSheet(f"color: {C.TEXT_MED}; border: none;")
            card_layout.addWidget(goal)
            risk_notes = item.get("riskNotes", [])
            if risk_notes:
                risk = QLabel("Limites: " + " ".join(str(value) for value in risk_notes))
                risk.setWordWrap(True)
                risk.setFont(QFont("Courier New", 7))
                risk.setStyleSheet(f"color: {C.PRI_DIM}; border: none;")
                card_layout.addWidget(risk)
            buttons = QHBoxLayout()
            proposal_id = str(item.get("id", ""))

            def _confirm(action: str, text: str, pid: str):
                answer = QMessageBox.question(dialog, "Confirmar decisão", text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
                if answer == QMessageBox.StandardButton.Yes:
                    result = capability_evolution(action, {"proposal_id": pid, "confirmed": True})
                    if not result.get("ok"):
                        QMessageBox.warning(dialog, "Laboratório de Evolução", str(result.get("error", "Falha ao registrar decisão.")))
                    _refresh()

            if status == "PROPOSTA":
                draft = QPushButton("PREPARAR RASCUNHO")
                draft.setFixedHeight(25); draft.setStyleSheet(_btn_style_dim())
                draft.clicked.connect(lambda _checked=False, pid=proposal_id: _confirm("draft", "Preparar o rascunho local? Nenhum código será criado ou executado.", pid))
                buttons.addWidget(draft)
            if status == "RASCUNHO":
                approve = QPushButton("APROVAR PLANO")
                approve.setFixedHeight(25); approve.setStyleSheet(_btn_style_dim())
                approve.clicked.connect(lambda _checked=False, pid=proposal_id: _confirm("approve", "Aprovar este plano para futura implementação revisada? Isso não executa código.", pid))
                buttons.addWidget(approve)
            if status not in {"APROVADA", "REJEITADA", "DESCARTADA"}:
                reject = QPushButton("REJEITAR")
                reject.setFixedHeight(25); reject.setStyleSheet(_btn_style_dim())
                reject.clicked.connect(lambda _checked=False, pid=proposal_id: _confirm("reject", "Rejeitar esta proposta sem criar código?", pid))
                buttons.addWidget(reject)
            buttons.addStretch(1)
            card_layout.addLayout(buttons)
            rows.addWidget(card)
        rows.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        close_btn = QPushButton("FECHAR")
        close_btn.setFixedHeight(28)
        close_btn.setStyleSheet(_btn_style_dim())
        close_btn.clicked.connect(dialog.reject)
        outer.addWidget(close_btn)
        dialog.exec()

    def _toggle_drawer(self, checked: bool):
        if checked:
            self._position_quick_drawer()
            self._quick_drawer.show()
            self._quick_drawer.raise_()
        else:
            self._quick_drawer.hide()

    def _position_quick_drawer(self):
        if not hasattr(self, '_quick_drawer'):
            return
        _W = 220
        self._quick_drawer.setFixedWidth(_W)
        self._quick_drawer.adjustSize()
        self._quick_drawer.setGeometry(12, 54, _W, self._quick_drawer.sizeHint().height())

    def _build_input_row(self) -> QHBoxLayout:
        row = QHBoxLayout(); row.setSpacing(5)
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a command or question…")
        self._input.setFont(QFont("Courier New", 9))
        self._input.setFixedHeight(30)
        self._input.setStyleSheet(f"""
            QLineEdit {{
                background: #000d14; color: {C.WHITE};
                border: 1px solid {C.BORDER}; border-radius: 3px; padding: 3px 7px;
            }}
            QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
        """)
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input)

        send = QPushButton("▸")
        send.setFixedSize(30, 30)
        send.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 3px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        send.clicked.connect(self._send)
        row.addWidget(send)
        return row

    def _build_content_panel(self) -> QWidget:
        """
        Collapsible panel below the HUD — shows search results, news, briefings.
        Hidden by default; appears when show_content() is called.
        """
        w = QWidget()
        w.setObjectName("ContentPanel")
        w.setStyleSheet(f"""
            QWidget#ContentPanel {{
                background: {C.PANEL};
                border-top: 1px solid {C.BORDER_B};
            }}
        """)
        w.hide()

        lay = QVBoxLayout(w)
        lay.setContentsMargins(12, 7, 12, 8)
        lay.setSpacing(5)

        # ── header row ───────────────────────────────────────────────────────
        hdr = QHBoxLayout(); hdr.setSpacing(6)

        dot = QLabel("◈")
        dot.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        dot.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(dot)

        self._content_title_lbl = QLabel("BRIEFING")
        self._content_title_lbl.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        self._content_title_lbl.setStyleSheet(
            f"color: {C.PRI}; background: transparent; letter-spacing: 1px;"
        )
        hdr.addWidget(self._content_title_lbl)
        hdr.addStretch()

        self._content_ts_lbl = QLabel("")
        self._content_ts_lbl.setFont(QFont("Courier New", 7))
        self._content_ts_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        hdr.addWidget(self._content_ts_lbl)

        dismiss = QPushButton("DISMISS  ✕")
        dismiss.setFont(QFont("Courier New", 7))
        dismiss.setFixedHeight(18)
        dismiss.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.TEXT_DIM};
                border: 1px solid {C.BORDER}; border-radius: 2px; padding: 0 5px;
            }}
            QPushButton:hover {{ color: {C.TEXT}; border-color: {C.BORDER_B}; }}
        """)
        dismiss.clicked.connect(w.hide)
        hdr.addWidget(dismiss)
        lay.addLayout(hdr)

        # ── separator ─────────────────────────────────────────────────────────
        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};"); lay.addWidget(sep)

        # ── text display ──────────────────────────────────────────────────────
        self._content_display = QTextEdit()
        self._content_display.setReadOnly(True)
        self._content_display.setFont(QFont("Courier New", 8))
        self._content_display.setMinimumHeight(60)
        self._content_display.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._content_display.setStyleSheet(f"""
            QTextEdit {{
                background: {C.DARK};
                color: {C.TEXT};
                border: 1px solid {C.BORDER};
                border-radius: 3px;
                padding: 6px 8px;
                selection-background-color: {C.PRI_GHO};
            }}
            QScrollBar:vertical {{
                background: {C.BG}; width: 6px; border: none;
            }}
            QScrollBar::handle:vertical {{
                background: {C.BORDER_B}; border-radius: 3px; min-height: 16px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0; border: none;
            }}
        """)
        lay.addWidget(self._content_display)

        return w

    def _show_content(self, title: str, text: str):
        """Slot — runs on Qt main thread. Updates and shows the content panel."""
        import time as _time
        self._content_title_lbl.setText(title.upper()[:48])
        self._content_ts_lbl.setText(_time.strftime("%H:%M:%S"))
        self._content_display.setPlainText(text)
        self._content_display.moveCursor(
            self._content_display.textCursor().MoveOperation.Start
        )
        first_show = not self._content_panel.isVisible()
        self._content_panel.show()
        if first_show:
            total = self._center_split.height()
            self._center_split.setSizes([max(total - 220, 120), 220])

    def _build_footer(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(22)
        w.setStyleSheet(f"background: {C.DARK}; border-top: 1px solid {C.BORDER};")
        lay = QHBoxLayout(w); lay.setContentsMargins(14, 0, 14, 0)

        def _fl(txt, color=C.TEXT_MED):
            l = QLabel(txt); l.setFont(QFont("Courier New", 7))
            l.setStyleSheet(f"color: {color}; background: transparent;")
            return l

        lay.addWidget(_fl("[F4] Mute  ·  [F11] Fullscreen"))
        lay.addStretch()
        lay.addWidget(_fl("By FatihMakes", C.PRI_DIM))
        return w

    def _on_files_selected(self, paths: list[str]):
        paths = [str(p) for p in paths if Path(p).is_file()]
        if not paths:
            return
        self._current_file = paths[0]
        self.hud.file_count = len(paths)
        self.hud.update()
        names = [Path(p).name for p in paths]
        total = sum(Path(p).stat().st_size for p in paths)
        label = names[0] if len(names) == 1 else f"{len(names)} arquivos: {', '.join(names[:3])}{'…' if len(names) > 3 else ''}"
        self._file_hint.setText(f"📚  {label}  ·  {_fmt_size(total)}  ·  Tell {self._assistant_name} what to do")
        self._log.append_log(f"FILES: {len(paths)} loaded")
        if self.on_text_command:
            payload = "\n".join(
                f"path={p} | name={Path(p).name} | type={Path(p).suffix.lstrip('.')} | size={_fmt_size(Path(p).stat().st_size)}"
                for p in paths
            )
            msg = (
                f"[FILES_UPLOADED] count={len(paths)}\n{payload}\n"
                "Tell the user briefly that you can access all uploaded files and ask what they'd like to do with them."
            )
            threading.Thread(target=self.on_text_command, args=(msg,), daemon=True).start()

    def _on_file_selected(self, path: str):
        self._on_files_selected([path])

    def notify_phone_connected(self) -> None:
        if self._remote_overlay and self._remote_overlay.isVisible():
            self._remote_overlay.mark_connected()

    def _open_remote(self):
        if not self.on_remote_clicked:
            self._log.append_log("SYS: Dashboard not running — remote unavailable.")
            return
        result = self.on_remote_clicked()
        if not result:
            self._log.append_log("SYS: Could not generate remote key.")
            return
        url    = result[0]
        key    = result[1]
        auto   = result[2] if len(result) >= 3 else ""
        manual = result[3] if len(result) >= 4 else url
        if self._remote_overlay:
            self._remote_overlay._do_close()
        cw  = self.centralWidget()
        ow, oh = RemoteKeyOverlay._OW, RemoteKeyOverlay._OH
        ov  = RemoteKeyOverlay(url, key, auto_login_url=auto, manual_url=manual,
                               expiry_secs=600, parent=cw)
        ov.set_new_key_callback(self.on_remote_clicked)
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.closed.connect(lambda: setattr(self, '_remote_overlay', None))
        ov.show()
        self._remote_overlay = ov
        self._log.append_log(f"SYS: Remote key generated — manual: {manual or url}")

    def _run_ui_callback_guarded(self, label: str, callback) -> None:
        """Keep button callbacks from escaping into Qt's event loop."""
        try:
            callback()
        except Exception as exc:
            self._log.append_log(f"ERR: {label}: {exc}")
            QMessageBox.warning(self, label, f"Não foi possível concluir a operação.\n\n{exc}")

    def _open_mobile_pairing(self) -> None:
        """Abre controles explícitos para a ponte Android-PC e o QR revogável."""
        if self._mobile_pairing_dialog and self._mobile_pairing_dialog.isVisible():
            self._mobile_pairing_dialog.raise_()
            self._mobile_pairing_dialog.activateWindow()
            return
        try:
            from actions import mobile_companion as companion
        except Exception as exc:
            QMessageBox.warning(self, "Pareamento Android", f"Não foi possível carregar a ponte local: {exc}")
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Pareamento Android — Rafael")
        dialog.setMinimumSize(560, 620)
        dialog.setStyleSheet(f"background: {C.DARK}; color: {C.TEXT};")
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(18, 18, 18, 18)
        outer.setSpacing(10)

        heading = QLabel("▣ PAREAMENTO ANDROID — REDE LOCAL")
        heading.setFont(QFont("Courier New", 11, QFont.Weight.Bold))
        heading.setStyleSheet(f"color: {C.PRI};")
        outer.addWidget(heading)

        notice = QLabel(
            "A ponte permanece desligada até você iniciar aqui. O QR contém um token revogável, "
            "funciona somente em IPv4 privado e não concede comandos mutáveis ao celular."
        )
        notice.setWordWrap(True)
        notice.setFont(QFont("Courier New", 8))
        notice.setStyleSheet(f"color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; padding: 9px;")
        outer.addWidget(notice)

        form = QHBoxLayout()
        form.setSpacing(8)
        host_input = QLineEdit(companion.suggested_private_host())
        host_input.setPlaceholderText("IPv4 privado, por exemplo 192.168.1.20")
        host_input.setFont(QFont("Courier New", 9))
        host_input.setStyleSheet(f"color: {C.TEXT}; background: {C.PANEL2}; border: 1px solid {C.BORDER}; padding: 7px;")
        port_input = QLineEdit("8791")
        port_input.setMaximumWidth(90)
        port_input.setFont(QFont("Courier New", 9))
        port_input.setStyleSheet(f"color: {C.TEXT}; background: {C.PANEL2}; border: 1px solid {C.BORDER}; padding: 7px;")
        form.addWidget(host_input, stretch=1)
        form.addWidget(port_input)
        outer.addLayout(form)

        qr_label = QLabel("QR indisponível")
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setMinimumHeight(210)
        qr_label.setStyleSheet("color: #91B8D0; background: white; border-radius: 10px; padding: 8px;")
        outer.addWidget(qr_label)

        state_label = QLabel()
        state_label.setWordWrap(True)
        state_label.setFont(QFont("Courier New", 8))
        state_label.setStyleSheet(f"color: {C.TEXT_MED}; background: {C.DARKER}; border: 1px solid {C.BORDER}; padding: 9px;")
        outer.addWidget(state_label)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        start_btn = QPushButton("PREPARAR E INICIAR")
        test_btn = QPushButton("TESTAR PONTE")
        revoke_btn = QPushButton("REVOGAR")
        for button in (start_btn, test_btn, revoke_btn):
            button.setFixedHeight(30)
            button.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(f"""
                QPushButton {{ background: {C.PANEL2}; color: {C.PRI}; border: 1px solid {C.PRI_DIM}; border-radius: 4px; }}
                QPushButton:hover {{ background: {C.PRI_GHO}; border-color: {C.PRI}; }}
            """)
            actions.addWidget(button)
        outer.addLayout(actions)

        close_btn = QPushButton("FECHAR")
        close_btn.setFixedHeight(28)
        close_btn.setFont(QFont("Courier New", 8))
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: 1px solid {C.BORDER}; border-radius: 4px;")
        close_btn.clicked.connect(dialog.accept)
        outer.addWidget(close_btn)

        def _render_qr(payload: dict) -> bool:
            try:
                import qrcode
                from io import BytesIO

                raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
                code = qrcode.QRCode(box_size=5, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
                code.add_data(raw)
                code.make(fit=True)
                image = code.make_image(fill_color="black", back_color="white")
                buffer = BytesIO()
                image.save(buffer, format="PNG")
                pixmap = QPixmap()
                if not pixmap.loadFromData(buffer.getvalue()):
                    raise ValueError("imagem QR inválida")
                qr_label.setPixmap(pixmap.scaled(205, 205, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                return True
            except Exception:
                qr_label.setText("QR indisponível\nVerifique qrcode[pil].")
                return False

        def _refresh() -> None:
            status = companion.mobile_companion("status")
            if not status.get("active"):
                qr_label.setText("QR indisponível\nPrepare e inicie a ponte local.")
                state_label.setText("Ponte desligada. Nada está acessível pelo celular.")
                test_btn.setEnabled(False)
                return
            result = companion.mobile_companion("qr")
            if not result.get("ok"):
                qr_label.setText("QR indisponível")
                state_label.setText(str(result.get("message", "Não foi possível preparar o QR.")))
                test_btn.setEnabled(False)
                return
            _render_qr(result["payload"])
            state_label.setText(
                f"Ponte ativa em {status.get('endpoint', '')}. Leia o QR no Rafael Mobile; "
                "o token não é exibido em texto e pode ser revogado a qualquer momento."
            )
            test_btn.setEnabled(True)

        def _start() -> None:
            current = companion.mobile_companion("status")
            if current.get("active"):
                _refresh()
                return
            host = host_input.text().strip()
            port = port_input.text().strip()
            try:
                companion._validate_private_host(host)
                companion._validate_port(port)
            except ValueError as exc:
                state_label.setText(str(exc))
                return
            answer = QMessageBox.question(
                dialog,
                "Iniciar ponte local",
                f"Iniciar uma ponte somente no IPv4 privado {host}:{port} para parear seu celular?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            prepared = companion.mobile_companion("prepare", confirmed=True)
            if not prepared.get("ok"):
                state_label.setText(str(prepared.get("message", "Não foi possível criar o pareamento.")))
                return
            started = companion.mobile_companion("start", confirmed=True, host=host, port=port)
            if not started.get("ok"):
                state_label.setText(str(started.get("message", "Não foi possível iniciar a ponte local.")))
                return
            self._log.append_log("SYS: Ponte Android-PC iniciada localmente; QR de pareamento exibido.")
            _refresh()

        def _test() -> None:
            result = companion.mobile_companion("test")
            state_label.setText(str(result.get("message", "Teste concluído.")))

        def _revoke() -> None:
            answer = QMessageBox.question(
                dialog,
                "Revogar pareamento",
                "Revogar o token de todos os celulares e interromper a ponte local?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            result = companion.mobile_companion("revoke", confirmed=True)
            state_label.setText(str(result.get("message", "Pareamento atualizado.")))
            self._log.append_log("SYS: Pareamento Android-PC revogado; ponte interrompida.")
            _refresh()

        start_btn.clicked.connect(_start)
        test_btn.clicked.connect(_test)
        revoke_btn.clicked.connect(_revoke)
        dialog.finished.connect(lambda _code: setattr(self, "_mobile_pairing_dialog", None))
        self._mobile_pairing_dialog = dialog
        _refresh()
        dialog.exec()

    # ── Auto-start ──────────────────────────────────────────────────────────────

    def _check_autostart(self) -> bool:
        """Returns True if auto-start is currently registered on this OS."""
        try:
            if _OS == "Windows":
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ)
                try:
                    winreg.QueryValueEx(key, "JARVIS_AI")
                    return True
                except FileNotFoundError:
                    return False
                finally:
                    winreg.CloseKey(key)
            elif _OS == "Darwin":
                return (Path.home() / "Library" / "LaunchAgents"
                        / "com.jarvis.assistant.plist").exists()
            else:
                return (Path.home() / ".config" / "autostart" / "jarvis.desktop").exists()
        except Exception:
            return False

    def _toggle_autostart(self):
        currently_on = self._check_autostart()
        try:
            script = str(Path(__file__).resolve().parent / "main.py")
            if _OS == "Windows":
                import winreg
                reg = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                    r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_ALL_ACCESS)
                if currently_on:
                    winreg.DeleteValue(reg, "JARVIS_AI")
                else:
                    pythonw = Path(sys.executable).parent / "pythonw.exe"
                    exe = str(pythonw if pythonw.exists() else sys.executable)
                    winreg.SetValueEx(reg, "JARVIS_AI", 0, winreg.REG_SZ,
                                      f'"{exe}" "{script}"')
                winreg.CloseKey(reg)
            elif _OS == "Darwin":
                plist_dir = Path.home() / "Library" / "LaunchAgents"
                plist_dir.mkdir(parents=True, exist_ok=True)
                plist = plist_dir / "com.jarvis.assistant.plist"
                if currently_on:
                    plist.unlink(missing_ok=True)
                else:
                    plist.write_text(
                        '<?xml version="1.0" encoding="UTF-8"?>\n'
                        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
                        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
                        '<plist version="1.0"><dict>\n'
                        '  <key>Label</key><string>com.jarvis.assistant</string>\n'
                        '  <key>ProgramArguments</key><array>\n'
                        f'    <string>{sys.executable}</string>\n'
                        f'    <string>{script}</string>\n'
                        '  </array>\n'
                        '  <key>RunAtLoad</key><true/>\n'
                        '</dict></plist>\n'
                    )
            else:
                desk_dir = Path.home() / ".config" / "autostart"
                desk_dir.mkdir(parents=True, exist_ok=True)
                desk = desk_dir / "jarvis.desktop"
                if currently_on:
                    desk.unlink(missing_ok=True)
                else:
                    desk.write_text(
                        "[Desktop Entry]\n"
                        f"Name={self._assistant_name}\n"
                        f"Exec={sys.executable} {script}\n"
                        "Type=Application\nTerminal=false\n"
                        "X-GNOME-Autostart-enabled=true\n"
                    )
            enabled = not currently_on
            self._update_autostart_btn(enabled)
            self._log.append_log(
                f"SYS: Auto-start {'enabled' if enabled else 'disabled'}.")
        except Exception as e:
            self._log.append_log(f"ERR: Auto-start failed — {e}")

    def _update_autostart_btn(self, enabled: bool):
        if not hasattr(self, '_autostart_btn'):
            return
        if enabled:
            self._autostart_btn.setText("◉  AUTO-START: ON")
            self._autostart_btn.setStyleSheet(f"""
                QPushButton {{
                    background: #001a08; color: {C.GREEN};
                    border: 1px solid {C.GREEN_D}; border-radius: 3px;
                }}
                QPushButton:hover {{ background: #002010; }}
            """)
        else:
            self._autostart_btn.setText("◉  AUTO-START: OFF")
            self._autostart_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.TEXT_DIM};
                    border: 1px solid {C.BORDER}; border-radius: 3px;
                }}
                QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
            """)

    def _toggle_brief(self):
        from memory.config_manager import get_brief_enabled, save_brief_enabled
        new_val = not get_brief_enabled()
        save_brief_enabled(new_val)
        self._update_brief_btn(new_val)

    def _update_brief_btn(self, enabled: bool):
        if not hasattr(self, '_brief_btn'):
            return
        if enabled:
            self._brief_btn.setText("☀  MORNING BRIEF: ON")
            self._brief_btn.setStyleSheet(f"""
                QPushButton {{
                    background: #001a08; color: {C.GREEN};
                    border: 1px solid {C.GREEN_D}; border-radius: 3px;
                    text-align: left; padding: 0 8px;
                }}
                QPushButton:hover {{ background: #002010; }}
            """)
        else:
            self._brief_btn.setText("☀  MORNING BRIEF: OFF")
            self._brief_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.TEXT_DIM};
                    border: 1px solid {C.BORDER}; border-radius: 3px;
                    text-align: left; padding: 0 8px;
                }}
                QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
            """)

    # ── Customization ────────────────────────────────────────────────────────────

    def _open_customize(self):
        cfg = _read_full_config()
        if self._customize_overlay:
            self._customize_overlay.hide()
        cw = self.centralWidget()
        ov = CustomizeOverlay(
            cfg.get("assistant_name", "Rafael") or "Rafael",
            cfg.get("user_name", "Usuário") or "Usuário",
            cfg.get("ui_color", "") or DEFAULT_UI_COLOR,
            parent=cw,
        )
        ow, oh = CustomizeOverlay._OW, CustomizeOverlay._OH
        oh = min(oh, cw.height() - 16)
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.on_preview = self._preview_ui_color
        ov.saved.connect(self._apply_name_update)
        ov.show()
        self._customize_overlay = ov

    def _preview_ui_color(self, hex_color: str):
        """Canlı önizleme — tüm arayüzü yeni renge boyar (config'e YAZMAZ)."""
        old = current_palette()
        if apply_ui_accent(hex_color):
            retheme_all_widgets(old, current_palette())

    def _apply_name_update(self, name: str, user_name: str, ui_color: str = ""):
        """Update all name/theme-dependent UI elements and persist to config."""
        self._assistant_name = name.strip() or "Rafael"
        display = self._assistant_name.upper()
        self.setWindowTitle(f"{display} — MARK XLIX")
        self._title_lbl.setText(display)
        if display in ("JARVIS", "J.A.R.V.I.S"):
            self._sub_lbl.setText("Just A Rather Very Intelligent System")
        else:
            self._sub_lbl.setText("Personal AI Assistant")
        self._log._ai_name_lc = self._assistant_name.lower()
        self.hud._assistant_name = display

        color_changed = False
        if ui_color:
            old = current_palette()
            if apply_ui_accent(ui_color):
                # Tüm arayüzü (paneller, butonlar, kenarlıklar, HUD) canlı boya
                retheme_all_widgets(old, current_palette())
                color_changed = old["PRI"] != C.PRI

        try:
            data = _read_full_config()
            data["assistant_name"] = self._assistant_name
            data["user_name"] = user_name.strip()
            if ui_color:
                data["ui_color"] = ui_color.strip().lower()
            API_FILE.write_text(json.dumps(data, indent=4), encoding="utf-8")
            self._log.append_log(f"SYS: Identity updated — {display}")
            if color_changed:
                self._log.append_log(f"SYS: UI colour applied — {ui_color}")
        except Exception as e:
            self._log.append_log(f"ERR: Config save failed — {e}")

    # ── Clipboard intelligence ───────────────────────────────────────────────────

    def _on_clipboard_changed(self):
        try:
            text = QApplication.clipboard().text().strip()
            if len(text) >= 10:
                self._clipboard_sig.emit(text)
        except Exception:
            pass

    def _show_clipboard_panel(self, text: str):
        self._clipboard_panel.show_clipboard(text)
        self._position_clipboard_panel()

    def _position_clipboard_panel(self):
        cw = self.centralWidget()
        pw = ClipboardPanel._W
        ph = self._clipboard_panel.sizeHint().height() or ClipboardPanel._H
        x = (cw.width() - pw) // 2
        y = cw.height() - ph - 6
        self._clipboard_panel.setGeometry(x, y, pw, ph)
        self._clipboard_panel.raise_()

    def _on_clipboard_action(self, cmd: str):
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(cmd,), daemon=True).start()

    def _handle_quick_notepad(self, action: str, text: str = "") -> None:
        """Open or close the lightweight note window on the Qt main thread."""
        action = str(action or "open").strip().lower()
        if action in {"close", "hide"}:
            if self._quick_notepad is not None:
                self._quick_notepad.close()
            return
        if self._quick_notepad is None:
            from actions.quick_notepad import QuickNotepad
            self._quick_notepad = QuickNotepad(self)
        if action == "replace":
            if hasattr(self._quick_notepad, "set_text"):
                self._quick_notepad.set_text(text)
            else:
                self._quick_notepad.editor.setPlainText(str(text or ""))
        elif text:
            self._quick_notepad.append_text(text)
        else:
            self._quick_notepad.showNormal()
            self._quick_notepad.raise_()
            self._quick_notepad.activateWindow()

    def show_quick_notepad(self, action: str = "open", text: str = "") -> None:
        """Thread-safe public API used by the assistant dispatcher."""
        self._notepad_sig.emit(str(action or "open"), str(text or "")[:50_000])

    def show_route_map(self, title: str, url: str, summary: str = "") -> None:
        """Thread-safe route map window. Uses Qt WebEngine only when already installed."""
        self._route_map_sig.emit(str(title or "TRAJETO")[:80], str(url or ""), str(summary or "")[:4000])

    def _show_route_map(self, title: str, url: str, summary: str) -> None:
        """Show a polished route HUD inspired by modern navigation apps.

        The visual shell is custom to Rafael; the map itself is loaded only when
        QtWebEngine is available. Without WebEngine, a lightweight dark preview
        is shown with the route details and an external-map button.
        """
        try:
            from PyQt6.QtWidgets import (
                QWidget, QMainWindow, QFrame, QLabel, QPushButton, QVBoxLayout,
                QHBoxLayout, QGridLayout, QScrollArea, QSizePolicy, QTextBrowser,
            )
            from PyQt6.QtGui import QDesktopServices, QColor, QPainter, QPen
            from PyQt6.QtCore import QUrl as _QUrl, Qt as _Qt, QRectF
        except Exception:
            return

        data: dict = {}
        try:
            parsed = json.loads(summary) if summary else {}
            if isinstance(parsed, dict):
                data = parsed
        except Exception:
            pass

        details = data.get("details") or {}
        origin = str(data.get("origin") or "localização atual")
        destination = str(data.get("destination") or title)
        mode = str(data.get("travelmode") or "driving")
        steps = details.get("steps") or []
        safe_url = str(url or "")

        win = self._route_map_window
        if win is None:
            win = QMainWindow(self)
            win.setAttribute(_Qt.WidgetAttribute.WA_DeleteOnClose, False)
            win.setWindowFlags(
                _Qt.WindowType.Tool
                | _Qt.WindowType.WindowStaysOnTopHint
                | _Qt.WindowType.WindowCloseButtonHint
                | _Qt.WindowType.WindowMinimizeButtonHint
            )
            win.resize(1280, 780)
            self._route_map_window = win

        # Root shell.
        root = QWidget()
        root.setStyleSheet("background:#0b0f12; color:#eef3f5;")
        root_layout = QGridLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Map layer.
        map_host = QFrame()
        map_host.setStyleSheet("background:#11161a; border:0;")
        map_layout = QVBoxLayout(map_host)
        map_layout.setContentsMargins(0, 0, 0, 0)
        map_layout.setSpacing(0)

        web = None
        try:
            from PyQt6.QtWebEngineWidgets import QWebEngineView  # type: ignore
            web = QWebEngineView()
            web.setUrl(_QUrl(safe_url))
            web.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            map_layout.addWidget(web)
        except Exception:
            fallback = QTextBrowser()
            fallback.setOpenExternalLinks(False)
            fallback.anchorClicked.connect(lambda q: QDesktopServices.openUrl(q))
            fallback.setStyleSheet("QTextBrowser{background:#10161a;color:#dbe4e8;border:0;font-size:14px;}")
            fallback.setHtml(
                "<div style='padding:40px; font-family:Segoe UI;'>"
                "<h2 style='color:#dcefe7'>Mapa do trajeto</h2>"
                "<p>Instale <b>PyQt6-WebEngine</b> para visualizar o mapa dentro da HUD.</p>"
                f"<p><a href='{safe_url}' style='color:#58d6c1'>Abrir rota no Google Maps</a></p>"
                "</div>"
            )
            map_layout.addWidget(fallback)

        root_layout.addWidget(map_host, 0, 0)

        # Dark navigation panel, styled like a modern route planner but kept unique.
        panel = QFrame(root)
        panel.setObjectName("routePanel")
        panel.setStyleSheet("""
            QFrame#routePanel {
                background: rgba(14, 18, 21, 245);
                border: 1px solid rgba(255,255,255,0.08);
                border-radius: 16px;
            }
            QLabel { color:#edf2f4; }
            QLabel#muted { color:#8f9aa0; }
            QLabel#routeName { font-size:18px; font-weight:700; }
            QLabel#metric { font-size:15px; font-weight:700; }
            QLabel#submetric { font-size:12px; color:#9aa7ad; }
            QPushButton {
                background:#162028; color:#e8f0f2; border:1px solid #2a3841;
                border-radius:10px; padding:8px 10px;
            }
            QPushButton:hover { background:#1d2b33; }
            QPushButton#activeMode { background:#17473e; border-color:#34c8ae; color:#dffbf4; }
            QScrollArea { border:0; background:transparent; }
            QScrollBar:vertical { background:#11171b; width:8px; margin:2px; }
            QScrollBar::handle:vertical { background:#39474e; border-radius:4px; min-height:30px; }
        """)
        panel.setGeometry(18, 18, 390, max(620, win.height() - 36))
        panel.raise_()

        pv = QVBoxLayout(panel)
        pv.setContentsMargins(16, 16, 16, 16)
        pv.setSpacing(10)

        header = QHBoxLayout()
        title_lbl = QLabel("Rafael • TRAJETO")
        title_lbl.setStyleSheet("font-size:12px; font-weight:700; color:#55d9bd; letter-spacing:1px;")
        header.addWidget(title_lbl)
        header.addStretch(1)
        close_btn = QPushButton("×")
        close_btn.setFixedSize(30, 30)
        close_btn.clicked.connect(win.close)
        header.addWidget(close_btn)
        pv.addLayout(header)

        # Mode row.
        mode_row = QHBoxLayout()
        labels = [("car", "🚗"), ("walking", "🚶"), ("bicycling", "🚲"), ("transit", "🚌")]
        for key, icon in labels:
            b = QPushButton(icon)
            b.setFixedSize(44, 38)
            if key == mode:
                b.setObjectName("activeMode")
            else:
                b.setEnabled(False)
            mode_row.addWidget(b)
        mode_row.addStretch(1)
        pv.addLayout(mode_row)

        # Search-like origin/destination boxes.
        origin_lbl = QLabel(f"●  {origin}")
        origin_lbl.setObjectName("muted")
        destination_lbl = QLabel(f"◆  {destination}")
        destination_lbl.setWordWrap(True)
        destination_lbl.setStyleSheet("font-size:14px; font-weight:600;")
        pv.addWidget(origin_lbl)
        pv.addWidget(destination_lbl)

        metrics = QFrame()
        metrics.setStyleSheet("background:#121a1e; border:1px solid #243139; border-radius:12px;")
        mg = QGridLayout(metrics)
        mg.setContentsMargins(12, 12, 12, 12)
        mg.setHorizontalSpacing(18)
        items = [
            ("Tempo", details.get("duration", "—")),
            ("Distância", details.get("distance", "—")),
            ("Trânsito", details.get("traffic_delay", "—") if details else "—"),
        ]
        for col, (name, value) in enumerate(items):
            lab = QLabel(name)
            lab.setObjectName("submetric")
            val = QLabel(str(value))
            val.setObjectName("metric")
            mg.addWidget(lab, 0, col)
            mg.addWidget(val, 1, col)
        pv.addWidget(metrics)

        if details.get("static_duration"):
            traffic_line = QLabel(
                f"Sem trânsito: {details.get('static_duration')}  •  atraso: {details.get('traffic_delay', '—')}"
            )
            traffic_line.setObjectName("muted")
            traffic_line.setWordWrap(True)
            pv.addWidget(traffic_line)

        # Steps.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        steps_host = QWidget()
        steps_layout = QVBoxLayout(steps_host)
        steps_layout.setContentsMargins(0, 0, 0, 0)
        steps_layout.setSpacing(8)

        if steps:
            for idx, step in enumerate(steps, start=1):
                card = QFrame()
                card.setStyleSheet("background:#11191d; border:1px solid #202d34; border-radius:10px;")
                cv = QHBoxLayout(card)
                cv.setContentsMargins(10, 9, 10, 9)
                n = QLabel(str(idx))
                n.setFixedWidth(24)
                n.setStyleSheet("color:#58d6c1; font-weight:700;")
                text = QLabel(str(step.get("instruction") or "Continue"))
                text.setWordWrap(True)
                text.setStyleSheet("font-size:13px;")
                dist = QLabel(str(step.get("distance") or ""))
                dist.setObjectName("muted")
                cv.addWidget(n, alignment=_Qt.AlignmentFlag.AlignTop)
                cv.addWidget(text, 1)
                cv.addWidget(dist, alignment=_Qt.AlignmentFlag.AlignTop)
                steps_layout.addWidget(card)
        else:
            hint = QLabel("Detalhes passo a passo aparecem quando a integração de rotas retorna as etapas.")
            hint.setWordWrap(True)
            hint.setObjectName("muted")
            steps_layout.addWidget(hint)
        steps_layout.addStretch(1)
        scroll.setWidget(steps_host)
        pv.addWidget(scroll, 1)

        actions = QHBoxLayout()
        open_btn = QPushButton("Abrir no Google Maps")
        open_btn.clicked.connect(lambda: QDesktopServices.openUrl(_QUrl(safe_url)))
        actions.addWidget(open_btn)
        pv.addLayout(actions)

        win.setWindowTitle(f"Rafael — {title}")
        win.setCentralWidget(root)
        win.showNormal()
        win.raise_()
        win.activateWindow()

        def _resize_panel(_event=None):
            try:
                panel.setGeometry(18, 18, min(420, max(360, int(win.width() * 0.34))), max(620, win.height() - 36))
            except Exception:
                pass

        old_resize = getattr(win, "_rafael_route_resize", None)
        if not old_resize:
            win._rafael_route_resize = _resize_panel  # type: ignore[attr-defined]
            old_handler = win.resizeEvent
            def _route_resize(evt):
                if old_handler:
                    try:
                        old_handler(evt)
                    except Exception:
                        pass
                _resize_panel(evt)
            win.resizeEvent = _route_resize  # type: ignore[method-assign]
        _resize_panel()

    # ────────────────────────────────────────────────────────────────────────────

    def _do_interrupt(self):
        if self.on_interrupt:
            self.on_interrupt()

    def _toggle_mute(self):
        self._muted = not self._muted
        self.hud.muted = self._muted
        self._style_mute_btn()
        if self._muted:
            self._apply_state("MUTED")
            self._log.append_log("SYS: Microphone muted.")
        else:
            self._apply_state("LISTENING")
            self._log.append_log("SYS: Microphone active.")

    def _style_mute_btn(self):
        if self._muted:
            self._mute_btn.setText("🔇  MICROPHONE MUTED")
            self._mute_btn.setStyleSheet(f"""
                QPushButton {{
                    background: #140006; color: {C.MUTED_C};
                    border: 1px solid {C.MUTED_C}; border-radius: 3px;
                }}
            """)
        else:
            self._mute_btn.setText("🎙  MICROPHONE ACTIVE")
            self._mute_btn.setStyleSheet(f"""
                QPushButton {{
                    background: #00140a; color: {C.GREEN};
                    border: 1px solid {C.GREEN}; border-radius: 3px;
                }}
                QPushButton:hover {{ background: #001f10; }}
            """)

    def _send(self):
        txt = self._input.text().strip()
        if not txt: return
        self._input.clear()
        self._log.append_log(f"You: {txt}")
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(txt,), daemon=True).start()

    def _apply_state(self, state: str):
        self.hud.state    = state
        self.hud.speaking = (state == "SPEAKING")
        log = getattr(self, "_log", None)
        if log is not None:
            log.set_speaking(state == "SPEAKING")

        # Durante a reprodução de voz, a HUD deixa de animar e de coletar
        # métricas no modo essencial. Isso libera o thread Qt para o áudio.
        if not _ESSENTIAL_MODE:
            return
        metric_timer = getattr(self, "_metric_tmr", None)
        hud_timer = getattr(getattr(self, "hud", None), "_tmr", None)
        if state == "SPEAKING":
            if metric_timer is not None:
                metric_timer.stop()
            if hud_timer is not None:
                hud_timer.stop()
                hud_timer.start(_HUD_SPEAKING_INTERVAL_MS)
        elif not self.isMinimized():
            if self._runtime_policy_pending is not None:
                pending = self._runtime_policy_pending
                self._runtime_policy_pending = None
                self._apply_runtime_policy(pending)
            if metric_timer is not None and not metric_timer.isActive():
                metric_timer.start(_METRIC_INTERVAL_MS)
            if hud_timer is not None and not hud_timer.isActive() and not self._runtime_visual_paused:
                hud_timer.start(_ANIMATION_INTERVAL_MS)

    def _check_config(self) -> bool:
        if not API_FILE.exists():
            return False
        try:
            return _config_ready(json.loads(API_FILE.read_text(encoding="utf-8")))
        except Exception:
            return False

    def _show_approval(self, text: str, timeout_ms: int, future: concurrent.futures.Future) -> None:
        """Diálogo de aprovação humana; padrão é Negar e expira negando."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(f"{self._assistant_name} pede aprovação")
        box.setText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        box.setEscapeButton(QMessageBox.StandardButton.No)
        approve_button = box.button(QMessageBox.StandardButton.Yes)
        approve_button.setText("Aprovar")
        box.button(QMessageBox.StandardButton.No).setText("Negar")
        box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        expire = QTimer(box)
        expire.setSingleShot(True)
        expire.timeout.connect(box.reject)
        expire.start(max(1000, int(timeout_ms)))
        # Respondido no celular (ou expirado lá): fecha o diálogo daqui.
        watch = QTimer(box)
        watch.timeout.connect(lambda: box.reject() if future.done() else None)
        watch.start(300)
        box.exec()
        # exec() devolve int no PyQt6; o botão clicado é a fonte confiável (expirar = nenhum).
        if not future.done():
            try:
                future.set_result(box.clickedButton() is approve_button)
            except concurrent.futures.InvalidStateError:
                pass  # o celular respondeu no mesmo instante

    def _show_setup(self):
        ov = SetupOverlay(self.centralWidget())
        cw = self.centralWidget()
        ow, oh = 460, 390
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.done.connect(self._on_setup_done)
        ov.show()
        self._overlay = ov

    def _on_setup_done(self, key: str, os_name: str):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        # Merge instead of replacing the file: preserve provider, model,
        # feature flags and user preferences from the example/current config.
        data = _merge_setup_config(_read_full_config(), key, os_name)
        API_FILE.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
        from core.secret_store import migrate_file_secrets
        moved = migrate_file_secrets(Path(API_FILE))
        if moved["moved"]:
            self._log.append_log("SYS: chave guardada no Gerenciador de Credenciais do Windows.")
        self._ready = True
        if self._overlay:
            self._overlay.hide()
            self._overlay = None
        self._apply_state("LISTENING")
        self._assistant_name = _read_full_config().get("assistant_name", "Rafael") or "Rafael"
        self._log.append_log(f"SYS: Initialised. OS={os_name.upper()}. {self._assistant_name} online.")

class _RootShim:
    def __init__(self, app: QApplication):
        self._app = app
    def mainloop(self):
        self._app.exec()
    def protocol(self, *_):
        pass


class JarvisUI:
    on_tuning = None  # o main registra aqui o que fazer quando o modo de energia muda

    def apply_prefs(self) -> None:
        """Reaplica tema e ajustes (HUD, menu lateral e ilha) depois de uma mudança por frase."""
        self._win._shell.restyle()
        self._win._apply_prefs()

    def __init__(self, face_path: str, size=None):
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setStyle("Fusion")
        self._win = MainWindow(face_path)
        self._mascot = None
        # HUD mascote (padrão): avatar pequeno + balão. "hud": "full" volta à janela grande.
        # Sem configuração pronta, a janela grande aparece para o assistente de configuração.
        # Com a ilha ligada (padrão) ela é a única coisa na tela: sem avatar no canto e sem janela grande até você abrir.
        self._island = None
        island_on = self._win._ready and _read_full_config().get("island", True) is not False
        if island_on:
            self._start_island()
        elif str(_read_full_config().get("hud", "mascot")).strip().lower() == "mascot" and self._win._ready:
            self._start_mascot()
        else:
            self._win.show()
        self.root = _RootShim(self._app)

    def _start_island(self) -> None:
        """Painelzinho flutuante no topo da tela (música, hora, falar com o Rafael, equipe)."""
        from ui_island import Island

        win = self._win

        def send(text: str) -> None:
            if win.on_text_command:
                threading.Thread(target=win.on_text_command, args=(text,), daemon=True).start()

        def open_panel() -> None:
            win.show()
            win.raise_()
            win.activateWindow()

        self._app.setQuitOnLastWindowClosed(False)  # fechar o painel grande não encerra o Rafael
        self._island = Island(
            win._assistant_name, on_send=send, on_open_panel=open_panel, on_toggle_mute=win._toggle_mute, on_quit=self._app.quit,
            on_stop=lambda: getattr(self, "on_stop", lambda: None)(),
            on_files=win._drop_zone._set_files,
            list_goals=lambda: getattr(self, "on_goals", lambda: [])(),
            cancel_goal=lambda gid: getattr(self, "on_cancel_goal", lambda _g: False)(gid),
        )
        win._prefs_listeners.append(self._island.apply_prefs)
        self._island.on_tuning = lambda tuning: (self.on_tuning or (lambda _t: None))(tuning)  # modo de energia mudou: o main ajusta os vigias
        win._log_sig.connect(self._island.on_log)
        win._state_sig.connect(self._island.on_state)
        self._island.show()

    def _start_mascot(self) -> None:
        from ui_mascot import MascotWidget

        win = self._win

        def send(text: str) -> None:
            win._input.setText(text)
            win._send()

        def open_panel() -> None:
            win.show()
            win.raise_()
            win.activateWindow()

        self._app.setQuitOnLastWindowClosed(False)  # fechar o painel não encerra o mascote
        self._mascot = MascotWidget(
            win._assistant_name, on_send=send, on_files=win._drop_zone._set_files,
            on_open_panel=open_panel, on_toggle_mute=win._toggle_mute, on_quit=self._app.quit,
            on_stop=lambda: getattr(self, "on_stop", lambda: None)(),
        )
        win._log_sig.connect(self._mascot.on_log)
        win._mascot_ref = self._mascot
        win._state_sig.connect(self._mascot.on_state)
        self._mascot.show()

    @property
    def muted(self) -> bool:
        return self._win._muted

    def start_approval(self, text: str, timeout_s: float, future: concurrent.futures.Future) -> None:
        """Abre o diálogo sem bloquear; quem responder primeiro (PC/celular) resolve o future."""
        self._win._approval_sig.emit(str(text), int(timeout_s * 1000), future)

    def ask_approval(self, text: str, timeout_s: float = 60.0) -> bool:
        """Pergunta à pessoa na tela; bloqueia a thread chamadora (nunca a da UI).

        Sem resposta no prazo, a resposta é não.
        """
        if threading.current_thread() is threading.main_thread():
            raise RuntimeError("ask_approval não pode rodar na thread da interface")
        future: concurrent.futures.Future = concurrent.futures.Future()
        self._win._approval_sig.emit(str(text), int(timeout_s * 1000), future)
        try:
            return bool(future.result(timeout=timeout_s + 5))
        except concurrent.futures.TimeoutError:
            return False

    @muted.setter
    def muted(self, v: bool):
        if v != self._win._muted:
            self._win._toggle_mute()

    @property
    def current_file(self) -> str | None:
        return self._win._drop_zone.current_file()

    @property
    def current_files(self) -> list[str]:
        return self._win._drop_zone.current_files()

    def connect_file_selected(self, callback) -> None:
        """Connect a lightweight callback for one or many selected local files."""
        self._win._drop_zone.files_selected.connect(callback)

    @property
    def on_text_command(self):
        return self._win.on_text_command

    @on_text_command.setter
    def on_text_command(self, cb):
        self._win.on_text_command = cb

    @property
    def on_remote_clicked(self):
        return self._win.on_remote_clicked

    @on_remote_clicked.setter
    def on_remote_clicked(self, cb):
        self._win.on_remote_clicked = cb

    @property
    def on_interrupt(self):
        return self._win.on_interrupt

    @on_interrupt.setter
    def on_interrupt(self, cb):
        self._win.on_interrupt = cb

    def notify_phone_connected(self) -> None:
        self._win.notify_phone_connected()

    def show_quick_notepad(self, action: str = "open", text: str = "") -> None:
        self._win.show_quick_notepad(action, text)

    def show_route_map(self, title: str, url: str, summary: str = "") -> None:
        self._win.show_route_map(title, url, summary)

    def set_state(self, state: str):
        self._win._state_sig.emit(state)

    def write_log(self, text: str):
        self._win._log_sig.emit(text)

    def notify(self, title: str, text: str) -> None:
        """Thread-safe: aviso na bandeja (segundo plano) ou no balão."""
        self._win._toast_sig.emit(str(title)[:60], str(text)[:240])

    def start_background(self) -> bool:
        """Abre escondido na bandeja, mas só se a configuração inicial já foi feita."""
        if not self._win._ready:
            return False
        self._win.set_background_mode(True)
        return True

    def wait_for_api_key(self):
        while not self._win._ready:
            time.sleep(0.1)

    def show_content(self, title: str, text: str):
        """Thread-safe: display content in the panel below the HUD."""
        self._win._content_sig.emit(title[:48], text[:4000])

    def prompt_reconfig(self):
        """Thread-safe: show the API key setup overlay (e.g. after an auth error)."""
        self._win._ready = False
        self._win._reconfig_sig.emit()

    def show_camera_frame(self, img_bytes: bytes):
        """Thread-safe: show a webcam frame in the small overlay (screen captures)."""
        self._win._camera_sig.emit(img_bytes)

    def start_camera_stream(self) -> None:
        """Thread-safe: start live camera feed in the full HUD area."""
        self._win.start_camera_stream()

    def stop_camera_stream(self) -> None:
        """Thread-safe: stop the live camera feed."""
        self._win.stop_camera_stream()

    @property
    def assistant_name(self) -> str:
        return self._win._assistant_name

    def start_speaking(self):
        self.set_state("SPEAKING")

    def stop_speaking(self):
        if not self.muted:
            self.set_state("LISTENING")
