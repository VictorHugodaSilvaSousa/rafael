"""Gerador leve de aplicativos para o Rafael.

O módulo cria apenas esqueletos declarativos com a biblioteca padrão do Python.
Ele não inicia servidores, não instala dependências, não abre aplicativos e não
executa o código gerado. A criação de arquivos exige ``confirmed=True``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

PROJECTS_DIR = Path.home() / "Desktop" / "RafaelProjects"
_MAX_NAME = 48
_MAX_DESCRIPTION = 1_000
_ALLOWED_TEMPLATES = {"python_cli", "python_tkinter", "web_static", "web_app", "web_pwa", "node_cli"}
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")


def _normalize_template(value: object) -> str:
    raw = str(value or "python_cli").strip().lower().replace("-", "_")
    aliases = {
        "python": "python_cli",
        "cli": "python_cli",
        "desktop": "python_tkinter",
        "tkinter": "python_tkinter",
        "web": "web_static",
        "html": "web_static",
        "site": "web_static",
        "website": "web_static",
        "landing": "web_static",
        "webapp": "web_app",
        "web_app": "web_app",
        "spa": "web_app",
        "app_web": "web_app",
        "pwa": "web_pwa",
        "mobile_web": "web_pwa",
        "aplicativo_web": "web_pwa",
        "javascript": "node_cli",
        "js": "node_cli",
        "node": "node_cli",
    }
    return aliases.get(raw, raw)


def _safe_name(value: object) -> str:
    raw = str(value or "").strip()
    if not raw or "/" in raw or "\\" in raw or ".." in Path(raw).parts:
        raise ValueError("Use um nome simples, sem barras ou travessia de diretório.")
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", raw)
    name = name.strip("._-")[:_MAX_NAME]
    if not name or not _NAME_RE.fullmatch(name):
        raise ValueError("Use um nome simples com letras, números, '_' ou '-'.")
    return name


def _safe_root(value: object) -> Path:
    root = Path(str(value or PROJECTS_DIR)).expanduser().resolve()
    allowed = PROJECTS_DIR.expanduser().resolve()
    # A custom root is useful for testes, but normal use stays under Desktop/RafaelProjects.
    if root != allowed:
        try:
            root.relative_to(allowed)
        except ValueError as exc:
            raise ValueError("A pasta de saída deve ficar dentro de Desktop/RafaelProjects.") from exc
    return root


def _files_for(template: str, project_name: str, description: str) -> dict[str, str]:
    title = project_name.replace("_", " ").replace("-", " ").title()
    description_json = json.dumps(description, ensure_ascii=False)
    common_readme = f"""# {title}\n\n{description or 'Aplicativo criado pelo Rafael a partir de um template leve.'}\n\n## Como começar\n\nEste esqueleto foi criado sem instalar dependências e sem executar o código automaticamente. Revise os arquivos antes de executar qualquer comando.\n"""
    gitignore = "__pycache__/\n*.py[cod]\nnode_modules/\n.env\n"
    if template == "python_cli":
        return {
            "README.md": common_readme + "\nComando sugerido: `python main.py`\n",
            ".gitignore": gitignore,
            "main.py": (
                '"""Ponto de entrada do aplicativo. Revise antes de executar."""\n\n'
                f"APP_DESCRIPTION = {description_json}\n\n\n"
                "def main() -> None:\n"
                "    print(\"Aplicativo iniciado. Personalize este ponto de entrada.\")\n\n\n"
                "if __name__ == \"__main__\":\n"
                "    main()\n"
            ),
        }
    if template == "python_tkinter":
        return {
            "README.md": common_readme + "\nComando sugerido: `python main.py`\n",
            ".gitignore": gitignore,
            "main.py": (
                '"""Janela desktop mínima usando Tkinter, sem dependências externas."""\n\n'
                "import tkinter as tk\n\n"
                f"APP_DESCRIPTION = {description_json}\n\n\n"
                "def main() -> None:\n"
                "    root = tk.Tk()\n"
                f"    root.title({title!r})\n"
                "    root.geometry(\"640x360\")\n"
                "    tk.Label(root, text=APP_DESCRIPTION, wraplength=560).pack(padx=24, pady=40)\n"
                "    root.mainloop()\n\n\n"
                "if __name__ == \"__main__\":\n"
                "    main()\n"
            ),
        }
    if template == "web_static":
        return {
            "README.md": common_readme + "\nAbra `index.html` no navegador; não há servidor obrigatório.\n",
            ".gitignore": gitignore,
            "index.html": (
                "<!doctype html>\n<html lang=\"pt-BR\">\n<head>\n"
                "  <meta charset=\"utf-8\">\n  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
                f"  <title>{title}</title>\n  <link rel=\"stylesheet\" href=\"styles.css\">\n</head>\n<body>\n"
                f"  <main><h1>{title}</h1><p id=\"description\"></p><button id=\"action\">Testar interação</button></main>\n"
                "  <script src=\"app.js\"></script>\n</body>\n</html>\n"
            ),
            "styles.css": "body{font-family:system-ui,sans-serif;max-width:720px;margin:4rem auto;padding:0 1rem;line-height:1.5}button{padding:.6rem 1rem;cursor:pointer}\n",
            "app.js": (
                f"const description = {description_json};\n"
                "document.querySelector('#description').textContent = description;\n"
                "document.querySelector('#action').addEventListener('click', () => {\n"
                "  document.querySelector('#action').textContent = 'Interação funcionando';\n"
                "});\n"
            ),
        }
    if template == "web_app":
        return {
            "README.md": common_readme + "\nAbra `index.html` no navegador; os dados de exemplo ficam no armazenamento local do navegador.\n",
            ".gitignore": gitignore,
            "index.html": (
                "<!doctype html>\n<html lang=\"pt-BR\">\n<head>\n"
                "  <meta charset=\"utf-8\">\n  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
                f"  <title>{title}</title>\n  <link rel=\"stylesheet\" href=\"styles.css\">\n</head>\n<body>\n"
                f"  <main><h1>{title}</h1><p id=\"description\"></p><form id=\"item-form\"><input id=\"item\" required maxlength=120 placeholder=\"Digite um item\"><button>Adicionar</button></form><ul id=\"items\"></ul></main>\n"
                "  <script src=\"app.js\"></script>\n</body>\n</html>\n"
            ),
            "styles.css": "body{font-family:system-ui,sans-serif;max-width:720px;margin:4rem auto;padding:0 1rem;line-height:1.5}form{display:flex;gap:.5rem}input{flex:1;padding:.6rem}button{padding:.6rem 1rem;cursor:pointer}li{margin:.5rem 0}\n",
            "app.js": (
                f"const description = {description_json};\n"
                "const storageKey = 'rafael-app-items';\n"
                "const descriptionNode = document.querySelector('#description');\n"
                "const list = document.querySelector('#items');\n"
                "const form = document.querySelector('#item-form');\n"
                "descriptionNode.textContent = description;\n"
                "const items = JSON.parse(localStorage.getItem(storageKey) || '[]');\n"
                "function render(){ list.replaceChildren(...items.map((item) => { const li=document.createElement('li'); li.textContent=item; return li; })); }\n"
                "form.addEventListener('submit', (event) => { event.preventDefault(); const input=document.querySelector('#item'); const value=input.value.trim(); if(!value) return; items.push(value); localStorage.setItem(storageKey, JSON.stringify(items)); input.value=''; render(); });\n"
                "render();\n"
            ),
        }
    if template == "web_pwa":
        files = _files_for("web_app", project_name, description)
        files["README.md"] = common_readme + "\nÉ um aplicativo web instalável. Para service worker, abra por localhost ou HTTPS; o Rafael não inicia servidor automaticamente.\n"
        files["manifest.webmanifest"] = json.dumps({
            "name": title,
            "short_name": title[:12],
            "start_url": ".",
            "display": "standalone",
            "background_color": "#0f172a",
            "theme_color": "#2563eb",
            "lang": "pt-BR",
        }, ensure_ascii=False, indent=2) + "\n"
        files["sw.js"] = "self.addEventListener('install', () => self.skipWaiting());\nself.addEventListener('fetch', (event) => { event.respondWith(fetch(event.request)); });\n"
        files["index.html"] = files["index.html"].replace(
            "  <link rel=\"stylesheet\" href=\"styles.css\">",
            "  <link rel=\"stylesheet\" href=\"styles.css\">\n  <link rel=\"manifest\" href=\"manifest.webmanifest\">",
        )
        files["app.js"] += "\nif ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});\n"
        return files
    if template == "node_cli":
        return {
            "README.md": common_readme + "\nComando sugerido: `node main.js`\n",
            ".gitignore": gitignore,
            "package.json": json.dumps({
                "name": project_name.lower().replace("_", "-"),
                "version": "0.1.0",
                "private": True,
                "type": "module",
                "scripts": {"start": "node main.js"},
            }, ensure_ascii=False, indent=2) + "\n",
            "main.js": (
                f"const description = {description_json};\n"
                "console.log('Aplicativo iniciado. Personalize este ponto de entrada.');\n"
                "console.log(description);\n"
            ),
        }
    raise ValueError("Template inválido.")


