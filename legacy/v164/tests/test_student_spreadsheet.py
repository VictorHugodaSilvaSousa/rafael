import json


def call(tmp_path, **params):
    from actions.student_spreadsheet import student_spreadsheet

    params.setdefault("file_path", str(tmp_path / "alunos.xlsx"))
    return json.loads(student_spreadsheet(params))


def test_student_spreadsheet_create_add_list_and_update(tmp_path):
    created = call(tmp_path, action="create", columns=["id", "nome", "turma", "nota"])
    assert created["ok"] is True
    assert "Nova planilha" in created["message"]
    assert created["columns"] == ["id", "nome", "turma", "nota"]

    added = call(
        tmp_path,
        action="add",
        fields_json=json.dumps({"id": "1", "nome": "Ana", "turma": "8A", "nota": 9.5}),
    )
    assert added["ok"] is True
    assert added["row_index"] == 1
    assert added["backup"].endswith(".xlsx")

    listed = call(tmp_path, action="list")
    assert listed["total"] == 1
    assert listed["rows"][0]["nome"] == "Ana"
    assert listed["rows"][0]["nota"] == 9.5

    updated = call(
        tmp_path,
        action="update",
        match_column="id",
        match_value="1",
        fields_json=json.dumps({"nota": 10, "turma": "8B"}),
    )
    assert updated["ok"] is True
    listed_again = call(tmp_path, action="list")
    assert listed_again["rows"][0]["turma"] == "8B"
    assert listed_again["rows"][0]["nota"] == 10


def test_student_spreadsheet_info_says_existing_file_was_loaded(tmp_path):
    created = call(tmp_path, action="create", columns=["id", "nome"])
    assert created["ok"] is True

    info = call(tmp_path, action="info")

    assert info["ok"] is True
    assert "existente carregada" in info["message"]
    assert "nenhuma planilha foi criada" in info["message"]


def test_student_spreadsheet_remove_requires_confirmation_and_creates_backup(tmp_path):
    call(tmp_path, action="create", columns=["id", "nome"])
    call(tmp_path, action="add", fields_json=json.dumps({"id": "1", "nome": "Ana"}))

    denied = call(tmp_path, action="remove", match_column="id", match_value="1")
    assert denied["ok"] is True
    assert denied["requires_confirmation"] is True
    assert call(tmp_path, action="info")["rows"] == 1

    removed = call(tmp_path, action="remove", match_column="id", match_value="1", confirmed=True)
    assert removed["ok"] is True
    assert removed["removed"] == 1
    assert call(tmp_path, action="info")["rows"] == 0


def test_student_spreadsheet_rejects_unknown_columns_without_mutating(tmp_path):
    call(tmp_path, action="create", columns=["id", "nome"])
    result = call(tmp_path, action="add", fields_json=json.dumps({"id": "1", "email_inexistente": "x"}))
    assert result["ok"] is True
    assert "não encontradas" in result["message"]
    assert call(tmp_path, action="info")["rows"] == 0


def test_student_spreadsheet_requires_one_match_for_update(tmp_path):
    call(tmp_path, action="create", columns=["id", "nome"])
    call(tmp_path, action="add", fields_json=json.dumps({"id": "1", "nome": "Ana"}))
    call(tmp_path, action="add", fields_json=json.dumps({"id": "2", "nome": "Ana"}))
    result = call(
        tmp_path,
        action="update",
        match_column="nome",
        match_value="Ana",
        fields_json=json.dumps({"nome": "Ana Clara"}),
    )
    assert result["ok"] is True
    assert result["matches"] == 2


def test_student_spreadsheet_rejects_existing_file_as_new_without_confirmation(tmp_path):
    call(tmp_path, action="create", columns=["id", "nome"])

    result = call(tmp_path, action="create", columns=["id", "nome"])

    assert result["ok"] is True
    assert result["requires_confirmation"] is True
    assert "já existe" in result["message"]
    assert "criada" not in result["message"]


def test_student_spreadsheet_info_does_not_mutate_existing_file(tmp_path):
    call(tmp_path, action="create", columns=["id", "nome"])
    path = tmp_path / "alunos.xlsx"
    before = path.read_bytes()

    info = call(tmp_path, action="info")

    assert info["ok"] is True
    assert path.read_bytes() == before
    assert info["rows"] == 0



def test_student_spreadsheet_create_message_is_explicit(tmp_path):
    created = call(tmp_path, action="create", columns=["id", "nome"])

    assert created["ok"] is True
    assert created["message"] == "Nova planilha de alunos criada e salva neste caminho."
