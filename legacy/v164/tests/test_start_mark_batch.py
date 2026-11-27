from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BATCH = (ROOT / "start_mark.bat").read_text(encoding="utf-8")


def test_installer_uses_delayed_expansion_for_profile_and_requirement_file():
    assert "EnableDelayedExpansion" in BATCH
    assert 'if /I "!MARK_PROFILE!"=="F"' in BATCH
    assert 'pip install -r "!REQ_FILE!"' in BATCH
    assert 'pip install -r "%REQ_FILE%"' not in BATCH


def test_installer_validates_requirement_file_before_pip():
    assert 'if not exist "!REQ_FILE!"' in BATCH
    assert "arquivo de dependencias nao encontrado" in BATCH


def test_installer_supports_lite_and_full_files():
    assert 'set "REQ_FILE=requirements.txt"' in BATCH
    assert 'set "REQ_FILE=requirements-lite.txt"' in BATCH
    assert (ROOT / "requirements.txt").exists()
    assert (ROOT / "requirements-lite.txt").exists()
    assert (ROOT / "requirements-vision.txt").exists()


def test_installer_does_not_use_shell_true():
    assert "shell=True" not in BATCH
    assert "os.system" not in BATCH


def test_profile_prompt_accepts_case_insensitive_full_selection():
    assert 'if /I "!MARK_PROFILE!"=="F"' in BATCH
    assert "Perfil Full selecionado." in BATCH
    assert "Perfil Lite selecionado." in BATCH


def test_full_first_install_includes_vision_requirements():
    assert 'pip install -r "requirements-vision.txt"' in BATCH
    assert 'Instalando extras de visao Full' in BATCH


def test_lite_to_full_upgrade_installs_full_base_before_vision_extras():
    upgrade_marker = 'Atualizando a instalacao para o perfil Full...'
    assert upgrade_marker in BATCH
    upgrade_block = BATCH[BATCH.index(upgrade_marker):]
    assert 'pip install -r "requirements.txt"' in upgrade_block
    assert upgrade_block.index('pip install -r "requirements.txt"') < upgrade_block.index('pip install -r "requirements-vision.txt"')
