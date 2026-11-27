"""Pipeline local e leve para análise e criação de imagens e vídeos.

O modo local não depende de modelos grandes nem envia arquivos para a rede. Ele
cria imagens visuais determinísticas a partir de um prompt e vídeos MP4/AVI a
partir dessas imagens ou de imagens fornecidas pelo usuário, usando uma
animação Ken Burns simples. Geração fotorrealista por IA exige um provedor
externo configurado separadamente e não é ativada implicitamente.
"""
from __future__ import annotations

import hashlib
import textwrap
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont, ImageOps

try:  # OpenCV é opcional no perfil Lite.
    import cv2
except Exception:  # pragma: no cover - depende da instalação local.
    cv2 = None

SUPPORTED_IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
SUPPORTED_VIDEOS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
_OUTPUT_IMAGE_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP", ".bmp": "BMP"}
_MAX_IMAGE_PIXELS = 4_000_000
_MAX_VIDEO_FRAMES = 1_440


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _prompt_digest(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8", "replace")).hexdigest()[:10]


def _number(value, default, minimum, maximum, cast=float):
    try:
        result = cast(value)
    except (TypeError, ValueError):
        result = cast(default)
    return max(minimum, min(maximum, result))


def _default_output(prompt: str, extension: str) -> Path:
    suffix = extension if extension.startswith(".") else f".{extension}"
    return Path("memory") / "media" / "generated" / f"rafael_{_prompt_digest(prompt)}{suffix}"


def _check_destination(destination: Path, overwrite: bool, confirmed: bool) -> dict | None:
    if destination.exists() and not overwrite:
        return {"ok": False, "message": f"O arquivo já existe; use outro caminho ou confirme overwrite: {destination}"}
    if destination.exists() and overwrite and not confirmed:
        return {"ok": False, "message": "Sobrescrever um arquivo de mídia exige confirmed=true após confirmação explícita."}
    return None


def _gradient_image(width: int, height: int, prompt: str, title: str, subtitle: str) -> Image.Image:
    """Renderiza uma arte local determinística sem depender de um modelo pesado."""
    digest = hashlib.sha256(prompt.encode("utf-8", "replace")).digest()
    first = (24 + digest[0] % 80, 36 + digest[1] % 80, 72 + digest[2] % 100)
    second = (80 + digest[3] % 100, 24 + digest[4] % 80, 48 + digest[5] % 100)
    image = Image.new("RGB", (width, height), first)
    pixels = image.load()
    for y in range(height):
        ratio = y / max(1, height - 1)
        row_color = tuple(int(first[i] * (1 - ratio) + second[i] * ratio) for i in range(3))
        for x in range(width):
            pixels[x, y] = row_color

    draw = ImageDraw.Draw(image, "RGBA")
    glow_size = max(80, min(width, height) // 2)
    draw.ellipse((width - glow_size, -glow_size // 3, width + glow_size // 2, glow_size), fill=(255, 190, 110, 38))
    draw.ellipse((-glow_size // 2, height - glow_size // 2, glow_size, height + glow_size // 2), fill=(80, 210, 255, 28))

    margin = max(24, min(width, height) // 16)
    panel_top = max(height - max(190, height // 3), margin)
    draw.rounded_rectangle((margin, panel_top, width - margin, height - margin), radius=20, fill=(8, 12, 24, 190), outline=(255, 255, 255, 85), width=2)
    font = ImageFont.load_default()
    small = ImageFont.load_default()
    draw.text((margin + 20, margin + 12), "RAFAEL • MÍDIA LOCAL", fill=(210, 235, 255, 235), font=small)

    clean_prompt = " ".join(prompt.split()) or "Composição visual criada localmente"
    wrapped = textwrap.wrap(clean_prompt, width=max(28, width // 12))[:5]
    draw.multiline_text((margin + 20, panel_top + 22), "\n".join(wrapped), fill=(255, 255, 255, 245), font=font, spacing=5)
    if title:
        draw.text((margin + 20, height - margin - 38), title[:100], fill=(150, 220, 255, 235), font=small)
    if subtitle:
        draw.text((width // 2, height - margin - 38), subtitle[:100], fill=(225, 225, 225, 210), font=small, anchor="ra")
    return image


def analyze_media(path: str, sample_seconds: float = 2.0) -> dict:
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        return {"ok": False, "message": f"Arquivo não encontrado: {file_path}"}
    suffix = file_path.suffix.lower()
    base = {"ok": True, "path": str(file_path), "name": file_path.name, "size_bytes": file_path.stat().st_size, "sha256_prefix": _digest(file_path)}
    if suffix in SUPPORTED_IMAGES:
        try:
            with Image.open(file_path) as image:
                base.update({"kind": "image", "format": image.format, "width": image.width, "height": image.height, "mode": image.mode, "frames": getattr(image, "n_frames", 1)})
            return base
        except Exception as exc:
            return {"ok": False, "message": f"Não foi possível ler a imagem: {exc}"}
    if suffix in SUPPORTED_VIDEOS:
        if cv2 is None:
            return {"ok": False, "message": "Análise de vídeo indisponível no perfil atual: instale o extra de visão ou use uma imagem."}
        capture = cv2.VideoCapture(str(file_path))
        if not capture.isOpened():
            return {"ok": False, "message": "Não foi possível abrir o vídeo com o OpenCV."}
        fps = capture.get(cv2.CAP_PROP_FPS) or 0
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        duration = frame_count / fps if fps else 0
        step = max(1, int((_number(sample_seconds, 2.0, 0.25, 30.0) * fps)))
        samples = []
        index = 0
        try:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                if index % step == 0:
                    samples.append({"second": round(index / fps, 2) if fps else None, "mean_brightness": round(float(frame.mean()), 2)})
                index += 1
                if len(samples) >= 120:
                    break
        finally:
            capture.release()
        base.update({"kind": "video", "fps": round(fps, 3), "frame_count": frame_count, "duration_seconds": round(duration, 2), "width": width, "height": height, "sample_count": len(samples), "samples": samples})
        return base
    return {"ok": False, "message": f"Formato não suportado: {suffix}"}


def create_image(
    prompt: str,
    output_path: str = "",
    width: int = 1280,
    height: int = 720,
    title: str = "",
    subtitle: str = "",
    overwrite: bool = False,
    confirmed: bool = False,
) -> dict:
    """Cria uma imagem local leve, adequada para cards, fundos e conceitos visuais."""
    prompt = str(prompt or "").strip()[:800]
    width = int(_number(width, 1280, 320, 1920, int))
    height = int(_number(height, 720, 240, 1080, int))
    if width * height > _MAX_IMAGE_PIXELS:
        height = max(240, min(height, _MAX_IMAGE_PIXELS // width))
    destination = Path(output_path).expanduser() if str(output_path).strip() else _default_output(prompt, ".png")
    if destination.suffix.lower() not in _OUTPUT_IMAGE_FORMATS:
        return {"ok": False, "message": "Use uma saída .png, .jpg, .jpeg, .webp ou .bmp."}
    blocked = _check_destination(destination, overwrite, confirmed)
    if blocked:
        return blocked
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        image = _gradient_image(width, height, prompt, title, subtitle)
        image.save(destination, format=_OUTPUT_IMAGE_FORMATS[destination.suffix.lower()], quality=90, optimize=True)
        return {"ok": True, "output": str(destination), "width": width, "height": height, "mode": "local", "message": "Imagem criada localmente sem enviar o prompt ou o arquivo para a rede."}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao criar a imagem: {exc}"}


def _load_video_images(image_paths: Iterable[str], prompt: str, width: int, height: int) -> list[Image.Image]:
    loaded: list[Image.Image] = []
    for raw_path in image_paths:
        source = Path(str(raw_path)).expanduser()
        if not source.is_file() or source.suffix.lower() not in SUPPORTED_IMAGES:
            raise ValueError(f"Imagem de entrada inválida ou ausente: {source}")
        with Image.open(source) as image:
            loaded.append(ImageOps.exif_transpose(image).convert("RGB").copy())
    if loaded:
        return loaded
    return [_gradient_image(width, height, prompt, "Vídeo local", "Rafael")]


def _video_frame(image: Image.Image, width: int, height: int, progress: float) -> Image.Image:
    target_ratio = width / height
    source = image.convert("RGB")
    source_ratio = source.width / max(1, source.height)
    if source_ratio > target_ratio:
        crop_height = source.height
        crop_width = int(crop_height * target_ratio)
    else:
        crop_width = source.width
        crop_height = int(crop_width / target_ratio)
    zoom = 1.0 + 0.06 * progress
    crop_width = max(2, int(crop_width / zoom))
    crop_height = max(2, int(crop_height / zoom))
    max_left = max(0, source.width - crop_width)
    max_top = max(0, source.height - crop_height)
    left = int(max_left * (0.25 + 0.5 * progress))
    top = int(max_top * (0.7 - 0.4 * progress))
    cropped = source.crop((left, top, left + crop_width, top + crop_height))
    return cropped.resize((width, height), Image.Resampling.LANCZOS)


def create_video(
    prompt: str = "",
    output_path: str = "",
    image_paths: Iterable[str] | None = None,
    seconds: float = 5.0,
    fps: int = 12,
    width: int = 1280,
    height: int = 720,
    overwrite: bool = False,
    confirmed: bool = False,
) -> dict:
    """Cria um vídeo local MP4/AVI com imagens e movimento suave, sem executar código."""
    if cv2 is None:
        return {"ok": False, "message": "Criação de vídeo indisponível no perfil atual: instale o extra de visão com OpenCV."}
    prompt = str(prompt or "").strip()[:800]
    fps = int(_number(fps, 12, 6, 24, int))
    seconds = float(_number(seconds, 5.0, 1.0, 60.0))
    width = int(_number(width, 1280, 320, 1280, int))
    height = int(_number(height, 720, 240, 720, int))
    frame_count = min(_MAX_VIDEO_FRAMES, max(1, int(round(seconds * fps))))
    destination = Path(output_path).expanduser() if str(output_path).strip() else _default_output(prompt, ".mp4")
    if destination.suffix.lower() not in {".mp4", ".avi", ".mov"}:
        return {"ok": False, "message": "Use uma saída .mp4, .avi ou .mov."}
    blocked = _check_destination(destination, overwrite, confirmed)
    if blocked:
        return blocked
    try:
        images = _load_video_images(image_paths or [], prompt, width, height)
    except Exception as exc:
        return {"ok": False, "message": str(exc)}

    try:
        import numpy as np

        destination.parent.mkdir(parents=True, exist_ok=True)
        codec = cv2.VideoWriter_fourcc(*("MJPG" if destination.suffix.lower() == ".avi" else "mp4v"))
        writer = cv2.VideoWriter(str(destination), codec, float(fps), (width, height))
        if not writer.isOpened():
            return {"ok": False, "message": "O codec de vídeo não pôde ser aberto nesta máquina; tente uma saída .avi ou instale o extra de visão."}
        try:
            for frame_index in range(frame_count):
                progress = frame_index / max(1, frame_count - 1)
                image_index = min(len(images) - 1, int(progress * len(images)))
                frame = _video_frame(images[image_index], width, height, progress)
                writer.write(cv2.cvtColor(np.asarray(frame), cv2.COLOR_RGB2BGR))
        finally:
            writer.release()
        if not destination.is_file() or destination.stat().st_size == 0:
            return {"ok": False, "message": "O arquivo de vídeo não foi criado corretamente."}
        return {"ok": True, "output": str(destination), "frames": frame_count, "fps": fps, "duration_seconds": round(frame_count / fps, 2), "width": width, "height": height, "source_count": len(images), "mode": "local", "message": "Vídeo criado localmente sem enviar imagens ou prompts para a rede."}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao criar o vídeo: {exc}"}


def create_thumbnail(input_path: str, output_path: str, max_size: int = 1280) -> dict:
    source = Path(input_path).expanduser()
    destination = Path(output_path).expanduser()
    try:
        with Image.open(source) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.convert("RGB").save(destination, quality=88, optimize=True)
        return {"ok": True, "output": str(destination), "message": "Miniatura criada localmente."}
    except Exception as exc:
        return {"ok": False, "message": f"Falha ao criar miniatura: {exc}"}


def extract_video_frame(input_path: str, output_path: str, second: float = 0.0) -> dict:
    if cv2 is None:
        return {"ok": False, "message": "Extração de quadro indisponível no perfil atual: instale o extra de visão."}
    source = Path(input_path).expanduser()
    destination = Path(output_path).expanduser()
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        return {"ok": False, "message": "Não foi possível abrir o vídeo."}
    capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(second)) * 1000)
    ok, frame = capture.read()
    capture.release()
    if not ok:
        return {"ok": False, "message": "Não foi possível obter um quadro nessa posição."}
    destination.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(destination), frame)
    return {"ok": True, "output": str(destination), "message": "Quadro extraído localmente."}
