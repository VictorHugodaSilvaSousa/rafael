"""
file_processor.py — JARVIS Universal File Processor

Supported types:
  image   → describe, ocr, resize, convert, compress, crop
  pdf     → summarize, extract_text, extract_pages, to_word
  docx    → summarize, extract_text, reformat, translate_hint
  txt/md  → summarize, reformat, translate_hint, word_count
  csv     → analyze, filter, sort, convert, stats
  xlsx    → analyze, filter, convert, stats
  json    → validate, format, extract, convert
  code    → explain, review, fix, run, document
  audio   → transcribe, trim, convert, info
  video   → trim, extract_audio, extract_frame, info, compress
    zip/rar → list, analyze, extract

  pptx    → summarize, extract_text, to_pdf
"""

import os
import re
import json
import shutil
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from datetime import datetime

from core.model_config import get_text_model

def _get_api_key() -> str:
    from core.secret_store import gemini_api_key
    return gemini_api_key()


def _gemini_client():
    from google import genai
    _c = genai.Client(api_key=_get_api_key())

    class _W:
        def generate_content(self, contents):
            return _c.models.generate_content(model=get_text_model(), contents=contents)

    return _W()


def _detect_type(path: Path) -> str:
    ext = path.suffix.lower().lstrip(".")
    image_exts = {"jpg", "jpeg", "png", "gif", "webp", "bmp", "tiff", "svg", "ico"}
    video_exts = {"mp4", "avi", "mov", "mkv", "wmv", "flv", "webm", "m4v", "3gp"}
    audio_exts = {"mp3", "wav", "ogg", "m4a", "aac", "flac", "wma", "opus"}
    code_exts = {
        "py", "js", "ts", "jsx", "tsx", "css", "java", "c", "cpp", "cs",
        "go", "rs", "rb", "php", "swift", "kt", "sh", "bash", "ps1",
        "lua", "r", "m", "sql", "yaml", "toml",
    }

    archive_exts = {"zip", "rar", "tar", "gz", "7z", "bz2", "xz"}

    if ext in image_exts:  return "image"
    if ext in video_exts:  return "video"
    if ext in audio_exts:  return "audio"
    if ext in code_exts:   return "code"
    if ext in archive_exts: return "archive"
    if ext == "pdf":       return "pdf"
    if ext in ("docx", "doc"): return "docx"
    if ext in ("txt", "md", "rst", "log"): return "text"
    if ext in ("html", "htm"): return "html"

    if ext in ("csv", "tsv"): return "csv"
    if ext in ("xlsx", "xls", "ods"): return "excel"
    if ext == "json":      return "json"
    if ext == "xml":       return "xml"
    if ext in ("pptx", "ppt"): return "pptx"
    return "unknown"


def _file_size_str(path: Path) -> str:
    size = path.stat().st_size
    if size < 1024:        return f"{size} B"
    if size < 1024**2:     return f"{size/1024:.1f} KB"
    if size < 1024**3:     return f"{size/1024**2:.1f} MB"
    return f"{size/1024**3:.1f} GB"

def _output_path(src: Path, suffix: str, new_ext: str = None) -> Path:
    ext  = new_ext or src.suffix
    name = f"{src.stem}_{suffix}{ext}"
    return src.parent / name

def _process_image(path: Path, action: str, params: dict, speak=None) -> str:
    try:
        from PIL import Image
    except ImportError:
        return "Pillow is not installed. Run: pip install Pillow"

    action = action or "describe"

    if action in ("describe", "ocr", "analyze", "read", "extract_text"):
        try:
            model  = _gemini_client()
            img    = Image.open(path)
            prompt = {
                "describe": "Describe this image in detail.",
                "ocr":      "Extract all text visible in this image. Return only the text, formatted clearly.",
                "analyze":  "Analyze this image thoroughly: objects, colors, composition, any text, context.",
                "read":     "Read all text in this image, preserving structure and formatting.",
                "extract_text": "Extract all text from this image.",
            }.get(action, "Describe this image.")

            if params.get("instruction"):
                prompt = params["instruction"]

            response = model.generate_content([prompt, img])
            result   = response.text.strip()

            if len(result) > 500 and params.get("save", True):
                out = _output_path(path, "result", ".txt")
                out.write_text(result, encoding="utf-8")
                return f"{result[:300]}...\n\nFull result saved to: {out}"
            return result
        except Exception as e:
            return f"AI image analysis failed: {e}"

    if action == "resize":
        width  = int(params.get("width",  0))
        height = int(params.get("height", 0))
        scale  = float(params.get("scale", 0))
        try:
            img = Image.open(path)
            w, h = img.size
            if scale:
                new_size = (int(w * scale), int(h * scale))
            elif width and height:
                new_size = (width, height)
            elif width:
                new_size = (width, int(h * width / w))
            elif height:
                new_size = (int(w * height / h), height)
            else:
                return "Please specify width, height, or scale."
            out = _output_path(path, f"resized_{new_size[0]}x{new_size[1]}")
            img.resize(new_size, Image.LANCZOS).save(out)
            return f"Resized from {w}x{h} to {new_size[0]}x{new_size[1]}. Saved: {out.name}"
        except Exception as e:
            return f"Resize failed: {e}"

    if action == "convert":
        fmt = params.get("format", "png").lower().strip(".")
        fmt_map = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG",
                   "webp": "WEBP", "bmp": "BMP", "tiff": "TIFF"}
        pil_fmt = fmt_map.get(fmt, fmt.upper())
        try:
            img = Image.open(path).convert("RGB") if fmt == "jpg" else Image.open(path)
            out = _output_path(path, "converted", f".{fmt}")
            img.save(out, pil_fmt)
            return f"Converted to {fmt.upper()}. Saved: {out.name}"
        except Exception as e:
            return f"Convert failed: {e}"

    if action == "compress":
        quality = int(params.get("quality", 70))
        try:
            img = Image.open(path).convert("RGB")
            out = _output_path(path, f"compressed_q{quality}", ".jpg")
            img.save(out, "JPEG", quality=quality, optimize=True)
            before = _file_size_str(path)
            after  = _file_size_str(out)
            return f"Compressed: {before} → {after}. Saved: {out.name}"
        except Exception as e:
            return f"Compress failed: {e}"

    if action == "info":
        try:
            img = Image.open(path)
            return (f"Image info: {img.format}, {img.size[0]}x{img.size[1]}px, "
                    f"mode: {img.mode}, size: {_file_size_str(path)}")
        except Exception as e:
            return f"Info failed: {e}"

    return _process_image(path, "describe", {"instruction": f"{action}: {params}"})

