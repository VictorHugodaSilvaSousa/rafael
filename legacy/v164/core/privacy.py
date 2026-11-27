"""Privacidade: nenhum dado de quem usa o PC (o dono, a família) sai pelo Rafael sem barreira.

Três modos (``privacy.mode`` no config, ou o comando digitado "modo privacidade ..."):

* ``local_only``: NADA vai para a nuvem. Sem Gemini (voz, texto, tela, arquivos); só Ollama, Vosk e a voz do Windows.
* ``protected`` (padrão): a nuvem só vê o que passou pelas barreiras abaixo.
* ``open``: sem máscara (só quem pede explicitamente, digitando; o modelo nunca muda o modo).

Barreiras do modo ``protected`` (todas rodam em código, não dependem do modelo se comportar):

1. **Máscara dos dados locais.** Resultado de ferramenta, memória e contexto que iriam para a nuvem têm CPF, CNPJ, cartão,
   e-mail, telefone, endereço, CEP, IP, senhas, chaves e o nome de usuário do Windows trocados por marcadores.
   A fala e o texto do próprio usuário só perdem segredos e documentos (CPF, CNPJ, cartão).
2. **Pastas e arquivos protegidos.** Perfis de navegador, credenciais do Windows, WhatsApp/Telegram/Signal, e-mail local,
   chaves SSH, ``.env``, cofres de senha e a pasta de OUTRO usuário do Windows nunca são lidos, nem pelo modelo, nem por
   ferramenta nenhuma. O usuário pode proteger mais pastas ("proteja a pasta X").
3. **Janelas sensíveis.** Com banco, mensageiro, e-mail, gerenciador de senhas ou página de login/pagamento na frente, a tela
   não é lida nem enviada.
4. **Endereços que levam dados.** URL com senha, com texto longo ou codificado no endereço, ou com dado pessoal é barrada
   (é assim que um site mal-intencionado tenta fazer o assistente "vazar" informação).
5. **Aprovação para enviar arquivo ou câmera à nuvem.** Sempre pergunta, mostrando o arquivo.
6. **Registro do que saiu.** ``memory/egress_audit.jsonl`` guarda só o tipo, o tamanho e a hora (nunca o conteúdo).

Limite que nenhum código resolve: no modo ``protected`` a VOZ vai para o Google (Gemini Live). Para voz 100% no PC use ``local_only``.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlparse

BASE_DIR = Path(__file__).resolve().parents[1]
SETTINGS_PATH = BASE_DIR / "memory" / "privacy.json"
AUDIT_PATH = BASE_DIR / "memory" / "egress_audit.jsonl"
CONFIG_PATH = BASE_DIR / "config" / "api_keys.json"
MODES = ("local_only", "protected", "open")
MAX_AUDIT_BYTES = 1_000_000
_lock = threading.Lock()


class PrivacyBlocked(RuntimeError):
    """Algo foi barrado pela proteção de privacidade (a mensagem explica o motivo)."""


# ----------------------------------------------------------------------------------------------- modo e ajustes
def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def mode() -> str:
    """Env > comando do usuário (memory/privacy.json) > config > padrão ``protected``. Valor inválido cai em ``protected``."""
    raw = os.environ.get("RAFAEL_PRIVACY_MODE") or _read_json(SETTINGS_PATH).get("mode")
    if not raw:
        block = _read_json(CONFIG_PATH).get("privacy")
        raw = block.get("mode") if isinstance(block, dict) else None
    raw = str(raw or "protected").strip().lower()
    return raw if raw in MODES else "protected"


def set_mode(value: str) -> str:
    """Só o comando digitado pelo usuário chama isto (o modelo não tem ferramenta para mudar o modo)."""
    value = value if value in MODES else "protected"
    with _lock:
        data = _read_json(SETTINGS_PATH)
        data["mode"] = value
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return value


def cloud_allowed() -> bool:
    return mode() != "local_only"


def local_brain_active() -> bool:
    """Cérebro local (Ollama) escolhido: os dados já ficam no PC e não precisam de máscara."""
    brain = str(_read_json(CONFIG_PATH).get("brain", "")).strip().lower()
    return mode() == "local_only" or brain in {"ollama", "local"}


def masking_needed() -> bool:
    """Os resultados de ferramentas podem chegar a um modelo da nuvem e o usuário não pediu modo aberto."""
    return mode() == "protected" and not local_brain_active()


def require_cloud(kind: str) -> None:
    """Levanta ``PrivacyBlocked`` no modo só local. Chamado antes de qualquer envio à nuvem."""
    if not cloud_allowed():
        raise PrivacyBlocked(f"Modo só local: não envio {kind} para a nuvem.")


# ----------------------------------------------------------------------------------------------- máscara
def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _cpf_ok(raw: str) -> bool:
    d = _digits(raw)
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for size in (9, 10):
        total = sum(int(d[i]) * (size + 1 - i) for i in range(size))
        if int(d[size]) != (total * 10 % 11) % 10:
            return False
    return True


def _cnpj_ok(raw: str) -> bool:
    d = _digits(raw)
    if len(d) != 14 or len(set(d)) == 1:
        return False
    for size, weights in ((12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]), (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])):
        total = sum(int(d[i]) * weights[i] for i in range(size))
        check = 0 if total % 11 < 2 else 11 - total % 11
        if int(d[size]) != check:
            return False
    return True


def _luhn_ok(raw: str) -> bool:
    d = _digits(raw)
    if not 13 <= len(d) <= 19 or len(set(d)) == 1:
        return False
    total, flip = 0, False
    for ch in reversed(d):
        n = int(ch)
        if flip:
            n = n * 2 - 9 if n * 2 > 9 else n * 2
        total += n
        flip = not flip
    return total % 10 == 0


SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"), re.compile(r"gh[pousr]_[0-9A-Za-z]{30,}"), re.compile(r"github_pat_[0-9A-Za-z_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{30,}"), re.compile(r"xox[bpas]-[0-9A-Za-z-]{10,}"), re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"eyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
LABELLED_SECRET = re.compile(r"(?i)\b(senha|password|passwd|pwd|token|chave|api[_ -]?key|secret|segredo|pin)\b\s*(?:é|e|:|=|is)?\s*[:=]?\s*([^\s,;]{4,})")
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
CNPJ = re.compile(r"(?<!\d)\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?!\d)")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?<![\d.])(?:\+?55[\s.-]?)?(?:\(\d{2}\)|\d{2})[\s.-]?9?\d{4}[\s.-]?\d{4}(?![\d])")
CEP = re.compile(r"(?<!\d)\d{5}-\d{3}(?!\d)")
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")
WIN_USER = re.compile(r"(?i)([A-Za-z]:[\\/]+Users[\\/]+)(?!Public\b|Default\b|All Users\b|<)[^\\/\s\"'<>|:*?]+")
ADDRESS = re.compile(r"(?i)\b(?:rua|r\.|avenida|av\.|travessa|alameda|quadra|qn[a-z]?|sq[a-z]{1,2}|shis|shin|conjunto|lote|bloco)\s"
                     r"[^,\n;]{2,60}(?:,\s*(?:n[ºo°.]*\s*)?\d{1,5})?")
BIRTH = re.compile(r"(?i)(nasc\w*|data de nascimento)[^\n]{0,20}?\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}")
PII_LABELS = ("segredo", "cpf", "cnpj", "cartão", "e-mail", "telefone", "endereço", "cep", "ip", "nome de usuário do Windows", "nascimento")


def _mask(text: str, level: str, found: list[str] | None = None) -> str:
    """level 'user' = só segredos e documentos; 'local' = tudo (dados que vêm do PC)."""
    def note(label: str) -> None:
        if found is not None and label not in found:
            found.append(label)

    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            note("segredo")
            text = pattern.sub("[segredo]", text)

    def secret(match: re.Match) -> str:
        note("segredo")
        return f"{match.group(1)} [segredo]"

    text = LABELLED_SECRET.sub(secret, text)

    def checked(pattern: re.Pattern, ok, tag: str, label: str) -> None:
        nonlocal text

        def swap(match: re.Match) -> str:
            if ok(match.group(0)):
                note(label)
                return tag
            return match.group(0)

        text = pattern.sub(swap, text)

    checked(CNPJ, _cnpj_ok, "[CNPJ]", "cnpj")
    checked(CPF, _cpf_ok, "[CPF]", "cpf")
    checked(CARD, _luhn_ok, "[cartão]", "cartão")
    if level == "user":
        return text
    for pattern, tag, label in ((EMAIL, "[e-mail]", "e-mail"), (BIRTH, "[data de nascimento]", "nascimento"), (ADDRESS, "[endereço]", "endereço"),
                                (CEP, "[CEP]", "cep"), (PHONE, "[telefone]", "telefone")):
        if pattern.search(text):
            note(label)
            text = pattern.sub(tag, text)
    def mask_ip(match: re.Match) -> str:
        value = match.group(0)
        if value in {"127.0.0.1", "0.0.0.0"} or not all(int(part) <= 255 for part in value.split(".")):
            return value
        note("ip")
        return "[ip]"

    text = IPV4.sub(mask_ip, text)
    if WIN_USER.search(text):
        note("nome de usuário do Windows")
        text = WIN_USER.sub(lambda m: m.group(1) + "<usuário>", text)
    return text


def redact(text: Any, level: str = "local") -> str:
    return _mask(str(text or ""), level)


def scan(text: Any, level: str = "local") -> list[str]:
    """Tipos de dado pessoal que aparecem no texto (para avisar a pessoa antes de enviar)."""
    found: list[str] = []
    _mask(str(text or ""), level, found)
    return found


def redact_obj(value: Any, level: str = "local", depth: int = 0) -> Any:
    """Máscara recursiva em textos dentro de dict/list/tuple. Não mexe em números, booleanos nem chaves."""
    if depth > 8:
        return value
    if isinstance(value, str):
        return _mask(value, level)
    if isinstance(value, dict):
        return {k: redact_obj(v, level, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(redact_obj(v, level, depth + 1) for v in value) if isinstance(value, tuple) else [redact_obj(v, level, depth + 1) for v in value]
    return value


def protect_result(result: Any) -> Any:
    """Resultado de ferramenta a caminho de um modelo da nuvem: mascara dados pessoais do PC. Modo local/aberto: devolve igual."""
    return redact_obj(result, "local") if masking_needed() else result


def for_cloud_local(text: str) -> str:
    """Texto que vem do PC (memória, contexto, arquivo) a caminho da nuvem."""
    return redact(text, "local") if masking_needed() else text


def for_cloud_user(text: str) -> str:
    """O que a pessoa digitou/falou, a caminho da nuvem: só segredos e documentos são mascarados (o resto ela mesma escolheu dizer)."""
    return redact(text, "user") if mode() == "protected" else text


# ----------------------------------------------------------------------------------------------- pastas e arquivos
BLOCKED_PARTS = (
    ("\\appdata\\local\\google\\chrome\\user data", "perfil do Chrome (senhas, cookies e histórico)"),
    ("\\appdata\\local\\microsoft\\edge\\user data", "perfil do Edge (senhas, cookies e histórico)"),
    ("\\appdata\\roaming\\mozilla\\firefox", "perfil do Firefox (senhas, cookies e histórico)"),
    ("\\appdata\\local\\bravesoftware", "perfil do Brave (senhas, cookies e histórico)"),
    ("\\appdata\\roaming\\opera", "perfil do Opera (senhas, cookies e histórico)"),
    ("\\appdata\\roaming\\microsoft\\credentials", "credenciais do Windows"),
    ("\\appdata\\local\\microsoft\\credentials", "credenciais do Windows"),
    ("\\appdata\\roaming\\microsoft\\protect", "chaves de proteção do Windows"),
    ("\\appdata\\roaming\\microsoft\\crypto", "chaves de criptografia do Windows"),
    ("\\appdata\\roaming\\whatsapp", "conversas do WhatsApp"), ("whatsappdesktop", "conversas do WhatsApp"),
    ("\\appdata\\roaming\\telegram desktop", "conversas do Telegram"), ("\\appdata\\roaming\\signal", "conversas do Signal"),
    ("\\appdata\\roaming\\discord", "dados do Discord"),
    ("\\appdata\\local\\microsoft\\outlook", "e-mail local (Outlook)"), ("\\documents\\outlook files", "e-mail local (Outlook)"),
    ("\\.ssh\\", "chaves SSH"), ("\\.gnupg\\", "chaves GPG"), ("\\.aws\\", "credenciais da AWS"), ("\\.kube\\", "credenciais do Kubernetes"),
    ("\\.azure\\", "credenciais do Azure"), ("\\.docker\\config", "credenciais do Docker"),
    ("\\windows\\system32\\config", "banco de contas do Windows"), ("ntuser.dat", "perfil de usuário do Windows"),
    ("cofre pessoal", "Cofre Pessoal do OneDrive"), ("personal vault", "Cofre Pessoal do OneDrive"),
)
BLOCKED_NAMES = re.compile(
    r"(?i)^(\.env(\..*)?|id_rsa.*|id_ed25519.*|id_ecdsa.*|.*\.(pem|key|pfx|p12|kdbx|kdb|ppk|keystore|jks|pst|ost)|api_keys\.json|"
    r"credentials?(\.json|\.xml|\.txt)?|secrets?\.(json|ya?ml|txt)|token(s)?\.json|logins?\.json|key[34]\.db|cookies(\.sqlite)?|login data|web data|"
    r".*(senhas?|passwords?)\.(txt|csv|xlsx?|docx?|json)|passwords?|senhas?)$")
SYSTEM_USERS = {"public", "default", "default user", "all users", "defaultuser0"}


def _extra_protected() -> list[str]:
    data = _read_json(SETTINGS_PATH).get("protected_paths", [])
    block = _read_json(CONFIG_PATH).get("privacy")
    more = block.get("protected_paths", []) if isinstance(block, dict) else []
    return [str(p) for p in [*(data if isinstance(data, list) else []), *(more if isinstance(more, list) else [])] if p]


def _normalize(path: Any, resolve: bool = True) -> str:
    text = str(path or "").strip().strip("\"'")
    try:
        expanded = Path(os.path.expandvars(text)).expanduser()
        resolved = str(expanded.resolve() if resolve else expanded)
    except (OSError, ValueError):
        resolved = text
    return resolved.replace("/", "\\").lower().rstrip("\\")


def blocked_path(path: Any, fast: bool = False) -> str:
    """Motivo (texto) se o caminho é protegido; vazio se pode. Modo ``open`` não protege nada (só quem digitou pediu).

    ``fast=True`` não resolve atalhos (para filtrar milhares de arquivos de uma varredura)."""
    if mode() == "open" or not path:
        return ""
    norm = _normalize(path, resolve=not fast)
    if not norm:
        return ""
    me = Path.home().name.lower()
    match = re.match(r"^[a-z]:\\users\\([^\\]+)", norm)
    if match and match.group(1) not in {me, *SYSTEM_USERS}:
        return "pasta de OUTRO usuário do Windows"
    for fragment, reason in BLOCKED_PARTS:
        if fragment in norm + "\\":
            return reason
    name = norm.rsplit("\\", 1)[-1]
    if BLOCKED_NAMES.match(name):
        return "arquivo de senha, chave ou credencial"
    for extra in _extra_protected():
        base = _normalize(extra)
        if base and (norm == base or norm.startswith(base + "\\")):
            return "pasta que você mandou proteger"
    for own, why in _self_protected():  # o modelo não pode ler nem reescrever as próprias travas por ferramenta de arquivo
        base = _normalize(own, resolve=not fast)
        if base and (norm == base or norm.startswith(base + "\\")):
            return why
    return ""


def _self_protected() -> list[tuple[Path, str]]:
    core = BASE_DIR / "core"
    return [(BASE_DIR / "config", "configuração do Rafael (chaves e modo de privacidade)"),
            (SETTINGS_PATH, "configuração de privacidade do Rafael"), (AUDIT_PATH, "registro de privacidade do Rafael"),
            (core / "privacy.py", "módulo de privacidade do Rafael"), (core / "human_approval.py", "módulo de aprovação humana do Rafael"),
            (core / "tool_router.py", "roteador de ferramentas do Rafael")]


def add_protected_path(path: str) -> str:
    """Comando do usuário: protege uma pasta. Devolve o caminho gravado ('' se não existir)."""
    resolved = Path(os.path.expandvars(str(path).strip().strip("\"'"))).expanduser()
    if not resolved.exists():
        return ""
    with _lock:
        data = _read_json(SETTINGS_PATH)
        paths = [p for p in data.get("protected_paths", []) if isinstance(p, str)]
        if str(resolved) not in paths:
            paths.append(str(resolved))
        data["protected_paths"] = paths[-50:]
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(resolved)


def remove_protected_path(path: str) -> bool:
    norm = _normalize(path)
    with _lock:
        data = _read_json(SETTINGS_PATH)
        paths = [p for p in data.get("protected_paths", []) if isinstance(p, str)]
        keep = [p for p in paths if _normalize(p) != norm]
        if len(keep) == len(paths):
            return False
        data["protected_paths"] = keep
        SETTINGS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


# ----------------------------------------------------------------------------------------------- janelas e endereços
SENSITIVE_TITLE = re.compile(
    r"(?i)(whatsapp|telegram|signal|messenger|e-?mail|gmail|outlook|inbox|caixa de entrada|bitwarden|lastpass|1password|keepass|dashlane|"
    r"banco|bradesco|ita[uú]|nubank|santander|caixa econ|sicredi|sicoob|inter\b|mercado pago|paypal|picpay|internet banking|"
    r"login|entrar|sign.?in|senha|password|pagamento|checkout|cart[aã]o|fatura|extrato|prontu[aá]rio|laudo|receita m[eé]dica)")
SENSITIVE_PROCESS = re.compile(r"(?i)(whatsapp|telegram|signal|outlook|thunderbird|keepass|bitwarden|1password|lastpass)")


def sensitive_window(title: str, process: str = "") -> str:
    """Motivo se a janela da frente mostra algo sensível (banco, mensageiro, e-mail, senha); vazio se não."""
    if mode() == "open":
        return ""
    hit = SENSITIVE_TITLE.search(title or "") or SENSITIVE_PROCESS.search(process or "")
    return f"a janela da frente parece sensível ({hit.group(0).lower()})" if hit else ""


def foreground_block_reason() -> str:
    """Motivo se a janela em foco é sensível (lê a janela ativa do Windows). Vazio fora do Windows ou sem janela."""
    try:
        from core.focus_target import foreground_info

        info = foreground_info() or {}
    except Exception:  # noqa: BLE001 - sem como ver a janela: não trava
        return ""
    return sensitive_window(str(info.get("title", "")), str(info.get("process", "")))


def url_block_reason(url: Any) -> str:
    """Motivo se o endereço pode estar levando dado para fora (ou mirando a rede de casa); vazio se parece normal."""
    text = str(url or "").strip()
    try:
        parsed = urlparse(text)
    except ValueError:
        return "endereço inválido"
    if parsed.scheme not in ("http", "https"):
        return "só endereços http e https"
    if parsed.username or parsed.password:
        return "endereço com usuário e senha embutidos"
    host = (parsed.hostname or "").lower()
    if not host:
        return "endereço sem site"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return "endereço da rede local (casa ou o próprio PC)"
    except ValueError:
        if host in {"localhost"} or host.endswith((".local", ".internal", ".lan")):
            return "endereço da rede local (casa ou o próprio PC)"
    if len(text) > 600:
        return "endereço longo demais: pode estar levando dados"
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        if len(value) > 200:
            return f"parâmetro '{key[:20]}' com texto longo demais"
        if re.fullmatch(r"[A-Za-z0-9+/=_-]{60,}", value):
            return f"parâmetro '{key[:20]}' parece dado codificado"
    found = scan(parsed.query + " " + parsed.path, "local")
    if found:
        return "o endereço contém " + ", ".join(found)
    return ""


# ----------------------------------------------------------------------------------------------- portão das ferramentas
PATH_KEYS = {"path", "file_path", "filepath", "folder", "directory", "dir", "root_path", "source", "src", "destination", "dest", "target",
             "output_path", "paths", "files", "file", "file_paths", "project_path", "workspace", "folder_path"}
URL_KEYS = {"url", "urls", "link", "links", "page", "site"}
QUERY_KEYS = {"query", "q", "search", "busca", "pesquisa", "topic"}
WINDOW_TOOLS = {"screen_process", "screen_vision", "context_capsule", "live_context", "proactive_helper", "game_buddy", "windows_autopilot"}
DRIVE_PATH = re.compile(r"^[A-Za-z]:[\\/]")


def _strings(value: Any, key: str = "", depth: int = 0):
    if depth > 5:
        return
    if isinstance(value, str):
        yield key.lower(), value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(v, str(k), depth + 1)
    elif isinstance(value, (list, tuple)):
        for item in value[:60]:
            yield from _strings(item, key, depth + 1)


def guard_tool_call(name: str, args: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Antes de qualquer ferramenta: (mensagem de bloqueio ou "", argumentos possivelmente limpos). Valem para TODAS as ferramentas."""
    if mode() == "open":
        return "", args
    for key, text in _strings(args):
        looks_like_path = key in PATH_KEYS or (len(text) < 400 and DRIVE_PATH.match(text))
        if looks_like_path and text:
            reason = blocked_path(text)
            if reason:
                return f"Bloqueado pela proteção de privacidade: {reason}. Não tente outro caminho para chegar nesse conteúdo.", args
        if key in URL_KEYS and text.startswith(("http", "www")):
            reason = url_block_reason(text if text.startswith("http") else "https://" + text)
            if reason:
                return f"Bloqueado pela proteção de privacidade: {reason}.", args
    sees_screen = name in WINDOW_TOOLS or (name in {"computer_control", "desktop_control"} and str(args.get("action", "")).lower().startswith("screen"))
    if sees_screen and masking_needed():
        reason = foreground_block_reason()
        if reason:
            return f"Bloqueado pela proteção de privacidade: {reason}. Mude de janela se quiser que eu veja.", args
    cleaned = args
    if any(key in QUERY_KEYS for key, _ in _strings(args)):
        cleaned = {k: (for_cloud_user(v) if str(k).lower() in QUERY_KEYS and isinstance(v, str) else v) for k, v in args.items()}
    return "", cleaned


