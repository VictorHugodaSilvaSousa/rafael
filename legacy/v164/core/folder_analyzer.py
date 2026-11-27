"""Analisar a estrutura de uma pasta e dizer o que ela é: projeto (Python, Node, Java...), jogo, mod, vault, biblioteca de mídia...

Só leitura e só regras locais (sem LLM, sem rede):
* varre no máximo ``MAX_ENTRIES`` itens, até ``MAX_DEPTH`` níveis, sem seguir atalhos/links;
* reconhece o tipo pelos arquivos-marca (``package.json``, ``pom.xml``, ``level.dat``, ``.obsidian``...), inclusive subprojetos;
* lê só manifestos pequenos (``package.json``, ``requirements.txt``, ``pyproject.toml``) para achar frameworks; nunca abre
  ``.env``, chaves, tokens ou senhas (os nomes aparecem como "arquivo sensível", sem o conteúdo);
* explica o papel de cada subpasta (src, tests, docs, assets...) e aponta problemas (pasta vazia, aninhamento fundo,
  sem README, ``node_modules`` enorme).
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

from core import privacy

MAX_ENTRIES = 20000
MAX_DEPTH = 12
MAX_MANIFEST = 200_000
SKIP_DIRS = {".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache", ".idea", ".vscode", ".gradle"}
HEAVY_DIRS = {"node_modules", "dist", "build", "target", "bin", "obj", ".next", ".cache", "Library", "Temp"}
SECRET_NAMES = {".env", ".env.local", "api_keys.json", "credentials.json", "token.json", "secrets.json", "id_rsa", "id_ed25519"}
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".kdbx")

# (nome, arquivos/pastas-marca que bastam, descrição)
MARKERS: list[tuple[str, tuple[str, ...], str]] = [
    ("Python", ("pyproject.toml", "requirements.txt", "setup.py", "Pipfile", "manage.py"), "projeto Python"),
    ("Node.js", ("package.json",), "projeto Node/JavaScript"),
    ("Java (Maven)", ("pom.xml",), "projeto Java com Maven"),
    ("Java/Kotlin (Gradle)", ("build.gradle", "build.gradle.kts", "settings.gradle"), "projeto Gradle (Java, Kotlin ou Android)"),
    ("Rust", ("Cargo.toml",), "projeto Rust"),
    ("Go", ("go.mod",), "projeto Go"),
    (".NET", ("*.csproj", "*.sln"), "projeto .NET (C#)"),
    ("PHP", ("composer.json",), "projeto PHP"),
    ("Ruby", ("Gemfile",), "projeto Ruby"),
    ("C/C++", ("CMakeLists.txt", "Makefile"), "projeto C/C++ (CMake ou Make)"),
    ("Docker", ("Dockerfile", "docker-compose.yml", "docker-compose.yaml"), "contêiner Docker"),
    ("Unity", ("ProjectSettings", "Assets"), "projeto Unity (jogo)"),
    ("Godot", ("project.godot",), "projeto Godot (jogo)"),
    ("Unreal", ("*.uproject",), "projeto Unreal Engine (jogo)"),
    ("Mundo de Minecraft", ("level.dat",), "mundo salvo do Minecraft"),
    ("Minecraft (mods)", ("mods", "config", "saves"), "instalação do Minecraft com mods"),
    ("Obsidian", (".obsidian",), "vault do Obsidian (notas)"),
    ("Site estático", ("index.html",), "site/página web"),
    ("LaTeX", ("*.tex",), "documento LaTeX"),
    ("Jupyter", ("*.ipynb",), "cadernos Jupyter (dados/estudo)"),
]
FRAMEWORKS = {"react": "React", "next": "Next.js", "vue": "Vue", "svelte": "Svelte", "express": "Express", "electron": "Electron",
              "vite": "Vite", "typescript": "TypeScript", "tailwindcss": "Tailwind",
              "django": "Django", "flask": "Flask", "fastapi": "FastAPI", "pytest": "pytest", "pyqt6": "PyQt6", "pyqt5": "PyQt5",
              "numpy": "NumPy", "pandas": "Pandas", "torch": "PyTorch", "tensorflow": "TensorFlow", "requests": "requests",
              "selenium": "Selenium", "discord": "discord.py", "google-genai": "Gemini API"}
FOLDER_ROLES = {
    "src": "código-fonte", "lib": "bibliotecas/código", "app": "código da aplicação", "core": "núcleo do código",
    "tests": "testes", "test": "testes", "spec": "testes", "docs": "documentação", "doc": "documentação",
    "assets": "imagens, sons e recursos", "static": "arquivos estáticos do site", "public": "arquivos públicos do site",
    "images": "imagens", "img": "imagens", "media": "mídia", "data": "dados", "datasets": "conjuntos de dados",
    "config": "configurações", "configs": "configurações", "scripts": "scripts de apoio", "tools": "ferramentas",
    "build": "saída de compilação (gerado)", "dist": "pacote final (gerado)", "node_modules": "dependências (gerado)",
    "bin": "executáveis (gerado)", "obj": "temporários de build (gerado)", "target": "saída de compilação (gerado)",
    "backups": "cópias de segurança", "backup": "cópias de segurança", "logs": "registros", "memory": "memória/estado salvo",
    "plugins": "plugins", "mods": "mods", "saves": "jogos salvos", "resourcepacks": "pacotes de textura", "shaderpacks": "shaders",
    "templates": "modelos", "components": "componentes de interface", "pages": "páginas", "api": "interface/API",
    "models": "modelos de dados", "migrations": "migrações do banco", "android": "app Android", "legacy": "versão antiga",
    "_arquivo": "arquivo morto", "temp": "temporários", "tmp": "temporários", "cache": "cache (regenerável)",
}
MEDIA = {"imagens": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg"}, "vídeos": {".mp4", ".mkv", ".avi", ".mov", ".webm"},
         "músicas": {".mp3", ".wav", ".flac", ".m4a", ".ogg"}, "documentos": {".pdf", ".docx", ".doc", ".txt", ".odt", ".pptx", ".xlsx", ".csv"},
         "compactados": {".zip", ".rar", ".7z", ".tar", ".gz"}, "programas": {".exe", ".msi"}, "código": {".py", ".js", ".ts", ".java", ".cs", ".cpp", ".go", ".rs", ".html", ".css"}}


def _human(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{size} B"


def _is_secret(name: str) -> bool:
    return name.lower() in SECRET_NAMES or name.lower().endswith(SECRET_SUFFIXES)


def _walk(root: Path) -> dict[str, Any]:
    """Uma varredura: contagens, extensões, tamanho por subpasta de 1º nível, árvore e problemas."""
    ext: Counter[str] = Counter()
    top: dict[str, dict[str, int]] = {}
    tree: list[str] = []
    entries = files = dirs = total = deepest = 0
    empty: list[str] = []
    secrets: list[str] = []
    names_at: dict[str, list[str]] = {}
    truncated = False
    for current, dnames, fnames in os.walk(root, topdown=True, followlinks=False):
        here = Path(current)
        rel = here.relative_to(root)
        depth = len(rel.parts)
        dnames[:] = sorted(d for d in dnames if d not in SKIP_DIRS and not (here / d).is_symlink()
                           and not privacy.blocked_path(here / d, fast=True))
        fnames = sorted(f for f in fnames if not (here / f).is_symlink())
        names_at[str(rel)] = list(dnames) + fnames
        deepest = max(deepest, depth)
        if depth and not dnames and not fnames:
            empty.append(str(rel))
        if depth >= MAX_DEPTH:
            dnames[:] = []
        heavy_here = any(part in HEAVY_DIRS for part in rel.parts)
        for name in fnames:
            entries += 1
            if entries > MAX_ENTRIES:
                truncated = True
                break
            files += 1
            if _is_secret(name):
                secrets.append(str(rel / name))
            try:
                size = (here / name).stat().st_size
            except OSError:
                size = 0
            total += size
            ext[Path(name).suffix.lower() or "(sem extensão)"] += 1
            if rel.parts:
                bucket = top.setdefault(rel.parts[0], {"files": 0, "bytes": 0})
                bucket["files"] += 1
                bucket["bytes"] += size
        if truncated:
            break
        dirs += len(dnames)
        if depth <= 2 and not heavy_here:
            tree.append(f"{'  ' * depth}{rel.name or root.name}/" + ("" if depth else ""))
            if depth == 2 or len(fnames) <= 3:
                shown = fnames[:3]
                tree.extend(f"{'  ' * (depth + 1)}{n}" + (" (sensível)" if _is_secret(n) else "") for n in shown)
                if len(fnames) > 3:
                    tree.append(f"{'  ' * (depth + 1)}... +{len(fnames) - 3} arquivo(s)")
    return {"ext": ext, "top": top, "tree": tree, "files": files, "dirs": dirs, "bytes": total, "deepest": deepest,
            "empty": empty, "secrets": secrets, "names_at": names_at, "truncated": truncated}


def _matches(pattern: str, names: list[str]) -> bool:
    if pattern.startswith("*"):
        return any(n.lower().endswith(pattern[1:].lower()) for n in names)
    return pattern in names


def _read_small(path: Path) -> str:
    try:
        if path.stat().st_size > MAX_MANIFEST:
            return ""
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _frameworks(folder: Path, names: list[str]) -> list[str]:
    found: list[str] = []
    text = ""
    if "package.json" in names:
        try:
            data = json.loads(_read_small(folder / "package.json") or "{}")
            deps = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}
            text = " ".join(str(k).lower() for k in deps)
        except (ValueError, AttributeError):
            text = ""
    for manifest in ("requirements.txt", "requirements-lite.txt", "pyproject.toml", "Pipfile"):
        if manifest in names:
            text += " " + _read_small(folder / manifest).lower()
    for key, label in FRAMEWORKS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", text) and label not in found:
            found.append(label)
    return found[:6]


def identify(root: Path, names_at: dict[str, list[str]]) -> list[dict[str, Any]]:
    """Tipos reconhecidos na raiz e em subpastas até 2 níveis (monorepos)."""
    found: list[dict[str, Any]] = []
    for rel, names in names_at.items():
        depth = 0 if rel == "." else len(Path(rel).parts)
        if depth > 2 or any(part in HEAVY_DIRS for part in Path(rel).parts):
            continue
        for kind, patterns, description in MARKERS:
            hits = [p for p in patterns if _matches(p, names)]
            # marcas de pasta (Unity, Minecraft mods) exigem todas; as demais, qualquer uma
            need_all = kind in {"Unity", "Minecraft (mods)"}
            if (need_all and len(hits) == len(patterns)) or (not need_all and hits):
                if kind == "Site estático" and any(f["kind"] == "Node.js" and f["where"] == rel for f in found):
                    continue
                found.append({"kind": kind, "where": rel if rel != "." else ".", "why": ", ".join(hits), "description": description,
                              "frameworks": _frameworks(root / ("" if rel == "." else rel), names)})
    if (root / ".git").exists():
        found.append({"kind": "Repositório Git", "where": ".", "why": ".git", "description": "controlado por Git", "frameworks": []})
    return found


def _mix(ext: Counter) -> tuple[str, str]:
    """Categoria dominante por tipo de arquivo: ("imagens", "62%")."""
    totals: Counter[str] = Counter()
    for suffix, count in ext.items():
        for label, suffixes in MEDIA.items():
            if suffix in suffixes:
                totals[label] += count
    everything = sum(ext.values()) or 1
    if not totals:
        return "", ""
    label, count = totals.most_common(1)[0]
    return label, f"{100 * count // everything}%"


def analyze(path: str | Path, tree_lines: int = 40) -> dict[str, Any]:
    """Relatório da pasta. ``ok`` falso se não for uma pasta aceitável."""
    try:
        root = Path(path).expanduser().resolve()
    except (OSError, ValueError):
        return {"ok": False, "message": "Caminho inválido."}
    if not root.is_dir() or root == Path(root.anchor):
        return {"ok": False, "message": "Informe uma pasta existente (não a raiz do disco)."}
    blocked = privacy.blocked_path(root)
    if blocked:
        return {"ok": False, "message": f"Bloqueado pela proteção de privacidade: {blocked}."}
    scan = _walk(root)
    kinds = identify(root, scan["names_at"])
    roles = {}
    for name in scan["names_at"].get(".", []):
        key = name.lower()
        if key in FOLDER_ROLES and (root / name).is_dir():
            roles[name] = FOLDER_ROLES[key]
    unknown = [n for n in scan["names_at"].get(".", []) if (root / n).is_dir() and n not in roles and n not in SKIP_DIRS]
    media, share = _mix(scan["ext"])
    problems: list[str] = []
    root_names = scan["names_at"].get(".", [])
    if kinds and not any(n.lower().startswith("readme") for n in root_names):
        problems.append("sem README explicando o projeto")
    if any(k["kind"] in {"Python", "Node.js"} for k in kinds) and ".gitignore" not in root_names and (root / ".git").exists():
        problems.append("repositório Git sem .gitignore")
    if scan["empty"]:
        problems.append(f"{len(scan['empty'])} pasta(s) vazia(s), por exemplo {scan['empty'][0]}")
    if scan["deepest"] >= 8:
        problems.append(f"pastas muito aninhadas ({scan['deepest']} níveis)")
    heavy = {n: v for n, v in scan["top"].items() if n in HEAVY_DIRS and v["bytes"] > 50 * 1024 * 1024}
    for name, value in heavy.items():
        problems.append(f"{name}/ pesa {_human(value['bytes'])} e é regenerável")
    if scan["secrets"]:
        problems.append(f"{len(scan['secrets'])} arquivo(s) sensível(is) (ex.: {Path(scan['secrets'][0]).name}); não li o conteúdo")
    if scan["truncated"]:
        problems.append(f"pasta muito grande: analisei só os primeiros {MAX_ENTRIES} itens")
    biggest = sorted(scan["top"].items(), key=lambda kv: -kv[1]["bytes"])[:5]
    if kinds:
        label = "; ".join(f"{k['description']}" + (f" ({', '.join(k['frameworks'])})" if k["frameworks"] else "") + ("" if k["where"] == "." else f" em {k['where']}") for k in kinds[:4])
    elif media and scan["files"]:
        label = f"coleção de {media} ({share} dos arquivos)"
    else:
        label = "pasta comum, sem marca de projeto conhecida"
    summary = (f"{root.name}: {label}. {scan['files']} arquivo(s), {scan['dirs']} pasta(s), {_human(scan['bytes'])}."
               + (f" Mais pesadas: " + ", ".join(f"{n} ({_human(v['bytes'])})" for n, v in biggest[:3]) + "." if biggest else "")
               + (f" Atenção: {problems[0]}." if problems else ""))
    return {"ok": True, "path": str(root), "identified": kinds, "folder_roles": roles, "unknown_folders": unknown[:12],
            "files": scan["files"], "folders": scan["dirs"], "bytes": scan["bytes"], "size": _human(scan["bytes"]),
            "top_extensions": scan["ext"].most_common(8), "dominant_media": media, "biggest_folders": [(n, _human(v["bytes"])) for n, v in biggest],
            "problems": problems, "tree": scan["tree"][:tree_lines], "read_only": True, "truncated": scan["truncated"], "message": summary}
