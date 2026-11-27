from types import ModuleType, SimpleNamespace
import sys

from actions import file_processor


def test_pdf_fallback_accepts_pages_without_text(tmp_path, monkeypatch):
    source = tmp_path / "sem_texto.pdf"
    source.write_bytes(b"fake-pdf")

    fake_pdfplumber = ModuleType("pdfplumber")
    monkeypatch.setitem(sys.modules, "pdfplumber", None)

    class FakeReader:
        def __init__(self, _handle):
            self.pages = [SimpleNamespace(extract_text=lambda: None), SimpleNamespace(extract_text=lambda: "Aluno")]

    fake_pypdf = ModuleType("pypdf")
    fake_pypdf.PdfReader = FakeReader
    monkeypatch.setitem(sys.modules, "pypdf", fake_pypdf)

    result = file_processor._process_pdf(source, "extract_text", {}, None)

    assert result.startswith("Text extracted")
    assert (tmp_path / "sem_texto_text.txt").read_text(encoding="utf-8") == "\nAluno\n"


def test_rar_scan_validates_members_without_backend_execution(tmp_path, monkeypatch):
    archive_path = tmp_path / "alunos.rar"
    archive_path.write_bytes(b"fake-rar")

    class FakeInfo:
        filename = "docs/relatorio.txt"
        file_size = 12

        @staticmethod
        def is_dir():
            return False

        @staticmethod
        def is_symlink():
            return False

    class FakeRarFile:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def infolist(self):
            return [FakeInfo()]

    fake_rarfile = ModuleType("rarfile")
    fake_rarfile.RarFile = FakeRarFile
    monkeypatch.setitem(sys.modules, "rarfile", fake_rarfile)

    entries = file_processor._scan_archive(archive_path)

    assert entries == [("docs/relatorio.txt", 12, False)]


def test_rar_rejects_path_traversal(tmp_path, monkeypatch):
    archive_path = tmp_path / "perigoso.rar"
    archive_path.write_bytes(b"fake-rar")

    class FakeInfo:
        filename = "../../fora.txt"
        file_size = 1

        @staticmethod
        def is_dir():
            return False

        @staticmethod
        def is_symlink():
            return False

    class FakeRarFile:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def infolist(self):
            return [FakeInfo()]

    fake_rarfile = ModuleType("rarfile")
    fake_rarfile.RarFile = FakeRarFile
    monkeypatch.setitem(sys.modules, "rarfile", fake_rarfile)

    result = file_processor.file_processor({"file_path": str(archive_path), "action": "list"})

    assert "unsafe archive member path" in result


def test_rar_extracts_with_backend_and_preserves_size(tmp_path, monkeypatch):
    archive_path = tmp_path / "dados.rar"
    archive_path.write_bytes(b"fake-rar")
    payload = b"conteudo seguro"

    class FakeInfo:
        filename = "dados.txt"
        file_size = len(payload)

        @staticmethod
        def is_dir():
            return False

        @staticmethod
        def is_symlink():
            return False

    class FakeSource:
        def __init__(self):
            self._data = payload

        def read(self, size=-1):
            data, self._data = self._data[:size], self._data[size:]
            return data

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class FakeRarFile:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def infolist(self):
            return [FakeInfo()]

        def open(self, _name):
            return FakeSource()

    fake_rarfile = ModuleType("rarfile")
    fake_rarfile.RarFile = FakeRarFile
    monkeypatch.setitem(sys.modules, "rarfile", fake_rarfile)

    destination = tmp_path / "extraido"
    result = file_processor.file_processor({
        "file_path": str(archive_path),
        "action": "extract",
        "destination": str(destination),
    })

    assert "extraído com segurança" in result
    assert (destination / "dados.txt").read_bytes() == payload


def test_rar_missing_backend_returns_actionable_error(tmp_path, monkeypatch):
    archive_path = tmp_path / "sem_backend.rar"
    archive_path.write_bytes(b"fake-rar")

    class FakeRarCannotExec(RuntimeError):
        pass

    class FakeRarFile:
        def __init__(self, _path):
            pass

        def __enter__(self):
            raise FakeRarCannotExec("backend ausente")

        def __exit__(self, *_args):
            return False

    fake_rarfile = ModuleType("rarfile")
    fake_rarfile.RarFile = FakeRarFile
    fake_rarfile.RarCannotExec = FakeRarCannotExec
    fake_rarfile.RarExecError = FakeRarCannotExec
    monkeypatch.setitem(sys.modules, "rarfile", fake_rarfile)

    result = file_processor.file_processor({"file_path": str(archive_path), "action": "list"})

    assert "backend" in result.lower()
    assert "unrar" in result.lower() or "7-zip" in result.lower()


def test_rar_requires_confirmation_for_non_empty_destination(tmp_path, monkeypatch):
    archive_path = tmp_path / "confirmar.rar"
    archive_path.write_bytes(b"fake-rar")
    destination = tmp_path / "destino"
    destination.mkdir()
    (destination / "existente.txt").write_text("não substituir", encoding="utf-8")

    class FakeInfo:
        filename = "novo.txt"
        file_size = 1

        @staticmethod
        def is_dir():
            return False

        @staticmethod
        def is_symlink():
            return False

    class FakeRarFile:
        def __init__(self, _path):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def infolist(self):
            return [FakeInfo()]

    fake_rarfile = ModuleType("rarfile")
    fake_rarfile.RarFile = FakeRarFile
    monkeypatch.setitem(sys.modules, "rarfile", fake_rarfile)

    result = file_processor.file_processor({
        "file_path": str(archive_path),
        "action": "extract",
        "destination": str(destination),
    })

    assert "Confirme" in result
    assert (destination / "existente.txt").read_text(encoding="utf-8") == "não substituir"
    assert not (destination / "novo.txt").exists()


def test_installer_allowlist_contains_rarfile():
    from core import installer

    packages = {package for _module, package in installer._ON_DEMAND.values()}
    assert "rarfile" in packages
    assert "rarfile" not in {package for _module, package in installer._CORE}
