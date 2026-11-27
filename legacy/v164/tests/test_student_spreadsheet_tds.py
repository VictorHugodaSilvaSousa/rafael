import json

from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill


def make_tds_model(path):
    workbook = Workbook()
    first = workbook.active
    first.title = "TDS1"
    sheets = {
        "TDS1": ["Nome do Aluno", "Ética Aplicada à Informática", "Web Design", "Observações", "Data da última comunicação", "Column 12", "Contato"],
        "TDS2": ["Nome do Aluno", "Banco de Dados", "Programação Web", "Observações", "Data da última comunicação"],
        "TDS3": ["Nome do Aluno", "Banco de Dados II", "Sistemas Operacionais", "Observações"],
    }
    for index, (name, headers) in enumerate(sheets.items()):
        ws = first if index == 0 else workbook.create_sheet(name)
        ws.title = name
        for col, header in enumerate(headers, 1):
            ws.cell(1, col, header)
        ws.freeze_panes = "B2"
        ws.cell(1, 3).fill = PatternFill("solid", fgColor="5B3F86")
    first.append(["Ana Silva", "", 8.5, "", "", "", "111"])
    first.append(["Bruno Lima", "", 7.0, "", "", "", "222"])
    # Add a styled but empty row: it must not be counted as a student.
    for col in range(1, first.max_column + 1):
        first.cell(10, col)._style = first.cell(1, col)._style
    workbook.save(path)


def call(path, **params):
    from actions.student_spreadsheet import student_spreadsheet

    params.setdefault("file_path", str(path))
    return json.loads(student_spreadsheet(params))


def test_profile_detects_tds_tabs_courses_and_ignores_placeholder(tmp_path):
    path = tmp_path / "modelo.xlsx"
    make_tds_model(path)

    result = call(path, action="profile")

    assert result["ok"] is True
    assert result["sheet_names"] == ["TDS1", "TDS2", "TDS3"]
    assert result["total_rows"] == 2
    tds1 = result["sheets"][0]
    assert tds1["name_column"] == "Nome do Aluno"
    assert "Web Design" in tds1["course_columns"]
    assert "Column 12" not in tds1["course_columns"]


def test_info_on_multitab_model_returns_profile_without_mutation(tmp_path):
    path = tmp_path / "modelo.xlsx"
    make_tds_model(path)
    before = path.read_bytes()

    result = call(path, action="info")

    assert result["ok"] is True
    assert result["sheet_names"] == ["TDS1", "TDS2", "TDS3"]
    assert path.read_bytes() == before


def test_update_by_name_alias_preserves_other_sheets_and_style(tmp_path):
    path = tmp_path / "modelo.xlsx"
    make_tds_model(path)

    result = call(
        path,
        action="update",
        sheet_name="TDS1",
        match_column="nome",
        match_value="Ana Silva",
        fields_json={"Web Design": 10, "Observações": "Contato realizado"},
    )

    assert result["ok"] is True
    assert result["sheet"] == "TDS1"
    assert result["backup"].endswith(".xlsx")
    workbook = load_workbook(path, data_only=False)
    assert workbook.sheetnames == ["TDS1", "TDS2", "TDS3"]
    assert workbook["TDS1"]["C2"].value == 10
    assert workbook["TDS1"]["D2"].value == "Contato realizado"
    assert workbook["TDS1"]["C1"].fill.fgColor.rgb.endswith("5B3F86")
    workbook.close()


def test_bulk_add_previews_then_adds_without_duplicate_names(tmp_path):
    path = tmp_path / "modelo.xlsx"
    make_tds_model(path)

    preview = call(
        path,
        action="bulk_add",
        sheet_name="TDS2",
        records_json=[
            {"Nome do Aluno": "Carlos Souza", "Programação Web": 9},
            {"Nome do Aluno": "Ana Silva", "Programação Web": 8},
        ],
    )
    assert preview["ok"] is True
    assert preview["requires_confirmation"] is True
    assert preview["total"] == 2

    applied = call(
        path,
        action="bulk_add",
        sheet_name="TDS2",
        records_json=[
            {"Nome do Aluno": "Carlos Souza", "Programação Web": 9},
            {"Nome do Aluno": "Ana Silva", "Programação Web": 8},
        ],
        confirmed=True,
    )
    assert applied["ok"] is True
    assert applied["added"] == 2
    listed = call(path, action="list", sheet_name="TDS2", limit=10)
    assert listed["total"] == 2
    assert {row["Nome do Aluno"] for row in listed["rows"]} == {"Carlos Souza", "Ana Silva"}


