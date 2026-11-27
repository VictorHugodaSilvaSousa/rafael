"""Projeto NeoForge compilável: arquivos, validação de entrada, wrapper, build e versões."""
import hashlib
import io
import json
import struct
import zlib

import pytest

from actions import minecraft_neoforge as nf
from actions.minecraft_studio import minecraft_studio


def _create(tmp_path, **extra):
    return nf.create_project({"project_name": "Poderes Arcanos", "project_path": str(tmp_path / "mod"), **extra})


def test_project_has_mdk_structure_for_latest_version(tmp_path):
    result = _create(tmp_path)
    root = tmp_path / "mod"
    assert result["ok"] and result["minecraft_version"] == nf.LATEST == "26.3"
    for relative in ("build.gradle", "settings.gradle", "gradle.properties", "gradlew", "gradlew.bat",
                     "gradle/wrapper/gradle-wrapper.jar", "gradle/wrapper/gradle-wrapper.properties",
                     "src/main/templates/META-INF/neoforge.mods.toml"):
        assert (root / relative).is_file(), relative
    props = (root / "gradle.properties").read_text(encoding="utf-8")
    assert "minecraft_version=26.3" in props and "neo_version=26.3.0.95" in props
    assert "mod_id=poderes_arcanos" in props
    assert "net.neoforged.moddev' version '2.0.148'" in (root / "build.gradle").read_text(encoding="utf-8")
    assert "JavaLanguageVersion.of(25)" in (root / "build.gradle").read_text(encoding="utf-8")
    assert "gradle-9.2.1-bin.zip" in (root / "gradle/wrapper/gradle-wrapper.properties").read_text(encoding="utf-8")


def test_wrapper_jar_is_the_verified_official_one(tmp_path):
    _create(tmp_path)
    jar = (tmp_path / "mod/gradle/wrapper/gradle-wrapper.jar").read_bytes()
    assert hashlib.sha256(jar).hexdigest() == nf.WRAPPER_JAR_SHA256
    assert b"\r\n" in (tmp_path / "mod/gradlew.bat").read_bytes()


def test_tampered_wrapper_is_refused(tmp_path, monkeypatch):
    fake = tmp_path / "wrapper"
    fake.mkdir()
    for name in ("gradlew", "gradlew.bat"):
        (fake / name).write_text("x", encoding="utf-8")
    (fake / "gradle-wrapper.jar").write_bytes(b"jar adulterado")
    monkeypatch.setattr(nf, "WRAPPER_DIR", fake)
    with pytest.raises(RuntimeError, match="SHA-256"):
        _create(tmp_path)


def test_items_are_registered_with_models_textures_and_translations(tmp_path):
    result = _create(tmp_path)
    root = tmp_path / "mod"
    java = root / "src/main/java/com/rafael/poderes_arcanos"
    items_java = (java / "ModItems.java").read_text(encoding="utf-8")
    assets = root / "src/main/resources/assets/poderes_arcanos"
    lang = json.loads((assets / "lang/pt_br.json").read_text(encoding="utf-8"))
    for item in result["items"]:
        assert f'"{item["id"]}"' in items_java
        assert f"output.accept({item['id'].upper()}.get());" in items_java
        definition = json.loads((assets / f"items/{item['id']}.json").read_text(encoding="utf-8"))
        assert definition["model"]["model"] == f"poderes_arcanos:item/{item['id']}"
        assert (assets / f"models/item/{item['id']}.json").is_file()
        assert lang[f"item.poderes_arcanos.{item['id']}"] == item["name"]
    assert "Ability.FIRE_BURST" in items_java and "new AbilityItem(" in items_java
    assert (java / "AbilityItem.java").is_file() and (java / "PoderesArcanosMod.java").is_file()
    assert '@Mod(PoderesArcanosMod.MODID)' in (java / "PoderesArcanosMod.java").read_text(encoding="utf-8")


def test_textures_are_valid_16x16_png(tmp_path):
    _create(tmp_path)
    for png in (tmp_path / "mod").rglob("*.png"):
        data = png.read_bytes()
        assert data.startswith(b"\x89PNG\r\n\x1a\n")
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (16, 16)
        idat_len = struct.unpack(">I", data[33:37])[0]
        raw = zlib.decompress(data[41:41 + idat_len])
        assert len(raw) == 16 * (1 + 16 * 4)


