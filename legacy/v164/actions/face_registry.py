"""Local, lightweight face enrollment and recognition.

This module deliberately keeps face samples on the user's computer. It stores
normalized grayscale vectors rather than photographs and uses OpenCV's bundled
Haar cascade for detection, avoiding a large neural-network download.

It is a convenience feature, not a security/authentication system. Lighting,
angle and camera quality affect recognition accuracy.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

try:
    import cv2
except ImportError:  # Installed by start_mark.bat on the user's PC.
    cv2 = None
import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
REGISTRY_PATH = BASE_DIR / "memory" / "face_registry.json"
_CASCADE_FILENAME = "haarcascade_frontalface_default.xml"
# Some minimal or broken OpenCV installations expose the module but not
# ``data``/``CascadeClassifier``. Resolve the path lazily instead of failing
# while importing the assistant.
CASCADE_PATH = ""
if cv2 is not None:
    try:
        _haarcascades = getattr(getattr(cv2, "data", None), "haarcascades", "")
        if _haarcascades:
            CASCADE_PATH = str(Path(_haarcascades) / _CASCADE_FILENAME)
    except Exception:
        CASCADE_PATH = ""
FACE_SIZE = (64, 64)
MIN_FACE_SIZE = (60, 60)
DEFAULT_THRESHOLD = 0.70
_DETECTOR = None
_REGISTRY_CACHE: dict[str, Any] | None = None
_REGISTRY_MTIME_NS: int | None = None


def _require_cv2() -> None:
    """Validate the small OpenCV surface used by this module on demand.

    ``import cv2`` can succeed with a partial, conflicting, or corrupted
    installation. Checking the required symbols here keeps the UI and text
    assistant alive while reporting the origin and a repair command. This
    function is called only when the camera feature is requested.
    """
    if cv2 is None:
        raise RuntimeError(
            "OpenCV não está instalado. No Windows, feche o Rafael e execute "
            "set RAFAEL_REPAIR_VISION=1 && start_mark.bat; ou instale pelo perfil Full."
        )
    required = ("CascadeClassifier", "VideoCapture", "cvtColor", "resize", "equalizeHist")
    missing = [name for name in required if not callable(getattr(cv2, name, None))]
    if missing:
        names = ", ".join(missing)
        origin = str(getattr(cv2, "__file__", "origem desconhecida") or "origem desconhecida")
        origin_hint = " Verifique também se não existe um arquivo local chamado cv2.py ou uma pasta cv2 no projeto."
        raise RuntimeError(
            "A instalação do OpenCV está incompleta ou é o pacote errado "
            f"(faltando: {names}; origem: {origin}). "
            "Repare com set RAFAEL_REPAIR_VISION=1 && start_mark.bat."
            f"{origin_hint}"
        )
    if not CASCADE_PATH:
        # ``cv2.data`` is normally available, but resolve a standard wheel
        # layout as a fallback for minimal builds that omit that attribute.
        package_dir = Path(getattr(cv2, "__file__", "")).resolve().parent
        candidates = (
            package_dir / "data" / _CASCADE_FILENAME,
            package_dir.parent / "data" / _CASCADE_FILENAME,
        )
        for candidate in candidates:
            if candidate.is_file():
                globals()["CASCADE_PATH"] = str(candidate)
                break
    if not CASCADE_PATH or not Path(CASCADE_PATH).is_file():
        raise RuntimeError(
            "O detector Haar do OpenCV não foi encontrado. "
            "Reinstale opencv-python pelo perfil Full/vision."
        )


def _load_registry() -> dict[str, Any]:
    global _REGISTRY_CACHE, _REGISTRY_MTIME_NS
    if not REGISTRY_PATH.exists():
        _REGISTRY_CACHE = {"version": 1, "people": {}}
        _REGISTRY_MTIME_NS = None
        return _REGISTRY_CACHE
    try:
        mtime_ns = REGISTRY_PATH.stat().st_mtime_ns
        if _REGISTRY_CACHE is not None and _REGISTRY_MTIME_NS == mtime_ns:
            return _REGISTRY_CACHE
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("invalid registry")
        data.setdefault("version", 1)
        data.setdefault("people", {})
        _REGISTRY_CACHE = data
        _REGISTRY_MTIME_NS = mtime_ns
        return data
    except Exception as exc:
        print(f"[Face] Registry could not be loaded: {exc}")
        return {"version": 1, "people": {}}


def _save_registry(data: dict[str, Any]) -> None:
    global _REGISTRY_CACHE, _REGISTRY_MTIME_NS
    REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = REGISTRY_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(REGISTRY_PATH)
    _REGISTRY_CACHE = data
    _REGISTRY_MTIME_NS = REGISTRY_PATH.stat().st_mtime_ns


def _detector() -> cv2.CascadeClassifier:
    global _DETECTOR
    _require_cv2()
    if _DETECTOR is None:
        try:
            detector = cv2.CascadeClassifier(CASCADE_PATH)
            if detector is None or detector.empty():
                raise ValueError("cascade returned empty")
            _DETECTOR = detector
        except Exception as exc:
            _DETECTOR = None
            raise RuntimeError(
                "Não foi possível inicializar o detector facial do OpenCV. "
                "Reinstale o perfil Full/vision."
            ) from exc
    return _DETECTOR


def _embedding(gray: np.ndarray, box: tuple[int, int, int, int]) -> list[float]:
    x, y, w, h = box
    crop = gray[max(0, y):y + h, max(0, x):x + w]
    if crop.size == 0:
        raise ValueError("empty face crop")
    crop = cv2.resize(crop, FACE_SIZE, interpolation=cv2.INTER_AREA)
    crop = cv2.equalizeHist(crop).astype(np.float32) / 255.0
    vector = crop.reshape(-1)
    vector -= float(vector.mean())
    norm = float(np.linalg.norm(vector)) or 1.0
    return (vector / norm).round(6).tolist()


def _faces(frame: np.ndarray) -> list[tuple[int, int, int, int]]:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    found = _detector().detectMultiScale(
        gray,
        scaleFactor=1.08,
        minNeighbors=4,
        minSize=MIN_FACE_SIZE,
    )
    # Prefer larger, frontal candidates and avoid noisy tiny detections.
    boxes = [tuple(map(int, box)) for box in found if int(box[2]) >= MIN_FACE_SIZE[0] and int(box[3]) >= MIN_FACE_SIZE[1]]
    return sorted(boxes, key=lambda box: box[2] * box[3], reverse=True)


def list_people() -> dict[str, Any]:
    people = _load_registry().get("people", {})
    return {"count": len(people), "people": sorted(people.keys())}


def delete_person(name: str) -> dict[str, Any]:
    name = (name or "").strip()
    data = _load_registry()
    if name not in data["people"]:
        return {"ok": False, "message": f"Pessoa não cadastrada: {name}"}
    del data["people"][name]
    _save_registry(data)
    return {"ok": True, "message": f"Cadastro removido: {name}"}


def enroll_person(name: str, camera_index: int = 0, samples: int = 5) -> dict[str, Any]:
    _require_cv2()
    name = (name or "").strip()
    if not name:
        return {"ok": False, "message": "Informe um nome para o cadastro."}
    samples = max(3, min(int(samples or 5), 12))
    cap = cv2.VideoCapture(int(camera_index), cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else 0)
    if not cap.isOpened():
        return {"ok": False, "message": f"Não foi possível abrir a câmera {camera_index}."}

    detector = _detector()
    vectors: list[list[float]] = []
    deadline = time.time() + 30
    try:
        while len(vectors) < samples and time.time() < deadline:
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            found = detector.detectMultiScale(gray, 1.08, 4, minSize=MIN_FACE_SIZE)
            if len(found) != 1:
                time.sleep(0.08)
                continue
            vectors.append(_embedding(gray, tuple(map(int, found[0]))))
            time.sleep(0.25)
    finally:
        cap.release()

    if len(vectors) < 3:
        return {"ok": False, "message": "Não consegui capturar três amostras válidas. Melhore a iluminação e olhe para a câmera."}

    data = _load_registry()
    data["people"][name] = {
        "samples": vectors,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    _save_registry(data)
    return {"ok": True, "message": f"{name} cadastrado(a) localmente com {len(vectors)} amostras."}


def recognize_frame(frame: np.ndarray, threshold: float = DEFAULT_THRESHOLD) -> list[dict[str, Any]]:
    data = _load_registry()
    people = data.get("people", {})
    if not people:
        return []
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    results: list[dict[str, Any]] = []
    for box in _faces(frame):
        current = np.asarray(_embedding(gray, box), dtype=np.float32)
        best_name = "desconhecido"
        best_score = -1.0
        for name, record in people.items():
            for sample in record.get("samples", []):
                known = np.asarray(sample, dtype=np.float32)
                score = float(np.dot(current, known) / ((np.linalg.norm(current) * np.linalg.norm(known)) or 1.0))
                if score > best_score:
                    best_name, best_score = name, score
        if best_score < threshold:
            best_name = "desconhecido"
        results.append({
            "name": best_name,
            "confidence": round(max(0.0, min(1.0, best_score)), 3),
            "box": list(box),
        })
    return results


def recognize_camera(camera_index: int = 0) -> dict[str, Any]:
    _require_cv2()
    registered = list_people()
    if registered["count"] == 0:
        return {"ok": True, "matches": [], "faces_detected": 0, "registered_count": 0, "message": "Nenhuma pessoa cadastrada. Cadastre uma pessoa antes de reconhecer."}
    cap = cv2.VideoCapture(int(camera_index), cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") else 0)
    if not cap.isOpened():
        return {"ok": False, "message": f"Não foi possível abrir a câmera {camera_index}. Verifique a permissão da câmera."}
    try:
        for _ in range(3):
            cap.read()
        ok, frame = cap.read()
        if not ok or frame is None:
            return {"ok": False, "message": "A câmera não retornou uma imagem. Verifique se outro programa está usando a câmera."}
        matches = recognize_frame(frame)
        named = [match for match in matches if match["name"] != "desconhecido"]
        message = "Nenhum rosto detectado; melhore a iluminação e aproxime-se." if not matches else (f"{len(named)} pessoa(s) reconhecida(s)." if named else "Rosto detectado, mas sem correspondência suficiente no cadastro.")
        return {"ok": True, "matches": matches, "faces_detected": len(matches), "registered_count": registered["count"], "message": message}
    finally:
        cap.release()