def _plan(project_name: str, template: str, description: str, root: Path) -> dict[str, Any]:
    files = _files_for(template, project_name, description)
    destination = root / project_name
    return {
        "ok": True,
        "action": "plan",
        "template": template,
        "project_name": project_name,
        "destination": str(destination),
        "files": list(files),
        "file_count": len(files),
        "dependencies": [],
        "runs_automatically": False,
        "install_automatically": False,
        "suggested_commands": {
            "python_cli": "python main.py",
            "python_tkinter": "python main.py",
            "web_static": "abrir index.html no navegador",
            "node_cli": "node main.js",
            "web_app": "abrir index.html no navegador",
            "web_pwa": "usar um servidor local autorizado; nenhum servidor é iniciado automaticamente",
        }[template],
    }


def app_builder(parameters: dict | None = None, player=None) -> dict[str, Any]:
    """List templates, preview a plan, validate or create a lightweight app."""
    p = parameters or {}
    action = str(p.get("action", "plan") or "plan").strip().lower()
    if action in {"templates", "list", "listar"}:
        return {
            "ok": True,
            "templates": sorted(_ALLOWED_TEMPLATES),
            "note": "Templates usam somente arquivos pequenos e não instalam dependências.",
        }
    if action not in {"plan", "preview", "create", "validate"}:
        return {"ok": False, "error": "Ação inválida. Use templates, plan, validate ou create."}

    try:
        project_name = _safe_name(p.get("project_name") or p.get("name"))
        template = _normalize_template(p.get("template", "python_cli"))
        if template not in _ALLOWED_TEMPLATES:
            return {"ok": False, "error": f"Template inválido. Use: {', '.join(sorted(_ALLOWED_TEMPLATES))}."}
        description = str(p.get("description") or "").strip()[:_MAX_DESCRIPTION]
        root = _safe_root(p.get("root_path"))
        plan = _plan(project_name, template, description, root)
    except (TypeError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}

    if action in {"plan", "preview"}:
        plan["action"] = "plan"
        return plan

    destination = Path(plan["destination"])
    if action == "validate":
        if not destination.exists():
            return {"ok": False, "exists": False, "destination": str(destination), "message": "Projeto ainda não existe."}
        expected = set(plan["files"])
        found = {path.relative_to(destination).as_posix() for path in destination.rglob("*") if path.is_file()}
        return {"ok": expected.issubset(found), "exists": True, "destination": str(destination), "missing": sorted(expected - found), "unexpected": sorted(found - expected)}

    if not bool(p.get("confirmed", False)):
        return {**plan, "action": "create", "requires_confirmation": True, "message": "Confirme antes de criar os arquivos do aplicativo."}
    if destination.exists():
        return {"ok": False, "error": "A pasta do projeto já existe; nada foi sobrescrito.", "destination": str(destination)}

    try:
        files = _files_for(template, project_name, description)
        destination.mkdir(parents=True, exist_ok=False)
        for relative, content in files.items():
            path = destination / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"Não foi possível criar o projeto: {exc}", "destination": str(destination)}

    if player:
        player.write_log(f"[AppBuilder] Projeto criado por template: {project_name}")
    return {
        **plan,
        "action": "create",
        "created": True,
        "message": "Aplicativo criado sem instalar dependências e sem executar código. Revise os arquivos antes de rodar.",
    }


__all__ = ["app_builder"]
