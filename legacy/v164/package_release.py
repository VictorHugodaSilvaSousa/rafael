from __future__ import annotations

import fnmatch
import hashlib
import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT.parent / "Rafael_v164.zip"  # um script só (antes havia 18 cópias package_vNN.py)

EXCLUDED_DIRS = {
    ".git",
    ".github",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "__pycache__",
    "tests",
    "logs",
    "reports",
    "relatorios",
    "docs",
    "documentation",
    "certs",
    "certificates",
    ".venv",
    "venv",
    "node_modules",
}

EXCLUDED_PATTERNS = (
    "CHANGELOG*",
    "RELATORIO*",
    "REPORT*",
    "AUDIT*",
    "MATRIX*",
    "MANUAL*",
    "*empacotamento*",
    "package_v*.py",
    "*.zip",
    "*.7z",
    "*.rar",
    "*.tar",
    "*.gz",
    "*.xlsx",
    "*.xls",
    "*.ods",
    "*.csv",
    "*.db",
    "*.sqlite",
    ".env",
    ".env.*",
    "api_keys.json",
    "credentials.json",
    "token.json",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
)


def _excluded(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if relative.parts and relative.parts[0] == "memory" and path.suffix.lower() in {".json", ".jsonl"}:
        return True
    if any(part in EXCLUDED_DIRS for part in relative.parts[:-1]):
        return True
    name = path.name
    return any(fnmatch.fnmatch(name, pattern) for pattern in EXCLUDED_PATTERNS)


def _iter_files() -> list[Path]:
    files = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or _excluded(path):
            continue
        files.append(path)
    return sorted(files, key=lambda item: item.relative_to(ROOT).as_posix().lower())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    files = _iter_files()
    OUTPUT.unlink(missing_ok=True)
    with ZipFile(OUTPUT, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in files:
            archive.write(path, path.relative_to(ROOT).as_posix())

    print(f"PACKAGE_OK files={len(files)}")
    print(f"PATH={OUTPUT}")
    print(f"BYTES={OUTPUT.stat().st_size}")
    print(f"SHA256={_sha256(OUTPUT)}")


if __name__ == "__main__":
    main()