def _process_html(path: Path, action: str, params: dict, speak=None) -> str:
    """Extract HTML locally first; use the model only for semantic actions."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return "beautifulsoup4 não está instalado. Execute: pip install beautifulsoup4"
    try:
        raw = path.read_text(encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style", "noscript"]):
            tag.decompose()
        text = "\\n".join(line.strip() for line in soup.get_text("\\n").splitlines() if line.strip())
        action = action or "extract_text"
        if action in ("info", "metadata"):
            return f"HTML: {len(soup.find_all())} elementos, {len(text)} caracteres de texto, tamanho {_file_size_str(path)}"
        if action in ("extract_text", "read"):
            out = _output_path(path, "text", ".txt")
            out.write_text(text, encoding="utf-8")
            return f"Texto extraído do HTML ({len(text)} caracteres). Salvo em: {out.name}"
        if action in ("links", "list_links"):
            links = [a.get("href") for a in soup.find_all("a", href=True)]
            return "\\n".join(links[:200]) or "Nenhum link encontrado."
        if action in ("tables", "list_tables"):
            tables = soup.find_all("table")
            return f"Foram encontradas {len(tables)} tabelas HTML."
        if action in ("summarize", "analyze"):
            model = _gemini_client()
            prompt = f"{'Summarize' if action == 'summarize' else 'Analyze'} this HTML document:\\n\\n{text[:40000]}"
            return model.generate_content(prompt).text.strip()
        return f"Ação HTML desconhecida: {action}. Use extract_text, info, links, tables, summarize ou analyze."
    except Exception as exc:
        return f"Falha ao processar HTML: {exc}"


def _process_pdf(path: Path, action: str, params: dict, speak=None) -> str:

    action = action or "summarize"

    def _extract_pdf_text(max_chars=50000) -> str:
        text = ""
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                for page in pdf.pages:
                    text += (page.extract_text() or "") + "\n"
        except ImportError:
            try:
                from pypdf import PdfReader
                with open(path, "rb") as f:
                    reader = PdfReader(f)
                    for page in reader.pages:
                        text += (page.extract_text() or "") + "\n"
            except ImportError:
                return ""
        return text[:max_chars]

    if action in ("summarize", "extract_text", "translate_hint", "analyze", "reformat"):
        text = _extract_pdf_text()
        if not text.strip():
            return "Could not extract text from PDF (may be scanned/image-based)."

        if action == "extract_text":
            out = _output_path(path, "text", ".txt")
            out.write_text(text, encoding="utf-8")
            return f"Text extracted ({len(text)} chars). Saved: {out.name}"

        prompt_map = {
            "summarize":      f"Summarize this PDF document concisely:\n\n{text}",
            "analyze":        f"Analyze this document thoroughly:\n\n{text}",
            "translate_hint": f"What language is this document in and what does it say? Summarize:\n\n{text}",
            "reformat":       f"Reformat this text cleanly with proper structure:\n\n{text}",
        }
        try:
            model    = _gemini_client()
            response = model.generate_content(prompt_map.get(action, f"Analyze:\n\n{text}"))
            result   = response.text.strip()
            if len(result) > 600 and params.get("save", True):
                out = _output_path(path, action, ".txt")
                out.write_text(result, encoding="utf-8")
                return f"{result[:400]}...\n\nFull result saved: {out.name}"
            return result
        except Exception as e:
            return f"AI analysis failed: {e}"

    if action == "info":
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                pages = len(pdf.pages)
            return f"PDF: {pages} pages, size: {_file_size_str(path)}"
        except Exception:
            return f"PDF size: {_file_size_str(path)}"

    if action == "to_word":
        text = _extract_pdf_text()
        if not text:
            return "Could not extract text to convert."
        try:
            from docx import Document
            doc  = Document()
            doc.add_heading(path.stem, 0)
            for para in text.split("\n\n"):
                if para.strip():
                    doc.add_paragraph(para.strip())
            out = _output_path(path, "converted", ".docx")
            doc.save(out)
            return f"Converted to Word document. Saved: {out.name}"
        except ImportError:
            return "python-docx not installed. Run: pip install python-docx"

    return f"Unknown PDF action: '{action}'. Try: summarize, extract_text, info, to_word"

def _process_text_doc(path: Path, file_type: str, action: str,
                       params: dict, speak=None) -> str:
    action = action or "summarize"

    def _read_content() -> str:
        if file_type == "docx":
            try:
                from docx import Document
                doc  = Document(path)
                return "\n".join(p.text for p in doc.paragraphs)
            except ImportError:
                return "python-docx not installed."
            except Exception as e:
                return f"Read failed: {e}"
        else:
            return path.read_text(encoding="utf-8", errors="ignore")

    content = _read_content()
    if not content.strip():
        return "File appears to be empty."

    if action == "word_count":
        words = len(content.split())
        chars = len(content)
        lines = content.count("\n")
        return f"Word count: {words} words, {chars} characters, {lines} lines."

    if action == "extract_text":
        if file_type != "txt":
            out = _output_path(path, "extracted", ".txt")
            out.write_text(content, encoding="utf-8")
            return f"Text extracted. Saved: {out.name}"
        return content[:2000]

    instruction = params.get("instruction", "")
    prompt_map  = {
        "summarize":  f"Summarize this document concisely:\n\n{content[:40000]}",
        "analyze":    f"Analyze this document:\n\n{content[:40000]}",
        "reformat":   f"Reformat this text with clean structure, proper headings and paragraphs:\n\n{content[:40000]}",
        "fix":        f"Fix grammar, spelling and style issues in this text:\n\n{content[:40000]}",
        "translate_hint": f"What language is this and what does it say? Summarize:\n\n{content[:10000]}",
        "to_bullet":  f"Convert this text into a clear bullet-point summary:\n\n{content[:40000]}",
        "custom":     f"{instruction}\n\n{content[:40000]}",
    }

    if action not in prompt_map:

        action  = "custom"
        instruction = action

    try:
        model    = _gemini_client()
        response = model.generate_content(prompt_map[action])
        result   = response.text.strip()
        if len(result) > 600 and params.get("save", True):
            out = _output_path(path, action, ".txt")
            out.write_text(result, encoding="utf-8")
            return f"{result[:400]}...\n\nFull result saved: {out.name}"
        return result
    except Exception as e:
        return f"AI processing failed: {e}"


def _process_data(path: Path, file_type: str, action: str,
                  params: dict, speak=None) -> str:
    try:
        import pandas as pd
    except ImportError:
        return "pandas not installed. Run: pip install pandas openpyxl"

    action = action or "analyze"

    try:
        if file_type == "csv":
            df = pd.read_csv(path, encoding="utf-8", errors="replace")
        elif path.suffix.lower() == ".ods":
            df = pd.read_excel(path, engine="odf")
        else:
            df = pd.read_excel(path)

    except Exception as e:
        return f"Could not read file: {e}"

    if action == "info":
        return (f"Rows: {len(df)}, Columns: {len(df.columns)}\n"
                f"Columns: {', '.join(df.columns.tolist())}\n"
                f"Size: {_file_size_str(path)}")

    if action == "stats":
        try:
            desc = df.describe(include="all").to_string()
            return f"Statistics:\n{desc[:2000]}"
        except Exception as e:
            return f"Stats failed: {e}"

    if action == "analyze":
        preview = df.head(50).to_string()
        prompt  = (f"Analyze this dataset. Columns: {list(df.columns)}\n"
                   f"Rows: {len(df)}\nPreview:\n{preview}\n\n"
                   f"Give insights, patterns, and notable findings.")
        try:
            model    = _gemini_client()
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            return f"AI analysis failed: {e}"

    if action in ("convert", "to_csv", "to_excel", "to_json"):
        fmt = {"to_csv": "csv", "to_excel": "xlsx", "to_json": "json",
               "convert": params.get("format", "csv")}.get(action, "csv")
        try:
            if fmt == "csv":
                out = _output_path(path, "converted", ".csv")
                df.to_csv(out, index=False, encoding="utf-8")
            elif fmt == "xlsx":
                out = _output_path(path, "converted", ".xlsx")
                df.to_excel(out, index=False)
            elif fmt == "json":
                out = _output_path(path, "converted", ".json")
                df.to_json(out, orient="records", force_ascii=False, indent=2)
            return f"Converted to {fmt.upper()}. Saved: {out.name}"
        except Exception as e:
            return f"Convert failed: {e}"

    if action == "filter":
        col       = params.get("column", "")
        value     = params.get("value", "")
        condition = params.get("condition", "equals")
        if not col or col not in df.columns:
            return f"Column '{col}' not found. Available: {', '.join(df.columns)}"
        try:
            if condition == "equals":     filtered = df[df[col] == value]
            elif condition == "contains": filtered = df[df[col].astype(str).str.contains(str(value), case=False)]
            elif condition == "gt":       filtered = df[df[col] > float(value)]
            elif condition == "lt":       filtered = df[df[col] < float(value)]
            else:                         filtered = df[df[col] == value]
            out = _output_path(path, "filtered", ".csv")
            filtered.to_csv(out, index=False)
            return f"Filtered: {len(filtered)} rows match. Saved: {out.name}"
        except Exception as e:
            return f"Filter failed: {e}"

    if action == "sort":
        col = params.get("column", df.columns[0])
        asc = params.get("ascending", True)
        try:
            sorted_df = df.sort_values(col, ascending=asc)
            out = _output_path(path, "sorted", path.suffix)
            sorted_df.to_csv(out, index=False)
            return f"Sorted by '{col}'. Saved: {out.name}"
        except Exception as e:
            return f"Sort failed: {e}"

    preview = df.head(30).to_string()
    try:
        model    = _gemini_client()
        response = model.generate_content(
            f"Task: {action}\nDataset ({len(df)} rows, cols: {list(df.columns)}):\n{preview}"
        )
        return response.text.strip()
    except Exception as e:
        return f"Processing failed: {e}"


def _process_json(path: Path, action: str, params: dict, speak=None) -> str:
    action = action or "analyze"
    try:
        content = path.read_text(encoding="utf-8")
        data    = json.loads(content)
    except Exception as e:
        return f"Invalid JSON: {e}"

    if action == "validate":
        return f"Valid JSON. Type: {type(data).__name__}, size: {_file_size_str(path)}"

    if action == "format":
        out = _output_path(path, "formatted", ".json")
        out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return f"Formatted JSON saved: {out.name}"

    if action in ("analyze", "summarize", "extract"):
        preview = json.dumps(data, indent=2, ensure_ascii=False)[:8000]
        prompt  = f"Task: {action} this JSON data:\n{preview}"
        if params.get("instruction"):
            prompt = f"{params['instruction']}\n\nJSON data:\n{preview}"
        try:
            model    = _gemini_client()
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            return f"AI processing failed: {e}"

    if action == "to_csv":
        try:
            import pandas as pd
            if isinstance(data, list):
                df  = pd.DataFrame(data)
                out = _output_path(path, "converted", ".csv")
                df.to_csv(out, index=False)
                return f"Converted to CSV. Saved: {out.name}"
            return "JSON must be an array of objects to convert to CSV."
        except ImportError:
            return "pandas not installed."

    return _process_json(path, "analyze", {"instruction": action})

def _process_code(path: Path, action: str, params: dict, speak=None) -> str:
    action  = action or "explain"
    content = path.read_text(encoding="utf-8", errors="ignore")
    ext     = path.suffix.lstrip(".")

    if action == "run":
        if ext == "py":
            try:
                result = subprocess.run(
                    ["python", str(path)],
                    capture_output=True, text=True, timeout=30
                )
                out = result.stdout or result.stderr
                return f"Output:\n{out[:2000]}" if out else "No output."
            except subprocess.TimeoutExpired:
                return "Execution timed out (30s)."
            except Exception as e:
                return f"Run failed: {e}"
        return f"Direct execution not supported for .{ext} files."

    if action == "info":
        lines = content.count("\n")
        words = len(content.split())
        return f"Code file: {lines} lines, {words} words, {_file_size_str(path)}"

    prompt_map = {
        "explain":   f"Explain this {ext} code clearly:\n\n```{ext}\n{content[:30000]}\n```",
        "review":    f"Review this {ext} code for bugs, issues, and improvements:\n\n```{ext}\n{content[:30000]}\n```",
        "fix":       f"Fix any bugs in this {ext} code and return the corrected version:\n\n```{ext}\n{content[:30000]}\n```",
        "optimize":  f"Optimize this {ext} code for performance and readability:\n\n```{ext}\n{content[:30000]}\n```",
        "document":  f"Add proper documentation/comments to this {ext} code:\n\n```{ext}\n{content[:30000]}\n```",
        "summarize": f"Summarize what this {ext} code does:\n\n```{ext}\n{content[:30000]}\n```",
        "test":      f"Write unit tests for this {ext} code:\n\n```{ext}\n{content[:30000]}\n```",
    }

    instruction = params.get("instruction", "")
    if action not in prompt_map:
        prompt = f"{action}\n\n```{ext}\n{content[:30000]}\n```"
        if instruction:
            prompt = f"{instruction}\n\n```{ext}\n{content[:30000]}\n```"
    else:
        prompt = prompt_map[action]

    try:
        model    = _gemini_client()
        response = model.generate_content(prompt)
        result   = response.text.strip()

        if action in ("fix", "optimize", "document") and params.get("save", True):
            out = _output_path(path, action)
            code_match = re.search(r"```(?:\w+)?\n(.*?)```", result, re.DOTALL)
            code_to_save = code_match.group(1) if code_match else result
            out.write_text(code_to_save, encoding="utf-8")
            return f"{result[:400]}...\n\nSaved: {out.name}"
        return result
    except Exception as e:
        return f"AI processing failed: {e}"

def _process_audio(path: Path, action: str, params: dict, speak=None) -> str:
    action = action or "transcribe"

    if action == "info":
        try:
            from pydub import AudioSegment
            audio    = AudioSegment.from_file(path)
            duration = len(audio) / 1000
            mins, secs = divmod(int(duration), 60)
            return (f"Audio: {mins}m {secs}s, "
                    f"{audio.channels} ch, "
                    f"{audio.frame_rate}Hz, "
                    f"{_file_size_str(path)}")
        except ImportError:
            return f"Audio file: {_file_size_str(path)} (install pydub for more info)"
        except Exception as e:
            return f"Info failed: {e}"

    if action == "transcribe":
        try:
            model   = _gemini_client()
            content = path.read_bytes()
            mime    = {
                "mp3": "audio/mp3", "wav": "audio/wav",
                "ogg": "audio/ogg", "m4a": "audio/mp4",
                "aac": "audio/aac", "flac": "audio/flac",
            }.get(path.suffix.lstrip(".").lower(), "audio/mpeg")
            response = model.generate_content([
                "Transcribe all speech in this audio file accurately.",
                {"mime_type": mime, "data": content}
            ])
            result = response.text.strip()
            if params.get("save", True):
                out = _output_path(path, "transcript", ".txt")
                out.write_text(result, encoding="utf-8")
                return f"Transcription saved: {out.name}\n\nPreview: {result[:300]}"
            return result
        except Exception as e:
            return f"Transcription failed: {e}"

    if action == "convert":
        fmt = params.get("format", "mp3").lstrip(".")
        try:
            from pydub import AudioSegment
            audio = AudioSegment.from_file(path)
            out   = _output_path(path, "converted", f".{fmt}")
            audio.export(out, format=fmt)
            return f"Converted to {fmt.upper()}. Saved: {out.name}"
        except ImportError:
            return "pydub not installed. Run: pip install pydub"
        except Exception as e:
            return f"Convert failed: {e}"

    if action == "trim":
        start = float(params.get("start", 0))
        end   = float(params.get("end",   0))
        try:
            from pydub import AudioSegment
            audio   = AudioSegment.from_file(path)
            end_ms  = int(end * 1000)   if end   else len(audio)
            trimmed = audio[int(start * 1000):end_ms]
            out     = _output_path(path, f"trim_{int(start)}s_{int(end)}s")
            trimmed.export(out, format=path.suffix.lstrip("."))
            return f"Trimmed audio ({int(start)}s–{int(end)}s). Saved: {out.name}"
        except ImportError:
            return "pydub not installed."
        except Exception as e:
            return f"Trim failed: {e}"

    return f"Unknown audio action: '{action}'. Try: transcribe, info, convert, trim"

def _process_video(path: Path, action: str, params: dict, speak=None) -> str:
    action = action or "info"


    def _ffmpeg_available() -> bool:
        try:
            subprocess.run(["ffmpeg", "-version"], capture_output=True, timeout=3)
            return True
        except Exception:
            return False

    if action == "info":
        try:
            result = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json",
                 "-show_format", "-show_streams", str(path)],
                capture_output=True, text=True, timeout=10
            )
            data     = json.loads(result.stdout)
            fmt      = data.get("format", {})
            duration = float(fmt.get("duration", 0))
            mins, secs = divmod(int(duration), 60)
            size     = _file_size_str(path)
            streams  = data.get("streams", [])
            video_s  = next((s for s in streams if s["codec_type"] == "video"), {})
            w        = video_s.get("width", "?")
            h        = video_s.get("height", "?")
            fps      = video_s.get("r_frame_rate", "?")
            return f"Video: {mins}m {secs}s, {w}x{h}, {fps} fps, {size}"
        except Exception:
            return f"Video file: {_file_size_str(path)}"

    if action == "extract_audio":
        if not _ffmpeg_available():
            return "ffmpeg not found. Install ffmpeg to extract audio."
        out = _output_path(path, "audio", ".mp3")
        try:
            subprocess.run(
                ["ffmpeg", "-i", str(path), "-q:a", "0", "-map", "a", str(out), "-y"],
                capture_output=True, timeout=300
            )
            return f"Audio extracted. Saved: {out.name}"
        except Exception as e:
            return f"Extract audio failed: {e}"

    if action == "trim":
        start = params.get("start", "00:00:00")
        end   = params.get("end",   "")
        if not _ffmpeg_available():
            return "ffmpeg not found."
        out = _output_path(path, f"trim", path.suffix)
        try:
            cmd = ["ffmpeg", "-i", str(path), "-ss", str(start)]
            if end:
                cmd += ["-to", str(end)]
            cmd += ["-c", "copy", str(out), "-y"]
            subprocess.run(cmd, capture_output=True, timeout=600)
            return f"Trimmed video saved: {out.name}"
        except Exception as e:
            return f"Trim failed: {e}"

    if action == "extract_frame":
        timestamp = params.get("timestamp", "00:00:01")
        if not _ffmpeg_available():
            return "ffmpeg not found."
        out = _output_path(path, f"frame_{timestamp.replace(':', '')}", ".jpg")
        try:
            subprocess.run(
                ["ffmpeg", "-i", str(path), "-ss", timestamp,
                 "-vframes", "1", str(out), "-y"],
                capture_output=True, timeout=30
            )
            return f"Frame extracted at {timestamp}. Saved: {out.name}"
        except Exception as e:
            return f"Extract frame failed: {e}"

    if action == "compress":
        crf = int(params.get("quality", 28))  
        if not _ffmpeg_available():
            return "ffmpeg not found."
        out = _output_path(path, f"compressed_crf{crf}", ".mp4")
        try:
            subprocess.run(
                ["ffmpeg", "-i", str(path),
                 "-c:v", "libx264", "-crf", str(crf),
                 "-preset", "medium", "-c:a", "copy",
                 str(out), "-y"],
                capture_output=True, timeout=1800
            )
            before = _file_size_str(path)
            after  = _file_size_str(out)
            return f"Compressed: {before} → {after}. Saved: {out.name}"
        except Exception as e:
            return f"Compress failed: {e}"

    if action == "transcribe":
        if not _ffmpeg_available():
            return "ffmpeg not found. Needed for video transcription."
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as handle:
            tmp_audio = Path(handle.name)
        try:

            subprocess.run(
                ["ffmpeg", "-i", str(path), "-q:a", "0", "-map", "a",
                 str(tmp_audio), "-y"],
                capture_output=True, timeout=300
            )
            result = _process_audio(tmp_audio, "transcribe", params, speak)
            return result
        except Exception as e:
            return f"Video transcription failed: {e}"
        finally:
            if tmp_audio.exists():
                tmp_audio.unlink()

    if action == "convert":
        fmt = params.get("format", "mp4").lstrip(".")
        if not _ffmpeg_available():
            return "ffmpeg not found."
        out = _output_path(path, "converted", f".{fmt}")
        try:
            subprocess.run(
                ["ffmpeg", "-i", str(path), str(out), "-y"],
                capture_output=True, timeout=1800
            )
            return f"Converted to {fmt.upper()}. Saved: {out.name}"
        except Exception as e:
            return f"Convert failed: {e}"

    return f"Unknown video action: '{action}'. Try: info, trim, extract_audio, extract_frame, compress, transcribe, convert"

_ARCHIVE_MAX_MEMBERS = 5000
_ARCHIVE_MAX_MEMBER_BYTES = 128 * 1024 * 1024
_ARCHIVE_MAX_TOTAL_BYTES = 512 * 1024 * 1024


def _safe_archive_member(name: str) -> bool:
    """Reject absolute paths, traversal and Windows drive paths inside archives."""
    raw = str(name or "").replace("\\", "/")
    if not raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return False
    parts = PurePosixPath(raw).parts
    return bool(parts) and all(part not in ("", ".", "..") for part in parts)


def _archive_target(dest: Path, name: str) -> Path:
    if not _safe_archive_member(name):
        raise ValueError(f"unsafe archive member path: {name!r}")
    parts = PurePosixPath(str(name).replace("\\", "/")).parts
    target = (dest.joinpath(*parts)).resolve()
    root = dest.resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"archive member escapes destination: {name!r}")
    return target


def _seven_zip_path() -> str | None:
    candidates = [shutil.which("7z"), shutil.which("7zz")]
    if os.name == "nt":
        for root in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", ""), os.environ.get("ProgramFiles(x86)", "")):
            if root:
                candidates.append(str(Path(root) / "7-Zip" / "7z.exe"))
    return next((item for item in candidates if item and Path(item).is_file()), None)


def _configure_rar_backend() -> str | None:
    """Find a RAR backend on Windows without starting a permanent process."""
    candidates = []
    for name in ("unrar", "unar", "7z", "7zz", "bsdtar"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    if os.name == "nt":
        program_dirs = [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", ""), os.environ.get("ProgramFiles(x86)", "")]
        candidates.extend(str(Path(root) / "7-Zip" / exe) for root in program_dirs if root for exe in ("7z.exe", "7zG.exe"))
        candidates.extend(str(Path(root) / "WinRAR" / "UnRAR.exe") for root in program_dirs if root)
    try:
        import rarfile
        for candidate in candidates:
            if candidate and Path(candidate).is_file():
                # rarfile uses this as the executable for extraction.
                if Path(candidate).name.lower().startswith("unrar"):
                    rarfile.UNRAR_TOOL = candidate
                return candidate
    except Exception:
        return None
    return None


def _rar_backend_hint() -> str:
    """Return a concise hint when rarfile has no extraction backend."""
    backend = _configure_rar_backend()
    if backend:
        return f"backend encontrado: {backend}"
    return "instale 7-Zip ou UnRAR no Windows; rarfile é apenas o adaptador Python"


def _is_rar_backend_error(exc: Exception) -> bool:
    """Detect rarfile backend errors even when the SDK exposes custom subclasses."""
    if exc.__class__.__name__ in {"RarCannotExec", "RarExecError"}:
        return True
    try:
        import rarfile
        backend_types = tuple(
            error_type for error_type in (
                getattr(rarfile, "RarCannotExec", None),
                getattr(rarfile, "RarExecError", None),
            )
            if isinstance(error_type, type)
        )
        return bool(backend_types) and isinstance(exc, backend_types)
    except Exception:
        return False


def _copy_archive_member(source, target: Path, expected_size: int) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with target.open("wb") as output:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            written += len(chunk)
            if written > _ARCHIVE_MAX_MEMBER_BYTES:
                raise ValueError("archive member exceeds the 128 MB safety limit")
            output.write(chunk)
    if expected_size >= 0 and written != expected_size:
        raise ValueError("archive member size changed during extraction")


def _archive_entries(path: Path):
    """Yield archive metadata only; archive handles never escape their context."""
    import tarfile
    ext = path.suffix.lower()
    if ext == ".zip":
        import zipfile
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                name = info.filename
                is_dir = name.endswith("/")
                is_link = ((info.external_attr >> 16) & 0o170000) == 0o120000
                yield name, int(getattr(info, "file_size", 0) or 0), is_dir, is_link
        return
    if ext in (".tar", ".gz", ".bz2", ".xz"):
        with tarfile.open(path) as archive:
            for info in archive.getmembers():
                yield info.name, int(getattr(info, "size", 0) or 0), info.isdir(), info.issym() or info.islnk()
        return
    if ext == ".rar":
        _configure_rar_backend()
        try:
            import rarfile
        except ImportError as exc:
            raise RuntimeError("rarfile não está instalado; diga 'instalar suporte RAR'") from exc
        try:
            with rarfile.RarFile(path) as archive:
                for info in archive.infolist():
                    name = str(getattr(info, "filename", ""))
                    is_dir = bool(getattr(info, "is_dir", lambda: name.endswith("/"))())
                    is_link = bool(getattr(info, "is_symlink", lambda: False)())
                    yield name, int(getattr(info, "file_size", 0) or 0), is_dir, is_link
        except Exception as exc:
            if _is_rar_backend_error(exc):
                raise RuntimeError(f"RAR encontrado, mas falta um backend de extração compatível; {_rar_backend_hint()}. Instale ou atualize UnRAR, 7-Zip ou unar.") from exc
            raise
        return
    raise ValueError(f"unsupported archive format: {ext}")


def _scan_archive(path: Path):
    entries = []
    total_size = 0
    for index, (name, size, is_dir, is_link) in enumerate(_archive_entries(path), 1):
        if index > _ARCHIVE_MAX_MEMBERS:
            raise ValueError(f"archive exceeds the {_ARCHIVE_MAX_MEMBERS} member safety limit")
        if not _safe_archive_member(name):
            raise ValueError(f"unsafe archive member path: {name!r}")
        if is_link:
            raise ValueError(f"symbolic links are not allowed in archives: {name!r}")
        if size > _ARCHIVE_MAX_MEMBER_BYTES:
            raise ValueError(f"archive member exceeds the 128 MB safety limit: {name!r}")
        total_size += max(0, size)
        if total_size > _ARCHIVE_MAX_TOTAL_BYTES:
            raise ValueError("archive exceeds the 512 MB expanded-size safety limit")
        entries.append((name, size, is_dir))
    return entries


def _copy_from_archive(path: Path, name: str, target: Path, expected_size: int) -> None:
    ext = path.suffix.lower()
    if ext == ".zip":
        import zipfile
        with zipfile.ZipFile(path) as archive:
            with archive.open(archive.getinfo(name)) as source:
                _copy_archive_member(source, target, expected_size)
        return
    if ext in (".tar", ".gz", ".bz2", ".xz"):
        import tarfile
        with tarfile.open(path) as archive:
            source = archive.extractfile(archive.getmember(name))
            if source is None:
                raise ValueError(f"archive member is not a regular file: {name!r}")
            with source:
                _copy_archive_member(source, target, expected_size)
        return
    if ext == ".rar":
        _configure_rar_backend()
        try:
            import rarfile
            with rarfile.RarFile(path) as archive:
                with archive.open(name) as source:
                    _copy_archive_member(source, target, expected_size)
            return
        except ImportError as exc:
            raise RuntimeError("rarfile não está instalado; diga 'instalar suporte RAR'") from exc
        except Exception as exc:
            if exc.__class__.__name__ in {"RarCannotExec", "RarExecError"}:
                tool = _seven_zip_path()
                if tool:
                    command = [tool, "e", "-so", str(path), name]
                    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    with proc.stdout as source:
                        _copy_archive_member(source, target, expected_size)
                    stderr = proc.stderr.read().decode(errors="replace") if proc.stderr else ""
                    code = proc.wait()
                    if code == 0:
                        return
                    raise RuntimeError(f"7-Zip não conseguiu extrair {name}: {stderr.strip()[:300]}") from exc
                raise RuntimeError(f"falta um backend de extração RAR compatível; {_rar_backend_hint()}.") from exc
            raise
    raise ValueError(f"unsupported archive format: {ext}")


def _process_archive(path: Path, action: str, params: dict, speak=None) -> str:
    action = action or "list"
    try:
        entries = _scan_archive(path)
    except Exception as exc:
        return f"Archive validation failed: {exc}"

    if action in ("list", "analyze", "info"):
        names = [name for name, _size, _is_dir in entries]
        if action == "analyze":
            counts = {}
            for name in names:
                suffix = Path(name).suffix.lower() or "[sem extensão]"
                counts[suffix] = counts.get(suffix, 0) + 1
            extensions = ", ".join(f"{key}: {value}" for key, value in sorted(counts.items())) or "nenhuma"
            total = sum(size for _name, size, _is_dir in entries)
            return (f"Arquivo compactado válido: {path.suffix.lower()} | {len(entries)} itens | "
                    f"tamanho comprimido: {_file_size_str(path)} | tamanho expandido estimado: {total} bytes | "
                    f"extensões: {extensions}")
        preview = "\n".join(names[:30])
        suffix = f"\n... e mais {len(names) - 30}" if len(names) > 30 else ""
        return f"O arquivo contém {len(names)} itens:\n{preview}{suffix}"

    if action in ("convert", "to_zip", "to_7z") and params.get("format"):
        try:
            from actions.file_converter import convert_file
            return convert_file(path, params.get("format"), params)
        except Exception as exc:
            return f"Conversão falhou: {exc}"

    if action == "extract":
        destination = str(params.get("destination", "")).strip()
        dest = Path(destination) if destination else path.parent / f"{path.stem}_extraido"
        if dest.exists() and any(dest.iterdir()) and not bool(params.get("confirmed")):
            return f"Destino já contém arquivos: {dest}. Confirme a substituição com confirmed=true."
        try:
            dest.mkdir(parents=True, exist_ok=True)
            for name, size, is_dir in entries:
                target = _archive_target(dest, name)
                if is_dir:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                _copy_from_archive(path, name, target, size)
            return f"Arquivo {path.suffix.lower()} extraído com segurança para: {dest}"
        except Exception as exc:
            return f"Falha ao extrair {path.suffix.lower()}: {exc}"

    return f"Ação de arquivo compactado desconhecida: '{action}'. Use list, analyze ou extract."

def _process_pptx(path: Path, action: str, params: dict, speak=None) -> str:
    action = action or "summarize"

    def _read_pptx_text() -> str:
        try:
            from pptx import Presentation
            prs  = Presentation(path)
            text = []
            for i, slide in enumerate(prs.slides, 1):
                slide_text = f"\n--- Slide {i} ---\n"
                for shape in slide.shapes:
                    if hasattr(shape, "text") and shape.text.strip():
                        slide_text += shape.text.strip() + "\n"
                text.append(slide_text)
            return "\n".join(text)
        except ImportError:
            return "python-pptx not installed."

    if action in ("summarize", "extract_text", "analyze"):
        text = _read_pptx_text()
        if action == "extract_text":
            out = _output_path(path, "text", ".txt")
            out.write_text(text, encoding="utf-8")
            return f"Text extracted. Saved: {out.name}"
        try:
            model    = _gemini_client()
            prompt   = f"{'Summarize' if action == 'summarize' else 'Analyze'} this presentation:\n{text[:30000]}"
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            return f"AI processing failed: {e}"

    return f"Unknown PPTX action: '{action}'. Try: summarize, extract_text, analyze"

def _resolve_batch_paths(parameters: dict) -> list[Path]:
    """Resolve one or many files without loading their contents into RAM."""
    raw_paths = parameters.get("file_paths")
    if isinstance(raw_paths, (list, tuple)):
        candidates = [str(x).strip() for x in raw_paths if str(x).strip()]
    else:
        candidates = []
    single = str(parameters.get("file_path", "") or "").strip()
    if single and single not in candidates:
        candidates.insert(0, single)

    paths: list[Path] = []
    seen: set[str] = set()
    for raw in candidates[:32]:
        path = Path(raw).expanduser()
        key = str(path.resolve()) if path.exists() else str(path.absolute())
        if key in seen:
            continue
        seen.add(key)
        if path.exists() and path.is_file():
            paths.append(path)
    return paths


def _extract_batch_context(path: Path, limit: int = 12000) -> str:
    """Cheap textual preview for cross-file analysis; avoids decoding media."""
    file_type = _detect_type(path)
    try:
        if file_type in {"text", "code", "html", "json", "xml"}:
            return path.read_text(encoding="utf-8", errors="ignore")[:limit]
        if file_type == "pdf":
            result = _process_pdf(path, "extract_text", {"_preview_only": True}, None)
            out = _output_path(path, "text", ".txt")
            if isinstance(result, str) and out.exists():
                text = out.read_text(encoding="utf-8", errors="ignore")[:limit]
                try: out.unlink()
                except OSError: pass
                return text
        if file_type in {"docx", "pptx"}:
            handler = _process_text_doc if file_type == "docx" else _process_pptx
            result = handler(path, "extract_text", {}, None)
            out = _output_path(path, "text", ".txt")
            if out.exists():
                text = out.read_text(encoding="utf-8", errors="ignore")[:limit]
                try: out.unlink()
                except OSError: pass
                return text
            return str(result)[:limit]
        if file_type in {"csv", "excel"}:
            import pandas as pd
            frame = pd.read_csv(path, nrows=40) if file_type == "csv" else pd.read_excel(path, nrows=40)
            return frame.to_csv(index=False)[:limit]
    except Exception as exc:
        return f"[Não foi possível extrair texto: {exc}]"
    return f"[Arquivo {path.suffix.lower()} — análise específica necessária]"


def _process_multiple_files(parameters: dict, paths: list[Path], player=None, speak=None) -> str:
    """Process multiple files sequentially, or build one shared AI context."""
    action = (parameters.get("action") or "summarize").lower().strip()
    instruction = str(parameters.get("instruction") or "").strip()
    if action in {"multi_analyze", "compare", "cross_analyze", "context"}:
        max_chars = 60000
        parts = []
        remaining = max_chars
        for path in paths:
            if remaining <= 0:
                break
            text = _extract_batch_context(path, min(12000, remaining))
            block = f"\n===== {path.name} =====\n{text}\n"
            parts.append(block)
            remaining -= len(block)
        try:
            model = _gemini_client()
            task = instruction or "Analise os arquivos em conjunto, identifique relações, diferenças, problemas e pontos importantes."
            response = model.generate_content(
                f"Você recebeu vários arquivos locais. Não invente conteúdo ausente.\n\n"
                f"TAREFA: {task}\n\nARQUIVOS:\n{''.join(parts)}"
            )
            return response.text.strip()
        except Exception as exc:
            return "Contexto extraído dos arquivos, mas a análise de IA falhou: " + str(exc)

    results = []
    for index, path in enumerate(paths, 1):
        local_params = dict(parameters)
        local_params["file_path"] = str(path)
        local_params.pop("file_paths", None)
        result = file_processor(local_params, player=player, speak=speak)
        results.append(f"===== {index}/{len(paths)} — {path.name} =====\n{result}")
    return "\n\n".join(results)


def file_processor(parameters: dict, player=None, speak=None) -> str:
    paths = _resolve_batch_paths(parameters)
    if not paths:
        requested = parameters.get("file_paths") or parameters.get("file_path") or ""
        return f"Nenhum arquivo válido encontrado: {requested}"
    if len(paths) > 1:
        return _process_multiple_files(parameters, paths, player=player, speak=speak)

    path = paths[0]
    file_path_str = str(path)

    file_type   = _detect_type(path)
    action      = (parameters.get("action") or "").lower().strip()
    instruction = parameters.get("instruction", "")
    params      = {**parameters, "instruction": instruction}

    log_msg = f"[FileProcessor] {file_type.upper()} | {path.name} | action={action or 'auto'}"
    print(log_msg)
    if player:
        player.write_log(log_msg)

    # Universal conversion is centralized here so every supported file type
    # can opt into the same local-first converter without loading heavy
    # backends at startup.
    if action in ("convert", "to_pdf", "to_docx", "to_xlsx", "to_csv", "to_json", "to_zip", "to_7z") and params.get("format"):
        try:
            from actions.file_converter import convert_file
            return convert_file(path, params.get("format"), params)
        except Exception as exc:
            return f"Conversão falhou: {exc}"

    if file_type == "unknown":
        try:
            content = path.read_text(encoding="utf-8", errors="ignore")[:10000]
            model   = _gemini_client()
            prompt  = f"File: {path.name}\nContent preview:\n{content}\n\nTask: {action or instruction or 'Describe what this file contains and what can be done with it.'}"
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            return f"Unknown file type ({path.suffix}). Could not process: {e}"

    dispatch = {
        "image":   _process_image,
        "pdf":     _process_pdf,
        "docx":    lambda p, a, pm, s: _process_text_doc(p, "docx", a, pm, s),
        "text":    lambda p, a, pm, s: _process_text_doc(p, "text", a, pm, s),
        "html":    _process_html,

        "csv":     lambda p, a, pm, s: _process_data(p, "csv",   a, pm, s),
        "excel":   lambda p, a, pm, s: _process_data(p, "excel", a, pm, s),
        "json":    _process_json,
        "xml":     lambda p, a, pm, s: _process_json(p, a, pm, s),  
        "code":    _process_code,
        "audio":   _process_audio,
        "video":   _process_video,
        "archive": _process_archive,
        "pptx":    _process_pptx,
    }

    handler = dispatch.get(file_type)
    if not handler:
        return f"Unsupported file type: {file_type}"

    try:
        result = handler(path, action, params, speak)
        return result or "Done."
    except Exception as e:
        import traceback
        traceback.print_exc()
        return f"Processing failed: {e}"