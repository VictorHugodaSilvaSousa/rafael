from pathlib import Path
from actions.spreadsheet_pipeline import spreadsheet_pipeline
from actions import skill_registry


def test_xlsx_crud(tmp_path):
    p = tmp_path / 'dados.xlsx'
    out = spreadsheet_pipeline({'action':'create','file_path':str(p),'sheet_name':'Dados','headers':['Nome','Status']})
    assert p.exists()
    spreadsheet_pipeline({'action':'add','file_path':str(p),'sheet_name':'Dados','fields_json':'{"Nome":"Ana","Status":"Ativa"}','confirmed':True})
    info = spreadsheet_pipeline({'action':'info','file_path':str(p),'sheet_name':'Dados'})
    assert 'Ana' not in info
    rows = spreadsheet_pipeline({'action':'list','file_path':str(p),'sheet_name':'Dados'})
    assert 'Ana' in rows
    spreadsheet_pipeline({'action':'update','file_path':str(p),'sheet_name':'Dados','row':2,'fields_json':'{"Status":"Inativa"}','confirmed':True})
    spreadsheet_pipeline({'action':'delete','file_path':str(p),'sheet_name':'Dados','row':2,'confirmed':True})
    rows = spreadsheet_pipeline({'action':'list','file_path':str(p),'sheet_name':'Dados'})
    assert 'Ana' not in rows


def test_new_skill_templates_are_available(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_registry, 'SKILLS_DIR', tmp_path)
    for name in ('pixel_intelligent_clicker','automated_form_pipeline','file_type_sorter_pro'):
        result = skill_registry.create_template(name, True)
        assert result['ok']
