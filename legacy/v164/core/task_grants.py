"""Liberação por pasta: "pode criar arquivos na pasta X por 60 minutos" para o Rafael trabalhar sozinho enquanto você está fora.

Só a PESSOA cria a liberação (frase digitada ou falada, ``parse_folder_grant``); nenhuma ferramenta do modelo chama ``grant_folder``.
Dentro da pasta liberada, e só pelo tempo combinado, ``file_controller`` pode:
* ler, listar, procurar e medir (já não pedem aprovação);
* criar arquivo, criar pasta, escrever e copiar, desde que o destino ainda NÃO exista (nunca sobrescreve).
Fora disso continua pedindo aprovação, e SEMPRE excluídos: apagar, mover, renomear, organizar, desligar, reiniciar, encerrar processo,
enviar mensagem. Caminho com ``..`` ou fora da pasta, atalho/link e a raiz do disco ou a pasta pessoal inteira são recusados.
"""
from __future__ import annotations

import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

MAX_MINUTES = 240
MAX_FOLDERS = 3
READ_ACTIONS = frozenset({"list", "read", "find", "info", "largest", "disk_usage"})
CREATE_ACTIONS = frozenset({"create_file", "create_folder", "write", "copy"})
ALIASES = {"downloads": "Downloads", "desktop": "Desktop", "escritorio": "Desktop", "documentos": "Documents", "documents": "Documents",
           "imagens": "Pictures", "pictures": "Pictures"}

_lock = threading.Lock()
_folders: dict[str, float] = {}  # pasta resolvida -> instante (monotonic) em que expira


def _norm(text: str) -> str:
    plain = "".join(c for c in unicodedata.normalize("NFD", str(text or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(plain.split())


def _resolve_dir(raw: str) -> Path | None:
    word = _norm(raw).strip(" .,\"'")
    path = Path.home() / ALIASES[word] if word in ALIASES else Path(str(raw).strip(" \"'")).expanduser()
    try:
        resolved = path.resolve()
    except (OSError, ValueError):
        return None
    if not resolved.is_dir() or resolved == Path(resolved.anchor) or resolved == Path.home().resolve():
        return None  # raiz do disco ou a pasta pessoal inteira é largo demais
    return resolved


def grant_folder(raw_path: str, minutes: float) -> tuple[Path, float] | None:
    """Libera a pasta por N minutos. Devolve (pasta, segundos) ou None se a pasta não serve."""
    folder = _resolve_dir(raw_path)
    if folder is None:
        return None
    seconds = max(1.0, min(float(minutes), MAX_MINUTES)) * 60
    with _lock:
        _prune()
        if len(_folders) >= MAX_FOLDERS and str(folder) not in _folders:
            oldest = min(_folders, key=_folders.get)
            _folders.pop(oldest)
        _folders[str(folder)] = time.monotonic() + seconds
    try:
        from core.human_approval import _audit

        _audit("*", "folder", "user_grant", f"{folder.name} {int(seconds // 60)}min")
    except ImportError:
        pass
    return folder, seconds


def _prune() -> None:
    now = time.monotonic()
    for key in [k for k, until in _folders.items() if until <= now]:
        _folders.pop(key)


def revoke_folders() -> None:
    with _lock:
        _folders.clear()


def active() -> list[tuple[str, int]]:
    """[(pasta, minutos restantes)]"""
    with _lock:
        _prune()
        now = time.monotonic()
        return [(k, int((v - now) // 60) + 1) for k, v in _folders.items()]


def _inside(target: Path, root: Path) -> bool:
    try:
        target.resolve().relative_to(root)  # resolve segue atalhos: um link que aponta para fora cai fora da pasta
    except (ValueError, OSError):
        return False
    return True


def folder_allows(name: str, args: dict[str, Any]) -> bool:
    """True se ``file_controller`` está pedindo algo que uma liberação de pasta ativa cobre."""
    if name != "file_controller":
        return False
    action = str(args.get("action", "") or "").strip().lower()
    if action in READ_ACTIONS or action not in CREATE_ACTIONS:
        return action in READ_ACTIONS
    with _lock:
        _prune()
        roots = [Path(k) for k in _folders]
    if not roots:
        return False
    try:
        from actions.file_controller import _resolve_path

        base = _resolve_path(str(args.get("path") or ""))
        target = (base / str(args["name"])) if args.get("name") else base
        fresh = [target]  # o que será criado: não pode existir ainda
        inside = [target]
        if action == "copy":  # a origem existe e só precisa estar dentro da pasta; o destino é que não pode existir
            if not args.get("destination"):
                return False
            dest = _resolve_path(str(args["destination"]))
            fresh = [dest / target.name if dest.is_dir() else dest]
            inside = [target, fresh[0]]
    except Exception:  # noqa: BLE001 - caminho que não resolve não é liberado
        return False
    if ".." in str(args.get("path", "")) + str(args.get("name", "")) + str(args.get("destination", "")):
        return False
    if action != "create_folder" and any(item.exists() for item in fresh):  # nunca sobrescreve o que já existe
        return False
    return all(any(_inside(item, root) for root in roots) for item in inside)


# ---------------------------------------------------------------- frase da pessoa
_GRANT = re.compile(r"\b(libere|libera|liberar|pode (?:ler|criar|mexer|usar|escrever|trabalhar)[a-z ]{0,30}?)\b.{0,25}?\bpasta\b\s+(.+)")
_REVOKE = re.compile(r"\b(revog\w*|tire|tira|cancel\w*)\b.{0,25}\b(libera\w*|permiss\w*)\b.{0,15}\bpasta")
_TIME = re.compile(r"\s+por\s+(\d+(?:[.,]\d+)?)\s*(min\w*|h\b|hora\w*)\s*$")


def parse_folder_grant(text: str) -> tuple[str, str, float] | None:
    """('grant', caminho, minutos) | ('revoke', '', 0) | ('status', '', 0) | None. Só frases da pessoa."""
    raw = str(text or "").strip()
    value = _norm(raw)
    if len(value) > 200:
        return None
    if _REVOKE.search(value):
        return ("revoke", "", 0.0)
    if re.search(r"\bquais pastas\b.*\blibera", value):
        return ("status", "", 0.0)
    match = _GRANT.search(value)
    if not match:
        return None
    # o caminho vem do texto ORIGINAL (maiúsculas e acentos do Windows importam)
    original = re.search(r"\bpasta\b\s+(.+)", raw, re.I)
    tail = original.group(1) if original else match.group(2)
    minutes = 60.0
    stamp = _TIME.search(_norm(tail))
    if stamp:
        amount = float(stamp.group(1).replace(",", "."))
        minutes = amount * 60 if stamp.group(2).startswith("h") else amount
        tail = re.sub(r"\s+por\s+\d.*$", "", tail, flags=re.I)
    path = tail.strip().strip("\"'").rstrip(".,!?")
    return ("grant", path, minutes) if path else None
