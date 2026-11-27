import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.student_import import extract_names, student_import


def test_extract_names_from_csv_and_deduplicate(tmp_path):
    source = tmp_path / "export.csv"
    source.write_text("Nome;Curso\nAna Souza;Curso A\nAna Souza;Curso A\nBruno Lima;Curso B\n", encoding="utf-8")
    names = extract_names([str(source)])
    assert [item["nome"] for item in names] == ["Ana Souza", "Bruno Lima"]


def test_extract_names_from_xlsx_and_import_to_xlsx(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    source = tmp_path / "export.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["Nome completo", "Turma"])
    sheet.append(["Carla Mendes", "8A"])
    sheet.append(["Diego Alves", "8B"])
    workbook.save(source)

    destination = tmp_path / "alunos.xlsx"
    preview = json.loads(student_import({"action": "preview", "source_files": [str(source)]}))
    assert preview["total"] == 2
    pending = json.loads(student_import({"action": "run", "source_files": [str(source)], "destination_path": str(destination)}))
    assert pending["requires_confirmation"] is True
    result = json.loads(student_import({"action": "run", "source_files": [str(source)], "destination_path": str(destination), "confirmed": True}))
    assert result["ok"] is True
    assert result["added"] == 2


def test_csv_destination_preserves_semicolon(tmp_path):
    source = tmp_path / "source.csv"
    destination = tmp_path / "dest.csv"
    source.write_text("Nome;Curso\nEva Martins;A\n", encoding="utf-8")
    destination.write_text("Nome;Turma\nExistente;B\n", encoding="utf-8")
    result = json.loads(student_import({
        "action": "run",
        "source_file": str(source),
        "destination_path": str(destination),
        "confirmed": True,
    }))
    assert result["ok"] is True
    assert ";" in destination.read_text(encoding="utf-8")
    assert "Eva Martins" in destination.read_text(encoding="utf-8")


def test_disabled_daily_run_is_a_noop_and_enabled_run_records_metadata(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    history = tmp_path / "student_import_history.jsonl"
    source = tmp_path / "daily.csv"
    destination = tmp_path / "daily.xlsx"
    source.write_text("nome\nIara Fernandes\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    monkeypatch.setattr(mod, "DEFAULT_HISTORY", history)

    skipped = json.loads(student_import({"action": "run_config"}))
    assert skipped["skipped"] is True
    assert not destination.exists()

    config.write_text(json.dumps({
        "enabled": True,
        "source_files": [str(source)],
        "destination_path": str(destination),
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "run_config"}))
    assert result["ok"] is True
    assert result["automatic"] is True
    assert history.exists()
    assert "Iara Fernandes" not in history.read_text(encoding="utf-8")


def test_unknown_sheet_is_reported_instead_of_using_another_sheet(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    source = tmp_path / "multi.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.title = "Alunos"
    workbook["Alunos"].append(["Nome"])
    workbook["Alunos"].append(["João Silva"])
    workbook.create_sheet("Notas")
    workbook.save(source)
    result = json.loads(student_import({
        "action": "preview",
        "source_files": [str(source)],
        "source_sheet": "Inexistente",
    }))
    assert result["ok"] is False
    assert "não existe" in result["error"]


def test_auto_upload_requires_confirmation_and_updates_once(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    history = tmp_path / "student_import_history.jsonl"
    source = tmp_path / "received.csv"
    destination = tmp_path / "modelo.xlsx"
    source.write_text("Nome\nMarina Costa\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    monkeypatch.setattr(mod, "DEFAULT_HISTORY", history)

    pending = json.loads(student_import({
        "action": "configure_auto_upload",
        "destination_path": str(destination),
    }))
    assert pending["requires_confirmation"] is True
    assert not config.exists()

    enabled = json.loads(student_import({
        "action": "configure_auto_upload",
        "destination_path": str(destination),
        "destination_name_column": "Nome completo",
        "confirmed": True,
    }))
    assert enabled["enabled"] is True

    first = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert first["ok"] is True
    assert first["added"] == 1
    second = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert second["skipped"] is True
    assert second["duplicate"] is True

    workbook = openpyxl.load_workbook(destination, data_only=True)
    values = [row[0] for row in workbook.active.iter_rows(min_row=2, values_only=True)]
    assert values == ["Marina Costa"]
    assert "Marina Costa" not in history.read_text(encoding="utf-8")


def test_auto_upload_disabled_does_not_mutate_destination(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    source = tmp_path / "received.csv"
    destination = tmp_path / "modelo.xlsx"
    source.write_text("Nome\nPedro Santos\n", encoding="utf-8")
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    result = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert result["skipped"] is True
    assert not destination.exists()


def test_auto_upload_status_is_metadata_only(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(tmp_path / "modelo.xlsx"),
        "processed_uploads": {"private-signature": "2026-08-17T10:00:00"},
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "auto_upload_status"}))
    assert result["enabled"] is True
    assert result["processed_uploads"] == 1
    assert "private-signature" not in json.dumps(result)


def test_auto_upload_preserves_daily_schedule_config(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    config.write_text(json.dumps({"enabled": True, "hour": 18, "minute": 30}), encoding="utf-8")
    result = json.loads(student_import({
        "action": "configure_auto_upload",
        "destination_path": str(tmp_path / "dest.csv"),
        "confirmed": True,
    }))
    assert result["ok"] is True
    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved["enabled"] is True
    assert saved["hour"] == 18
    assert saved["minute"] == 30


def test_auto_upload_custom_source_name_column(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    source = tmp_path / "source.csv"
    destination = tmp_path / "dest.csv"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    source.write_text("Pessoa;Curso\nElisa Ramos;Matemática\n", encoding="utf-8")
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_source_name_column": "Pessoa",
        "auto_upload_destination_path": str(destination),
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert result["ok"] is True
    assert result["added"] == 1
    assert "Elisa Ramos" in destination.read_text(encoding="utf-8")


def test_auto_upload_invalid_destination_is_rejected(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    result = json.loads(student_import({
        "action": "configure_auto_upload",
        "destination_path": str(tmp_path / "modelo.pdf"),
        "confirmed": True,
    }))
    assert result["ok"] is False
    assert not config.exists()


def test_auto_upload_source_update_can_add_new_names(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    source = tmp_path / "source.csv"
    destination = tmp_path / "dest.csv"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    source.write_text("Nome\nAline Souza\n", encoding="utf-8")
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(destination),
    }), encoding="utf-8")
    first = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert first["added"] == 1
    source.write_text("Nome\nAline Souza\nBianca Lima\n", encoding="utf-8")
    second = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert second["ok"] is True
    assert second["added"] == 1
    assert "Bianca Lima" in destination.read_text(encoding="utf-8")


def test_auto_upload_disable_requires_confirmation(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    config.write_text(json.dumps({"auto_upload_enabled": True}), encoding="utf-8")
    pending = json.loads(student_import({"action": "disable_auto_upload"}))
    assert pending["requires_confirmation"] is True
    assert json.loads(config.read_text(encoding="utf-8"))["auto_upload_enabled"] is True


def test_supported_extensions_include_requested_sources():
    import actions.student_import as mod
    assert {".csv", ".xlsx", ".html", ".htm", ".json", ".ods", ".pdf"} <= mod.SUPPORTED_SOURCE_EXTENSIONS
    assert {".csv", ".xlsx", ".ods"} <= mod.SUPPORTED_DESTINATION_EXTENSIONS


def test_auto_upload_state_is_bounded(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "processed_uploads": {f"signature-{i}": "time" for i in range(250)},
    }), encoding="utf-8")
    result = json.loads(student_import({
        "action": "configure_auto_upload",
        "destination_path": str(tmp_path / "dest.csv"),
        "confirmed": True,
    }))
    assert result["ok"] is True
    saved = json.loads(config.read_text(encoding="utf-8"))
    assert len(saved["processed_uploads"]) == 200


def test_auto_upload_no_names_does_not_mark_source(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "student_import.json"
    source = tmp_path / "source.csv"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    source.write_text("Curso\nMatemática\n", encoding="utf-8")
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(tmp_path / "dest.csv"),
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert result["ok"] is False
    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved.get("processed_uploads", {}) == {}


def test_auto_upload_status_default_is_disabled(tmp_path, monkeypatch):
    import actions.student_import as mod
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", tmp_path / "missing.json")
    result = json.loads(student_import({"action": "auto_upload_status"}))
    assert result["enabled"] is False
    assert result["processed_uploads"] == 0


def test_auto_upload_does_not_execute_formulas_as_names(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    import actions.student_import as mod

    config = tmp_path / "config.json"
    source = tmp_path / "source.xlsx"
    destination = tmp_path / "dest.xlsx"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    book = openpyxl.Workbook()
    book.active.append(["Nome"])
    book.active.append(["Carlos Oliveira"])
    book.active.append(["=2+2"])
    book.save(source)
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(destination),
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert result["ok"] is True
    workbook = openpyxl.load_workbook(destination, data_only=False)
    values = [row[0] for row in workbook.active.iter_rows(min_row=2, values_only=True)]
    assert values == ["Carlos Oliveira"]


def test_auto_upload_preserves_existing_rows_and_backup(tmp_path, monkeypatch):
    import actions.student_import as mod

    config = tmp_path / "config.json"
    source = tmp_path / "source.csv"
    destination = tmp_path / "dest.csv"
    monkeypatch.setattr(mod, "DEFAULT_CONFIG", config)
    source.write_text("Nome\nFábio Dias\n", encoding="utf-8")
    destination.write_text("Nome\nAntigo Nome\n", encoding="utf-8")
    config.write_text(json.dumps({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(destination),
    }), encoding="utf-8")
    result = json.loads(student_import({"action": "auto_upload", "source_file": str(source)}))
    assert result["ok"] is True
    text = destination.read_text(encoding="utf-8")
    assert "Antigo Nome" in text and "Fábio Dias" in text
    assert result["backup"]
