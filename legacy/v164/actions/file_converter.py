"""Lightweight universal file conversion helpers for Rafael.

Conversions are local-first and optional-dependency driven. Originals are never
removed; output files are created beside the source unless an explicit output
folder is supplied.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable


IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "bmp", "tiff", "gif", "ico"}
TEXT_EXTS = {"txt", "md", "rst", "log", "csv", "tsv"}
ARCHIVE_EXTS = {"zip", "tar", "gz", "bz2", "xz", "7z", "rar"}


def _out(src: Path, target_ext: str, params: dict) -> Path:
    target_ext = "." + target_ext.lstrip(".").lower()
    folder = Path(params.get("output_dir") or src.parent)
    folder.mkdir(parents=True, exist_ok=True)
    stem = src.stem
    suffix = params.get("suffix", "converted")
    name = f"{stem}_{suffix}{target_ext}"
    candidate = folder / name
    n = 2
    while candidate.exists():
        candidate = folder / f"{stem}_{suffix}_{n}{target_ext}"
        n += 1
    return candidate


def _run(cmd: list[str], timeout: int = 600) -> tuple[bool, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, (p.stderr or p.stdout or "").strip()
    except FileNotFoundError:
        return False, f"programa não encontrado: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return False, "tempo limite excedido"
    except Exception as exc:
        return False, str(exc)


def _7z() -> str | None:
    candidates = [shutil.which("7z"), shutil.which("7zz")]
    if __import__("os").name == "nt":
        for root in (__import__("os").environ.get("ProgramFiles", ""), __import__("os").environ.get("ProgramW6432", ""), __import__("os").environ.get("ProgramFiles(x86)", "")):
            if root:
                candidates.append(str(Path(root) / "7-Zip" / "7z.exe"))
    return next((str(p) for p in candidates if p and Path(p).is_file()), None)


def _libreoffice() -> str | None:
    candidates = [shutil.which("libreoffice"), shutil.which("soffice")]
    if __import__("os").name == "nt":
        for base in (__import__("os").environ.get("ProgramFiles", ""), __import__("os").environ.get("ProgramFiles(x86)", "")):
            if base:
                candidates.append(str(Path(base) / "LibreOffice" / "program" / "soffice.exe"))
    return next((str(p) for p in candidates if p and Path(p).is_file()), None)


def convert_file(path: str | Path, target_format: str, params: dict | None = None) -> str:
    params = dict(params or {})
    src = Path(path).expanduser().resolve()
    if not src.is_file():
        return f"Arquivo não encontrado: {src}"
    target = target_format.lower().lstrip(".")
    ext = src.suffix.lower().lstrip(".")
    if not target:
        return "Informe o formato de destino."
    if target == ext:
        return f"O arquivo já está no formato {target.upper()}: {src.name}"

    # Images
    if ext in IMAGE_EXTS and target in IMAGE_EXTS:
        try:
            from PIL import Image
            out = _out(src, target, params)
            img = Image.open(src)
            if target in {"jpg", "jpeg"}:
                if img.mode not in {"RGB", "L"}:
                    img = img.convert("RGB")
                img.save(out, "JPEG", quality=int(params.get("quality", 92)), optimize=True)
            else:
                img.save(out, target.upper())
            return f"Convertido: {src.name} → {out.name}"
        except ImportError:
            return "Pillow não está instalado."
        except Exception as exc:
            return f"Falha ao converter imagem: {exc}"

    # Text/CSV/TSV
    if ext in TEXT_EXTS and target == "pdf":
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
            from reportlab.lib.units import mm
            out = _out(src, "pdf", params)
            c = canvas.Canvas(str(out), pagesize=A4)
            width, height = A4
            x, y = 18 * mm, height - 18 * mm
            line_h = 4.5 * mm
            for raw in src.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw[:120]
                c.drawString(x, y, line)
                y -= line_h
                if y < 18 * mm:
                    c.showPage(); y = height - 18 * mm
            c.save()
            return f"Convertido para PDF: {out.name}"
        except ImportError:
            return "ReportLab não está instalado."
        except Exception as exc:
            return f"Falha ao gerar PDF: {exc}"

    if ext in TEXT_EXTS and target in {"txt", "md", "csv"}:
        out = _out(src, target, params)
        if target == ext:
            shutil.copy2(src, out)
        elif target == "txt":
            out.write_text(src.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        else:
            # Safe plain-text conversion for non-tabular text.
            out.write_text(src.read_text(encoding="utf-8", errors="replace"), encoding="utf-8")
        return f"Convertido: {out.name}"

    # Excel/CSV/ODS
    if ext in {"xlsx", "xls", "ods", "csv", "tsv"} and target in {"xlsx", "csv", "json", "ods"}:
        try:
            import pandas as pd
            if ext == "csv":
                df = pd.read_csv(src)
            elif ext == "tsv":
                df = pd.read_csv(src, sep="\t")
            else:
                df = pd.read_excel(src)
            out = _out(src, target, params)
            if target == "xlsx":
                df.to_excel(out, index=False)
            elif target == "csv":
                df.to_csv(out, index=False, encoding="utf-8")
            elif target == "json":
                df.to_json(out, orient="records", force_ascii=False, indent=2)
            elif target == "ods":
                df.to_excel(out, index=False, engine="odf")
            return f"Convertido: {src.name} → {out.name}"
        except ImportError:
            return "pandas/openpyxl/odfpy não estão instalados."
        except Exception as exc:
            return f"Falha na conversão de planilha: {exc}"

    # JSON ↔ CSV
    if ext == "json" and target == "csv":
        try:
            import json, pandas as pd
            data = json.loads(src.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                return "Para JSON → CSV, o conteúdo deve ser uma lista de objetos."
            out = _out(src, "csv", params)
            pd.DataFrame(data).to_csv(out, index=False, encoding="utf-8")
            return f"Convertido: {out.name}"
        except Exception as exc:
            return f"Falha JSON → CSV: {exc}"

    # Office documents via LibreOffice, if available.
    if ext in {"docx", "doc", "xlsx", "xls", "ods", "pptx", "ppt", "odt", "rtf"} and target in {"pdf", "docx", "xlsx", "pptx", "odt"}:
        lo = _libreoffice()
        if not lo:
            return "LibreOffice não está instalado. Instale-o para converter documentos Office/PDF localmente."
        out_dir = Path(params.get("output_dir") or src.parent)
        out_dir.mkdir(parents=True, exist_ok=True)
        ok, err = _run([lo, "--headless", "--convert-to", target, "--outdir", str(out_dir), str(src)], timeout=900)
        expected = out_dir / f"{src.stem}.{target}"
        if ok and expected.exists():
            return f"Convertido: {src.name} → {expected.name}"
        return f"Falha na conversão Office: {err[:400] or 'saída não encontrada'}"

    # Generic archive conversion: extract safely then repackage using 7-Zip.
    if ext in ARCHIVE_EXTS and target in ARCHIVE_EXTS:
        if target == "rar":
            return "Criação de RAR não é feita automaticamente; extraia o arquivo ou use 7-Zip/WinRAR para empacotar em RAR."
        tool = _7z()
        if not tool:
            return "7-Zip não encontrado. Instale o 7-Zip para converter arquivos compactados."
        out = _out(src, target, params)
        with tempfile.TemporaryDirectory(prefix="rafael_convert_") as tmp:
            tmpdir = Path(tmp) / "in"
            tmpdir.mkdir()
            ok, err = _run([tool, "x", "-y", f"-o{tmpdir}", str(src)], timeout=900)
            if not ok:
                return f"Falha ao extrair arquivo compactado: {err[:400]}"
            fmt = "7z" if target == "7z" else target
            ok, err = _run([tool, "a", "-t" + fmt, str(out), "."], timeout=900)
            if not ok or not out.exists():
                return f"Falha ao criar {target.upper()}: {err[:400]}"
        return f"Convertido: {src.name} → {out.name}"

    # Audio/video via ffmpeg.
    media_exts = {"mp3", "wav", "ogg", "m4a", "aac", "flac", "mp4", "mkv", "mov", "avi", "webm"}
    if ext in media_exts and target in media_exts:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return "FFmpeg não encontrado. Instale-o para converter áudio/vídeo."
        out = _out(src, target, params)
        ok, err = _run([ffmpeg, "-y", "-i", str(src), str(out)], timeout=1800)
        if ok and out.exists():
            return f"Convertido: {src.name} → {out.name}"
        return f"Falha na conversão de mídia: {err[:400]}"

    return f"Conversão {ext.upper()} → {target.upper()} ainda não está disponível neste ambiente."
