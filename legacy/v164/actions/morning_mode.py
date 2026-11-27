"""Fast local morning briefing orchestration."""
from __future__ import annotations

import json
import re
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any

from actions.email_digest import unread_email_subjects
from memory.config_manager import load_api_keys


def _read_local_commitments(path_value: str, limit: int = 8) -> list[dict[str, str]]:
    path = Path(path_value).expanduser()
    if not path.is_file() or path.stat().st_size > 2_000_000:
        return []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    summaries = re.findall(r"SUMMARY(?:;[^:]*)?:(.*)", text)
    starts = re.findall(r"DTSTART(?:;[^:]*)?:(.*)", text)
    items = []
    for index, summary in enumerate(summaries[:limit]):
        items.append({"summary": summary.strip(), "start": starts[index].strip() if index < len(starts) else ""})
    return items


def morning_mode(open_tabs: bool = True, include_email: bool = True, city: str = "") -> dict[str, Any]:
    cfg = load_api_keys()
    urls = cfg.get("morning_work_urls", [])
    if not isinstance(urls, list):
        urls = []
    urls = [str(url).strip() for url in urls if isinstance(url, str) and str(url).strip().startswith(("http://", "https://"))][:12]
    opened = []
    if open_tabs:
        for url in urls:
            try:
                if webbrowser.open_new_tab(url):
                    opened.append(url)
            except Exception:
                continue
    email = unread_email_subjects(int(cfg.get("email", {}).get("max_unread", 5))) if include_email else {"ok": True, "skipped": True}
    calendar_path = str(cfg.get("calendar_ics_path", "")).strip()
    commitments = _read_local_commitments(calendar_path)
    weather = {
        "city": (city or cfg.get("weather_city", "")).strip(),
        "query": "weather",
        "note": "Use weather_report/web_search para obter a previsão atual; esta etapa não inventa dados meteorológicos.",
    }
    return {
        "ok": True,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "opened_tabs": opened,
        "email": email,
        "commitments": commitments,
        "weather": weather,
        "message": "Modo Bom Dia preparado; consulte a previsão atual pela ferramenta de clima antes de falar os dados.",
    }


if __name__ == "__main__":
    print(json.dumps(morning_mode(), ensure_ascii=False, indent=2))
