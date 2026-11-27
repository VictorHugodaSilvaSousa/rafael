"""Runner de tarefas de desenvolvimento (só stdlib; igual em Windows e Linux).

    python scripts/tasks.py check     # tudo abaixo, em ordem; para no primeiro erro
    python scripts/tasks.py test | lint | types | bandit | secrets | audit
    python scripts/tasks.py lock      # regenera requirements/*.lock com hashes
    python scripts/tasks.py dist      # gera dist/rafael-<versão>.zip (instalador)

Nunca usa shell=True: todos os comandos são listas de argumentos.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable

# Padrões de segredo para varrer o repositório. Testes que precisam de valores parecidos
# com segredos os constroem em tempo de execução, então nunca casam aqui.
SECRET_PATTERNS = {
    "openai_key": re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    "google_key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    "assigned_secret": re.compile(
        r"(?im)^\s*RAFAEL_[A-Z_]*(KEY|TOKEN|SECRET|PASSWORD)\s*=\s*\S+"
    ),
}
_SKIP_SUFFIXES = {".png", ".jpg", ".ico", ".db", ".sqlite3", ".lock"}


def run(*args: str) -> int:
    print("$", " ".join(args), flush=True)
    return subprocess.call(list(args), cwd=ROOT)


def task_test() -> int:
    return run(PY, "-m", "pytest", "-q")


def task_lint() -> int:
    return run(PY, "-m", "ruff", "check", ".")


def task_types() -> int:
    return run(PY, "-m", "mypy", "src")


def task_bandit() -> int:
    return run(PY, "-m", "bandit", "-q", "-r", "src", "-c", "pyproject.toml")


def task_audit() -> int:
    return run(PY, "-m", "pip_audit", "--skip-editable", "--progress-spinner", "off")


def _repo_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return [ROOT / line for line in out.splitlines() if line]


def task_secrets() -> int:
    print("$ secret scan (arquivos versionados e não ignorados)", flush=True)
    problems: list[str] = []
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", ".env"], cwd=ROOT, check=False
    ).returncode == 0
    if not ignored:
        problems.append(".env não está no .gitignore")
    for path in _repo_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel == ".env" or (rel.startswith(".env.") and rel != ".env.example"):
            problems.append(f"{rel}: arquivo de ambiente seria versionado")
            continue
        if path.suffix in _SKIP_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for name, pattern in SECRET_PATTERNS.items():
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                problems.append(f"{rel}:{line}: possível segredo ({name})")
    for problem in problems:
        print("  " + problem)
    print(f"  {len(problems)} problema(s)")
    return 1 if problems else 0


def task_lock() -> int:
    (ROOT / "requirements").mkdir(exist_ok=True)
    base =[PY, "-m", "piptools", "compile", "--quiet", "--generate-hashes",
            "--strip-extras", "--allow-unsafe"]
    code = run(*base, "-o", "requirements/runtime.lock", "pyproject.toml")
    code = code or run(*base, "--extra", "voice", "-o", "requirements/voice.lock",
                       "pyproject.toml")
    return code or run(*base, "--extra", "dev", "--extra", "voice", "-o",
                       "requirements/dev.lock", "pyproject.toml")


def _project_version() -> str:
    text = (ROOT / "src" / "rafael" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'__version__ = "([^"]+)"', text)
    if not match:
        raise SystemExit("versão não encontrada em src/rafael/__init__.py")
    return match.group(1)


# Nada disto pode ir para o pacote de distribuição.
_FORBIDDEN_IN_WHEEL = re.compile(
    r"(^|/)(\.env|.*\.db|.*\.db-wal|.*\.sqlite3|.*\.log|tests?/|__pycache__/|.*\.pyc)$"
)
_REQUIRED_IN_WHEEL = (
    "rafael/__init__.py",
    "rafael/storage/sql/0001_initial.sql",
    "rafael/storage/sql/0002_notes_reminders.sql",
    "rafael/dashboard/static/index.html",
    "rafael/dashboard/static/app.js",
    "rafael/dashboard/static/style.css",
)


def _check_wheel(wheel: Path) -> list[str]:
    import zipfile

    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
    problems = [f"conteúdo proibido no wheel: {n}" for n in names if _FORBIDDEN_IN_WHEEL.search(n)]
    # TODO arquivo do código-fonte precisa estar no wheel (um .gitignore errado já deixou
    # o pacote rafael/memory de fora sem nenhum aviso).
    src = ROOT / "src"
    required = set(_REQUIRED_IN_WHEEL) | {
        p.relative_to(src).as_posix() for p in (src / "rafael").rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    }
    problems += [f"arquivo obrigatório ausente no wheel: {r}" for r in sorted(required)
                 if r not in names]
    return problems


def task_dist() -> int:
    """Monta dist/rafael-<versão>.zip: wheel + runtime.lock + instaladores + SHA256SUMS."""
    import hashlib
    import shutil
    import zipfile

    version = _project_version()
    dist = ROOT / "dist"
    build = dist / "wheel"
    bundle = dist / f"rafael-{version}"
    for path in (build, bundle):
        if path.exists():
            shutil.rmtree(path)
    build.mkdir(parents=True)
    bundle.mkdir(parents=True)

    code = run(PY, "-m", "pip", "wheel", ".", "--no-deps", "--quiet", "-w", str(build))
    if code:
        return code
    wheels = list(build.glob("rafael-*.whl"))
    if len(wheels) != 1:
        print(f"esperava 1 wheel, encontrei {len(wheels)}")
        return 1
    problems = _check_wheel(wheels[0])
    if problems:
        print("\n".join("  " + p for p in problems))
        return 1

    shutil.copy2(wheels[0], bundle / wheels[0].name)
    shutil.copy2(ROOT / "requirements" / "runtime.lock", bundle / "runtime.lock")
    shutil.copy2(ROOT / "requirements" / "voice.lock", bundle / "voice.lock")
    shutil.copy2(ROOT / "installer" / "LEIA-ME.txt", bundle / "LEIA-ME.txt")
    for script in ("install.ps1", "uninstall.ps1"):
        # Windows PowerShell 5.1 lê .ps1 sem BOM como ANSI: gravar UTF-8 com BOM e CRLF.
        text = (ROOT / "installer" / script).read_text(encoding="utf-8")
        (bundle / script).write_text(text, encoding="utf-8-sig", newline="\r\n")
    # Ponto de entrada com dois cliques no Windows (.ps1 abre no editor, não executa).
    text = (ROOT / "installer" / "INSTALAR.bat").read_text(encoding="utf-8")
    (bundle / "INSTALAR.bat").write_text(text, encoding="utf-8", newline="\r\n")
    for script in ("install.sh", "uninstall.sh"):
        text = (ROOT / "installer" / script).read_text(encoding="utf-8")
        (bundle / script).write_text(text, encoding="utf-8", newline="\n")

    files = sorted(p for p in bundle.iterdir() if p.is_file())
    sums = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files
    )
    (bundle / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")

    archive_path = dist / f"rafael-{version}.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(bundle.iterdir()):
            mode = 0o755 if path.suffix == ".sh" else 0o644
            info = zipfile.ZipInfo(f"rafael-{version}/{path.name}")
            info.external_attr = (mode | 0o100000) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    print(f"OK: {archive_path.relative_to(ROOT)} ({archive_path.stat().st_size // 1024} KiB)")
    print(f"    sha256 {digest}")
    for path in files:
        print(f"    - {path.name}")
    return 0


def task_check() -> int:
    for task in (task_test, task_lint, task_types, task_bandit, task_secrets, task_audit):
        code = task()
        if code:
            print(f"FALHOU: {task.__name__.removeprefix('task_')} (exit {code})")
            return code
    print("OK: todas as verificações passaram")
    return 0


TASKS: dict[str, Callable[[], int]] = {
    name.removeprefix("task_"): fn for name, fn in globals().items() if name.startswith("task_")
}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in TASKS:
        print(f"uso: python scripts/tasks.py [{'|'.join(sorted(TASKS))}]")
        raise SystemExit(2)
    raise SystemExit(TASKS[sys.argv[1]]())