# ----------------------------------------------------------------------------------------------- registro do que sai
def note_cloud_use(kind: str, nbytes: int = 0, host: str = "generativelanguage.googleapis.com") -> None:
    """Registra que algo foi para a nuvem: tipo, tamanho e hora. NUNCA o conteúdo."""
    entry = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": str(kind)[:30], "bytes": int(nbytes), "host": host, "mode": mode()}
    try:
        with _lock:
            AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
            if AUDIT_PATH.exists() and AUDIT_PATH.stat().st_size > MAX_AUDIT_BYTES:
                AUDIT_PATH.replace(AUDIT_PATH.with_suffix(".old"))
            with AUDIT_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def egress_summary(day: str | None = None) -> dict[str, int]:
    """Quantas vezes cada tipo de dado foi para a nuvem no dia (padrão: hoje)."""
    day = day or time.strftime("%Y-%m-%d")
    counts: dict[str, int] = {}
    try:
        for line in AUDIT_PATH.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if str(row.get("at", "")).startswith(day):
                counts[row.get("kind", "?")] = counts.get(row.get("kind", "?"), 0) + 1
    except OSError:
        pass
    return counts


# ----------------------------------------------------------------------------------------------- comandos do usuário
_PROTECT = re.compile(r"(?i)^\s*(?:rafael[,\s]+)?(?:proteja|proteger|bloqueie|bloquear|n[aã]o (?:deixe|permita)[^.]{0,40}?(?:mexer|acessar|ler))\s+(?:a |na |nos |nas )?(?:pasta|diret[oó]rio|arquivo)s?\s+(.+?)\s*[.!]?$")
_UNPROTECT = re.compile(r"(?i)^\s*(?:rafael[,\s]+)?(?:desproteja|desbloqueie|libere a prote[cç][aã]o d[aeo])\s+(?:a |na )?(?:pasta|diret[oó]rio)\s+(.+?)\s*[.!]?$")
_MODE = re.compile(r"(?i)^\s*(?:rafael[,\s]+)?modo\s+(?:de\s+)?privacidade\s*[:\-]?\s*(.*?)\s*[.!]?$")
_STATUS = re.compile(r"(?i)(o que (?:j[aá] )?saiu do pc|o que foi (?:enviado|para a nuvem)|quais pastas (?:est[aã]o )?protegidas|status (?:da )?privacidade)")