def test_find_all_searches_name_across_tds_tabs(tmp_path):
    path = tmp_path / "modelo.xlsx"
    make_tds_model(path)
    workbook = load_workbook(path)
    workbook["TDS2"].append(["Ana Silva", "", "", "", ""])
    workbook.save(path)
    workbook.close()

    result = call(path, action="find_all", match_column="nome", match_value="Ana Silva")

    assert result["ok"] is True
    assert result["total"] == 2
    assert {row["sheet"] for row in result["rows"]} == {"TDS1", "TDS2"}


def make_activity_model(path):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Web Design"
    headers = [
        "Nome do aluno",
        "Matéria",
        "Status",
        "Hits no curso",
        "Dias com acesso",
        "Observações",
    ]
    worksheet.append(headers)
    worksheet.append(["Ana Silva", "Web Design", "Ativo", 2, 1, ""])
    worksheet.append(["Ana Silva", "Lógica", "Não Ativo", 0, 0, ""])
    worksheet.freeze_panes = "A2"
    workbook.create_sheet("Acompanhamento").append(headers)
    workbook.save(path)


def test_profile_detects_activity_by_row_layout(tmp_path):
    path = tmp_path / "atividade.xlsx"
    make_activity_model(path)

    result = call(path, action="profile")

    assert result["ok"] is True
    assert result["sheet_names"] == ["Web Design", "Acompanhamento"]
    web_design = result["sheets"][0]
    assert web_design["layout"] == "activity_by_row"
    assert web_design["row_fields"] == ["Nome do aluno", "Matéria", "Status", "Observações"]
    assert "Matéria" not in web_design["course_columns"]
    assert "Status" not in web_design["course_columns"]


def test_activity_add_requires_subject_and_updates_exact_row(tmp_path):
    path = tmp_path / "atividade.xlsx"
    make_activity_model(path)

    rejected = call(
        path,
        action="add",
        sheet_name="Web Design",
        fields_json={"nome": "Carlos Souza", "status": "Ativo"},
    )
    assert rejected["ok"] is True
    assert "matéria" in rejected["message"]

    updated = call(
        path,
        action="update",
        sheet_name="Web Design",
        match_column="nome",
        match_value="Ana Silva",
        subject_value="Web Design",
        fields_json={"status": "Não Ativo", "observacoes": "Contato realizado"},
    )
    assert updated["ok"] is True
    workbook = load_workbook(path, data_only=False)
    assert workbook["Web Design"]["C2"].value == "Não Ativo"
    assert workbook["Web Design"]["F2"].value == "Contato realizado"
    workbook.close()


def test_activity_bulk_deduplicates_by_name_and_subject(tmp_path):
    path = tmp_path / "atividade.xlsx"
    make_activity_model(path)

    preview = call(
        path,
        action="bulk_add",
        sheet_name="Web Design",
        records_json=[
            {"nome": "Ana Silva", "materia": "Web Design", "status": "Ativo"},
            {"nome": "Ana Silva", "materia": "Banco de Dados", "status": "Ativo"},
        ],
    )
    assert preview["ok"] is True
    assert preview["duplicates"] == ["Ana Silva — Web Design"]

    applied = call(
        path,
        action="bulk_add",
        sheet_name="Web Design",
        records_json=[
            {"nome": "Ana Silva", "materia": "Web Design", "status": "Ativo"},
            {"nome": "Ana Silva", "materia": "Banco de Dados", "status": "Ativo"},
        ],
        confirmed=True,
    )
    assert applied["ok"] is True
    assert applied["added"] == 1
    assert applied["skipped_duplicates"] == 1
