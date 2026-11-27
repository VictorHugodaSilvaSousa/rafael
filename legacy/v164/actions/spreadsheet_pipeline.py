"""Pipeline de planilhas com prévia de diferenças e aplicação confirmada.

A leitura e a escrita de XLSX acontecem somente quando a ação é chamada. A aplicação
reutiliza student_import, que já cria backup e preserva o fluxo de confirmação.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_MAX_NAMES = 5000


def _clean(value: Any, limit: int = 1000) -> str:
    return " ".join(str(value or "").replace("\x00", "").split())[:limit]


def _norm(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _load_names(destination: Path, sheet_name: str, name_column: str) -> tuple[list[str], str]:
    # Import tardio: openpyxl não participa do startup Lite.
    from openpyxl import load_workbook
    workbook = load_workbook(destination, read_only=True, data_only=True)
    try:
        sheet = workbook[sheet_name] if sheet_name and sheet_name in workbook.sheetnames else workbook.active
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, ())
        headers = [str(item or "").strip() for item in header]
        wanted = _norm(name_column or "nome")
        index = next((i for i, item in enumerate(headers) if _norm(item) == wanted), None)
        if index is None:
            index = next((i for i, item in enumerate(headers) if "nome" in _norm(item)), None)
        if index is None:
            return [], ""
        values = []
        for row in rows:
            if index < len(row) and _clean(row[index], 250):
                values.append(_clean(row[index], 250))
            if len(values) >= _MAX_NAMES:
                break
        return values, headers[index] if index < len(headers) else ""
    finally:
        workbook.close()


def _open_workbook(path: Path, sheet_name: str = ""):
    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=False)
    if sheet_name and sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    else:
        ws = wb.active
    return wb, ws

def _json_arg(value, default=None):
    if isinstance(value, (dict, list)):
        return value
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except Exception:
        return default

def _generic_workbook_action(params: dict[str, Any]) -> str:
    action = _clean(params.get("action", "info"), 40).lower()
    target = Path(_clean(params.get("file_path") or params.get("destination_path"))).expanduser()
    if action == "create":
        target.parent.mkdir(parents=True, exist_ok=True)
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = _clean(params.get("sheet_name") or "Dados", 31)
        headers = _json_arg(params.get("headers"), []) or []
        for col, value in enumerate(headers, 1): ws.cell(1, col, _clean(value, 100))
        wb.save(target); wb.close()
        return json.dumps({"ok": True, "created": str(target), "sheet": ws.title}, ensure_ascii=False)
    if not target.exists() or target.suffix.lower() != ".xlsx":
        return json.dumps({"ok": False, "error": "Informe um arquivo XLSX existente (ou action=create para criar)."}, ensure_ascii=False)
    if not bool(params.get("confirmed", False)) and action in {"add", "update", "delete", "remove_row", "add_sheet", "delete_sheet", "rename_sheet", "clear"}:
        return json.dumps({"ok": False, "requires_confirmation": True, "message": "Esta alteração exige confirmed=true."}, ensure_ascii=False)
    wb, ws = _open_workbook(target, _clean(params.get("sheet_name"), 31))
    try:
        if action in {"info", "profile"}:
            return json.dumps({"ok": True, "file": str(target), "sheets": wb.sheetnames, "active": ws.title, "rows": ws.max_row, "columns": ws.max_column}, ensure_ascii=False)
        if action == "list":
            rows = []
            limit = min(int(params.get("limit", 100) or 100), 500)
            for row in ws.iter_rows(min_row=1, max_row=limit, values_only=True): rows.append(list(row))
            return json.dumps({"ok": True, "sheet": ws.title, "rows": rows}, ensure_ascii=False, default=str)
        if action == "add":
            fields = _json_arg(params.get("fields_json") or params.get("fields"), {}) or {}
            headers = [str(ws.cell(1,c).value or "").strip() for c in range(1, ws.max_column+1)]
            row = ws.max_row + 1
            for key, value in fields.items():
                if key not in headers:
                    headers.append(str(key)); ws.cell(1, len(headers), str(key))
                ws.cell(row, headers.index(str(key))+1, value)
            wb.save(target); return json.dumps({"ok": True, "added_row": row, "sheet": ws.title}, ensure_ascii=False)
        if action in {"update", "delete", "remove_row"}:
            row = int(params.get("row", 0) or 0)
            if row < 2 or row > ws.max_row: return json.dumps({"ok": False, "error": "Linha inválida."}, ensure_ascii=False)
            if action in {"delete", "remove_row"}:
                ws.delete_rows(row, 1)
            else:
                fields = _json_arg(params.get("fields_json") or params.get("fields"), {}) or {}
                headers = [str(ws.cell(1,c).value or "").strip() for c in range(1, ws.max_column+1)]
                for key, value in fields.items():
                    if key in headers: ws.cell(row, headers.index(str(key))+1, value)
            wb.save(target); return json.dumps({"ok": True, "updated": action, "row": row}, ensure_ascii=False)
        if action == "add_sheet":
            name = _clean(params.get("new_sheet") or params.get("sheet_name"), 31) or "NovaAba"
            if name in wb.sheetnames: return json.dumps({"ok": False, "error": "Aba já existe."}, ensure_ascii=False)
            wb.create_sheet(name); wb.save(target); return json.dumps({"ok": True, "sheet_created": name}, ensure_ascii=False)
        if action == "delete_sheet":
            name = _clean(params.get("new_sheet") or params.get("sheet_name"), 31)
            if name not in wb.sheetnames or len(wb.sheetnames) == 1: return json.dumps({"ok": False, "error": "Aba inválida ou única."}, ensure_ascii=False)
            del wb[name]; wb.save(target); return json.dumps({"ok": True, "sheet_deleted": name}, ensure_ascii=False)
        if action == "rename_sheet":
            old = _clean(params.get("old_sheet"),31); new = _clean(params.get("new_sheet"),31)
            if old not in wb.sheetnames or not new: return json.dumps({"ok": False, "error": "Aba inválida."}, ensure_ascii=False)
            wb[old].title = new; wb.save(target); return json.dumps({"ok": True, "renamed": [old,new]}, ensure_ascii=False)
        if action == "clear":
            for row in ws.iter_rows():
                for cell in row: cell.value = None
            wb.save(target); return json.dumps({"ok": True, "cleared": ws.title}, ensure_ascii=False)
        return json.dumps({"ok": False, "error": "Ação XLSX desconhecida."}, ensure_ascii=False)
    finally:
        wb.close()


def spreadsheet_pipeline(parameters: dict[str, Any] | None = None, **_kwargs) -> str:
    params = dict(parameters or {})
    action = _clean(params.get("action", "preview_diff"), 40).lower()
    if action in {"create", "info", "profile", "list", "add", "update", "delete", "remove_row", "add_sheet", "delete_sheet", "rename_sheet", "clear"}:
        return _generic_workbook_action(params)
    try:
        if action in {"preview", "preview_diff", "diff", "compare"}:
            from actions.student_import import extract_names
            sources = params.get("source_files") or params.get("source_paths") or params.get("source_file") or []
            if isinstance(sources, str):
                sources = [sources]
            sources = [str(value) for value in sources if _clean(value)]
            if not sources:
                return json.dumps({"ok": False, "error": "Informe pelo menos um arquivo de origem."}, ensure_ascii=False)
            extracted_records = extract_names(sources, str(params.get("name_column", "")), str(params.get("source_sheet", "")))[:_MAX_NAMES]
            extracted = [_clean(record.get("nome"), 250) for record in extracted_records if isinstance(record, dict) and _clean(record.get("nome"), 250)]
            destination = Path(_clean(params.get("destination_path") or params.get("file_path"))).expanduser()
            if not destination.exists() or destination.suffix.lower() != ".xlsx":
                return json.dumps({"ok": True, "preview_only": True, "extracted": extracted, "records": extracted_records, "new_names": extracted, "duplicates": [], "message": "Prévia da origem concluída; informe um XLSX de destino para comparar duplicados."}, ensure_ascii=False)
            existing, resolved_column = _load_names(destination, str(params.get("destination_sheet", "")), str(params.get("destination_name_column") or params.get("name_column", "nome")))
            known = {_norm(value) for value in existing}
            new_names = [name for name in extracted if _norm(name) not in known]
            duplicates = [name for name in extracted if _norm(name) in known]
            return json.dumps({"ok": True, "preview_only": True, "destination": str(destination), "name_column": resolved_column, "extracted": extracted, "records": extracted_records, "new_names": new_names, "duplicates": duplicates, "message": "Prévia concluída; nenhuma planilha foi alterada."}, ensure_ascii=False)

        if action in {"apply", "run", "import"}:
            if not bool(params.get("confirmed", False)):
                return json.dumps({"ok": True, "requires_confirmation": True, "message": "A aplicação exige confirmed=true. Execute preview_diff antes para revisar novos nomes e duplicados."}, ensure_ascii=False)
            from actions.student_import import student_import
            params["action"] = "run"
            return str(student_import(params))

        if action in {"history", "historico"}:
            from actions.student_import import student_import
            return str(student_import({"action": "history", "limit": params.get("limit", 20)}))

        return json.dumps({"ok": False, "error": "Ação desconhecida. Use preview_diff, apply, history ou ações XLSX como create, info, list, add, update, delete, add_sheet e rename_sheet."}, ensure_ascii=False)
    except Exception as exc:
        return json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False)


__all__ = ["spreadsheet_pipeline"]
