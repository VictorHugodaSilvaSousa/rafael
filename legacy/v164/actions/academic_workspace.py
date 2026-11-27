from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower())


def _read_table(path: Path):
    import pandas as pd
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return {"csv": pd.read_csv(path)}
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        return pd.read_excel(path, sheet_name=None)
    raise ValueError("Use CSV ou Excel para análise acadêmica estruturada.")


def _numeric_insights(df):
    import pandas as pd
    numeric = df.select_dtypes(include="number")
    insights = []
    for col in numeric.columns:
        s = pd.to_numeric(numeric[col], errors="coerce").dropna()
        if s.empty:
            continue
        insights.append({
            "column": str(col),
            "count": int(s.size),
            "mean": round(float(s.mean()), 2),
            "min": round(float(s.min()), 2),
            "max": round(float(s.max()), 2),
            "median": round(float(s.median()), 2),
            "missing": int(df[col].isna().sum()),
        })
    return insights


def _text_columns(df):
    return [str(c) for c in df.columns if df[c].dtype == "object"][:20]


def academic_workspace(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    params = dict(parameters or {})
    action = str(params.get("action", "analyze")).lower().strip()
    path = Path(str(params.get("file_path") or params.get("path") or "")).expanduser()
    if not path.is_file():
        return {"ok": False, "error": "Arquivo acadêmico não encontrado."}

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages[:50]):
            pages.append({"page": i + 1, "text": (page.extract_text() or "").strip()[:5000]})
        text = "\n".join(p["text"] for p in pages)
        return {"ok": True, "type": "pdf", "pages": len(reader.pages), "preview": text[:12000],
                "action": action}

    if suffix == ".docx":
        from docx import Document
        doc = Document(str(path))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        return {"ok": True, "type": "docx", "paragraphs": len(paragraphs), "preview": "\n".join(paragraphs[:300])[:12000]}

    try:
        tables = _read_table(path)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    result = {"ok": True, "type": suffix.lstrip("."), "sheets": {}}
    for name, df in list(tables.items())[:30]:
        result["sheets"][str(name)] = {
            "rows": int(len(df)), "columns": [str(c) for c in df.columns],
            "numeric_insights": _numeric_insights(df),
            "text_columns": _text_columns(df),
            "missing_cells": int(df.isna().sum().sum()),
        }
    result["academic_focus"] = "Desenvolvimento de Sistemas / IFB / SUAP"
    result["notes"] = [
        "Use numeric_insights para notas, médias e indicadores.",
        "Cruze colunas de aluno, disciplina e data para acompanhar evolução.",
        "Para Power BI, os dados podem ser exportados para uma tabela limpa CSV/XLSX antes da modelagem.",
    ]
    return result
