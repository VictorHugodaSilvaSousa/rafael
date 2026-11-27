"""Long-document workspace for Rafael.

Local-first extraction + chunked analysis for PDFs, DOCX, PPTX, spreadsheets,
images (metadata only here), text, and source code. Designed to avoid feeding a
whole large file into a single model request.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.model_config import get_text_model


def _api_key() -> str:
    from core.secret_store import gemini_api_key
    return gemini_api_key()


def _model():
    from google import genai
    return genai.Client(api_key=_api_key()).models


def _read_text(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".txt", ".md", ".rst", ".log", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml"} or ext in {
        ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".kts", ".c", ".cpp", ".cs", ".go", ".rs", ".rb", ".php", ".sql", ".html", ".css", ".scss", ".sh", ".ps1"
    }:
        return path.read_text(encoding="utf-8", errors="ignore")
    if ext == ".docx":
        from docx import Document
        doc = Document(path)
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
            parts.append("\n".join(rows))
        return "\n".join(parts)
    if ext in {".pptx", ".ppt"}:
        from pptx import Presentation
        prs = Presentation(path)
        parts = []
        for i, slide in enumerate(prs.slides, 1):
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    texts.append(shape.text.strip())
            if texts:
                parts.append(f"[SLIDE {i}]\n" + "\n".join(texts))
        return "\n".join(parts)
    if ext == ".pdf":
        try:
            import pdfplumber
            with pdfplumber.open(path) as pdf:
                return "\n\n".join((p.extract_text() or "") for p in pdf.pages)
        except Exception:
            from pypdf import PdfReader
            return "\n\n".join((p.extract_text() or "") for p in PdfReader(str(path)).pages)
    if ext in {".xlsx", ".xls", ".ods"}:
        import pandas as pd
        xls = pd.ExcelFile(path)
        blocks = []
        for sheet in xls.sheet_names:
            df = pd.read_excel(path, sheet_name=sheet, nrows=None)
            blocks.append(f"[SHEET: {sheet}]\n{df.to_csv(index=False)}")
        return "\n\n".join(blocks)
    return path.read_text(encoding="utf-8", errors="ignore")


def _chunk(text: str, size: int = 14000, overlap: int = 700) -> list[str]:
    if not text:
        return []
    out = []
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + size)
        out.append(text[start:end])
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return out


def _ask(prompt: str) -> str:
    response = _model().generate_content(model=get_text_model(), contents=prompt)
    return (getattr(response, "text", "") or "").strip()


def _summarize_long(text: str, title: str, instruction: str) -> str:
    chunks = _chunk(text)
    if not chunks:
        return "Documento sem texto extraível."
    notes = []
    for i, chunk in enumerate(chunks, 1):
        notes.append(_ask(
            "Você é um analista de documentos. Trabalhe somente com o trecho abaixo; não invente fatos. "
            f"Documento: {title}\nTrecho {i}/{len(chunks)}\n"
            f"TAREFA: {instruction}\n\n{chunk}"
        ))
    if len(notes) == 1:
        return notes[0]
    joined = "\n\n--- RESUMO DE TRECHO ---\n\n".join(notes)
    return _ask(
        "Consolide os resumos abaixo em um único relatório coerente. Preserve fatos, números e termos do documento. "
        "Indique explicitamente quando uma informação não estiver disponível. Não invente.\n\n"
        f"DOCUMENTO: {title}\n\n{joined}"
    )


def document_workspace(parameters: dict | None = None, player=None, **_) -> str:
    p = parameters or {}
    action = str(p.get("action") or "analyze").lower()
    raw = p.get("file_paths") or p.get("source_files") or p.get("file_path") or p.get("source_file")
    paths = [Path(x) for x in raw] if isinstance(raw, list) else [Path(raw)] if raw else []
    paths = [x for x in paths if x.exists() and x.is_file()][:32]
    if not paths:
        return "Nenhum arquivo válido foi fornecido."

    instruction = str(p.get("instruction") or "Analise o documento em profundidade, extraindo fatos, dados, estrutura e pontos importantes.")

    if action in {"analyze", "summarize", "extract", "review"}:
        results = []
        for path in paths:
            text = _read_text(path)
            if action == "extract":
                out = path.with_name(f"{path.stem}_texto_extraido.txt")
                out.write_text(text, encoding="utf-8")
                results.append(f"{path.name}: {len(text):,} caracteres extraídos → {out.name}")
            else:
                result = _summarize_long(text, path.name, instruction if action == "review" else ("Resuma" if action == "summarize" else instruction))
                results.append(f"===== {path.name} =====\n{result}")
        return "\n\n".join(results)

    if action in {"compare", "compare_versions", "diff"}:
        if len(paths) < 2:
            return "A comparação precisa de pelo menos dois arquivos."
        prepared = []
        for path in paths[:8]:
            text = _read_text(path)
            prepared.append(f"===== {path.name} =====\n{text[:120000]}")
        return _ask(
            "Compare os documentos abaixo como um revisor técnico. Identifique alterações de conteúdo, estrutura, números, "
            "seções adicionadas/removidas, diferenças importantes e possíveis impactos. Não invente alterações não presentes. "
            "Para código, destaque mudanças comportamentais e potenciais regressões.\n\n" + "\n\n".join(prepared)
        )

    if action in {"index", "profile", "info"}:
        rows = []
        for path in paths:
            text = _read_text(path)
            rows.append(f"{path.name}: {len(text):,} caracteres, {len(_chunk(text))} blocos, extensão {path.suffix.lower() or '[sem extensão]'}")
        return "\n".join(rows)

    return "Ação desconhecida. Use analyze, summarize, extract, compare, compare_versions ou info."
