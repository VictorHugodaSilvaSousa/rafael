"""open_app no Windows só diz "aberto" quando o processo existe (nada real é aberto aqui)."""
from actions import open_app as mod
from core import windows_launcher as w


def test_hints_drop_exe_accents_and_spaces():
    assert "calc" in w.hints_for("calc.exe")
    assert "whatsapp" in w.hints_for("WhatsApp")
    assert "googlechrome" in w.hints_for("Google Chrome") and "chrome" in w.hints_for("Google Chrome")
    assert w.hints_for("") == []


def test_unconfirmed_launch_is_reported_as_failure(monkeypatch):
    monkeypatch.setattr(mod, "_SYSTEM", "Windows")
    monkeypatch.setattr(w, "open_windows", lambda requested, normalized: (False, "nenhum método confirmou"))
    out = mod.open_app({"app_name": "appinexistente"})
    assert out.startswith("NÃO consegui") and "Não diga que abriu" in out


def test_confirmed_launch_names_the_method(monkeypatch):
    monkeypatch.setattr(mod, "_SYSTEM", "Windows")
    monkeypatch.setattr(w, "open_windows", lambda requested, normalized: (True, "executável"))
    assert mod.open_app({"app_name": "calculator"}) == "calculator: aberto (executável)."


def test_existing_process_alone_is_not_proof(monkeypatch):
    """O console do Rafael e um cmd.exe: ja existir um nao pode contar como "abri"."""
    monkeypatch.setattr(w, "count", lambda hints: 1)
    monkeypatch.setattr(w.shutil, "which", lambda n: None)
    monkeypatch.setattr(w, "_app_paths", lambda n: "")
    monkeypatch.setattr(w, "_start_menu_shortcut", lambda h: "")
    monkeypatch.setattr(w, "_store_app_id", lambda n: "")
    import sys
    monkeypatch.setitem(sys.modules, "pyautogui", None)
    ok, how = w.open_windows("cmd", "cmd.exe")
    assert ok and "confira a tela" in how


def test_confirm_needs_a_new_process(monkeypatch):
    monkeypatch.setattr(w, "count", lambda hints: 1)
    assert w._confirm(["cmd"], 0.5, before=1) is False
    assert w._confirm(["cmd"], 0.5, before=0) is True


def test_nothing_found_returns_false_without_typing(monkeypatch):
    monkeypatch.setattr(w, "count", lambda hints: 0)
    monkeypatch.setattr(w.shutil, "which", lambda n: None)
    monkeypatch.setattr(w, "_app_paths", lambda n: "")
    monkeypatch.setattr(w, "_start_menu_shortcut", lambda h: "")
    monkeypatch.setattr(w, "_store_app_id", lambda n: "")
    import sys
    monkeypatch.setitem(sys.modules, "pyautogui", None)  # import falha: sem teclado de verdade
    assert w.open_windows("zzz", "zzz")[0] is False