def parse_privacy_command(text: str) -> tuple[str, str] | None:
    """('protect'|'unprotect', pasta) | ('mode', 'local_only'|'protected'|'open') | ('status', '') | None. Só frases da pessoa."""
    raw = str(text or "").strip()
    if len(raw) > 240:
        return None
    match = _UNPROTECT.match(raw)
    if match:
        return ("unprotect", match.group(1).strip(" \"'"))
    match = _PROTECT.match(raw)
    if match:
        return ("protect", match.group(1).strip(" \"'"))
    match = _MODE.match(raw)
    if match:
        word = match.group(1).lower()
        if re.search(r"somente local|so local|só local|offline|privado|local", word):
            return ("mode", "local_only")
        if re.search(r"aberto|livre", word):
            return ("mode", "open")
        if re.search(r"protegid|padr", word):
            return ("mode", "protected")
        return ("status", "")
    if _STATUS.search(raw):
        return ("status", "")
    return None


# ----------------------------------------------------------------------------------------------- guarda único do SDK da nuvem
import contextlib  # noqa: E402
import contextvars  # noqa: E402
import functools  # noqa: E402

_CHAT_SCOPE: contextvars.ContextVar[bool] = contextvars.ContextVar("rafael_chat_scope", default=False)
_GUARD_INSTALLED = {"done": False}


