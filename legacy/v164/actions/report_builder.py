"""Relatórios e PDFs locais, com pesquisa opcional sob demanda."""
from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = ROOT / "memory" / "reports"
MAX_TEXT = 35_000
MAX_TITLE = 180


def _clean(value: Any, limit: int = 1000) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _urls(text: str) -> list[str]:
    urls = re.findall(r"https?://[^\s)\]>]+", str(text or ""))
    return list(dict.fromkeys(u.rstrip(".,;\"'") for u in urls))[:30]


def _safe_name(text: str) -> str:
    name = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(text or "relatorio").strip())
    return (name[:90] or "relatorio").strip("_")


def _markdown(title: str, content: str, sources: list[str]) -> str:
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    lines = [f"# {title}", "", f"Data: {now}", "", content[:MAX_TEXT], "", "## Links e fontes"]
    if sources:
        lines.extend(f"- {u}" for u in sources[:30])
    else:
        lines.append("- Nenhuma fonte URL foi identificada automaticamente.")
    lines.extend(["", "## Observação", "Este relatório foi gerado localmente. Verifique fontes primárias e a data das informações antes de usar o conteúdo em decisões importantes."])
    return "\n".join(lines)


def _write_pdf(title: str, markdown_text: str, output_path: Path) -> tuple[bool, str | None]:
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.enums import TA_LEFT
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
        from reportlab.lib.units import mm
    except ImportError:
        return False, "Pacote opcional 'reportlab' não está instalado. O relatório Markdown continua disponível."

    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("RafaelBody", parent=styles["BodyText"], fontName="Helvetica", fontSize=9, leading=12, spaceAfter=6, alignment=TA_LEFT)
    heading = ParagraphStyle("RafaelHeading", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, spaceBefore=8, spaceAfter=6)
    title_style = ParagraphStyle("RafaelTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=16, leading=19, spaceAfter=10)

    doc = SimpleDocTemplate(str(output_path), pagesize=A4, leftMargin=16*mm, rightMargin=16*mm, topMargin=16*mm, bottomMargin=16*mm)
    story = []
    for raw in markdown_text.splitlines():
        line = raw.strip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        if line.startswith("# "):
            story.append(Paragraph(html.escape(line[2:]), title_style))
        elif line.startswith("## "):
            story.append(Paragraph(html.escape(line[3:]), heading))
        elif line.startswith("- "):
            story.append(Paragraph("• " + html.escape(line[2:]), body))
        elif re.match(r"^\d+\. ", line):
            story.append(Paragraph(html.escape(line), body))
        elif line.startswith("> "):
            story.append(Paragraph(html.escape(line[2:]), body))
        else:
            # Keep links clickable when reportlab supports them.
            safe = html.escape(line)
            safe = re.sub(r"(https?://[^\s<]+)", r'<link href="\1" color="blue">\1</link>', safe)
            story.append(Paragraph(safe, body))
    doc.build(story)
    return True, None


def build_report(parameters: dict[str, Any] | None = None, player=None) -> dict[str, Any]:
    args = parameters if isinstance(parameters, dict) else {}
    action = _clean(args.get("action", "create"), 30).lower()
    title = _clean(args.get("title") or args.get("topic") or "Relatório Rafael", MAX_TITLE)
    content = str(args.get("content") or "").strip()
    query = _clean(args.get("query") or args.get("topic"), 500)
    source_urls = [str(u).strip() for u in (args.get("source_urls") or []) if str(u).strip()][:30]
    make_pdf = bool(args.get("pdf", False))
    do_research = bool(args.get("research", False)) or action in {"research", "deep_research"}

    if do_research and query:
        from actions.web_search import web_search
        content = str(web_search({"mode": "research", "query": query}, player=player) or "").strip()
        source_urls.extend(_urls(content))
        source_urls = list(dict.fromkeys(source_urls))[:30]
    if not content:
        return {"ok": False, "message": "Informe um conteúdo ou um tema para pesquisa."}

    markdown = _markdown(title, content, source_urls)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = REPORT_DIR / f"{stamp}_{_safe_name(title)}"
    md_path = base.with_suffix(".md")
    md_path.write_text(markdown, encoding="utf-8")

    pdf_path = None
    pdf_error = None
    if make_pdf:
        ok, pdf_error = _write_pdf(title, markdown, base.with_suffix(".pdf"))
        if ok:
            pdf_path = str(base.with_suffix(".pdf"))

    return {
        "ok": True,
        "title": title,
        "markdown_path": str(md_path),
        "pdf_path": pdf_path,
        "sources": source_urls,
        "source_count": len(source_urls),
        "pdf_available": bool(pdf_path),
        "pdf_error": pdf_error,
        "message": "Relatório criado localmente. Nenhuma publicação ou envio automático foi realizado.",
    }


__all__ = ["build_report"]
