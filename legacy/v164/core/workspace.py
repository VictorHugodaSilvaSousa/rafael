"""Pasta de trabalho dos agentes ("universo 06"): um lugar combinado onde o trabalho acontece.

    Documents/Rafael_Trabalho/
        entrada/    arquivos que VOCÊ quer que o Rafael e os agentes processem
        saida/      entregas prontas (o maestro salva aqui)
        projetos/   trabalhos em andamento, uma subpasta por projeto
        Cada pasta tem um CONTEXTO.md: para que serve e, na seção "Já feito", o que os agentes registraram.

O agente recebe uma linha curta com o caminho e a contagem de arquivos, e lê o CONTEXTO.md quando precisa saber onde está e o que
já foi feito (assim não repete trabalho nem se perde). Nada aqui apaga arquivo. Nunca se grava segredo no CONTEXTO.md.
"""
from __future__ import annotations

import time
from pathlib import Path

from core.autonomy import contains_secret

AREAS = {
    "entrada": "Coloque aqui os arquivos que você quer que o Rafael e os agentes processem (PDFs, planilhas, textos, fotos).",
    "saida": "Entregas prontas feitas pelos agentes (relatórios, pitches, resumos). O maestro salva aqui.",
    "projetos": "Trabalhos em andamento. Uma subpasta por projeto, cada uma com o seu CONTEXTO.md.",
}
LOG_HEADER = "## Já feito"
MAX_LOG_LINES = 200


def default_root() -> Path:
    return Path.home() / "Documents" / "Rafael_Trabalho"


def ensure(base: Path | None = None) -> dict[str, Path]:
    """Cria as pastas e os CONTEXTO.md que faltam (nunca mexe no que já existe). Devolve {área: pasta}."""
    root = Path(base or default_root())
    out: dict[str, Path] = {}
    for area, purpose in AREAS.items():
        folder = root / area
        folder.mkdir(parents=True, exist_ok=True)
        ctx = folder / "CONTEXTO.md"
        if not ctx.exists():
            ctx.write_text(f"# {area}\n\n{purpose}\n\n{LOG_HEADER}\n", encoding="utf-8")
        out[area] = folder
    return out


def log(area: str, text: str, base: Path | None = None) -> bool:
    """Anota uma linha em "Já feito" do CONTEXTO.md da área (ou do projeto). Recusa texto com cara de segredo."""
    line = " ".join(str(text or "").split())[:240]
    if not line or contains_secret(line) or area not in AREAS:
        return False
    ensure(base)
    ctx = Path(base or default_root()) / area / "CONTEXTO.md"
    lines = ctx.read_text(encoding="utf-8").splitlines()
    lines.append(f"- {time.strftime('%Y-%m-%d %H:%M')} {line}")
    head = lines[: lines.index(LOG_HEADER) + 1] if LOG_HEADER in lines else lines[:1]
    body = lines[len(head):][-MAX_LOG_LINES:]
    ctx.write_text("\n".join(head + body) + "\n", encoding="utf-8")
    return True


def _count(folder: Path) -> int:
    try:
        return sum(1 for p in folder.iterdir() if p.is_file() and p.name != "CONTEXTO.md")
    except OSError:
        return 0


def context_line(base: Path | None = None) -> str:
    """Uma linha para o prompt do agente. Vazia se a pasta ainda não existe."""
    root = Path(base or default_root())
    if not (root / "entrada").is_dir():
        return ""
    counts = {a: _count(root / a) for a in AREAS if a != "projetos"}
    try:
        projects = sum(1 for p in (root / "projetos").iterdir() if p.is_dir())
    except OSError:
        projects = 0
    return (f"\n[PASTA DE TRABALHO] {root} — entrada ({counts['entrada']} arquivo(s)): o que a pessoa quer processar; saida "
            f"({counts['saida']}): entregas prontas; projetos ({projects}). Leia o CONTEXTO.md da pasta antes de mexer nela e "
            "registre o que fez com a ferramenta de arquivos em modo criar/escrever.")