def test_custom_items_are_validated():
    with pytest.raises(ValueError, match="Habilidade"):
        nf.normalize_items([{"id": "x_wand", "name": "X", "ability": "explodir_pc"}], "m")
    with pytest.raises(ValueError, match="repetido"):
        nf.normalize_items([{"id": "a", "name": "A"}, {"id": "a", "name": "B"}], "m")
    items = nf.normalize_items([{"id": "Ice Wand!", "name": "Varinha", "ability": "dash", "cooldown": 99999}], "m")
    assert items == [{"id": "ice_wand", "name": "Varinha", "ability": "dash", "cooldown": 1200}]
    assert len(nf.normalize_items([{"id": f"i{n}", "name": "n"} for n in range(50)], "m")) == nf.MAX_ITEMS


def test_java_strings_cannot_be_injected(tmp_path):
    result = _create(tmp_path, items=[{"id": "ok", "name": 'a"); System.exit(0); //'}])
    java = (tmp_path / "mod/src/main/java/com/rafael/poderes_arcanos/ModItems.java").read_text(encoding="utf-8")
    assert "System.exit" not in java  # nomes só entram nas traduções (JSON)
    assert result["items"][0]["id"] == "ok"


def test_unsupported_version_is_refused():
    with pytest.raises(ValueError, match="não suportado"):
        nf.project_files({"minecraft_version": "1.12.2"})


def test_existing_files_are_preserved_without_overwrite(tmp_path):
    _create(tmp_path)
    readme = tmp_path / "mod/README.md"
    readme.write_text("meu texto", encoding="utf-8")
    again = _create(tmp_path)
    assert readme.read_text(encoding="utf-8") == "meu texto"
    assert again["created_count"] == 0 and "README.md" in again["preserved"]


def test_build_without_java_asks_for_setup(tmp_path, monkeypatch):
    _create(tmp_path)
    monkeypatch.setattr(nf, "find_java", lambda required: None)
    result = nf.build_project(str(tmp_path / "mod"))
    assert result["ok"] is False and result["needs_java"] == 25


def test_build_rejects_other_tasks_and_folders(tmp_path):
    _create(tmp_path)
    assert "não permitida" in nf.build_project(str(tmp_path / "mod"), task="publish")["message"]
    assert nf.build_project(str(tmp_path))["ok"] is False


def test_build_runs_gradlew_with_jdk(tmp_path, monkeypatch):
    _create(tmp_path)
    jdk = tmp_path / "jdk"
    calls = []

    class Done:
        returncode = 0
        stdout = "BUILD SUCCESSFUL"
        stderr = ""

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        libs = tmp_path / "mod/build/libs"
        libs.mkdir(parents=True)
        (libs / "poderes_arcanos-1.0.0.jar").write_bytes(b"jar")
        return Done()

    monkeypatch.setattr(nf, "find_java", lambda required: jdk)
    monkeypatch.setattr(nf.subprocess, "run", fake_run)
    result = nf.build_project(str(tmp_path / "mod"))
    command, kwargs = calls[0]
    assert result["ok"] and result["jars"][0].endswith("poderes_arcanos-1.0.0.jar")
    assert command[1:] == ["build", "--console=plain", "--no-daemon"]
    assert kwargs["env"]["JAVA_HOME"] == str(jdk) and "shell" not in kwargs


def test_find_java_reads_release_file(tmp_path, monkeypatch):
    home = tmp_path / "tools" / "jdk-25.0.4"
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "java.exe").write_bytes(b"")
    (home / "bin" / "java").write_bytes(b"")
    (home / "release").write_text('JAVA_VERSION="25.0.4"\n', encoding="utf-8")
    monkeypatch.delenv("JAVA_HOME", raising=False)
    monkeypatch.setattr(nf, "TOOLS_DIR", tmp_path / "tools")
    for env in ("ProgramFiles", "ProgramW6432"):
        monkeypatch.delenv(env, raising=False)
    assert nf.find_java(25) == home
    assert nf.find_java(26) is None


