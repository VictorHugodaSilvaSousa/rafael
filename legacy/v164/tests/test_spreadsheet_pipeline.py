from __future__ import annotations

import json


def test_spreadsheet_pipeline_preview_diff_is_read_only(tmp_path):
    from openpyxl import Workbook
    from actions.spreadsheet_pipeline import spreadsheet_pipeline

    source = tmp_path / "origem.csv"
    source.write_text("nome\nAna Silva\nBruno Souza\n", encoding="utf-8")
    destination = tmp_path / "alunos.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Alunos"
    sheet.append(["nome"])
    sheet.append(["Ana Silva"])
    workbook.save(destination)
    workbook.close()

    result = json.loads(spreadsheet_pipeline({"action": "preview_diff", "source_files": [str(source)], "destination_path": str(destination)}))
    assert result["ok"] is True
    assert result["preview_only"] is True
    assert result["new_names"] == ["Bruno Souza"]
    assert result["duplicates"] == ["Ana Silva"]
    assert destination.exists()


def test_spreadsheet_pipeline_apply_requires_confirmation():
    from actions.spreadsheet_pipeline import spreadsheet_pipeline
    result = json.loads(spreadsheet_pipeline({"action": "apply"}))
    assert result["ok"] is True
    assert result["requires_confirmation"] is True
