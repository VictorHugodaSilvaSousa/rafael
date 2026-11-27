"""Operações locais, leves e seguras sobre planilhas de alunos.

O módulo aceita o modelo TDS com abas TDS1, TDS2 e TDS3, preserva as colunas
acadêmicas e estilos existentes, ignora linhas apenas formatadas e cria backup
antes de qualquer alteração. Não executa macros, fórmulas, links externos ou
código dos arquivos. O caminho de áudio e microfone não é importado aqui.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unicodedata
from copy import copy
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SHEET = "Alunos"
DEFAULT_PATH = BASE_DIR / "memory" / "spreadsheets" / "alunos.xlsx"
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_ROWS_RETURNED = 25
MAX_BULK_RECORDS = 100
DEFAULT_STUDENT_COLUMNS = (
    "id",
    "nome",
    "matricula",
    "turma",
    "email",
    "telefone",
    "data_nascimento",
    "nota",
    "faltas",
    "status",
    "observacoes",
)

_HEADER_ALIASES = {
    "name": (
        "nome",
        "nome do aluno",
        "nome completo",
        "aluno",
        "estudante",
        "student",
        "name",
    ),
    "observations": (
        "observacoes",
        "observacao",
        "observations",
        "observation",
        "notes",
        "notas",
    ),
    "last_contact": (
        "data da ultima comunicacao",
        "ultima comunicacao",
        "data comunicacao",
        "ultimo contato",
        "ultima mensagem",
    ),
    "contact": (
        "contato",
        "telefone",
        "celular",
        "whatsapp",
        "email",
    ),
    "id": ("id", "ra", "registro", "codigo", "codigo do aluno"),
    "matricula": ("matricula", "numero da matricula", "n matricula"),
    "subject": ("materia", "disciplina", "componente curricular", "subject", "course"),
    "status": ("status", "situacao", "situação"),
}
_PLACEHOLDER_HEADERS = {"column 12", "column 11", "coluna 12", "coluna 11"}
_CONTROL_SEMANTICS = {"name", "observations", "last_contact", "contact", "id", "matricula"}
_ROW_SEMANTICS = ("name", "subject", "status", "observations", "last_contact")


def _normalise(value: Any) -> str:
    return "" if value is None else str(value).replace("\u00a0", " ").strip().casefold()


def _header_key(value: Any) -> str:
    text = _normalise(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _display(value: Any) -> str:
    return " ".join(str(value or "").replace("\u00a0", " ").split()).strip()


def _path(value: str | Path | None, *, for_create: bool = False) -> Path:
    raw = str(value or "").strip()
    path = Path(raw).expanduser() if raw else DEFAULT_PATH
    if not path.is_absolute():
        path = BASE_DIR / path
    if path.suffix.lower() != ".xlsx":
        path = path.with_suffix(".xlsx")
    if for_create:
        path.parent.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _validate_path(path: Path) -> None:
    if path.exists() and path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("A planilha excede o limite seguro de 25 MB.")


def _load_openpyxl():
    try:
        import openpyxl
        from openpyxl.styles import Font
        return openpyxl, Font
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("A biblioteca openpyxl não está instalada. Execute: pip install openpyxl") from exc


def _parse_fields(value: Any) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    if isinstance(value, dict):
        raw = value
    else:
        try:
            raw = json.loads(str(value))
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("fields_json precisa ser um objeto JSON, por exemplo {\"nome\":\"Ana\"}.") from exc
    if not isinstance(raw, dict):
        raise ValueError("fields_json precisa conter um objeto JSON.")
    return {str(k).strip(): v for k, v in raw.items() if str(k).strip()}


def _parse_records(value: Any) -> list[dict[str, Any]]:
    if value is None or value == "":
        return []
    if isinstance(value, dict):
        raw = [value]
    else:
        try:
            raw = json.loads(str(value)) if isinstance(value, str) else value
        except (TypeError, json.JSONDecodeError) as exc:
            raise ValueError("records_json precisa ser uma lista de objetos JSON.") from exc
    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list) or any(not isinstance(item, dict) for item in raw):
        raise ValueError("records_json precisa conter uma lista de objetos JSON.")
    if len(raw) > MAX_BULK_RECORDS:
        raise ValueError(f"Informe no máximo {MAX_BULK_RECORDS} registros por lote.")
    return [{str(k).strip(): v for k, v in item.items() if str(k).strip()} for item in raw]


def _resolve_header(headers: list[str], requested: str = "", *, required: bool = True) -> str | None:
    wanted = _header_key(requested)
    if wanted:
        for header in headers:
            if _header_key(header) == wanted:
                return header
        for aliases in _HEADER_ALIASES.values():
            if wanted in {_header_key(alias) for alias in aliases}:
                for header in headers:
                    if _header_key(header) in {_header_key(alias) for alias in aliases}:
                        return header
        if required:
            raise ValueError(f"Coluna '{requested}' não encontrada. Disponíveis: {', '.join(headers)}")
        return None
    for alias in _HEADER_ALIASES["name"]:
        alias_key = _header_key(alias)
        for header in headers:
            if _header_key(header) == alias_key:
                return header
    if required:
        raise ValueError("Não encontrei uma coluna de nomes. Informe match_column ou verifique o cabeçalho.")
    return None


def _semantic_header(headers: list[str], semantic: str) -> str | None:
    for alias in _HEADER_ALIASES.get(semantic, ()):
        found = _resolve_header(headers, alias, required=False)
        if found:
            return found
    return None


def _headers(ws) -> list[str]:
    values = [ws.cell(1, col).value for col in range(1, ws.max_column + 1)]
    headers = [_display(value) if value is not None else "" for value in values]
    while headers and not headers[-1]:
        headers.pop()
    if not headers or any(not item for item in headers):
        raise ValueError("A primeira linha da planilha precisa conter cabeçalhos não vazios.")
    if len(set(_header_key(item) for item in headers)) != len(headers):
        raise ValueError("A planilha contém cabeçalhos duplicados.")
    return headers


def _data_row_numbers(ws, headers: list[str]) -> list[int]:
    result: list[int] = []
    for row_number in range(2, ws.max_row + 1):
        if any(ws.cell(row_number, col).value not in (None, "") for col in range(1, len(headers) + 1)):
            result.append(row_number)
    return result


def _row_dict(ws, headers: list[str], row_number: int) -> dict[str, Any]:
    return {header: ws.cell(row_number, index + 1).value for index, header in enumerate(headers)}


def _sheet(workbook, sheet_name: str = "", *, require_explicit: bool = False):
    requested = str(sheet_name or "").strip()
    if requested:
        if requested in workbook.sheetnames:
            return workbook[requested]
        raise ValueError(f"A aba '{requested}' não existe. Abas disponíveis: {', '.join(workbook.sheetnames)}")
    if DEFAULT_SHEET in workbook.sheetnames:
        return workbook[DEFAULT_SHEET]
    if len(workbook.sheetnames) == 1:
        return workbook.active
    if require_explicit:
        raise ValueError(f"A planilha possui várias abas. Informe sheet_name: {', '.join(workbook.sheetnames)}")
    return workbook.active


def _load(path: Path, sheet_name: str = "", *, require_explicit: bool = False):
    openpyxl, _ = _load_openpyxl()
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Planilha não encontrada: {path}")
    _validate_path(path)
    workbook = openpyxl.load_workbook(path, read_only=False, data_only=False, keep_links=False)
    try:
        worksheet = _sheet(workbook, sheet_name, require_explicit=require_explicit)
    except Exception:
        workbook.close()
        raise
    return workbook, worksheet


def _layout_info(headers: list[str]) -> tuple[str, list[str]]:
    """Detecta abas normalizadas (uma linha por atividade) sem perder compatibilidade com TDS."""
    row_fields = [
        header
        for semantic in _ROW_SEMANTICS
        if (header := _semantic_header(headers, semantic))
    ]
    has_activity_fields = bool(
        _semantic_header(headers, "subject") and _semantic_header(headers, "status")
    )
    return ("activity_by_row" if has_activity_fields else "student_by_row"), row_fields


def _profile_sheet(ws) -> dict[str, Any]:
    headers = _headers(ws)
    data_rows = _data_row_numbers(ws, headers)
    name_header = _semantic_header(headers, "name")
    layout, row_fields = _layout_info(headers)
    control_headers = {
        found for semantic in _CONTROL_SEMANTICS if (found := _semantic_header(headers, semantic))
    }
    if layout == "activity_by_row":
        control_headers.update(row_fields)
    placeholders = {header for header in headers if _header_key(header) in _PLACEHOLDER_HEADERS}
    course_columns = [header for header in headers if header not in control_headers and header not in placeholders]
    return {
        "sheet": ws.title,
        "columns": headers,
        "name_column": name_header,
        "layout": layout,
        "row_fields": row_fields,
        "course_columns": course_columns,
        "rows": len(data_rows),
        "first_data_row": data_rows[0] if data_rows else None,
        "last_data_row": data_rows[-1] if data_rows else None,
        "freeze_panes": str(ws.freeze_panes) if ws.freeze_panes else None,
        "auto_filter": str(ws.auto_filter.ref) if ws.auto_filter.ref else None,
    }


def _workbook_profile(path: Path) -> dict[str, Any]:
    openpyxl, _ = _load_openpyxl()
    _validate_path(path)
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False, keep_links=False)
    sheets: list[dict[str, Any]] = []
    try:
        for ws in workbook.worksheets:
            first = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
            headers = [_display(value) if value is not None else "" for value in first]
            while headers and not headers[-1]:
                headers.pop()
            if not headers:
                continue
            rows = 0
            for values in ws.iter_rows(min_row=2, values_only=True):
                if any(value not in (None, "") for value in values[:len(headers)]):
                    rows += 1
            name_column = _semantic_header(headers, "name")
            layout, row_fields = _layout_info(headers)
            control_headers = {
                found for semantic in _CONTROL_SEMANTICS if (found := _semantic_header(headers, semantic))
            }
            if layout == "activity_by_row":
                control_headers.update(row_fields)
            placeholders = {header for header in headers if _header_key(header) in _PLACEHOLDER_HEADERS}
            sheets.append({
                "sheet": ws.title,
                "columns": headers,
                "name_column": name_column,
                "layout": layout,
                "row_fields": row_fields,
                "course_columns": [header for header in headers if header not in control_headers and header not in placeholders],
                "rows": rows,
                "freeze_panes": str(getattr(ws, "freeze_panes", None)) if getattr(ws, "freeze_panes", None) else None,
            })
    finally:
        workbook.close()
    total_rows = sum(item["rows"] for item in sheets)
    return {
        "path": str(path),
        "sheet_names": [item["sheet"] for item in sheets],
        "sheets": sheets,
        "total_rows": total_rows,
        # Compatibilidade com consumidores antigos que esperam rows no nível do workbook.
        "rows": total_rows,
    }


def _matching_rows(
    ws,
    headers: list[str],
    row_index: int | None,
    match_column: str,
    match_value: Any,
    subject_value: Any = None,
) -> list[int]:
    data_rows = _data_row_numbers(ws, headers)
    if row_index is not None:
        try:
            requested_index = int(row_index)
        except (TypeError, ValueError):
            return []
        if requested_index < 1 or requested_index > len(data_rows):
            return []
        return [data_rows[requested_index - 1]]
    column = _resolve_header(headers, match_column)
    wanted = _normalise(match_value)
    col = headers.index(column) + 1
    subject_column = _semantic_header(headers, "subject")
    subject_wanted = _normalise(subject_value) if subject_value not in (None, "") else None
    subject_col = headers.index(subject_column) + 1 if subject_column and subject_wanted is not None else None
    matches: list[int] = []
    for row in data_rows:
        if _normalise(ws.cell(row, col).value) != wanted:
            continue
        if subject_col is not None and _normalise(ws.cell(row, subject_col).value) != subject_wanted:
            continue
        matches.append(row)
    return matches


def _backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = path.with_name(f"{path.stem}.backup_{stamp}{path.suffix}")
    shutil.copy2(path, backup)
    return backup


def _atomic_save(workbook, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.stem}_", suffix=".xlsx", dir=path.parent)
    os.close(fd)
    temp_path = Path(temp_name)
    try:
        workbook.save(temp_path)
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def _copy_row_style(ws, source_row: int, target_row: int, max_col: int) -> None:
    for col in range(1, max_col + 1):
        source = ws.cell(source_row, col)
        target = ws.cell(target_row, col)
        if source.has_style:
            target._style = copy(source._style)
        if source.number_format:
            target.number_format = source.number_format
        if source.alignment:
            target.alignment = copy(source.alignment)
        if source.protection:
            target.protection = copy(source.protection)
    if source_row in ws.row_dimensions:
        ws.row_dimensions[target_row].height = ws.row_dimensions[source_row].height


def _append_record(ws, headers: list[str], fields: dict[str, Any]) -> tuple[int, int]:
    existing_rows = _data_row_numbers(ws, headers)
    row_number = existing_rows[-1] + 1 if existing_rows else 2
    if existing_rows:
        _copy_row_style(ws, existing_rows[-1], row_number, len(headers))
    for column, value in fields.items():
        ws.cell(row_number, headers.index(column) + 1, value)
    return row_number, len(existing_rows) + 1


def _map_fields(fields: dict[str, Any], headers: list[str]) -> tuple[dict[str, Any], list[str]]:
    mapped: dict[str, Any] = {}
    unknown: list[str] = []
    for requested, value in fields.items():
        resolved = _resolve_header(headers, requested, required=False)
        if resolved is None:
            unknown.append(requested)
        else:
            mapped[resolved] = value
    return mapped, sorted(unknown)


def _name_is_empty(fields: dict[str, Any], headers: list[str]) -> bool:
    name_header = _semantic_header(headers, "name")
    return not name_header or not _display(fields.get(name_header))


def _subject_is_empty(fields: dict[str, Any], headers: list[str]) -> bool:
    subject_header = _semantic_header(headers, "subject")
    return bool(subject_header) and not _display(fields.get(subject_header))


def _record_key(fields: dict[str, Any], headers: list[str]) -> tuple[str, str]:
    name_header = _semantic_header(headers, "name")
    subject_header = _semantic_header(headers, "subject")
    name = _normalise(fields.get(name_header)) if name_header else ""
    subject = _normalise(fields.get(subject_header)) if subject_header else ""
    return name, subject


def _row_key(ws, headers: list[str], row: int) -> tuple[str, str]:
    return _record_key(_row_dict(ws, headers, row), headers)


def _result(message: str, **extra: Any) -> str:
    payload = {"ok": True, "message": message, **extra}
    return json.dumps(payload, ensure_ascii=False, default=str)


def _find_across_workbook(path: Path, match_column: str, match_value: Any, limit: int) -> str:
    openpyxl, _ = _load_openpyxl()
    workbook = openpyxl.load_workbook(path, read_only=False, data_only=False, keep_links=False)
    matches: list[dict[str, Any]] = []
    total = 0
    try:
        for ws in workbook.worksheets:
            headers = _headers(ws)
            column = _resolve_header(headers, match_column)
            col = headers.index(column) + 1
            wanted = _normalise(match_value)
            for position, row in enumerate(_data_row_numbers(ws, headers), 1):
                if _normalise(ws.cell(row, col).value) == wanted:
                    total += 1
                    if len(matches) < limit:
                        matches.append({
                            "sheet": ws.title,
                            "row_index": position,
                            "excel_row": row,
                            "data": _row_dict(ws, headers, row),
                        })
    finally:
        workbook.close()
    return _result("Busca concluída em todas as abas.", rows=matches, total=total, truncated=total > limit)


def _create_workbook(path: Path, sheet_name: str, columns: list[str]):
    openpyxl, Font = _load_openpyxl()
    if not columns:
        columns = list(DEFAULT_STUDENT_COLUMNS)
    columns = [str(col).strip() for col in columns if str(col).strip()]
    if not columns or len(set(_header_key(col) for col in columns)) != len(columns):
        raise ValueError("Informe pelo menos uma coluna e não repita nomes de colunas.")
    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = str(sheet_name or DEFAULT_SHEET).strip()[:31] or DEFAULT_SHEET
    for index, column in enumerate(columns, 1):
        cell = ws.cell(1, index, column)
        cell.font = Font(bold=True)
        ws.column_dimensions[cell.column_letter].width = min(max(len(column) + 2, 12), 32)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(1, len(columns)).coordinate}"
    _atomic_save(workbook, path)
    actual_sheet = ws.title
    workbook.close()
    return path, actual_sheet, columns



def _create_monitoring_template(path: Path):
    openpyxl, Font = _load_openpyxl()
    from openpyxl.styles import PatternFill, Alignment
    wb=openpyxl.Workbook(); ws=wb.active; ws.title="Acompanhamento"
    headers=["Nome do aluno","Matrícula/ID","Módulo","Matéria","Status do cadastro","Status de acesso","Hits","Dias com acesso","Último acesso","Atividades esperadas","Atividades enviadas","Pendentes","Progresso %","Status das atividades","Observações","Data da última comunicação"]
    fill=PatternFill("solid",fgColor="152238")
    for c,h in enumerate(headers,1):
        cell=ws.cell(1,c,h); cell.font=Font(bold=True,color="FFFFFF"); cell.fill=fill; cell.alignment=Alignment(horizontal="center",vertical="center",wrap_text=True); ws.column_dimensions[cell.column_letter].width=min(max(len(h)+2,14),32)
    ws.freeze_panes="A2"; ws.auto_filter.ref=f"A1:{ws.cell(1,len(headers)).coordinate}"
    summary=wb.create_sheet("Resumo"); summary.merge_cells("A1:F1"); summary["A1"]="RAFAEL — MODELO DE ACOMPANHAMENTO DE ALUNOS"; summary["A1"].font=Font(size=15,bold=True,color="FFFFFF"); summary["A1"].fill=fill; summary["A3"]="Use student_activity_audit com export_xlsx para preencher automaticamente."; summary["A3"].alignment=Alignment(wrap_text=True); summary.column_dimensions["A"].width=80
    for name in ("Sem acesso","Sem atividade","Parciais"):
        sh=wb.create_sheet(name)
        for c,h in enumerate(headers,1): sh.cell(1,c,h); sh.cell(1,c).font=Font(bold=True,color="FFFFFF"); sh.cell(1,c).fill=fill; sh.cell(1,c).alignment=Alignment(horizontal="center",wrap_text=True); sh.column_dimensions[sh.cell(1,c).column_letter].width=min(max(len(h)+2,14),32)
        sh.freeze_panes="A2"; sh.auto_filter.ref=f"A1:{sh.cell(1,len(headers)).coordinate}"
    path.parent.mkdir(parents=True,exist_ok=True); _atomic_save(wb,path); wb.close(); return path

def student_spreadsheet(parameters: dict | None = None, **_kwargs) -> str:
    """Executa uma operação explícita e local sobre uma planilha XLSX."""
    params = dict(parameters or {})
    action = str(params.get("action", "info") or "info").strip().lower()
    sheet_name = str(params.get("sheet_name", "") or "").strip()
    try:
        path = _path(params.get("file_path"), for_create=action == "create")
        if action in {"profile", "model_info", "workbook_info", "info_all"}:
            profile = _workbook_profile(path)
            return _result("Modelo de planilha carregado; nenhuma planilha foi criada ou alterada.", **profile)

        if action in {"create_monitoring", "criar_acompanhamento", "monitoring_template"}:
            if path.exists() and not bool(params.get("overwrite", False)):
                return _result("A planilha de acompanhamento já existe. Use outro caminho ou confirme overwrite=true.", path=str(path), requires_confirmation=True)
            if path.exists() and not bool(params.get("confirmed", False)):
                return _result("A criação substituiria uma planilha existente. Confirme antes de sobrescrever.", path=str(path), requires_confirmation=True)
            created=_create_monitoring_template(path)
            return _result("Modelo de acompanhamento criado com abas Acompanhamento, Resumo, Sem acesso, Sem atividade e Parciais.", path=str(created), sheets=["Acompanhamento","Resumo","Sem acesso","Sem atividade","Parciais"])

        if action == "create":
            if path.exists() and not bool(params.get("overwrite", False)):
                return _result("A planilha já existe. Use outro caminho ou informe overwrite=true com confirmação.", path=str(path), requires_confirmation=True)
            if path.exists() and not bool(params.get("confirmed", False)):
                return _result("A criação substituiria uma planilha existente. Confirme antes de sobrescrever.", path=str(path), requires_confirmation=True)
            columns = params.get("columns") or list(DEFAULT_STUDENT_COLUMNS)
            path, actual_sheet, headers = _create_workbook(path, sheet_name or DEFAULT_SHEET, list(columns))
            return _result("Nova planilha de alunos criada e salva neste caminho.", path=str(path), sheet=actual_sheet, columns=headers)

        if action in {"find_all", "buscar_todas", "search_all"} and not sheet_name:
            limit = max(1, min(int(params.get("limit", MAX_ROWS_RETURNED)), MAX_ROWS_RETURNED))
            return _find_across_workbook(path, str(params.get("match_column", "nome")), params.get("match_value", ""), limit)

        if action in {"info", "status"} and not sheet_name:
            profile = _workbook_profile(path)
            return _result("Planilha existente carregada para consulta; nenhuma planilha foi criada ou alterada.", **profile)

        if action in {"find", "buscar", "search"} and not sheet_name and DEFAULT_SHEET not in _workbook_profile(path)["sheet_names"]:
            limit = max(1, min(int(params.get("limit", MAX_ROWS_RETURNED)), MAX_ROWS_RETURNED))
            return _find_across_workbook(path, str(params.get("match_column", "nome")), params.get("match_value", ""), limit)

        mutation_actions = {"add", "adicionar", "insert", "bulk_add", "adicionar_lote", "bulk_insert", "update", "edit", "alterar", "modificar", "remove", "delete", "excluir", "remover"}
        require_explicit = action in mutation_actions and not sheet_name
        workbook, ws = _load(path, sheet_name, require_explicit=require_explicit)
        try:
            headers = _headers(ws)
            data_rows = _data_row_numbers(ws, headers)

            if action in {"info", "status"}:
                summary = _profile_sheet(ws)
                return _result("Planilha existente carregada para consulta; nenhuma planilha foi criada ou alterada.", path=str(path), **summary)

            if action in {"list", "listar"}:
                limit = max(1, min(int(params.get("limit", MAX_ROWS_RETURNED)), MAX_ROWS_RETURNED))
                return _result("Registros encontrados.", path=str(path), sheet=ws.title, rows=[_row_dict(ws, headers, row) for row in data_rows[:limit]], total=len(data_rows), truncated=len(data_rows) > limit)

            if action in {"find", "buscar", "search"}:
                matches = _matching_rows(ws, headers, None, str(params.get("match_column", "nome")), params.get("match_value", ""), params.get("subject_value"))
                limit = max(1, min(int(params.get("limit", MAX_ROWS_RETURNED)), MAX_ROWS_RETURNED))
                return _result("Busca concluída.", path=str(path), sheet=ws.title, rows=[_row_dict(ws, headers, row) for row in matches[:limit]], total=len(matches), truncated=len(matches) > limit)

            if action in {"add", "adicionar", "insert"}:
                fields, unknown = _map_fields(_parse_fields(params.get("fields_json")), headers)
                if unknown:
                    return _result(f"Colunas não encontradas: {', '.join(unknown)}. Nenhum registro foi alterado.", requires_confirmation=False)
                if _name_is_empty(fields, headers):
                    return _result("Informe o nome do aluno para adicionar o registro. Nenhuma alteração foi feita.")
                if _subject_is_empty(fields, headers):
                    return _result("Informe a matéria/atividade para adicionar uma linha nesta aba. Nenhuma alteração foi feita.")
                backup = _backup(path)
                row, row_index = _append_record(ws, headers, fields)
                _atomic_save(workbook, path)
                return _result("Aluno adicionado ao modelo da turma.", path=str(path), sheet=ws.title, backup=str(backup), row_index=row_index, excel_row=row)

            if action in {"bulk_add", "adicionar_lote", "bulk_insert"}:
                raw_records = params.get("records_json", params.get("fields_json"))
                records = _parse_records(raw_records)
                if not records:
                    return _result("Nenhum registro foi informado para o lote.")
                prepared: list[dict[str, Any]] = []
                errors: list[str] = []
                for index, record in enumerate(records, 1):
                    mapped, unknown = _map_fields(record, headers)
                    if unknown:
                        errors.append(f"registro {index}: colunas não encontradas: {', '.join(unknown)}")
                    elif _name_is_empty(mapped, headers):
                        errors.append(f"registro {index}: nome do aluno vazio")
                    elif _subject_is_empty(mapped, headers):
                        errors.append(f"registro {index}: matéria/atividade vazia")
                    else:
                        prepared.append(mapped)
                if errors:
                    return _result("Lote recusado sem alterar a planilha.", errors=errors)
                keys_existing = {_row_key(ws, headers, row) for row in data_rows}
                name_header = _semantic_header(headers, "name")
                subject_header = _semantic_header(headers, "subject")
                names_new = [_display(item.get(name_header)) for item in prepared]
                labels_new = [
                    " — ".join(part for part in (_display(item.get(name_header)), _display(item.get(subject_header))) if part)
                    for item in prepared
                ]
                duplicate_labels = [
                    label for item, label in zip(prepared, labels_new)
                    if _record_key(item, headers) in keys_existing
                ]
                if not bool(params.get("confirmed", False)):
                    return _result("Prévia do lote pronta. Confirme para gravar os registros; nenhum dado foi alterado.", requires_confirmation=True, sheet=ws.title, total=len(prepared), names=names_new, records=labels_new, duplicates=duplicate_labels)
                backup = _backup(path)
                added = 0
                row_indexes: list[int] = []
                for mapped in prepared:
                    key = _record_key(mapped, headers)
                    if key in keys_existing:
                        continue
                    _, row_index = _append_record(ws, headers, mapped)
                    keys_existing.add(key)
                    row_indexes.append(row_index)
                    added += 1
                _atomic_save(workbook, path)
                return _result("Lote de alunos aplicado ao modelo da turma.", path=str(path), sheet=ws.title, backup=str(backup), added=added, skipped_duplicates=len(prepared) - added, row_indexes=row_indexes)

            fields, unknown = _map_fields(_parse_fields(params.get("fields_json")), headers)
            if action in {"update", "edit", "alterar", "modificar"}:
                if not fields:
                    return _result("Nenhum campo para alterar foi informado.")
                if unknown:
                    return _result(f"Colunas não encontradas: {', '.join(unknown)}. Nenhum registro foi alterado.")
                matches = _matching_rows(ws, headers, params.get("row_index"), str(params.get("match_column", "nome")), params.get("match_value", ""), params.get("subject_value"))
                if len(matches) != 1:
                    return _result("A alteração exige exatamente um aluno correspondente.", matches=len(matches), requires_confirmation=False)
                backup = _backup(path)
                row = matches[0]
                for column, value in fields.items():
                    ws.cell(row, headers.index(column) + 1, value)
                _atomic_save(workbook, path)
                return _result("Registro do aluno atualizado no modelo da turma.", path=str(path), sheet=ws.title, backup=str(backup), row_index=data_rows.index(row) + 1)

            if action in {"remove", "delete", "excluir", "remover"}:
                if not bool(params.get("confirmed", False)):
                    return _result("A remoção exige confirmação explícita. Nenhuma linha foi apagada.", requires_confirmation=True)
                matches = _matching_rows(ws, headers, params.get("row_index"), str(params.get("match_column", "nome")), params.get("match_value", ""), params.get("subject_value"))
                if not matches:
                    return _result("Nenhum aluno correspondente foi encontrado.")
                if len(matches) > 1 and not bool(params.get("all_matches", False)):
                    return _result("Mais de um aluno corresponde ao filtro. Informe row_index ou all_matches=true após conferir.", matches=len(matches), requires_confirmation=True)
                backup = _backup(path)
                for row in sorted(matches, reverse=True):
                    ws.delete_rows(row, 1)
                _atomic_save(workbook, path)
                return _result("Aluno(s) removido(s) do modelo da turma.", path=str(path), sheet=ws.title, backup=str(backup), removed=len(matches))

            return _result("Ação desconhecida. Use profile, info, list, find, find_all, add, bulk_add, update ou remove.")
        finally:
            workbook.close()
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)