@contextlib.contextmanager
def chat_scope():
    """O chat de texto (GeminiTextChat) já aplica as próprias máscaras (fala do usuário em nível 'user'); o guarda não repete."""
    token = _CHAT_SCOPE.set(True)
    try:
        yield
    finally:
        _CHAT_SCOPE.reset(token)


def _sanitize_contents(contents: Any, depth: int = 0) -> tuple[Any, int, int]:
    """Máscara 'local' nos textos de uma chamada ao modelo. Devolve (conteúdo limpo, bytes de texto, nº de imagens/arquivos)."""
    if depth > 6:
        return contents, 0, 0
    if isinstance(contents, str):
        clean = _mask(contents, "local")
        return clean, len(clean.encode("utf-8", errors="ignore")), 0
    if isinstance(contents, dict):
        out, size, media = {}, 0, 0
        for key, value in contents.items():
            new, n, m = _sanitize_contents(value, depth + 1) if key in {"text", "parts", "contents", "content"} or isinstance(value, (list, dict)) else (value, 0, 0)
            out[key], size, media = new, size + n, media + m
            if key in {"inline_data", "file_data"}:
                media += 1
        return out, size, media
    if isinstance(contents, (list, tuple)):
        items, size, media = [], 0, 0
        for item in contents:
            new, n, m = _sanitize_contents(item, depth + 1)
            items.append(new)
            size, media = size + n, media + m
        return (items if isinstance(contents, list) else tuple(items)), size, media
    # objetos do SDK (Part, Content) e imagens: não dá para mascarar pixels; só conta como mídia
    text = getattr(contents, "text", None)
    if isinstance(text, str) and text:
        with contextlib.suppress(Exception):
            contents = contents.model_copy(update={"text": _mask(text, "local")})
    return contents, 0, 1 if not isinstance(text, str) else 0


