"""Analisar estrutura de pastas: tipo, papel das subpastas, problemas e privacidade. Só leitura."""
import json

from actions.project_organizer import project_organizer
from core.folder_analyzer import analyze


def build(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "docs").mkdir()
    (tmp_path / "vazia").mkdir()
    (tmp_path / "src" / "app.py").write_text("print(1)", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("PyQt6==6.7\npytest\nrequests\n", encoding="utf-8")
    (tmp_path / ".env").write_text("SEGREDO=abc123", encoding="utf-8")
    (tmp_path / ".git").mkdir()
    return tmp_path


def test_identifies_python_project_with_frameworks_and_roles(tmp_path):
    out = analyze(build(tmp_path))
    kinds = {k["kind"] for k in out["identified"]}
    assert {"Python", "Repositório Git"} <= kinds
    python = next(k for k in out["identified"] if k["kind"] == "Python")
    assert {"PyQt6", "pytest", "requests"} <= set(python["frameworks"])
    assert out["folder_roles"]["src"] == "código-fonte" and out["folder_roles"]["tests"] == "testes"
    assert "Python" in out["message"] or "projeto Python" in out["message"]


def test_problems_found_and_secrets_never_read(tmp_path):
    out = analyze(build(tmp_path))
    text = " ".join(out["problems"])
    assert "README" in text and "vazia" in text and "sensível" in text and ".gitignore" in text
    assert "abc123" not in json.dumps(out, ensure_ascii=False)


def test_identifies_other_kinds(tmp_path):
    (tmp_path / "ProjectSettings").mkdir()
    (tmp_path / "Assets").mkdir()
    (tmp_path / "world").mkdir()
    (tmp_path / "world" / "level.dat").write_bytes(b"x")
    kinds = {(k["kind"], k["where"]) for k in analyze(tmp_path)["identified"]}
    assert ("Unity", ".") in kinds and ("Mundo de Minecraft", "world") in kinds


def test_media_collection_and_plain_folder(tmp_path):
    for i in range(6):
        (tmp_path / f"foto{i}.jpg").write_bytes(b"x")
    out = analyze(tmp_path)
    assert out["dominant_media"] == "imagens" and "coleção de imagens" in out["message"]
    empty = tmp_path / "outra"
    empty.mkdir()
    assert "sem marca de projeto" in analyze(empty)["message"]


def test_monorepo_subprojects_and_heavy_dirs_skipped(tmp_path):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text(json.dumps({"dependencies": {"react": "1", "vite": "1"}}), encoding="utf-8")
    (tmp_path / "web" / "node_modules" / "x").mkdir(parents=True)
    (tmp_path / "web" / "node_modules" / "x" / "package.json").write_text("{}", encoding="utf-8")
    found = [(k["kind"], k["where"], k["frameworks"]) for k in analyze(tmp_path)["identified"]]
    assert found == [("Node.js", "web", ["React", "Vite"])]


def test_rejects_bad_paths_and_wires_into_the_tool(tmp_path):
    assert not analyze(tmp_path / "nao_existe")["ok"]
    assert not analyze(tmp_path.anchor)["ok"]
    out = project_organizer({"action": "analyze", "path": str(build(tmp_path))})
    assert out["ok"] and out["read_only"] and out["files"] >= 3
    assert not project_organizer({"action": "analyze"})["ok"]
