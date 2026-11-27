"""Chamadas de baixo nível ao Windows. Único módulo do Rafael que toca o sistema operacional.

Fronteira de execução:
- **nenhum** comando é montado a partir de texto do modelo ou do usuário;
- a única execução de processo é a descoberta de programas: ``powershell.exe`` com argumentos
  **constantes** (``Get-StartApps``), sem shell, com timeout;
- abrir programa = ``ShellExecute`` de ``shell:AppsFolder\\<AppID>``, onde o AppID vem da
  lista descoberta (validado por quem chama), sem argumentos;
- Lixeira = ``SHFileOperationW`` com ``FOF_ALLOWUNDO`` (recuperável) e ``FOF_WANTNUKEWARNING``
  (o Windows avisa se fosse apagar de vez);
- desligar = ``InitiateSystemShutdownExW`` com contagem regressiva, cancelável por
  ``AbortSystemShutdownW``.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess  # nosec B404 - uso restrito a um comando constante (ver _discover_apps)
import sys
from ctypes import wintypes
from functools import cache
from pathlib import Path
from typing import Any

from rafael.core.errors import ExternalServiceError, InputValidationError

IS_WINDOWS = sys.platform == "win32"

DISCOVERY_TIMEOUT_SECONDS = 30


def _require_windows() -> None:
    if not IS_WINDOWS:
        raise InputValidationError("ação só disponível no Windows",
                                   public_message="Esta ação só está disponível no Windows.")


@cache
def _dll(name: str) -> Any:
    """Carrega uma DLL do sistema preservando o GetLastError de cada chamada."""
    loader: Any = getattr(ctypes, "WinDLL")  # noqa: B009 - só existe no Windows
    return loader(name, use_last_error=True)


def _last_error() -> int:
    getter: Any = getattr(ctypes, "get_last_error")  # noqa: B009 - só existe no Windows
    return int(getter())


# ------------------------------------------------------------------ programas
def discover_apps() -> list[dict[str, str]]:
    """Lista programas do Menu Iniciar e aplicativos (nome + AppID)."""
    _require_windows()
    powershell = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / (
        r"System32\WindowsPowerShell\v1.0\powershell.exe")
    argv = [str(powershell), "-NoProfile", "-NonInteractive", "-Command",
            "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"]
    try:
        result = subprocess.run(  # noqa: S603 # nosec B603 - executável e argumentos constantes
            argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=DISCOVERY_TIMEOUT_SECONDS, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ExternalServiceError(f"descoberta de programas falhou: {type(exc).__name__}",
                                   public_message="Não consegui listar os programas.") from None
    if result.returncode != 0 or not result.stdout.strip():
        raise ExternalServiceError(f"Get-StartApps saiu com {result.returncode}",
                                   public_message="Não consegui listar os programas.")
    raw = json.loads(result.stdout)
    items = raw if isinstance(raw, list) else [raw]
    return [{"name": str(i["Name"]), "app_id": str(i["AppID"])}
            for i in items if isinstance(i, dict) and i.get("Name") and i.get("AppID")]


def launch_app(app_id: str) -> None:
    """Abre um programa pelo AppID (já validado contra a lista descoberta)."""
    _require_windows()
    if any(ch in app_id for ch in '\x00\r\n"'):
        raise InputValidationError("AppID inválido")
    startfile: Any = getattr(os, "startfile")  # noqa: B009 - só existe no Windows
    try:
        startfile(f"shell:AppsFolder\\{app_id}")  # alvo vem da lista descoberta
    except OSError as exc:
        code = getattr(exc, "winerror", None) or exc.errno
        raise ExternalServiceError(f"falha ao abrir programa (erro {code})",
                                   public_message="O Windows não conseguiu abrir o programa.") \
            from None


# ------------------------------------------------------------------ Lixeira
_FO_DELETE = 0x0003
_FOF_SILENT = 0x0004
_FOF_NOCONFIRMATION = 0x0010
_FOF_ALLOWUNDO = 0x0040
_FOF_NOERRORUI = 0x0400
_FOF_WANTNUKEWARNING = 0x4000
_DRIVE_FIXED = 3


class _SHFileOpStruct(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def recycle_bin_available(path: Path) -> bool:
    """Só unidades fixas locais têm Lixeira; em rede/USB o 'apagar' seria permanente."""
    _require_windows()
    drive_type = _dll("kernel32").GetDriveTypeW(str(Path(path.anchor)))
    return bool(drive_type == _DRIVE_FIXED)


def move_to_recycle_bin(path: Path) -> None:
    _require_windows()
    if not recycle_bin_available(path):
        raise InputValidationError(
            "unidade sem Lixeira",
            public_message="Essa unidade não tem Lixeira (rede/removível); o arquivo seria "
            "apagado de vez, então a ação foi recusada.")
    op = _SHFileOpStruct()
    op.wFunc = _FO_DELETE
    op.pFrom = str(path) + "\x00"  # lista terminada em duplo NUL
    op.fFlags = (_FOF_ALLOWUNDO | _FOF_NOCONFIRMATION | _FOF_SILENT | _FOF_NOERRORUI
                 | _FOF_WANTNUKEWARNING)
    result = _dll("shell32").SHFileOperationW(ctypes.byref(op))
    if result != 0 or op.fAnyOperationsAborted:
        raise ExternalServiceError(f"SHFileOperationW retornou {result:#x}",
                                   public_message="O Windows não moveu o item para a Lixeira.")


# ------------------------------------------------------------------ energia
_SE_PRIVILEGE_ENABLED = 0x00000002
_TOKEN_ADJUST_PRIVILEGES = 0x0020
_TOKEN_QUERY = 0x0008
_SHTDN_REASON = 0x00000000 | 0x00000000 | 0x80000000  # other/other/planned


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class _LUIDAndAttributes(ctypes.Structure):
    _fields_ = [("Luid", _LUID), ("Attributes", wintypes.DWORD)]


class _TokenPrivileges(ctypes.Structure):
    _fields_ = [("PrivilegeCount", wintypes.DWORD),
                ("Privileges", _LUIDAndAttributes * 1)]


def _enable_shutdown_privilege() -> None:
    advapi = _dll("advapi32")
    kernel = _dll("kernel32")
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(),
                                   _TOKEN_ADJUST_PRIVILEGES | _TOKEN_QUERY,
                                   ctypes.byref(token)):
        raise ExternalServiceError("OpenProcessToken falhou",
                                   public_message="Sem permissão para desligar o computador.")
    try:
        luid = _LUID()
        if not advapi.LookupPrivilegeValueW(None, "SeShutdownPrivilege", ctypes.byref(luid)):
            raise ExternalServiceError("LookupPrivilegeValueW falhou",
                                       public_message="Sem permissão para desligar o computador.")
        privileges = _TokenPrivileges(1, (_LUIDAndAttributes * 1)(
            _LUIDAndAttributes(luid, _SE_PRIVILEGE_ENABLED)))
        advapi.AdjustTokenPrivileges(token, False, ctypes.byref(privileges), 0, None, None)
        if _last_error() != 0:  # ex.: ERROR_NOT_ALL_ASSIGNED (privilégio ausente)
            raise ExternalServiceError("AdjustTokenPrivileges falhou",
                                       public_message="Sem permissão para desligar o computador.")
    finally:
        kernel.CloseHandle(token)


def schedule_shutdown(*, restart: bool, delay_seconds: int, message: str) -> None:
    _require_windows()
    _enable_shutdown_privilege()
    ok = _dll("advapi32").InitiateSystemShutdownExW(
        None, message, delay_seconds, False, restart, _SHTDN_REASON)
    if not ok:
        raise ExternalServiceError(f"InitiateSystemShutdownExW falhou ({_last_error()})",
                                   public_message="O Windows recusou o desligamento.")


def abort_shutdown() -> bool:
    _require_windows()
    _enable_shutdown_privilege()
    return bool(_dll("advapi32").AbortSystemShutdownW(None))
