"""Ferramenta escrever: grava só na pasta própria, nunca sobrescreve, formatos e erros tratados."""
from actions.escrever import DECLARATION, escrever


def run(tmp_path, params, **kw):
    opened = []
    out = escrever(params, folder=tmp_path, opener=opened.append, **kw)
    return out, opened


def test_writes_text_opens_it_and_never_overwrites(tmp_path):
    out, opened = run(tmp_path, {"title": "Carta de Apresentação", "text": "Prezados,\n\nOlá."})
    assert out["ok"] and out["words"] == 2 and opened == [out["path"]]
    assert (tmp_path / "Carta_de_Apresentacao.txt").read_text(encoding="utf-8").startswith("Prezados")
    again, _ = run(tmp_path, {"title": "Carta de Apresentação", "text": "outra"})
    assert again["path"].endswith("Carta_de_Apresentacao-2.txt")
    assert (tmp_path / "Carta_de_Apresentacao.txt").exists()


def test_instruction_is_composed_by_the_writer_model(tmp_path):
    seen = []
    out, _ = run(tmp_path, {"title": "poema", "instruction": "um poema sobre o mar", "format": "md"},
                 compose=lambda ins: seen.append(ins) or "O mar azul.")
    assert out["ok"] and seen == ["um poema sobre o mar"] and out["path"].endswith(".md")


def test_docx_is_a_real_word_file(tmp_path):
    out, _ = run(tmp_path, {"title": "Relatório", "text": "Parágrafo um.\n\nParágrafo dois.", "format": "docx"})
    from docx import Document

    doc = Document(out["path"])
    assert [p.text for p in doc.paragraphs if p.text][-2:] == ["Parágrafo um.", "Parágrafo dois."]


def test_failures_are_reported_not_raised(tmp_path):
    assert not run(tmp_path, {"title": "x"})[0]["ok"]
    assert not run(tmp_path, {"title": "x", "text": "a", "format": "exe"})[0]["ok"]
    assert not run(tmp_path, {"title": "x", "instruction": "algo"}, compose=lambda ins: None)[0]["ok"]
    assert list(tmp_path.iterdir()) == []


def test_no_path_parameter_and_names_are_sanitized(tmp_path):
    out, _ = run(tmp_path, {"title": "../../Windows/evil", "text": "oi", "path": "C:/Windows/x.txt", "folder": "C:/"})
    assert out["ok"] and tmp_path in __import__("pathlib").Path(out["path"]).parents
    assert ".." not in out["path"].replace(str(tmp_path), "")
    assert "path" not in DECLARATION["parameters"]["properties"]


def test_open_false_does_not_open(tmp_path):
    out, opened = run(tmp_path, {"title": "n", "text": "oi", "open": False})
    assert out["ok"] and opened == [] and not out["opened"]
