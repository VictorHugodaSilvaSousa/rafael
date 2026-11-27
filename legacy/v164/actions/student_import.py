"""Import names from common educational exports into local spreadsheets.

The importer is deterministic and local-first. It previews extracted names before
mutation, deduplicates by default, creates backups for existing destinations and
never executes content from source files. Daily scheduling is opt-in and uses the
current Windows user rather than SYSTEM or elevated privileges.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = BASE_DIR / "memory" / "spreadsheets" / "student_import.json"
DEFAULT_HISTORY = BASE_DIR / "memory" / "spreadsheets" / "student_import_history.jsonl"
DEFAULT_DESTINATION = BASE_DIR / "memory" / "spreadsheets" / "alunos.xlsx"
SUPPORTED_SOURCE_EXTENSIONS = {".csv", ".xlsx", ".html", ".htm", ".json", ".ods", ".pdf"}
SUPPORTED_DESTINATION_EXTENSIONS = {".csv", ".xlsx", ".ods"}
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_NAMES = 10_000
MAX_SOURCE_FILES = 32
NAME_ALIASES = (
    "nome", "nome completo", "aluno", "estudante", "name", "full name",
    "student", "username", "usuário", "usuario", "participante", "participant",
)
STOP_WORDS = {
    "course", "curso", "sistema", "system", "quiz", "questionário", "questionario",
    "atividade", "activity", "módulo", "modulo", "module", "web", "the user",
    "visualizado", "viewed", "section", "seção", "secao", "id", "data", "date",
}


def _norm(value: Any) -> str:
    text = "" if value is None else str(value)
    return " ".join(text.replace("\u00a0", " ").split()).casefold()


def _display(value: Any) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").split()).strip()


def _safe_file(path_value: str | Path) -> Path:
    path = Path(path_value).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    path = path.resolve()
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"Arquivo excede o limite seguro de {MAX_FILE_BYTES // (1024 * 1024)} MB: {path.name}")
    return path


def _read_text(path: Path) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _header_key(header: Any) -> str:
    return _norm(header).replace("_", " ").replace("-", " ")


def _is_name_header(header: Any) -> bool:
    key = _header_key(header)
    return any(alias == key or alias in key for alias in NAME_ALIASES)


def _looks_like_header(row: list[Any]) -> bool:
    values = [_display(value) for value in row]
    if any(_is_name_header(value) for value in values):
        return True
    normalized = {_header_key(value) for value in values if value}
    return bool(normalized & {"matricula", "turma", "course", "curso", "date", "data", "timestamp", "email"})


def _rows_to_records(rows: Iterable[Iterable[Any]], source: str, sheet: str = "") -> list[dict[str, Any]]:
    material = [[_display(value) for value in row] for row in rows]
    material = [row for row in material if any(row)]
    if not material:
        return []
    if _looks_like_header(material[0]):
        headers = material[0]
        data = material[1:]
    else:
        headers = [f"coluna_{index + 1}" for index in range(max(len(row) for row in material))]
        data = material
    records: list[dict[str, Any]] = []
    for row_number, row in enumerate(data, 2):
        values = row + [""] * (len(headers) - len(row))
        records.append({
            header or f"coluna_{index + 1}": values[index]
            for index, header in enumerate(headers)
        } | {"_source": source, "_sheet": sheet, "_row": row_number})
    return records


def _csv_records(path: Path) -> list[dict[str, Any]]:
    text = _read_text(path)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        rows = list(csv.reader(text.splitlines(), dialect))
    except csv.Error:
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
    return _rows_to_records(rows, str(path))


def _xlsx_records(path: Path, sheet_name: str = "") -> list[dict[str, Any]]:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("openpyxl não está instalado; execute o instalador do Rafael Lite.") from exc
    workbook = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    records: list[dict[str, Any]] = []
    if sheet_name and sheet_name not in workbook.sheetnames:
        workbook.close()
        raise ValueError(f"A aba de origem '{sheet_name}' não existe. Abas: {', '.join(workbook.sheetnames)}")
    sheets = [workbook[sheet_name]] if sheet_name else workbook.worksheets
    for worksheet in sheets:
        rows = worksheet.iter_rows(values_only=True)
        records.extend(_rows_to_records(rows, str(path), worksheet.title))
    workbook.close()
    return records


def _html_records(path: Path) -> list[dict[str, Any]]:
    try:
        from bs4 import BeautifulSoup
    except ImportError as exc:
        raise RuntimeError("beautifulsoup4 não está instalado.") from exc
    soup = BeautifulSoup(_read_text(path), "html.parser")
    records: list[dict[str, Any]] = []
    for table_index, table in enumerate(soup.find_all("table"), 1):
        rows = []
        for tr in table.find_all("tr"):
            rows.append([cell.get_text(" ", strip=True) for cell in tr.find_all(["th", "td"])])
        records.extend(_rows_to_records(rows, str(path), f"table_{table_index}"))
    if records:
        return records
    return _text_records(soup.get_text("\n", strip=True), str(path))


def _json_rows(data: Any) -> list[Any]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key, value in data.items():
            if _header_key(key) in {"data", "items", "rows", "students", "alunos", "results", "registros"} and isinstance(value, list):
                return value
        return [data]
    return [{"valor": data}]


def _json_records(path: Path) -> list[dict[str, Any]]:
    data = json.loads(_read_text(path))
    rows = []
    for item in _json_rows(data):
        rows.append(item if isinstance(item, dict) else {"valor": item})
    records = []
    for index, item in enumerate(rows, 1):
        records.append({str(key): value for key, value in item.items()} | {"_source": str(path), "_sheet": "", "_row": index})
    return records


def _ods_records(path: Path) -> list[dict[str, Any]]:
    try:
        from odf.opendocument import load
        from odf.table import Table, TableCell, TableRow
        from odf.text import P
    except ImportError as exc:
        raise RuntimeError("odfpy não está instalado; execute o instalador do Rafael Lite.") from exc
    document = load(str(path))
    all_records: list[dict[str, Any]] = []
    for table in document.getElementsByType(Table):
        rows = []
        for row in table.getElementsByType(TableRow):
            values = []
            for cell in row.getElementsByType(TableCell):
                text = " ".join(str(node) for node in cell.getElementsByType(P))
                repeat = int(cell.getAttribute("numbercolumnsrepeated") or 1)
                values.extend([text] * min(repeat, 100))
            rows.append(values)
        all_records.extend(_rows_to_records(rows, str(path), str(table.getAttribute("name") or "Sheet")))
    return all_records


def _pdf_text(path: Path) -> str:
    errors = []
    try:
        from pypdf import PdfReader
        return "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except Exception as exc:
        errors.append(exc)
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception as exc:
        errors.append(exc)
    raise RuntimeError("Não foi possível ler o PDF. Instale pypdf no perfil do Rafael.") from errors[-1]


def _plausible_name(value: Any) -> bool:
    text = _display(value)
    normalized = _norm(text)
    if not text or len(text) < 3 or "@" in text or "http" in normalized:
        return False
    if any(word in normalized for word in STOP_WORDS):
        return False
    tokens = re.findall(r"[A-Za-zÀ-ÿ]+", text)
    if len(tokens) < 2 or len(tokens) > 8:
        return False
    return sum(len(token) >= 2 for token in tokens) >= 2


def _candidate_from_record(record: dict[str, Any], name_column: str = "") -> str:
    if name_column:
        for key, value in record.items():
            if key.startswith("_"):
                continue
            if _norm(key) == _norm(name_column):
                return _display(value)
    for key, value in record.items():
        if not key.startswith("_") and _is_name_header(key) and _display(value):
            return _display(value)
    candidates = [value for key, value in record.items() if not key.startswith("_") and _plausible_name(value)]
    return max((_display(value) for value in candidates), key=len, default="")


def _text_records(text: str, source: str) -> list[dict[str, Any]]:
    records = []
    for index, raw_line in enumerate(text.splitlines(), 1):
        line = _display(raw_line)
        if not line:
            continue
        match = re.match(r"(?i)^(?:nome|name|aluno|estudante|student|participante)\s*[:\-]\s*(.+)$", line)
        candidate = _display(match.group(1) if match else line)
        if _plausible_name(candidate):
            records.append({"nome": candidate, "_source": source, "_sheet": "", "_row": index})
    return records


def _pdf_records(path: Path) -> list[dict[str, Any]]:
    return _text_records(_pdf_text(path), str(path))


def _read_source(path: Path, sheet_name: str = "") -> list[dict[str, Any]]:
    ext = path.suffix.lower()
    if ext not in SUPPORTED_SOURCE_EXTENSIONS:
        raise ValueError(f"Formato de origem não suportado: {ext or path.name}")
    if ext == ".csv":
        return _csv_records(path)
    if ext == ".xlsx":
        return _xlsx_records(path, sheet_name)
    if ext in {".html", ".htm"}:
        return _html_records(path)
    if ext == ".json":
        return _json_records(path)
    if ext == ".ods":
        return _ods_records(path)
    return _pdf_records(path)


def extract_names(source_paths: list[str], name_column: str = "", sheet_name: str = "") -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    if len(source_paths) > MAX_SOURCE_FILES:
        raise ValueError(f"Informe no máximo {MAX_SOURCE_FILES} arquivos por importação.")
    for source_value in source_paths:
        path = _safe_file(source_value)
        records = _read_source(path, sheet_name)
        for record in records:
            name = _candidate_from_record(record, name_column)
            if not _plausible_name(name):
                continue
            key = _norm(name)
            if key in seen:
                continue
            seen.add(key)
            results.append({
                "nome": name,
                "origem": str(path),
                "aba": record.get("_sheet", ""),
                "linha": record.get("_row", ""),
            })
            if len(results) >= MAX_NAMES:
                return results
    return results


def _destination_path(value: str | Path | None) -> Path:
    path = Path(str(value or DEFAULT_DESTINATION)).expanduser()
    if not path.is_absolute():
        path = BASE_DIR / path
    path = path.resolve()
    if path.suffix.lower() not in SUPPORTED_DESTINATION_EXTENSIONS:
        raise ValueError("O destino precisa terminar em .xlsx, .csv ou .ods.")
    return path


def _backup(path: Path) -> Path | None:
    if not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = path.with_name(f"{path.stem}.backup_{stamp}{path.suffix}")
    shutil.copy2(path, backup)
    return backup


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=path.suffix, dir=path.parent)
    os.close(fd)
    temp_path = Path(temporary)
    try:
        temp_path.write_bytes(data)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def _find_header(headers: list[str], requested: str = "") -> str:
    if requested:
        for header in headers:
            if _norm(header) == _norm(requested):
                return header
        # The default name column is intentionally tolerant of common school
        # headers such as "Nome completo", "Aluno" and "Student".
        if _norm(requested) not in {"nome", "name", "aluno", "estudante", "student"}:
            raise ValueError(f"A coluna de nome '{requested}' não existe. Colunas: {', '.join(headers)}")
    for header in headers:
        if _is_name_header(header):
            return header
    raise ValueError("Não encontrei uma coluna de nomes. Informe name_column conforme o modelo da planilha.")


def _table_from_xlsx(path: Path, sheet_name: str = ""):
    from openpyxl import load_workbook
    workbook = load_workbook(path, data_only=False, keep_links=False)
    if sheet_name:
        if sheet_name not in workbook.sheetnames:
            available = ", ".join(workbook.sheetnames)
            workbook.close()
            raise ValueError(f"A aba de destino '{sheet_name}' não existe. Abas: {available}")
        worksheet = workbook[sheet_name]
    else:
        worksheet = workbook.active
    headers = [_display(cell.value) for cell in worksheet[1]]
    while headers and not headers[-1]:
        headers.pop()
    if not headers:
        raise ValueError("A planilha de destino não possui cabeçalhos na primeira linha.")
    return workbook, worksheet, headers


def _table_from_csv(path: Path):
    text = _read_text(path)
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
        rows = list(csv.reader(text.splitlines(), dialect))
    except csv.Error:
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        rows = list(csv.reader(text.splitlines(), delimiter=delimiter))
    if not rows:
        raise ValueError("CSV de destino vazio.")
    headers = [_display(value) for value in rows[0]]
    return rows, headers, delimiter


def _table_from_ods(path: Path):
    records = _ods_records(path)
    if not records:
        raise ValueError("ODS de destino vazio.")
    headers = [key for key in records[0] if not key.startswith("_")]
    return records, headers


def _create_destination(path: Path, name_column: str, sheet_name: str, columns: list[str] | None = None):
    columns = [str(value).strip() for value in (columns or [name_column, "origem", "importado_em"]) if str(value).strip()]
    if name_column not in columns:
        columns.insert(0, name_column)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = (sheet_name or "Alunos")[:31]
        for index, header in enumerate(columns, 1):
            cell = worksheet.cell(1, index, header)
            cell.font = Font(bold=True)
            worksheet.column_dimensions[cell.column_letter].width = min(max(len(header) + 2, 12), 32)
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = f"A1:{worksheet.cell(1, len(columns)).coordinate}"
        return workbook, worksheet, columns
    if path.suffix.lower() == ".csv":
        return [], columns, columns
    return None, [], columns


def _append_to_xlsx(path: Path, names: list[dict[str, Any]], name_column: str, sheet_name: str, columns: list[str] | None) -> tuple[int, Path | None]:
    if path.exists():
        workbook, worksheet, headers = _table_from_xlsx(path, sheet_name)
    else:
        workbook, worksheet, headers = _create_destination(path, name_column, sheet_name, columns)
    name_header = _find_header(headers, name_column)
    name_index = headers.index(name_header) + 1
    existing = {_norm(worksheet.cell(row, name_index).value) for row in range(2, worksheet.max_row + 1)}
    timestamp = datetime.now().isoformat(timespec="seconds")
    added = 0
    for item in names:
        name = item["nome"]
        if _norm(name) in existing:
            continue
        row = worksheet.max_row + 1
        values = {name_header: name}
        if "origem" in headers:
            values["origem"] = item["origem"]
        if "importado_em" in headers:
            values["importado_em"] = timestamp
        for header, value in values.items():
            worksheet.cell(row, headers.index(header) + 1, value)
        existing.add(_norm(name))
        added += 1
    backup = _backup(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=".xlsx", dir=path.parent)
    os.close(fd)
    temp_path = Path(temporary)
    try:
        workbook.save(temp_path)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)
    return added, backup


def _append_to_csv(path: Path, names: list[dict[str, Any]], name_column: str, columns: list[str] | None) -> tuple[int, Path | None]:
    delimiter = ","
    if path.exists():
        rows, headers, delimiter = _table_from_csv(path)
        if not headers:
            headers = [name_column]
            rows = [headers]
    else:
        headers = [name_column, "origem", "importado_em"] if not columns else list(columns)
        if name_column not in headers:
            headers.insert(0, name_column)
        rows = [headers]
    name_header = _find_header(headers, name_column)
    name_index = headers.index(name_header)
    existing = {_norm(row[name_index]) for row in rows[1:] if len(row) > name_index}
    timestamp = datetime.now().isoformat(timespec="seconds")
    added = 0
    for item in names:
        if _norm(item["nome"]) in existing:
            continue
        row = [""] * len(headers)
        row[name_index] = item["nome"]
        if "origem" in headers:
            row[headers.index("origem")] = item["origem"]
        if "importado_em" in headers:
            row[headers.index("importado_em")] = timestamp
        rows.append(row)
        existing.add(_norm(item["nome"]))
        added += 1
    backup = _backup(path)
    output = "\ufeff" + "\n".join(delimiter.join('"' + str(cell).replace('"', '""') + '"' for cell in row) for row in rows) + "\n"
    _atomic_write_bytes(path, output.encode("utf-8"))
    return added, backup


def _append_to_ods(path: Path, names: list[dict[str, Any]], name_column: str, sheet_name: str, columns: list[str] | None) -> tuple[int, Path | None]:
    try:
        from odf.opendocument import OpenDocumentSpreadsheet, load
        from odf.table import Table, TableCell, TableRow
        from odf.text import P
    except ImportError as exc:
        raise RuntimeError("odfpy não está instalado; execute o instalador do Rafael Lite.") from exc
    if path.exists():
        records = _ods_records(path)
        headers = [key for key in records[0] if not key.startswith("_")] if records else []
        rows = [[record.get(header, "") for header in headers] for record in records]
    else:
        headers = list(columns or [name_column, "origem", "importado_em"])
        rows = []
    if name_column not in headers:
        headers.insert(0, name_column)
        rows = [[""] + row for row in rows]
    name_index = headers.index(name_column)
    existing = {_norm(row[name_index]) for row in rows if len(row) > name_index}
    timestamp = datetime.now().isoformat(timespec="seconds")
    added = 0
    for item in names:
        if _norm(item["nome"]) in existing:
            continue
        row = [""] * len(headers)
        row[name_index] = item["nome"]
        if "origem" in headers:
            row[headers.index("origem")] = item["origem"]
        if "importado_em" in headers:
            row[headers.index("importado_em")] = timestamp
        rows.append(row)
        existing.add(_norm(item["nome"]))
        added += 1
    backup = _backup(path)
    document = OpenDocumentSpreadsheet()
    table = Table(name=sheet_name or "Alunos")
    header_row = TableRow()
    for value in headers:
        cell = TableCell()
        cell.addElement(P(text=str(value)))
        header_row.addElement(cell)
    table.addElement(header_row)
    for row in rows:
        table_row = TableRow()
        for value in row:
            cell = TableCell()
            cell.addElement(P(text=str(value or "")))
            table_row.addElement(cell)
        table.addElement(table_row)
    document.spreadsheet.addElement(table)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=".ods", dir=path.parent)
    os.close(fd)
    temp_path = Path(temporary)
    try:
        document.save(str(temp_path))
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)
    return added, backup


def _load_config() -> dict[str, Any]:
    if not DEFAULT_CONFIG.exists():
        return {}
    try:
        return json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_config(config: dict[str, Any]) -> None:
    DEFAULT_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_CONFIG.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def _upload_signature(path: Path) -> str:
    """Return a cheap content/version signature without reading the whole file."""
    stat = path.stat()
    return f"{path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"


def _auto_upload_status() -> str:
    config = _load_config()
    return json.dumps({
        "ok": True,
        "enabled": bool(config.get("auto_upload_enabled", False)),
        "destination": str(config.get("auto_upload_destination_path", "")),
        "destination_name_column": str(config.get("auto_upload_destination_name_column", "nome")),
        "destination_sheet": str(config.get("auto_upload_destination_sheet", "Alunos")),
        "processed_uploads": len(config.get("processed_uploads", {}) or {}),
        "config": str(DEFAULT_CONFIG),
    }, ensure_ascii=False)


def _configure_auto_upload(parameters: dict[str, Any]) -> str:
    if not bool(parameters.get("confirmed", False)):
        return json.dumps({
            "ok": True,
            "requires_confirmation": True,
            "message": "O modo automático poderá alterar a planilha quando um arquivo novo for recebido. Confirme explicitamente depois de informar o modelo e a coluna de nomes.",
        }, ensure_ascii=False)
    destination = _destination_path(parameters.get("destination_path") or parameters.get("file_path"))
    config = _load_config()
    config.update({
        "auto_upload_enabled": True,
        "auto_upload_destination_path": str(destination),
        "auto_upload_destination_name_column": str(parameters.get("destination_name_column") or parameters.get("name_column") or "nome"),
        "auto_upload_destination_sheet": str(parameters.get("destination_sheet") or "Alunos"),
        "auto_upload_source_name_column": str(parameters.get("auto_upload_source_name_column") or parameters.get("source_name_column") or ""),
        "auto_upload_source_sheet": str(parameters.get("source_sheet") or ""),
        "auto_upload_columns": parameters.get("columns"),
        "processed_uploads": dict(config.get("processed_uploads", {}) or {}),
        "auto_upload_updated_at": datetime.now().isoformat(timespec="seconds"),
    })
    # Bound the state so a long-running assistant remains small.
    if len(config["processed_uploads"]) > 200:
        config["processed_uploads"] = dict(list(config["processed_uploads"].items())[-200:])
    _save_config(config)
    return json.dumps({
        "ok": True,
        "enabled": True,
        "message": "Atualização automática por arquivo recebido ativada. O arquivo-modelo original será preservado por backup antes de cada alteração.",
        "destination": str(destination),
        "config": str(DEFAULT_CONFIG),
    }, ensure_ascii=False)


def _disable_auto_upload(parameters: dict[str, Any]) -> str:
    if not bool(parameters.get("confirmed", False)):
        return json.dumps({
            "ok": True,
            "requires_confirmation": True,
            "message": "Confirme explicitamente para desativar a atualização automática por arquivo recebido.",
        }, ensure_ascii=False)
    config = _load_config()
    config["auto_upload_enabled"] = False
    config["auto_upload_updated_at"] = datetime.now().isoformat(timespec="seconds")
    _save_config(config)
    return json.dumps({"ok": True, "enabled": False, "message": "Atualização automática por arquivo recebido desativada."}, ensure_ascii=False)


def _auto_upload(parameters: dict[str, Any]) -> dict[str, Any]:
    config = _load_config()
    if not bool(config.get("auto_upload_enabled", False)):
        return {"ok": True, "skipped": True, "automatic": True, "message": "Atualização automática desativada; nenhuma planilha foi alterada."}
    source = parameters.get("source_file") or parameters.get("path")
    if not source:
        return {"ok": False, "automatic": True, "error": "O upload não informou o arquivo de origem."}
    path = _safe_file(str(source))
    signature = _upload_signature(path)
    processed = dict(config.get("processed_uploads", {}) or {})
    if signature in processed:
        return {"ok": True, "skipped": True, "automatic": True, "duplicate": True, "message": "Esse arquivo já foi processado; nenhuma alteração foi feita."}
    run_parameters = {
        "enabled": True,
        "confirmed": True,
        "source_file": str(path),
        "name_column": str(config.get("auto_upload_source_name_column", "")),
        "source_sheet": str(config.get("auto_upload_source_sheet", "")),
        "destination_path": config.get("auto_upload_destination_path"),
        "destination_name_column": config.get("auto_upload_destination_name_column", "nome"),
        "destination_sheet": config.get("auto_upload_destination_sheet", "Alunos"),
        "columns": config.get("auto_upload_columns"),
    }
    result = _run_import(run_parameters, automatic=True)
    if result.get("ok"):
        processed[signature] = datetime.now().isoformat(timespec="seconds")
        if len(processed) > 200:
            processed = dict(list(processed.items())[-200:])
        config["processed_uploads"] = processed
        try:
            _save_config(config)
        except OSError:
            # The spreadsheet mutation already succeeded; do not report a false failure.
            pass
    return result


def _record_history(result: dict[str, Any], automatic: bool) -> None:
    """Keep a small local audit trail without storing the extracted names."""
    event = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "automatic": bool(automatic),
        "ok": bool(result.get("ok")),
        "extracted": int(result.get("extracted", 0) or 0),
        "added": int(result.get("added", 0) or 0),
        "destination": str(result.get("destination", "")),
        "error": str(result.get("error", ""))[:500],
    }
    try:
        DEFAULT_HISTORY.parent.mkdir(parents=True, exist_ok=True)
        with DEFAULT_HISTORY.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        # Keep the file bounded for low-end PCs and long-running daily tasks.
        lines = DEFAULT_HISTORY.read_text(encoding="utf-8").splitlines()
        if len(lines) > 500:
            DEFAULT_HISTORY.write_text("\n".join(lines[-500:]) + "\n", encoding="utf-8")
    except OSError:
        # The spreadsheet result remains authoritative if the optional audit
        # log cannot be written because of permissions or a locked folder.
        return


def _schedule_windows(hour: int, minute: int) -> str:
    task_name = "RafaelStudentImport"
    script = Path(__file__).resolve()
    command = f'"{sys.executable}" "{script}" --run-config'
    result = subprocess.run(
        ["schtasks", "/Create", "/TN", task_name, "/TR", command, "/SC", "DAILY",
         "/ST", f"{hour:02d}:{minute:02d}", "/F", "/RL", "LIMITED"],
        capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode != 0:
        return json.dumps({"ok": False, "error": result.stderr.strip() or "Falha ao criar a tarefa diária."}, ensure_ascii=False)
    return json.dumps({"ok": True, "message": f"Importação diária agendada para {hour:02d}:{minute:02d} no usuário atual.", "task": task_name}, ensure_ascii=False)


def _schedule(parameters: dict[str, Any]) -> str:
    if not bool(parameters.get("confirmed", False)):
        return json.dumps({"ok": True, "requires_confirmation": True, "message": "Agendar a importação diária executará alterações na planilha no horário escolhido. Confirme explicitamente."}, ensure_ascii=False)
    if os.name != "nt":
        return json.dumps({"ok": False, "error": "O agendamento automático desta versão está preparado para Windows."}, ensure_ascii=False)
    hour = max(0, min(23, int(parameters.get("hour", 18))))
    minute = max(0, min(59, int(parameters.get("minute", 0))))
    config = _load_config()
    config.update({"enabled": True, "hour": hour, "minute": minute, "updated_at": datetime.now().isoformat(timespec="seconds")})
    _save_config(config)
    response = _schedule_windows(hour, minute)
    try:
        scheduled = json.loads(response)
    except json.JSONDecodeError:
        scheduled = {"ok": False}
    if not scheduled.get("ok"):
        config["enabled"] = False
        _save_config(config)
    return response


def _history_status(limit: int = 20) -> str:
    try:
        limit = max(1, min(100, int(limit or 20)))
    except (TypeError, ValueError):
        limit = 20
    if not DEFAULT_HISTORY.exists():
        return json.dumps({"ok": True, "events": [], "history": str(DEFAULT_HISTORY)}, ensure_ascii=False)
    try:
        lines = DEFAULT_HISTORY.read_text(encoding="utf-8").splitlines()[-limit:]
        events = []
        for line in lines:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return json.dumps({"ok": True, "events": events, "history": str(DEFAULT_HISTORY)}, ensure_ascii=False)
    except OSError as exc:
        return json.dumps({"ok": False, "error": f"Não foi possível ler o histórico: {exc}"}, ensure_ascii=False)


def _cancel_schedule() -> str:
    if os.name != "nt":
        return json.dumps({"ok": False, "error": "O cancelamento automático desta versão está preparado para Windows."}, ensure_ascii=False)
    result = subprocess.run(["schtasks", "/Delete", "/TN", "RafaelStudentImport", "/F"], capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    config = _load_config()
    config["enabled"] = False
    _save_config(config)
    return json.dumps({"ok": result.returncode == 0, "message": "Importação diária cancelada." if result.returncode == 0 else "Nenhuma tarefa diária encontrada."}, ensure_ascii=False)


def _run_import(parameters: dict[str, Any], automatic: bool = False) -> dict[str, Any]:
    if automatic and not bool(parameters.get("enabled", False)):
        return {"ok": True, "skipped": True, "automatic": True, "message": "Importação diária desativada; nenhuma planilha foi alterada."}
    if not automatic and not bool(parameters.get("confirmed", False)):
        return {"ok": True, "requires_confirmation": True, "message": "A importação vai acrescentar nomes à planilha. Confirme para executar; use preview antes se quiser revisar."}
    sources = parameters.get("source_files") or parameters.get("source_paths") or parameters.get("source_file") or []
    if isinstance(sources, str):
        sources = [sources]
    if not sources:
        return {"ok": False, "error": "Informe pelo menos um arquivo de origem."}
    names = extract_names([str(value) for value in sources], str(parameters.get("name_column", "")), str(parameters.get("source_sheet", "")))
    if not names:
        return {"ok": False, "error": "Nenhum nome confiável foi extraído. Informe name_column ou revise o arquivo no modo preview."}
    destination = _destination_path(parameters.get("destination_path") or parameters.get("file_path"))
    name_column = str(parameters.get("destination_name_column") or parameters.get("name_column") or "nome")
    sheet_name = str(parameters.get("destination_sheet") or "Alunos")
    columns = parameters.get("columns")
    if destination.suffix.lower() == ".xlsx":
        added, backup = _append_to_xlsx(destination, names, name_column, sheet_name, columns)
    elif destination.suffix.lower() == ".csv":
        added, backup = _append_to_csv(destination, names, name_column, columns)
    else:
        added, backup = _append_to_ods(destination, names, name_column, sheet_name, columns)
    result = {"ok": True, "message": f"{added} nome(s) adicionados; {len(names) - added} já existiam ou foram duplicados.", "destination": str(destination), "extracted": len(names), "added": added, "backup": str(backup) if backup else "", "automatic": automatic}
    if automatic:
        _record_history(result, automatic=True)
    return result


def student_import(parameters: dict | None = None, **_kwargs) -> str:
    params = dict(parameters or {})
    action = str(params.get("action", "preview") or "preview").strip().lower()
    try:
        if action in {"schedule", "agendar"}:
            return _schedule(params)
        if action in {"cancel_schedule", "cancelar_agendamento"}:
            return _cancel_schedule()
        if action in {"schedule_status", "status_agendamento"}:
            config = _load_config()
            return json.dumps({"ok": True, "enabled": bool(config.get("enabled")), "hour": config.get("hour"), "minute": config.get("minute"), "config": str(DEFAULT_CONFIG)}, ensure_ascii=False)
        if action in {"history", "historico", "histórico"}:
            return _history_status(params.get("limit", 20))
        if action in {"auto_upload_status", "status_auto_upload"}:
            return _auto_upload_status()
        if action in {"configure_auto_upload", "configurar_auto_upload"}:
            return _configure_auto_upload(params)
        if action in {"disable_auto_upload", "desativar_auto_upload"}:
            return _disable_auto_upload(params)
        if action in {"auto_upload", "upload_auto", "automatic_upload"}:
            return json.dumps(_auto_upload(params), ensure_ascii=False)
        if action in {"preview", "extract", "analyze", "extrair"}:
            sources = params.get("source_files") or params.get("source_paths") or params.get("source_file") or []
            if isinstance(sources, str):
                sources = [sources]
            names = extract_names([str(value) for value in sources], str(params.get("name_column", "")), str(params.get("source_sheet", "")))
            return json.dumps({"ok": True, "message": "Prévia concluída; nenhuma planilha foi alterada.", "names": names[:100], "total": len(names), "truncated": len(names) > 100}, ensure_ascii=False)
        if action in {"run", "import", "importar"}:
            return json.dumps(_run_import(params), ensure_ascii=False)
        if action in {"run_config", "scheduled_run"}:
            config = _load_config()
            result = _run_import(config, automatic=True)
            if result.get("skipped"):
                return json.dumps(result, ensure_ascii=False)
            return json.dumps(result, ensure_ascii=False)
        if action in {"configure", "configurar"}:
            config = _load_config()
            allowed = {"source_files", "source_paths", "source_file", "destination_path", "destination_name_column", "name_column", "destination_sheet", "source_sheet", "columns", "hour", "minute", "auto_upload_source_name_column"}
            config.update({key: params[key] for key in allowed if key in params})
            config["updated_at"] = datetime.now().isoformat(timespec="seconds")
            _save_config(config)
            return json.dumps({"ok": True, "message": "Configuração diária salva; o agendamento ainda não foi ativado.", "config": str(DEFAULT_CONFIG)}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": "Ação desconhecida. Use preview, run, configure, configure_auto_upload, auto_upload_status, disable_auto_upload, schedule, history ou cancel_schedule."}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


if __name__ == "__main__":
    if "--run-config" in sys.argv:
        print(student_import({"action": "run_config"}))