def test_check_versions_compares_with_maven(monkeypatch):
    xml = ("<metadata><versioning><versions><version>26.3.0.95</version><version>26.3.0.110</version>"
           "<version>26.4.0.1-beta</version></versions></versioning></metadata>").encode()
    monkeypatch.setattr(nf.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(xml))
    report = nf.check_versions()["targets"]["26.3"]
    assert report == {"bundled": "26.3.0.95", "latest": "26.3.0.110", "update_available": True}


def test_studio_neoforge_requires_confirmation_and_creates(tmp_path):
    args = {"action": "create", "profile": "neoforge", "project_name": "Teste", "project_path": str(tmp_path / "m")}
    pending = minecraft_studio(args)
    assert pending["requires_confirmation"] and not (tmp_path / "m").exists()
    created = minecraft_studio({**args, "confirmed": True})
    assert created["ok"] and (tmp_path / "m/build.gradle").is_file()


def test_studio_build_and_java_download_require_confirmation(tmp_path):
    assert minecraft_studio({"action": "build", "project_path": str(tmp_path)})["requires_confirmation"]
    assert minecraft_studio({"action": "setup_java"})["requires_confirmation"]


def test_studio_reports_bad_input_without_crashing():
    result = minecraft_studio({"action": "preview", "profile": "neoforge", "minecraft_version": "1.8"})
    assert result["ok"] is False and "não suportado" in result["message"]


def test_datapack_uses_current_format_and_folders(tmp_path):
    minecraft_studio({"action": "create", "profile": "datapack", "project_path": str(tmp_path / "dp"), "confirmed": True})
    meta = json.loads((tmp_path / "dp/datapack/pack.mcmeta").read_text(encoding="utf-8"))["pack"]
    assert meta["min_format"] == meta["max_format"] == 121 and "pack_format" not in meta
    assert (tmp_path / "dp/datapack/data/minecraft/tags/function/load.json").is_file()
    assert not list((tmp_path / "dp").rglob("functions"))


def test_every_item_has_a_recipe_using_real_ids(tmp_path):
    result = _create(tmp_path)
    recipe_dir = tmp_path / "mod/src/main/resources/data/poderes_arcanos/recipe"
    known = {f"poderes_arcanos:{item['id']}" for item in result["items"]}
    for item in result["items"]:
        recipe = json.loads((recipe_dir / f"{item['id']}.json").read_text(encoding="utf-8"))
        assert recipe["result"]["id"] == f"poderes_arcanos:{item['id']}"
        ingredients = list(recipe.get("key", {}).values()) + recipe.get("ingredients", [])
        assert ingredients and all(i.startswith("minecraft:") or i in known for i in ingredients)
        if recipe["type"] == "minecraft:crafting_shaped":
            symbols = {ch for row in recipe["pattern"] for ch in row if ch != " "}
            assert symbols == set(recipe["key"])


def test_ability_code_uses_26x_api_names(tmp_path):
    # Conferido compilando contra NeoForge 26.3.0.95: hurtMarked virou needsSync no 26.x.
    _create(tmp_path)
    code = (tmp_path / "mod/src/main/java/com/rafael/poderes_arcanos/AbilityItem.java").read_text(encoding="utf-8")
    assert "player.needsSync = true;" in code and "hurtMarked =" not in code
    assert "public InteractionResult use(Level level, Player player, InteractionHand hand)" in code


def test_new_abilities_are_wired(tmp_path):
    result = _create(tmp_path)
    java = tmp_path / "mod/src/main/java/com/rafael/poderes_arcanos"
    code = (java / "AbilityItem.java").read_text(encoding="utf-8")
    enum = (java / "Ability.java").read_text(encoding="utf-8")
    for name in ("FROST", "LIGHTNING", "TELEPORT"):
        assert name in enum and f"case {name} ->" in code
    # nomes conferidos compilando contra o 26.3 (constantes de entidade foram para EntityTypes)
    assert "EntityTypes.LIGHTNING_BOLT.create(level, EntitySpawnReason.TRIGGERED)" in code
    assert {item["ability"] for item in result["items"] if "ability" in item} == nf.ABILITIES


