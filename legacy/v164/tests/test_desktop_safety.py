import json
from pathlib import Path

from actions import desktop


def test_generated_desktop_plan_rejects_python_and_unknown_operations():
    assert "plano JSON" in desktop._execute_generated_plan("print('não deve executar')")
    assert "não permitida" in desktop._execute_generated_plan('{"steps":[{"op":"open_app"}]}')
    assert desktop._execute_generated_code("exec('1+1')") != "Done."


def test_generated_desktop_plan_lists_without_dynamic_execution(tmp_path: Path, monkeypatch):
    (tmp_path / "arquivo.txt").write_text("ok", encoding="utf-8")
    monkeypatch.setattr(desktop, "_get_desktop", lambda: tmp_path)
    result = desktop._execute_generated_plan('{"steps":[{"op":"list_desktop"},{"op":"stats"}]}')
    assert "arquivo.txt" in result
    assert "Desktop stats" in result


def test_generated_desktop_plan_copies_only_inside_desktop_and_requires_confirmation(tmp_path: Path, monkeypatch):
    source = tmp_path / "origem.txt"
    source.write_text("conteúdo", encoding="utf-8")
    destination = tmp_path / "subpasta" / "copia.txt"
    monkeypatch.setattr(desktop, "_get_desktop", lambda: tmp_path)
    # json.dumps: no Windows o caminho tem "\U..." e quebraria o JSON montado com %s.
    payload = json.dumps({"steps": [{"op": "copy_file", "source": str(source),
                                     "destination": str(destination)}]})
    assert "Confirmação explícita" in desktop._execute_generated_plan(payload, confirmed=False)
    assert desktop._execute_generated_plan(payload, confirmed=True).startswith("Copiado:")
    assert destination.read_text(encoding="utf-8") == "conteúdo"

    outside = Path(tmp_path.parent) / "fora.txt"
    outside_payload = json.dumps({"steps": [{"op": "copy_file", "source": str(source),
                                             "destination": str(outside)}]})
    assert "dentro da Área de Trabalho" in desktop._execute_generated_plan(outside_payload, confirmed=True)


def test_desktop_module_no_longer_executes_generated_python():
    source = Path(desktop.__file__).read_text(encoding="utf-8")
    assert "exec(compile(" not in source
    assert "subprocess.run" in source  # usado somente nas funções explícitas de wallpaper do SO


def test_wallpaper_url_requires_confirmation_and_valid_scheme():
    pending = desktop.desktop_control({"action": "wallpaper_url", "url": "https://example.com/a.png"})
    assert "Confirmação explícita" in pending
    blocked = desktop.set_wallpaper_from_url("file:///etc/passwd")
    assert "URL bloqueada" in blocked


def test_wallpaper_url_blocks_local_hosts():
    result = desktop.set_wallpaper_from_url("http://127.0.0.1/image.png")
    assert "URL bloqueada" in result
    assert "locais" in result or "privadas" in result


def test_destructive_desktop_actions_require_confirmation():
    assert "Confirmação explícita" in desktop.desktop_control({"action": "organize"})
    assert "Confirmação explícita" in desktop.desktop_control({"action": "clean"})
