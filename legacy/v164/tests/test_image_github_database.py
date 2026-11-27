import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_show_image_opens_temp_file_and_schedules_delete(monkeypatch, tmp_path):
    import actions.show_image as si
    import actions.web_search as ws

    results = [
        {"title": "x.svg", "mime": "image/svg+xml", "url": "https://upload.wikimedia.org/x.svg"},
        {"title": "cow.jpg", "mime": "image/jpeg", "url": "https://upload.wikimedia.org/cow.jpg",
         "thumb_url": "https://upload.wikimedia.org/thumb/cow.jpg", "page_url": "p"},
    ]
    opened, deletes = [], []
    monkeypatch.setattr(ws, "_commons_image_search", lambda q, max_results=8: results)
    monkeypatch.setattr(si, "_download", lambda url: b"jpgdata")
    monkeypatch.setattr(si, "TEMP_DIR", tmp_path)
    monkeypatch.setattr(si.os, "startfile", lambda p: opened.append(p), raising=False)
    monkeypatch.setattr(si, "_delete_later", lambda path, delay: deletes.append((path, delay)))

    r = si.show_image({"query": "cow", "keep_seconds": 30})
    assert r["ok"] and r["shown"] == "cow.jpg"
    assert Path(opened[0]).parent == tmp_path and Path(opened[0]).suffix == ".jpg"
    assert deletes == [(Path(opened[0]), 30.0)]


def test_show_image_rejects_non_wikimedia_urls():
    import pytest
    from actions.show_image import _download

    with pytest.raises(ValueError):
        _download("https://evil.example.com/a.jpg")
    with pytest.raises(ValueError):
        _download("http://upload.wikimedia.org/a.jpg")


def test_github_readme_validates_repo_and_code_needs_token(monkeypatch):
    import actions.github_research as gh

    monkeypatch.setattr(gh, "_token", lambda: "")
    assert not gh.github_research({"action": "readme", "repo": "../etc/passwd"})["ok"]
    assert "github_token" in gh.github_research({"action": "code", "query": "x"})["error"]


def test_database_expert_dialects():
    from actions.database_expert import database_expert

    assert "ON DUPLICATE KEY" in database_expert({"action": "generate", "kind": "upsert", "dialect": "mysql"})["sql"]
    assert "excluded.valor" in database_expert({"action": "generate", "kind": "upsert", "dialect": "sqlite"})["sql"]
    assert "EXCLUDED.valor" in database_expert({"action": "generate", "kind": "upsert"})["sql"]
    assert "ESR" in database_expert({"action": "explain", "dialect": "mongo"})["dialect_notes"]