def test_blocks_have_all_resources(tmp_path):
    result = _create(tmp_path, blocks=[{"id": "Lamp Block", "name": "Lâmpada", "light": 99, "hardness": 0}])
    block = result["blocks"][0]
    assert block == {"id": "lamp_block", "name": "Lâmpada", "light": 15, "hardness": 0.3}
    res = tmp_path / "mod/src/main/resources"
    for relative in ("assets/poderes_arcanos/blockstates/lamp_block.json",
                     "assets/poderes_arcanos/models/block/lamp_block.json",
                     "assets/poderes_arcanos/items/lamp_block.json",
                     "assets/poderes_arcanos/textures/block/lamp_block.png",
                     "data/poderes_arcanos/loot_table/blocks/lamp_block.json",
                     "data/poderes_arcanos/recipe/lamp_block.json"):
        assert (res / relative).is_file(), relative
    tag = json.loads((res / "data/minecraft/tags/block/mineable/pickaxe.json").read_text(encoding="utf-8"))
    assert tag["values"] == ["poderes_arcanos:lamp_block"]
    items_java = (tmp_path / "mod/src/main/java/com/rafael/poderes_arcanos/ModItems.java").read_text(encoding="utf-8")
    assert 'BLOCKS.registerSimpleBlock("lamp_block"' in items_java and ".lightLevel(state -> 15)" in items_java
    assert "output.accept(LAMP_BLOCK_ITEM.get());" in items_java
    lang = json.loads((res / "assets/poderes_arcanos/lang/pt_br.json").read_text(encoding="utf-8"))
    assert lang["block.poderes_arcanos.lamp_block"] == "Lâmpada"


def test_block_ids_cannot_clash_with_items():
    with pytest.raises(ValueError, match="bloco"):
        nf.normalize_blocks([{"id": "fire_wand", "name": "x"}], "m", {"fire_wand"})
    assert nf.normalize_blocks([], "m", set()) == []


def _fake_build(tmp_path):
    _create(tmp_path)
    libs = tmp_path / "mod/build/libs"
    libs.mkdir(parents=True)
    (libs / "poderes_arcanos-1.0.0.jar").write_bytes(b"jar-real")
    (libs / "poderes_arcanos-1.0.0-sources.jar").write_bytes(b"src")


def test_install_copies_jar_into_mods_without_deleting(tmp_path, monkeypatch):
    _fake_build(tmp_path)
    game = tmp_path / ".minecraft"
    (game / "mods").mkdir(parents=True)
    (game / "mods" / "outro_mod.jar").write_bytes(b"outro")
    (game / "versions" / "neoforge-26.3.0.95").mkdir(parents=True)
    monkeypatch.setattr(nf, "minecraft_dir", lambda: game)
    result = nf.install_jar(str(tmp_path / "mod"))
    assert result["ok"] and result["neoforge_installed"]
    assert (game / "mods/poderes_arcanos-1.0.0.jar").read_bytes() == b"jar-real"
    assert (game / "mods/outro_mod.jar").read_bytes() == b"outro"
    again = nf.install_jar(str(tmp_path / "mod"))
    assert again["ok"] is False and "overwrite" in again["message"]


def test_install_warns_without_neoforge_and_refuses_odd_folders(tmp_path, monkeypatch):
    _fake_build(tmp_path)
    monkeypatch.setattr(nf, "minecraft_dir", lambda: tmp_path / ".minecraft")
    result = nf.install_jar(str(tmp_path / "mod"))
    assert result["ok"] and not result["neoforge_installed"] and "NeoForge" in result["message"]
    assert nf.install_jar(str(tmp_path / "mod"), mods_dir=str(tmp_path / "Windows"))["ok"] is False


def test_install_requires_build_and_confirmation(tmp_path):
    _create(tmp_path)
    assert "action=build" in nf.install_jar(str(tmp_path / "mod"))["message"]
    assert minecraft_studio({"action": "install", "project_path": str(tmp_path / "mod")})["requires_confirmation"]
