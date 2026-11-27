"""Auditoria de alunos por disciplina a partir de exportações CSV/XLSX e arquivos compactados.

Princípios do módulo:
- lê somente os arquivos de dados relevantes dentro do pacote;
- mantém os alunos separados por disciplina para não misturar métricas;
- identifica acesso, atividades e envios com tolerância a nomes de colunas;
- não depende de IA e não executa arquivos extraídos;
- evita carregar logs gigantes quando os CSVs-resumo já fornecem as métricas.
"""
from __future__ import annotations

import csv
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

NAME_ALIASES = {
    "nome", "nome do aluno", "nome aluno", "nome do estudante", "aluno",
    "estudante", "student", "student name", "nome completo", "full name",
    "nome do usuário", "nome do utilizador", "username", "user name", "participante",
}
HITS_ALIASES = {
    "hits", "hits no curso", "acessos", "acesso", "visitas", "total de acessos",
    "acessos no curso", "visualizacoes", "visualizações",
}
DAYS_ALIASES = {
    "dias", "dias com acesso", "dias de acesso", "dias acessando", "dias ativos",
}
ACTIVITY_ALIASES = {
    "atividades", "atividade", "atividades respondidas", "atividades realizadas",
    "atividades concluídas", "atividades concluidas", "respostas",
    "total de atividades", "quantidade de atividades", "atividades feitas",
    "atividades completadas", "atividades concluídas", "qtd atividades",
}
SUBMITTED_ALIASES = {
    "tarefas enviadas", "tarefas", "tarefas entregues", "enviadas", "enviado",
    "submissoes", "submissões", "entregas", "respostas enviadas", "atividades entregues",
    "atividades enviadas", "atividades entregues", "envios", "total de envios",
}
ID_ALIASES = {
    "id", "id aluno", "id do aluno", "userid", "user id", "id usuario", "id usuário",
    "matricula", "matrícula", "numero da matricula", "n matricula", "codigo do aluno", "student id",
}
TASK_ALIASES = {
    "atividade", "nome da atividade", "atividade avaliativa", "tarefa", "nome da tarefa",
    "trabalho", "quiz", "assignment", "assignment name", "titulo", "título",
}
SUBMISSION_STATUS_ALIASES = {"status", "situacao", "situação", "estado", "submission status", "status da entrega"}
STATUS_VALUES = {
    "concluido", "concluida", "nao concluido", "nao concluida", "não concluído", "não concluída",
    "pendente", "em andamento", "em curso", "ativo", "nao ativo", "não ativo", "nao inscrito",
    "não inscrito", "aprovado", "reprovado", "sim", "nao", "não", "yes", "no", "true", "false",
    "em dia", "atrasado", "entregue", "não entregue", "nao entregue", "sem acesso", "pouco acesso",
}

PROGRESS_ALIASES = {
    "progresso", "percentual", "percentual concluido", "percentual concluído",
    "conclusao", "conclusão", "% concluido", "% concluído", "percentual de progresso",
}

LAST_ACCESS_ALIASES = {
    "ultimo acesso", "último acesso", "ultimo acesso ao curso", "último acesso ao curso",
    "last access", "last_access", "ultima atividade", "última atividade",
    "data do ultimo acesso", "data do último acesso", "ultimo login", "último login",
    "data", "date", "timestamp", "time", "horario", "horário", "hora", "data de acesso", "data acesso", "ultima visualizacao", "última visualização",
}

_ACTIVE_FILE = "numero de estudantes ativos"
_ACTIVITY_FILE = "numero de atividades do estudante"
_SUBMISSION_FILE = "tarefas enviadas"
_PROGRESS_FILE = "progress"
_ACCESS_DISTRIBUTION_FILE = "distribuicao do acesso aos conteudos"


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _header(headers, aliases):
    normalized = {_norm(header): header for header in headers}
    normalized_aliases = {_norm(alias) for alias in aliases}
    for alias in normalized_aliases:
        if alias in normalized:
            return normalized[alias]
    safe_aliases = {alias for alias in normalized_aliases if len(alias) >= 4}
    for header in headers:
        nh = _norm(header)
        if any(alias and alias in nh for alias in safe_aliases):
            return header
    return None


def _is_status_value(value: Any) -> bool:
    normalized = _norm(value)
    return normalized in {_norm(item) for item in STATUS_VALUES} or normalized.startswith("concluido") or normalized.startswith("nao conclu")


def _looks_like_person_name(value: Any) -> bool:
    text = str(value or "").strip()
    if not text or _is_status_value(text) or "@" in text or "http" in _norm(text):
        return False
    candidate = re.sub(r"\s*\([^)]*\d[^)]*\)\s*$", "", text).strip()
    if len(candidate) < 3 or len(candidate) > 120:
        return False
    if any(ch in candidate for ch in ":;|=@"):
        return False
    forbidden_phrases = {
        "texto ", "arquivo ", "atividade ", "questionario", "quiz", "aula ", "slides",
        "relatorio ", "relatório ", "formulario ", "formulário ", "assinatura ",
        "tentativa ", "modulo ", "módulo ", "curso visto", "curso visualizado",
        "visualizar", "visualizado", "visualizada", "visualizacao", "visualização",
        "evento ", "lista de ", "plano de ensino", "fale com o professor",
        "conclusao", "conclusão", "status da", "o usuario ", "o usuário ",
    }
    low = _norm(candidate)
    if any(_norm(phrase).strip() in low for phrase in forbidden_phrases if phrase.strip()):
        return False
    tokens = re.findall(r"[A-Za-zÀ-ÿ]+(?:[-'][A-Za-zÀ-ÿ]+)?", candidate)
    return 1 <= len(tokens) <= 10 and sum(len(token) >= 2 for token in tokens) >= 1


def _name_column(headers):
    normalized = [(header, _norm(header)) for header in headers]
    exact = {_norm(alias): 100 for alias in NAME_ALIASES}
    ranked = []
    for header, nh in normalized:
        if any(token in nh for token in ("status", "situacao", "situação", "conclu", "pendente")):
            continue
        score = exact.get(nh, 0)
        if not score and "nome do aluno" in nh: score = 98
        elif not score and "nome completo" in nh: score = 96
        elif not score and ("student name" in nh or "full name" in nh): score = 94
        elif not score and ("aluno" in nh or "estudante" in nh or "participante" in nh): score = 86
        elif not score and "nome" in nh: score = 75
        if score: ranked.append((score, header))
    if ranked:
        ranked.sort(key=lambda item: (-item[0], len(str(item[1]))))
        return ranked[0][1]
    first = next((h for h, nh in normalized if nh in {"nome", "first name", "firstname", "primeiro nome"}), None)
    last = next((h for h, nh in normalized if nh in {"sobrenome", "last name", "lastname", "ultimo nome", "último nome"}), None)
    return (first, last) if first and last else None


