"""Segredos fora do texto puro: Gerenciador de Credenciais do Windows.

A chave do Gemini ficava legível em ``config/api_keys.json``. Agora:

* ``migrate_file_secrets`` move a chave do arquivo para o cofre (confere a leitura de
  volta antes de apagar do arquivo) — roda na inicialização e depois da configuração;
* ``gemini_api_key`` resolve na ordem: variável de ambiente → cofre → arquivo (legado);
* fora do Windows (ou se o cofre falhar) tudo continua funcionando pelo arquivo.

O cofre do Windows é protegido pela conta do usuário (DPAPI): outro usuário do PC
não lê, e o valor nunca é gravado em log.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
from pathlib import Path
from typing import Protocol

TARGET_PREFIX = "Rafael/"
PLACEHOLDER = "COLE_SUA_CHAVE_GEMINI_AQUI"
# Só campos que já têm leitores ligados ao cofre entram na migração.
MIGRATED_FIELDS = ("gemini_api_key",)
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "api_keys.json"


class Backend(Protocol):
    def read(self, name: str) -> str | None: ...
    def write(self, name: str, value: str) -> None: ...
    def delete(self, name: str) -> None: ...


class MemoryBackend:
    """Cofre em memória (testes e sistemas sem Credential Manager)."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def read(self, name: str) -> str | None:
        return self.values.get(name)

    def write(self, name: str, value: str) -> None:
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)


class WindowsCredentialBackend:
    """CredReadW/CredWriteW/CredDeleteW (credencial genérica, só do usuário atual)."""

    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2
    ERROR_NOT_FOUND = 1168

    def __init__(self) -> None:
        from ctypes import wintypes

        class FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

        class CREDENTIALW(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD),
                ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR),
                ("LastWritten", FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]

        self._CREDENTIALW = CREDENTIALW
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        self._read = advapi.CredReadW
        self._read.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
        self._read.restype = wintypes.BOOL
        self._write = advapi.CredWriteW
        self._write.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
        self._write.restype = wintypes.BOOL
        self._delete = advapi.CredDeleteW
        self._delete.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._delete.restype = wintypes.BOOL
        self._free = advapi.CredFree
        self._free.argtypes = [ctypes.c_void_p]
        self._free.restype = None

    def read(self, name: str) -> str | None:
        pointer = ctypes.POINTER(self._CREDENTIALW)()
        if not self._read(TARGET_PREFIX + name, self.CRED_TYPE_GENERIC, 0, ctypes.byref(pointer)):
            error = ctypes.get_last_error()
            if error == self.ERROR_NOT_FOUND:
                return None
            raise OSError(error, "CredReadW falhou")
        try:
            cred = pointer.contents
            blob = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
            return blob.decode("utf-8")
        finally:
            self._free(pointer)

    def write(self, name: str, value: str) -> None:
        data = value.encode("utf-8")
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        cred = self._CREDENTIALW()
        cred.Type = self.CRED_TYPE_GENERIC
        cred.TargetName = TARGET_PREFIX + name
        cred.Comment = "Rafael (assistente local)"
        cred.CredentialBlobSize = len(data)
        cred.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = self.CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = "rafael"
        if not self._write(ctypes.byref(cred), 0):
            raise OSError(ctypes.get_last_error(), "CredWriteW falhou")

    def delete(self, name: str) -> None:
        if not self._delete(TARGET_PREFIX + name, self.CRED_TYPE_GENERIC, 0):
            error = ctypes.get_last_error()
            if error != self.ERROR_NOT_FOUND:
                raise OSError(error, "CredDeleteW falhou")


_backend: Backend | None = None


def backend() -> Backend | None:
    """Cofre disponível nesta máquina (None = só arquivo)."""
    global _backend
    if _backend is None and sys.platform == "win32":
        try:
            _backend = WindowsCredentialBackend()
        except (OSError, AttributeError) as exc:
            print(f"[Secrets] Gerenciador de Credenciais indisponível ({type(exc).__name__}); usando o arquivo.")
    return _backend


def set_backend(value: Backend | None) -> None:
    """Troca o cofre (usado pelos testes)."""
    global _backend
    _backend = value


def _valid(value: object) -> str:
    text = str(value or "").strip().strip('"').strip("'")
    return "" if text == PLACEHOLDER else text


def get_secret(name: str) -> str:
    store = backend()
    if store is None:
        return ""
    try:
        return _valid(store.read(name))
    except OSError as exc:
        print(f"[Secrets] não consegui ler {name} do cofre ({exc.args[0] if exc.args else exc}).")
        return ""


def store_secret(name: str, value: str) -> bool:
    """Grava e confere lendo de volta. False = cofre indisponível ou falhou."""
    store = backend()
    if store is None or not _valid(value):
        return False
    try:
        store.write(name, _valid(value))
        return store.read(name) == _valid(value)
    except OSError as exc:
        print(f"[Secrets] não consegui gravar {name} no cofre ({exc.args[0] if exc.args else exc}).")
        return False


def delete_secret(name: str) -> bool:
    store = backend()
    if store is None:
        return False
    try:
        store.delete(name)
        return True
    except OSError as exc:
        print(f"[Secrets] não consegui apagar {name} do cofre ({exc.args[0] if exc.args else exc}).")
        return False


def has_secret(name: str) -> bool:
    return bool(get_secret(name))


def _read_config(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def gemini_api_key(config_path: Path | None = None) -> str:
    """Ambiente → cofre → arquivo (legado, ainda não migrado)."""
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        value = _valid(os.environ.get(env_name, ""))
        if value:
            return value
    value = get_secret("gemini_api_key")
    if value:
        return value
    return _valid(_read_config(config_path or DEFAULT_CONFIG).get("gemini_api_key", ""))


def migrate_file_secrets(config_path: Path | None = None) -> dict[str, object]:
    """Move os segredos do arquivo para o cofre; só apaga do arquivo o que conferiu."""
    path = config_path or DEFAULT_CONFIG
    data = _read_config(path)
    moved, failed = [], []
    for field in MIGRATED_FIELDS:
        value = _valid(data.get(field, ""))
        if not value:
            continue
        if store_secret(field, value):
            data[field] = ""
            moved.append(field)
        else:
            failed.append(field)
    if moved:
        vaulted = sorted(set(data.get("_secrets_in_vault") or []) | set(moved))
        data["_secrets_in_vault"] = vaulted
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=4, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    return {"moved": moved, "failed": failed, "vault": backend() is not None}
