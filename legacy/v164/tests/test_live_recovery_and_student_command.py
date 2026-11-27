from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]
SRC=(ROOT/'main.py').read_text(encoding='utf-8')
TREE=ast.parse(SRC)

def _method(name):
    for node in ast.walk(TREE):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name==name:
            return node
    raise AssertionError(name)

def test_keepalive_recovery_tokens_present():
    assert 'keepalive ping timeout' in SRC
    assert 'no close frame received' in SRC
    assert '1011' in SRC

def test_student_audit_shortcut_exists():
    names={node.name for node in ast.walk(TREE) if isinstance(node,ast.FunctionDef)}
    assert '_looks_like_student_audit_command' in names
    assert '_run_student_audit_from_command' in {node.name for node in ast.walk(TREE) if isinstance(node,ast.AsyncFunctionDef)}

def test_student_audit_accepts_multiple_files():
    action=(ROOT/'actions'/'student_activity_audit.py').read_text(encoding='utf-8')
    assert 'file_paths' in action and 'tempfile.mkdtemp' in action