def _extract_student_id(row: dict[str, Any]) -> str:
    col = _header(row.keys(), ID_ALIASES)
    return str(row.get(col) or "").strip() if col else ""


def _clean_display_name(value: Any) -> str:
    text = str(value or "").replace("\u00a0", " ").strip()
    text = text.strip('\"\'')
    return " ".join(text.split()).strip()


def _extract_name(row):
    resolved = _name_column(row.keys())
    candidates = []
    if isinstance(resolved, tuple):
        candidate = " ".join(str(row.get(col) or "").strip() for col in resolved if col).strip()
        if candidate: candidates.append(candidate)
    elif resolved:
        value = _clean_display_name(row.get(resolved))
        if value: candidates.append(value)
    for key, value in row.items():
        if str(key).startswith("_"): continue
        text = _clean_display_name(value)
        if _looks_like_person_name(text): candidates.append(text)
    valid = [item for item in candidates if _looks_like_person_name(item)]
    return max(valid, key=lambda item: (len(re.findall(r"[A-Za-zÀ-ÿ]+", item)), len(item)), default="")


def _student_key(name: str, student_id: str = "") -> str:
    if student_id.strip():
        return f"id::{_norm(student_id)}"
    clean = re.sub(r"\s*\([^)]*\d[^)]*\)\s*$", "", name).strip()
    return f"name::{_norm(clean)}"


def _num(value) -> float:
    if value is None:
        return 0.0
    text = str(value).strip()
    if not text:
        return 0.0
    # Aceita tanto "12,5" quanto "12.5" e remove separadores de milhar simples.
    text = text.replace(" ", "")
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return 0.0


def _fmt_num(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{value:.1f}".rstrip("0").rstrip(".")


def _read_csv(path: Path, limit: int = 250_000):
    encodings = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
    last_error = None
    for encoding in encodings:
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                sample = handle.read(8192)
                handle.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(handle, dialect=dialect)
                rows = []
                for index, row in enumerate(reader):
                    rows.append(dict(row))
                    if index + 1 >= limit:
                        break
                return rows
        except (UnicodeError, csv.Error, OSError) as exc:
            last_error = exc
    raise ValueError(f"CSV não pôde ser lido: {path.name}: {last_error}")


def _read_excel(path: Path, limit: int = 100_000):
    # Iteração em streaming: evita list(ws.iter_rows(...)), que explode RAM em planilhas grandes.
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=True)
    rows = []
    try:
        for worksheet in workbook.worksheets:
            iterator = worksheet.iter_rows(values_only=True)
            try:
                first = next(iterator)
            except StopIteration:
                continue
            headers = [str(value or "") for value in first]
            for values in iterator:
                if not any(value not in (None, "") for value in values[:len(headers)]):
                    continue
                rows.append({headers[i]: values[i] if i < len(values) else "" for i in range(len(headers))})
                if len(rows) >= limit:
                    return rows
    finally:
        workbook.close()
    return rows




def _read_visualization_txt(path: Path) -> list[dict[str, Any]]:
    """Lê export textual de Visualizações do Moodle."""
    return _read_visualization_text_content(path.read_text(encoding="utf-8", errors="replace"))


def _extract_pdf_text(path: Path) -> str:
    """Extrai texto de PDF sem carregar todas as páginas em memória.

    Usa pypdf primeiro e pdfplumber como fallback para PDFs com layout/tabelas mais difíceis.
    """
    texts: list[str] = []
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        for page in reader.pages:
            try:
                text = page.extract_text() or ""
            except Exception:
                text = ""
            if text.strip():
                texts.append(text)
        joined = "\n".join(texts)
        if len(joined.strip()) >= 80:
            return joined
    except Exception:
        pass
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
                if text.strip():
                    texts.append(text)
        return "\n".join(texts)
    except Exception:
        return "\n".join(texts)


def _pdf_table_rows(path: Path) -> list[dict[str, Any]]:
    """Tenta transformar tabelas PDF em registros dict quando há cabeçalho reconhecível."""
    rows_out: list[dict[str, Any]] = []
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables() or []:
                    if not table or len(table) < 2:
                        continue
                    header = [str(v or "").strip() for v in table[0]]
                    if not any(header):
                        continue
                    for values in table[1:]:
                        if not values:
                            continue
                        row = {header[i]: (values[i] if i < len(values) else "") for i in range(len(header)) if header[i]}
                        if any(str(v or "").strip() for v in row.values()):
                            rows_out.append(row)
    except Exception:
        return []
    return rows_out


def _read_pdf(path: Path) -> list[dict[str, Any]]:
    """Lê PDFs acadêmicos de acesso/atividades.

    Prioriza o formato textual de Visualizações do Moodle; depois tenta tabelas estruturadas.
    PDFs escaneados sem camada de texto retornam vazio de forma segura, sem inventar alunos.
    """
    text = _extract_pdf_text(path)
    if text.strip():
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        # Normaliza quebras de linha artificiais comuns em PDFs tabelados sem remover
        # a separação necessária entre nomes e suas métricas.
        # O export de Visualizações do Moodle usa estes marcadores.
        joined_norm = _norm(text[:12000])
        if "sem acesso" in joined_norm or "hits no curso" in joined_norm or "dias com acesso" in joined_norm or "visualizacoes" in joined_norm or "numero de dias por semana" in joined_norm:
            records = _read_visualization_text_content(text)
            if records:
                return records
    table_rows = _pdf_table_rows(path)
    if table_rows:
        usable = []
        headers = list(table_rows[0].keys())
        if _name_column(headers) or _header(headers, NAME_ALIASES):
            usable.extend(table_rows)
        if usable:
            return usable
    return []


