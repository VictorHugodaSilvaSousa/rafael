"""main.py e core/tool_router.py recebem as ações via star import de live_runtime_config.

Um nome usado ali mas ausente do __all__ só explode em tempo de execução (NameError);
este teste pega isso estaticamente.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _module_level_names(tree: ast.Module) -> tuple[set[str], set[str]]:
    defined: set[str] = set()
    exported: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    defined.add(target.id)
                    if target.id == "__all__":
                        exported = {elt.value for elt in node.value.elts}
    return defined, exported


def _locally_bound(tree: ast.Module) -> set[str]:
    bound: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            bound.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
    return bound


def test_star_imported_names_are_exported():
    config = ast.parse((ROOT / "core" / "live_runtime_config.py").read_text(encoding="utf-8"))
    defined, exported = _module_level_names(config)
    for rel in ("main.py", "core/tool_router.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        missing = sorted(used & defined - exported - _locally_bound(tree))
        assert not missing, f"{rel} usa nomes fora do __all__: {missing}"
