from pathlib import Path
from actions import file_processor


def test_file_processor_accepts_multiple_text_files(tmp_path):
    a = tmp_path / "a.txt"
    b = tmp_path / "b.txt"
    a.write_text("arquivo A", encoding="utf-8")
    b.write_text("arquivo B", encoding="utf-8")

    result = file_processor.file_processor({
        "file_paths": [str(a), str(b)],
        "action": "word_count",
    })

    assert "1/2" in result
    assert "2/2" in result
    assert "a.txt" in result
    assert "b.txt" in result


def test_file_processor_deduplicates_multiple_paths(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("um dois", encoding="utf-8")
    result = file_processor.file_processor({
        "file_paths": [str(a), str(a)],
        "action": "word_count",
    })
    assert "2/2" not in result
    assert "Word count: 2 words" in result


def test_file_processor_rejects_missing_batch_files(tmp_path):
    result = file_processor.file_processor({
        "file_paths": [str(tmp_path / "nao_existe.txt")],
        "action": "summarize",
    })
    assert "Nenhum arquivo válido" in result