def _read_visualization_text_content(text: str) -> list[dict[str, Any]]:
    """Mesmo parser de Visualizações aplicado ao texto extraído do PDF."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    course = "Geral"
    module = "Geral"
    for line in lines[:12]:
        raw = line.strip()
        mm = re.search(r"(?:Curso:\s*)?\[?TDS[_ -]?M(\d+)\]?", raw, re.I)
        if mm:
            module = f"Módulo {mm.group(1)}"
        m = re.search(r"Curso:\s*(?:\[[^]]+\]\s*)?(.+)$", raw, re.I)
        if m:
            course = m.group(1).strip()
            break
    section = "students"
    records: list[dict[str, Any]] = []
    generic_headers = {
        "visualizacoes", "visualizações", "estudantes", "hits no curso", "dias com acesso",
        "numero de dias por semana com acesso", "número de dias por semana com acesso",
        "recursos com acesso", "número de recursos acessados por semana",
    }
    def numbers(line: str):
        match = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s+(\d+(?:[.,]\d+)?)\s*$", line)
        if match:
            return _num(match.group(1)), _num(match.group(2))
        parts = [part.strip() for part in re.split(r"[\t;]+|\s{2,}", line) if part.strip()]
        if len(parts) >= 2 and all(re.fullmatch(r"\d+(?:[.,]\d+)?", part) for part in parts[:2]):
            return _num(parts[0]), _num(parts[1])
        return None
    i = 0
    while i < len(lines):
        line = lines[i]
        nline = _norm(line)
        if nline == "sem acesso":
            section = "no_access"; i += 1; continue
        if nline in generic_headers or nline.startswith("numero de semanas") or nline.startswith("data de inicio") or nline.startswith("curso ") or ("estudantes" in nline and "hits no curso" in nline):
            i += 1; continue
        if "nenhum modulo foi acessado" in nline or "nenhum modulo foi acessado ate agora" in nline:
            i += 1; continue
        if section == "no_access":
            if _looks_like_person_name(line):
                records.append({"__kind__":"student","name":_clean_display_name(line),"course":course,"module":module,"hits":0.0,"days":0.0,"module_last_week":False,"explicit_no_access":True})
            i += 1; continue
        if _looks_like_person_name(line):
            hits_days = None; next_num_index = None
            for j in range(i + 1, min(i + 5, len(lines))):
                candidate = numbers(lines[j])
                if candidate:
                    hits_days = candidate; next_num_index = j; break
            if hits_days:
                between = [_norm(lines[j]) for j in range(i + 1, next_num_index + 1)]
                last_week = not any("nenhum modulo foi acessado" in x or "nenhum modulo foi acessado ate agora" in x for x in between)
                records.append({"__kind__":"student","name":_clean_display_name(line),"course":course,"module":module,"hits":hits_days[0],"days":hits_days[1],"module_last_week":last_week,"explicit_no_access":False})
                i = next_num_index + 1; continue
        i += 1
    return records

def _location_from_path(path: Path) -> tuple[str, str]:
    """Extrai módulo e disciplina de caminhos como materias/modulo 1/web/arquivo.csv."""
    parts = [part for part in path.parts if part]
    for index, part in enumerate(parts):
        normalized = _norm(part)
        if normalized.startswith("modulo ") and index + 1 < len(parts):
            return part, parts[index + 1]
    return "Geral", path.parent.name or "Geral"


def _file_kind(path: Path) -> str:
    stem = _norm(path.stem)
    if _ACTIVE_FILE in stem:
        return "active"
    if _ACTIVITY_FILE in stem:
        return "activities"
    if _SUBMISSION_FILE in stem:
        return "submissions"
    if _PROGRESS_FILE in stem:
        return "progress"
    if _ACCESS_DISTRIBUTION_FILE in stem:
        return "access_distribution"
    if stem.startswith("logs ") or stem.startswith("logs_") or "logs[" in stem:
        return "logs"
    if any(token in stem for token in ("comunicacao", "comunicacao", "visualizacoes", "visualizacao")):
        return "visualization_text"
    if path.suffix.lower() == ".pdf":
        return "pdf"
    return "other"


def _relevant_archive_files(archive: Path, root: Path) -> list[Path]:
    """Extrai somente CSV/XLS/XLSX relevantes. Logs gigantes ficam de fora por padrão."""
    # Importação tardia reduz o custo de inicialização do perfil Lite.
    from actions.file_processor import _scan_archive, _copy_from_archive

    entries = _scan_archive(archive)
    files: list[Path] = []
    for name, size, is_dir in entries:
        if is_dir:
            continue
        suffix = Path(name).suffix.lower()
        if suffix not in {".csv", ".xlsx", ".xlsm", ".xls", ".txt", ".pdf"}:
            continue
        kind = _file_kind(Path(name))
        if kind == "other":
            continue
        target = root.joinpath(*Path(name).parts).resolve()
        root_resolved = root.resolve()
        if root_resolved != target and root_resolved not in target.parents:
            raise ValueError(f"Entrada insegura no arquivo: {name}")
        _copy_from_archive(archive, name, target, size)
        files.append(target)
    return files


def _collect(source: Path):
    if source.is_dir():
        files = [p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in {".csv", ".xlsx", ".xlsm", ".xls", ".txt", ".pdf"}]
        return files, None
    if source.suffix.lower() in {".rar", ".zip", ".tar", ".gz", ".bz2", ".xz"}:
        temp_dir = Path(tempfile.mkdtemp(prefix="rafael_audit_"))
        try:
            files = _relevant_archive_files(source, temp_dir)
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
        return files, temp_dir
    return [source], None


def _rows_for(path: Path):
    ext = path.suffix.lower()
    if ext == ".csv":
        return _read_csv(path)
    if ext in {".xlsx", ".xlsm"}:
        return _read_excel(path)
    if ext == ".txt":
        return _read_visualization_txt(path)
    if ext == ".pdf":
        return _read_pdf(path)
    if ext == ".xls":
        # xlrd é opcional; só é chamado quando um XLS realmente aparece.
        try:
            import pandas as pd
            frame = pd.read_excel(path)
            return frame.fillna("").to_dict(orient="records")
        except Exception:
            return []
    return []


def _merge_metric(record: dict[str, Any], row: dict[str, Any], aliases, field: str) -> bool:
    column = _header(row.keys(), aliases)
    if not column:
        return False
    record[field] = max(float(record.get(field, 0) or 0), _num(row.get(column)))
    return True


def _date_token(value: Any) -> str:
    return str(value or "").strip()


def _task_key(row: dict[str, Any], fallback_index: int = 0) -> str:
    id_col = _header(row.keys(), {"atividade id", "activity id", "assignment id", "quiz id", "id atividade"})
    col = _header(row.keys(), TASK_ALIASES)
    if col and str(row.get(col) or "").strip():
        return _norm(row.get(col))
    if id_col and str(row.get(id_col) or "").strip():
        return _norm(row.get(id_col))
    return f"row::{fallback_index}"


def _submission_positive(row: dict[str, Any]) -> bool:
    col = _header(row.keys(), SUBMISSION_STATUS_ALIASES)
    if not col: return True
    value = _norm(row.get(col))
    if not value: return True
    negative = {"nao", "não", "nao enviado", "não enviado", "nao entregue", "não entregue", "pendente", "em branco", "0", "false"}
    positive = {"sim", "yes", "true", "enviado", "entregue", "concluido", "concluida", "submitted", "complete", "completed"}
    if value in negative: return False
    if value in positive: return True
    return not any(token in value for token in ("nao", "não", "pendente", "nao entregue", "não entregue"))

def _new_record(name: str, course: str) -> dict[str, Any]:
    return {
        "name": name,
        "module": "Geral",
        "subject": course,
        "course": course,
        "hits": 0.0,
        "days": 0.0,
        "activities": 0.0,
        "submitted": 0.0,
        "last_access": "",
        "progress": 0.0,
        "active": False,
        "has_activity_source": False,
        "has_submission_source": False,
        "student_id": "",
        "access_events": 0.0,
        "access_dates": set(),
        "activity_keys": set(),
        "submitted_keys": set(),
        "source_files": set(),
    }


def _load_roster(path: Path) -> list[dict[str, Any]]:
    if not path.exists() or not path.is_file(): return []
    try:
        if path.suffix.lower()==".csv":
            sources=[("Geral", _read_csv(path))]
        elif path.suffix.lower() in {".xlsx",".xlsm"}:
            from openpyxl import load_workbook
            wb=load_workbook(path,read_only=True,data_only=True,keep_links=False); sources=[]
            try:
                for ws in wb.worksheets:
                    it=ws.iter_rows(values_only=True); first=next(it,None)
                    if first is None: continue
                    headers=[str(v or "").strip() for v in first]; records=[]
                    for vals in it:
                        if any(v not in (None,"") for v in vals[:len(headers)]):
                            records.append({headers[i] if i<len(headers) and headers[i] else f"col_{i+1}": vals[i] if i<len(vals) else "" for i in range(len(headers))})
                    sources.append((ws.title,records))
            finally: wb.close()
        else: return []
    except Exception: return []
    negative={"nao ativo","não ativo","nao inscrito","não inscrito","inativo","inactive","pendente"}
    out=[]
    for sheet,rows in sources:
        if not rows: continue
        headers=list(rows[0].keys()); name_col=_name_column(headers); subject_col=_header(headers,{"materia","matéria","disciplina","componente curricular","subject","course"}); status_col=_header(headers,{"status","situacao","situação","estado"}); id_col=_header(headers,ID_ALIASES)
        if isinstance(name_col,tuple): continue
        if name_col and subject_col:
            for row in rows:
                name=_clean_display_name(row.get(name_col))
                if _looks_like_person_name(name): out.append({"name":name,"module":sheet,"subject":_clean_display_name(row.get(subject_col)) or "Geral","student_id":_clean_display_name(row.get(id_col)) if id_col else "","status":_clean_display_name(row.get(status_col)) if status_col else ""})
        elif name_col:
            control={name_col,status_col,id_col,_header(headers,{"observacoes","observações","ultima comunicacao","última comunicação","contato","dia"})}
            for row in rows:
                name=_clean_display_name(row.get(name_col))
                if not _looks_like_person_name(name): continue
                sid=_clean_display_name(row.get(id_col)) if id_col else ""
                for header in headers:
                    if header in control or not _clean_display_name(header): continue
                    status=_clean_display_name(row.get(header))
                    if status: out.append({"name":name,"module":sheet,"subject":header,"student_id":sid,"status":status})
    return out

def audit_students(source_path: str, **kwargs) -> dict:
    source = Path(source_path).expanduser().resolve()
    if not source.exists():
        return {"ok": False, "message": f"Arquivo/pasta não encontrado: {source}"}

    try:
        files, temp_dir = _collect(source)
    except Exception as exc:
        return {"ok": False, "message": str(exc)}

    courses: dict[str, dict[str, dict[str, Any]]] = {}
    course_meta: dict[str, dict[str, bool]] = {}
    analyzed_files = 0
    roster_path_value = kwargs.get("roster_path") or kwargs.get("student_roster")
    if roster_path_value:
        negative_status={"nao ativo","não ativo","nao inscrito","não inscrito","inativo","inactive","pendente"}
        for entry in _load_roster(Path(str(roster_path_value)).expanduser().resolve()):
            module=entry.get("module") or "Geral"; subject=entry.get("subject") or "Geral"; bucket_key=f"{_norm(module)}::{_norm(subject)}"
            bucket=courses.setdefault(bucket_key,{"_module":module,"_subject":subject,"_students":{}})
            meta=course_meta.setdefault(bucket_key,{"module":module,"subject":subject,"activity_source":False,"submission_source":False,"access_source":False,"active_source":False,"log_source":False})
            name=_clean_display_name(entry.get("name")); sid=_clean_display_name(entry.get("student_id"))
            if not _looks_like_person_name(name): continue
            rec=bucket["_students"].setdefault(_student_key(name,sid),_new_record(name,subject)); rec["name"]=name; rec["module"]=module; rec["subject"]=subject; rec["course"]=subject; rec["student_id"]=sid
            status=_norm(entry.get("status")); rec["active"]=bool(status) and status not in negative_status; meta["active_source"]=True
    try:
        # A leitura nominal tem prioridade: exports textuais de Visualizações fornecem a
        # lista real de alunos e a seção explícita "Sem acesso". Logs só complementam esse
        # cadastro; nunca podem criar alunos arbitrariamente.
        ordered_files = sorted(files, key=lambda item: (_file_kind(item) != "visualization_text", item.name.lower()))
        known_names: set[str] = set()
        known_buckets: dict[str, str] = {}
        for path in ordered_files:
            if _file_kind(path) not in {"visualization_text", "pdf"}:
                continue
            try:
                rows = _rows_for(path)
            except Exception:
                continue
            analyzed_files += 1
            if _file_kind(path) == "pdf" and not any(row.get("__kind__") == "student" for row in rows):
                continue
            course_name = next((str(row.get("course") or "Geral") for row in rows if row.get("course")), "Geral")
            module_name = next((str(row.get("module") or "Geral") for row in rows if row.get("module")), "Geral")
            m = re.match(r"\[?TDS[_ -]?M(\d+)\]?\s*", course_name, re.I)
            if m:
                module_name = f"Módulo {m.group(1)}"
            else:
                m = re.match(r"(?:\[[^]]+\]\s*)?(M[oó]dulo|Modulo)\s*(\d+)", course_name, re.I)
                if m:
                    module_name = f"Módulo {m.group(2)}"
            bucket_key = f"{_norm(module_name)}::{_norm(course_name)}"
            bucket = courses.setdefault(bucket_key, {"_module": module_name, "_subject": course_name, "_students": {}})
            meta = course_meta.setdefault(bucket_key, {"module": module_name, "subject": course_name, "activity_source": False, "submission_source": False, "access_source": True, "active_source": True, "log_source": False, "progress_source": False})
            for row in rows:
                name = _clean_display_name(row.get("name"))
                if not _looks_like_person_name(name):
                    continue
                key = _student_key(name)
                rec = bucket["_students"].setdefault(key, _new_record(name, course_name))
                rec["name"] = name
                rec["module"] = module_name
                rec["subject"] = course_name
                rec["course"] = course_name
                rec["active"] = True
                rec["hits"] = max(float(rec.get("hits", 0) or 0), float(row.get("hits") or 0))
                rec["days"] = max(float(rec.get("days", 0) or 0), float(row.get("days") or 0))
                rec["source_files"].add(path.name)
                rec["module_last_week"] = bool(row.get("module_last_week"))
                rec["explicit_no_access"] = bool(row.get("explicit_no_access"))
                if row.get("explicit_no_access"):
                    rec["hits"] = 0.0; rec["days"] = 0.0
                known_names.add(_norm(name))
                known_buckets[_norm(name)] = bucket_key

        # 2) Completa/atualiza a partir dos demais CSV/XLSX/logs.
        for path in ordered_files:
            kind = _file_kind(path)
            if kind not in {"active", "activities", "submissions", "progress", "access_distribution", "logs", "pdf"}:
                continue
            if kind == "pdf":
                try:
                    probe_rows = _rows_for(path)
                except Exception:
                    probe_rows = []
                if any(row.get("__kind__") == "student" for row in probe_rows):
                    continue
                rows = probe_rows
            else:
                try:
                    rows = _rows_for(path)
                except Exception:
                    continue
            analyzed_files += 1
            module, course = _location_from_path(path)
            # Logs trazem o contexto do curso no próprio CSV; use-o para casar com o
            # export de Visualizações quando possível.
            if kind == "logs" and rows:
                ctx_col = _header(rows[0].keys(), {"contexto do evento", "contexto", "curso"})
                ctx_value = str(rows[0].get(ctx_col) or "") if ctx_col else ""
                mctx = re.search(r"Curso:\s*(?:\[[^]]+\]\s*)?(.+?)(?:\s*$)", ctx_value, re.I)
                if mctx:
                    course = mctx.group(1).strip()
                    module = "Módulo 1" if "M1" in ctx_value.upper() else module
            if kind == "logs":
                # Se já há cadastro nominal vindo das Visualizações, roteia o log para o
                # mesmo bucket; caso contrário o log sozinho não cria uma turma nominal.
                module = next((courses[bk]["_module"] for bk in set(known_buckets.values()) if bk in courses), module) if len(set(known_buckets.values())) == 1 else module
                if known_buckets:
                    course = next((courses[bk]["_subject"] for bk in set(known_buckets.values()) if bk in courses), course) if len(set(known_buckets.values())) == 1 else course
            # Alguns exports são gráficos agregados (Category/Time ou Conteúdo/Acesso).
            # Só tratamos como agregados quando não existe coluna nominal; exports de teste
            # ou listas reais que contenham Nome do aluno continuam sendo analisados.
            headers = list(rows[0].keys()) if rows else []
            has_name_column = bool(_name_column(headers)) if headers else False
            if kind in {"active", "activities", "access_distribution"} and rows and not has_name_column:
                continue
            bucket_key = f"{_norm(module)}::{_norm(course)}"
            if kind == "logs" and known_names and bucket_key not in courses:
                # Em logs sem mapeamento de contexto, não criamos um universo paralelo de
                # alunos; os eventos serão mesclados apenas nos buckets já conhecidos.
                bucket_key = next(iter(known_buckets.values()))
                module = courses[bucket_key]["_module"]; course = courses[bucket_key]["_subject"]
            bucket = courses.setdefault(bucket_key, {"_module": module, "_subject": course, "_students": {}})
            student_bucket = bucket["_students"]
            meta = course_meta.setdefault(bucket_key, {"module": module, "subject": course, "activity_source": False, "submission_source": False, "access_source": False, "active_source": False})
            if kind == "progress" or (kind == "activities" and has_name_column) or (kind == "pdf" and _header(headers, ACTIVITY_ALIASES)):
                meta["activity_source"] = True
            # "número-de-atividades-do-estudante.csv" sem coluna nominal é um gráfico agregado por horário;
            # não contém nomes e, portanto, não define atividades esperadas por aluno.
            if kind == "submissions":
                meta["submission_source"] = True
            if kind == "progress":
                meta["progress_source"] = True
            if kind in {"access_distribution", "logs"} or (kind == "pdf" and (_header(headers, HITS_ALIASES) or _header(headers, DAYS_ALIASES))):
                meta["access_source"] = True
            if kind == "logs":
                meta["log_source"] = True
            for row_index, row in enumerate(rows, 1):
                name=_extract_name(row)
                if not name or not _looks_like_person_name(name): continue
                # Logs e PDFs adicionais nunca criam um universo nominal novo quando já
                # existe um cadastro reconhecido. Eles apenas completam o aluno conhecido.
                if kind in {"logs", "pdf"} and known_names and _norm(name) not in known_names:
                    continue
                target_key = known_buckets.get(_norm(name)) if kind in {"logs", "pdf"} else None
                if target_key and target_key in courses:
                    bucket_key = target_key; student_bucket = courses[target_key]["_students"]; module = courses[target_key]["_module"]; course = courses[target_key]["_subject"]
                student_id=_extract_student_id(row); key=_student_key(name,student_id); rec=student_bucket.setdefault(key,_new_record(name,course))
                if len(name)>len(str(rec.get("name") or "")): rec["name"]=name
                if student_id and not rec.get("student_id"): rec["student_id"]=student_id
                rec["module"]=module; rec["subject"]=course; rec["source_files"].add(path.name)
                if kind=="active": rec["active"]=True; meta["active_source"]=True
                _merge_metric(rec,row,HITS_ALIASES,"hits"); _merge_metric(rec,row,DAYS_ALIASES,"days")
                if kind == "access_distribution":
                    # Este arquivo é agregado por recurso; não o usamos para atribuir
                    # acesso individual a alunos. Mantemos a existência da fonte.
                    meta["access_source"] = True
                if kind == "logs":
                    date_col=_header(row.keys(),LAST_ACCESS_ALIASES)
                    if date_col and str(row.get(date_col) or "").strip():
                        candidate=_date_token(row.get(date_col)); rec["last_access"]=max(rec["last_access"],candidate); rec["access_dates"].add(candidate[:10]); rec["days"]=max(rec["days"],float(len(rec["access_dates"])))
                    event_text = _norm(f"{row.get('Nome do evento','')} {row.get('Descrição','')}")
                    if "tentativa do questionario entregue" in event_text or "envio de arquivos" in event_text:
                        rec["has_submission_source"] = True
                        rec["submitted"] += 1.0
                if kind in {"activities","progress"} or (kind == "pdf" and _header(row.keys(), ACTIVITY_ALIASES)):
                    rec["has_activity_source"] = True; activity_col = _header(row.keys(), ACTIVITY_ALIASES)
                    if activity_col:
                        rec["activities"] = max(rec["activities"], _num(row.get(activity_col)))
                    else:
                        rec["activity_keys"].add(_task_key(row, row_index)); rec["activities"] = max(rec["activities"], float(len(rec["activity_keys"])))
                progress_col=_header(row.keys(),PROGRESS_ALIASES)
                if progress_col:
                    progress=_num(row.get(progress_col)); progress=progress*100 if 0<progress<=1 else progress; rec["progress"]=max(rec.get("progress",0.0),min(progress,100.0))
                if kind == "submissions" or (kind == "pdf" and (_header(row.keys(), SUBMITTED_ALIASES) or _header(row.keys(), SUBMISSION_STATUS_ALIASES))):
                    rec["has_submission_source"] = True; submitted_col = _header(row.keys(), SUBMITTED_ALIASES)
                    if submitted_col:
                        rec["submitted"] = max(rec["submitted"], _num(row.get(submitted_col)))
                    elif _submission_positive(row):
                        rec["submitted_keys"].add(_task_key(row, row_index)); rec["submitted"] = max(rec["submitted"], float(len(rec["submitted_keys"])))
                last_col=_header(row.keys(),LAST_ACCESS_ALIASES)
                if last_col and str(row.get(last_col) or "").strip(): rec["last_access"]=max(rec["last_access"],_date_token(row.get(last_col)))

        # Só tratamos a lista de acesso como cadastro ativo quando o curso não possui
        # um arquivo explícito de estudantes ativos. Isso evita inflar a contagem e
        # misturar visitantes/usuários históricos com a turma atual.
        for bucket_key, bucket_meta in courses.items():
            meta = course_meta.get(bucket_key, {})
            if not meta.get("active_source") and meta.get("access_source"):
                for rec in bucket_meta.get("_students", {}).values():
                    rec["active"] = True

        # Os arquivos de atividades/envios são considerados fontes do curso mesmo quando
        # determinado aluno não aparece neles. Assim, ausência de uma linha de envio significa
        # zero envio, e não "sem dado".

        for bucket_key,bucket_meta in courses.items():
            meta=course_meta.get(bucket_key,{}); expected=max((float(rec.get("activities",0) or 0) for rec in bucket_meta.get("_students",{}).values()),default=0.0)
            for rec in bucket_meta.get("_students",{}).values():
                rec["activities_expected"]=expected if meta.get("activity_source") and expected>0 else float(rec.get("activities",0) or 0); rec["activities"]=rec["activities_expected"]
                if rec.get("submitted_keys"): rec["submitted"]=max(float(rec.get("submitted",0) or 0),float(len(rec["submitted_keys"])))

        details: list[dict[str, Any]] = []
        no_access: list[dict[str, Any]] = []
        no_activity_answer: list[dict[str, Any]] = []
        low_activity: list[dict[str, Any]] = []

        for bucket_key, bucket_meta in courses.items():
            module = bucket_meta.get("_module", "Geral")
            subject = bucket_meta.get("_subject", "Geral")
            meta = course_meta.get(bucket_key, {"module": module, "subject": subject, "activity_source": False, "submission_source": False})
            for rec in bucket_meta.get("_students", {}).values():
                # Quando existe cadastro explícito de alunos ativos, somente ele define
                # quem entra na auditoria nominal. Isso impede que linhas históricas de
                # visualização/envio apareçam como novos alunos.
                if meta.get("active_source") and not rec.get("active"):
                    continue
                rec["module"] = module
                rec["subject"] = subject
                rec["course"] = subject
                rec["has_activity_source"] = bool(rec["has_activity_source"] or meta["activity_source"] )
                rec["has_submission_source"] = bool(rec["has_submission_source"] or meta["submission_source"] )
                rec["access_status"] = "NÃO ACESSOU" if (rec.get("explicit_no_access") or (rec["hits"] <= 0 and rec["days"] <= 0)) else (
                    "POUCO ACESSO" if rec["days"] <= 2 or rec["hits"] <= 2 else "ATIVO"
                )
                if rec.get("explicit_no_access"):
                    rec["access_note"] = "Lista explícita 'Sem acesso' no export de Visualizações"
                elif rec.get("module_last_week") is False:
                    rec["access_note"] = "Nenhum módulo acessado na última semana"
                else:
                    rec["access_note"] = ""
                if rec.get("activities_expected", 0) <= 0 and rec.get("submitted", 0) > 0:
                    rec["activity_status"] = "ENVIO DETECTADO"
                elif not rec["has_activity_source"]:
                    rec["activity_status"] = "SEM DADO DE ATIVIDADE"
                elif rec.get("activities_expected",0)<=0:
                    rec["activity_status"] = "SEM ATIVIDADE REGISTRADA"
                elif not rec["has_submission_source"]:
                    rec["activity_status"] = "EM ANDAMENTO" if rec.get("progress",0)>0 else "SEM DADO DE ENVIO"
                elif rec["submitted"]<=0:
                    rec["activity_status"] = "NÃO RESPONDEU"
                elif rec["submitted"]<rec.get("activities_expected",rec["activities"]):
                    rec["activity_status"] = "PARCIAL"
                else:
                    rec["activity_status"] = "OK"
                rec["pending_activities"]=max(0.0,float(rec.get("activities_expected",0) or 0)-float(rec.get("submitted",0) or 0))

                details.append(rec)
                if rec["access_status"] == "NÃO ACESSOU":
                    no_access.append(rec)
                if rec["activity_status"] == "NÃO RESPONDEU" and float(rec.get("activities_expected", 0) or 0) > 0:
                    no_activity_answer.append(rec)
                if rec["activity_status"] == "PARCIAL":
                    low_activity.append(rec)

        details.sort(key=lambda item: (_norm(item["course"]), _norm(item["name"])))
        no_access.sort(key=lambda item: (_norm(item["course"]), _norm(item["name"])))
        no_activity_answer.sort(key=lambda item: (_norm(item["course"]), _norm(item["name"])))
        low_activity.sort(key=lambda item: (_norm(item["course"]), _norm(item["name"])))

        def serialise(items):
            out = []
            for item in items:
                copy = dict(item)
                copy["source_files"] = sorted(copy.get("source_files", set()))
                copy.pop("activity_keys", None); copy.pop("submitted_keys", None); copy.pop("access_dates", None)
                out.append(copy)
            return out

        active_total = sum(1 for item in details if item.get("active"))
        course_summary = []
        for bucket_key, bucket_meta in sorted(courses.items(), key=lambda pair: _norm(str(pair[0]))):
            module = bucket_meta.get("_module", "Geral")
            subject = bucket_meta.get("_subject", "Geral")
            active = [item for item in bucket_meta.get("_students", {}).values() if item.get("active")]
            course_summary.append({
                "module": module,
                "subject": subject,
                "course": subject,
                "students": len(active),
                "no_access": sum(1 for item in active if item.get("hits", 0) <= 0 and item.get("days", 0) <= 0),
                "no_activity": sum(1 for item in active if item.get("activity_status") == "NÃO RESPONDEU"),
                "partial": sum(1 for item in active if item.get("activity_status") == "PARCIAL"),
            })

        serialized_details = serialise(details)
        serialized_no_access = serialise(no_access)
        serialized_no_activity = serialise(no_activity_answer)
        serialized_partial = serialise(low_activity)

        return {
            "ok": True,
            "files_analyzed": analyzed_files,
            "students": active_total,
            "courses": course_summary,
            "details": serialized_details,
            "nomes_sem_acesso": [item["name"] for item in serialized_no_access],
            "nomes_sem_atividade": [item["name"] for item in serialized_no_activity],
            "nomes_atividades_parciais": [item["name"] for item in serialized_partial],
            "sem_acesso": [item["name"] for item in serialized_no_access],
            "sem_acesso_detalhado": serialized_no_access,
            "sem_atividade": [item["name"] for item in serialized_no_activity],
            "sem_atividade_detalhado": serialized_no_activity,
            "atividades_parciais": [item["name"] for item in serialized_partial],
            "atividades_parciais_detalhado": serialized_partial,
        }
    finally:
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)


def _detail_line(item: dict[str, Any]) -> str:
    last = f" | último: {item['last_access']}" if item.get("last_access") else ""
    return (
        f"- {item['name']} | {item['access_status']} | "
        f"acessos: {_fmt_num(item['hits'])} hits/{_fmt_num(item['days'])} dias | "
        f"atividades: {_fmt_num(item.get('activities_expected', item.get('activities', 0)))} | envios: {_fmt_num(item['submitted'])} | "
        f"pendentes: {_fmt_num(item.get('pending_activities', 0))} | progresso: {_fmt_num(item.get('progress', 0))}% | atividade: {item['activity_status']}{last}"
    )


def build_report(result: dict[str, Any], max_detail_rows: int = 1200) -> str:
    lines = [
        "RELATÓRIO DE ACESSO E ATIVIDADES — RAFAEL",
        "",
        f"Arquivos analisados: {result['files_analyzed']}",
        f"Alunos ativos encontrados: {result['students']}",
        f"Sem acesso: {len(result['sem_acesso'])}",
        f"Não responderam atividades: {len(result['sem_atividade'])}",
        f"Atividades parciais: {len(result['atividades_parciais'])}",
        "",
        "NOMES INDIVIDUAIS",
        "",
        "SEM ACESSO (NOMES)",
    ]
    for item in result.get("sem_acesso_detalhado", []):
        lines.append(f"- {item.get('name')} — {item.get('module', 'Geral')} / {item.get('subject', item.get('course', 'Geral'))}")
    if not result.get("sem_acesso_detalhado", []):
        lines.append("- Nenhum aluno ativo sem acesso encontrado.")
    lines.extend(["", "SEM RESPONDER (NOMES)"])
    for item in result.get("sem_atividade_detalhado", []):
        lines.append(f"- {item.get('name')} — {item.get('module', 'Geral')} / {item.get('subject', item.get('course', 'Geral'))}")
    if not result.get("sem_atividade_detalhado", []):
        lines.append("- Nenhum aluno com atividade registrada e zero envio encontrado.")
    lines.extend(["", "ATIVIDADES PARCIAIS (NOMES)"])
    for item in result.get("atividades_parciais_detalhado", []):
        lines.append(f"- {item.get('name')} — {item.get('module', 'Geral')} / {item.get('subject', item.get('course', 'Geral'))}")
    if not result.get("atividades_parciais_detalhado", []):
        lines.append("- Nenhum aluno com atividade parcial encontrado.")
    lines.extend(["", "RESUMO POR DISCIPLINA"])
    for summary in result.get("courses", []):
        lines.append(
            f"- {summary.get('module', 'Geral')} / {summary.get('subject', summary.get('course', 'Geral'))}: {summary['students']} alunos | "
            f"sem acesso {summary['no_access']} | sem resposta {summary['no_activity']} | "
            f"parciais {summary['partial']}"
        )

    lines.extend(["", "SEM ACESSAR"])
    for item in result.get("sem_acesso_detalhado", []):
        lines.append(_detail_line(item))
    if not result.get("sem_acesso_detalhado", []):
        lines.append("- Nenhum aluno ativo sem acesso foi encontrado.")

    lines.extend(["", "SEM RESPONDER ATIVIDADES"])
    for item in result.get("sem_atividade_detalhado", []):
        lines.append(_detail_line(item))
    if not result.get("sem_atividade_detalhado", []):
        lines.append("- Nenhum aluno com atividade registrada e zero envio foi encontrado.")

    lines.extend(["", "ATIVIDADES PARCIAIS"])
    for item in result.get("atividades_parciais_detalhado", []):
        lines.append(_detail_line(item))
    if not result.get("atividades_parciais_detalhado", []):
        lines.append("- Nenhum aluno com atividades parciais foi encontrado.")

    lines.extend(["", "ACOMPANHAMENTO DOS ALUNOS ATIVOS"])
    for item in result["details"][:max_detail_rows]:
        lines.append(f"[{item.get('module', 'Geral')} / {item.get('subject', item.get('course', 'Geral'))}] {_detail_line(item)}")
    if len(result["details"]) > max_detail_rows:
        lines.append(f"... {len(result['details']) - max_detail_rows} alunos adicionais foram omitidos do bloco por limite visual.")
    return "\n".join(lines)



def export_monitoring_workbook(result: dict[str, Any], output_path: str | Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.formatting.rule import FormulaRule
    from openpyxl.utils import get_column_letter
    target=Path(output_path).expanduser().resolve(); target.parent.mkdir(parents=True,exist_ok=True)
    wb=Workbook(); summary=wb.active; summary.title="Resumo"; dark=PatternFill("solid",fgColor="152238"); cyan=PatternFill("solid",fgColor="0E7490"); green=PatternFill("solid",fgColor="DCFCE7"); yellow=PatternFill("solid",fgColor="FEF3C7"); red=PatternFill("solid",fgColor="FEE2E2")
    summary.merge_cells("A1:H1"); summary["A1"]="RAFAEL — ACOMPANHAMENTO DE ACESSO E ATIVIDADES"; summary["A1"].font=Font(size=16,bold=True,color="FFFFFF"); summary["A1"].fill=dark; summary["A1"].alignment=Alignment(horizontal="center")
    kpis=[("Alunos",result.get("students",0)),("Sem acesso",len(result.get("sem_acesso",[]))), ("Sem resposta",len(result.get("sem_atividade",[]))), ("Parciais",len(result.get("atividades_parciais",[]))), ("Disciplinas",len(result.get("courses",[])))]
    for i,(lab,val) in enumerate(kpis,1): summary.cell(3,i,lab); summary.cell(4,i,val); summary.cell(3,i).fill=cyan; summary.cell(3,i).font=Font(bold=True,color="FFFFFF"); summary.cell(4,i).font=Font(size=14,bold=True); summary.cell(3,i).alignment=summary.cell(4,i).alignment=Alignment(horizontal="center")
    def detail_sheet(name,items,include_source):
        sh=wb.create_sheet(name); headers=["Nome","Matrícula/ID","Módulo","Matéria","Acesso","Hits","Dias","Último acesso","Atividades esperadas","Enviadas","Pendentes","Progresso %","Status atividades"] + (["Fonte"] if include_source else [])
        for c,h in enumerate(headers,1): sh.cell(1,c,h); sh.cell(1,c).fill=dark; sh.cell(1,c).font=Font(bold=True,color="FFFFFF")
        for r,item in enumerate(items,2):
            vals=[item.get("name",""),item.get("student_id",""),item.get("module","Geral"),item.get("subject","Geral"),item.get("access_status",""),item.get("hits",0),item.get("days",0),item.get("last_access",""),item.get("activities_expected",0),item.get("submitted",0),item.get("pending_activities",0),item.get("progress",0),item.get("activity_status","")] + ([", ".join(item.get("source_files",[]))] if include_source else [])
            for c,v in enumerate(vals,1): sh.cell(r,c,v); sh.cell(r,c).alignment=Alignment(vertical="center",wrap_text=True)
        sh.freeze_panes="A2"; sh.auto_filter.ref=f"A1:{get_column_letter(sh.max_column)}{max(1,sh.max_row)}"; return sh
    detail=detail_sheet("Alunos",result.get("details",[]),True)
    if detail.max_row>=2:
        detail.conditional_formatting.add(f"E2:E{detail.max_row}",FormulaRule(formula=['$E2="NÃO ACESSOU"'],fill=red)); detail.conditional_formatting.add(f"M2:M{detail.max_row}",FormulaRule(formula=['$M2="OK"'],fill=green)); detail.conditional_formatting.add(f"M2:M{detail.max_row}",FormulaRule(formula=['$M2="PARCIAL"'],fill=yellow))
    detail_sheet("Sem acesso",result.get("sem_acesso_detalhado",[]),False); detail_sheet("Sem atividade",result.get("sem_atividade_detalhado",[]),False); detail_sheet("Parciais",result.get("atividades_parciais_detalhado",[]),False)
    for c,h in enumerate(["Módulo","Matéria","Alunos","Sem acesso","Sem resposta","Parciais"],1): summary.cell(7,c,h); summary.cell(7,c).fill=dark; summary.cell(7,c).font=Font(bold=True,color="FFFFFF")
    for r,item in enumerate(result.get("courses",[]),8):
        for c,v in enumerate([item.get("module","Geral"),item.get("subject","Geral"),item.get("students",0),item.get("no_access",0),item.get("no_activity",0),item.get("partial",0)],1): summary.cell(r,c,v)
    for ws in wb.worksheets:
        for col in range(1,ws.max_column+1):
            longest=max((len(str(ws.cell(r,col).value or "")) for r in range(1,min(ws.max_row,200)+1)),default=12); ws.column_dimensions[get_column_letter(col)].width=min(max(longest+2,12),32)
    wb.save(target); wb.close(); return target

def student_activity_audit(parameters: dict | None = None, player=None, speak=None, **_kwargs) -> str:
    parameters = parameters or {}
    selected = parameters.get("file_paths") or parameters.get("source_files")
    selected_paths = [str(item).strip() for item in (selected or []) if str(item).strip()] if isinstance(selected, (list, tuple)) else []
    path = str(parameters.get("file_path") or parameters.get("source_path") or "").strip()
    temp_source = None
    if not path and selected_paths:
        from pathlib import Path
        unique = []
        seen = set()
        for item in selected_paths:
            resolved = str(Path(item).expanduser().resolve())
            if resolved not in seen and Path(resolved).is_file():
                seen.add(resolved); unique.append(resolved)
        if len(unique) == 1:
            path = unique[0]
        elif unique:
            # audit_students works on a directory; when files come from different
            # folders, stage only the selected inputs into a temporary directory.
            temp_source = Path(tempfile.mkdtemp(prefix="rafael_student_audit_"))
            for src in unique:
                target = temp_source / Path(src).name
                shutil.copy2(src, target)
            path = str(temp_source)
    if not path:
        return "Informe o caminho do RAR/ZIP, pasta ou arquivo CSV/XLSX, ou selecione um arquivo no Rafael."
    try:
        result = audit_students(path, roster_path=parameters.get("roster_path") or parameters.get("student_roster"))
    finally:
        if temp_source is not None:
            shutil.rmtree(temp_source, ignore_errors=True)
    if not result.get("ok"):
        return result.get("message", "Não consegui analisar os dados dos alunos.")
    report = build_report(result)
    export_path = str(parameters.get("export_xlsx") or parameters.get("spreadsheet_output") or "").strip()
    if export_path:
        try:
            exported = export_monitoring_workbook(result, export_path)
            report += f"\n\nPlanilha de acompanhamento criada em: {exported}"
        except Exception as exc:
            report += f"\n\nAviso: não consegui criar a planilha de acompanhamento: {exc}"
    open_notepad = parameters.get("open_notepad", True)
    if open_notepad and player is not None and hasattr(player, "show_quick_notepad"):
        player.show_quick_notepad("replace", report)
    return report