def install_cloud_guard() -> bool:
    """Instala UMA VEZ o guarda no SDK do Gemini: toda chamada à nuvem, de qualquer ferramenta, passa por aqui.

    * modo ``local_only``: levanta ``PrivacyBlocked`` (nada sai);
    * modo ``protected``: mascara dados pessoais dos textos que vêm do PC e registra o envio (tipo e tamanho, nunca o conteúdo);
    * sessão Live (voz e tela): bloqueada no modo só local e registrada nos outros.
    """
    if _GUARD_INSTALLED["done"]:
        return True
    try:
        from google.genai import live as genai_live
        from google.genai import models as genai_models
    except ImportError:
        return False

    def wrap_generate(original):
        @functools.wraps(original)
        def guarded(self, *args, **kwargs):
            require_cloud("texto ou imagem")
            size = media = 0
            if "contents" in kwargs and mode() == "protected" and not _CHAT_SCOPE.get():
                kwargs["contents"], size, media = _sanitize_contents(kwargs["contents"])
            elif "contents" in kwargs:  # chat de texto (já mascarado por ele mesmo) ou modo aberto: só conta o tamanho
                size = len(str(kwargs["contents"]))
            note_cloud_use("imagem/arquivo" if media else "texto", size)
            return original(self, *args, **kwargs)
        return guarded

    for owner, names in ((genai_models.Models, ("generate_content", "generate_content_stream")),):
        for name in names:
            original = getattr(owner, name, None)
            if original is not None and not getattr(original, "_rafael_guard", False):
                guarded = wrap_generate(original)
                guarded._rafael_guard = True
                setattr(owner, name, guarded)
    async_models = getattr(genai_models, "AsyncModels", None)
    if async_models is not None:
        original_async = getattr(async_models, "generate_content", None)
        if original_async is not None and not getattr(original_async, "_rafael_guard", False):
            @functools.wraps(original_async)
            async def guarded_async(self, *args, **kwargs):
                require_cloud("texto ou imagem")
                if "contents" in kwargs and mode() == "protected" and not _CHAT_SCOPE.get():
                    kwargs["contents"], size, media = _sanitize_contents(kwargs["contents"])
                    note_cloud_use("imagem/arquivo" if media else "texto", size)
                return await original_async(self, *args, **kwargs)

            guarded_async._rafael_guard = True
            async_models.generate_content = guarded_async
    live_class = getattr(genai_live, "AsyncLive", None)
    original_connect = getattr(live_class, "connect", None) if live_class is not None else None
    if original_connect is not None and not getattr(original_connect, "_rafael_guard", False):
        @functools.wraps(original_connect)
        def guarded_connect(self, *args, **kwargs):
            require_cloud("a voz ou a tela")
            note_cloud_use("sessao-live", 0, host="generativelanguage.googleapis.com (voz/tela)")
            return original_connect(self, *args, **kwargs)

        guarded_connect._rafael_guard = True
        live_class.connect = guarded_connect
    _GUARD_INSTALLED["done"] = True
    return True
