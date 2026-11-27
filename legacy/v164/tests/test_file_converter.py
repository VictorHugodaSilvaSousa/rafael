from pathlib import Path

from actions.file_converter import convert_file


def test_text_to_pdf(tmp_path):
    src = tmp_path / "nota.txt"
    src.write_text("Olá Rafael\nLinha 2", encoding="utf-8")
    out = convert_file(src, "pdf")
    assert "Convertido para PDF" in out
    assert (tmp_path / "nota_converted.pdf").exists()


def test_json_to_csv(tmp_path):
    src = tmp_path / "dados.json"
    src.write_text('[{"nome":"Ana","idade":20}]', encoding="utf-8")
    out = convert_file(src, "csv")
    assert "Convertido" in out
    assert (tmp_path / "dados_converted.csv").exists()
