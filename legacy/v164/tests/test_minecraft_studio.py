import json
from pathlib import Path
from actions.minecraft_studio import minecraft_studio

def test_status_lists_minecraft_features():
    r=minecraft_studio({'action':'status'})
    assert r['ok'] and 'model_3d' in r['features'] and 'powers' in r['features']

def test_preview_does_not_create(tmp_path):
    root=tmp_path/'mc'
    r=minecraft_studio({'action':'preview','project_path':str(root),'project_name':'Rafael Magic','namespace':'rafael_magic','profile':'full'})
    assert r['preview_only'] and not root.exists()

def test_create_requires_confirmation(tmp_path):
    r=minecraft_studio({'action':'create','project_path':str(tmp_path/'mc'),'profile':'full'})
    assert r['ok'] is False and r['requires_confirmation'] is True

def test_create_generates_mod_assets_and_datapack(tmp_path):
    root=tmp_path/'mc'
    r=minecraft_studio({'action':'create','project_path':str(root),'project_name':'Rafael Magic','namespace':'rafael_magic','profile':'full','confirmed':True})
    assert r['ok'] and r['created_count'] > 10
    assert (root/'models/source/rafael_magic_core.obj').is_file()
    assert (root/'models/source/rafael_magic_core_blender.py').is_file()
    assert (root/'datapack/data/rafael_magic/function/powers/fire_burst.mcfunction').is_file()
    assert (root/'fabric/src/main/java/com/rafael/rafael_magic/RafaelMagicMod.java').is_file()
    assert (root/'neoforge/build.gradle').is_file()  # profile full inclui o projeto NeoForge compilável
    manifest=json.loads((root/'rafael_minecraft_manifest.json').read_text(encoding='utf-8'))
    assert 'npc' in manifest['features'] and 'structures' in manifest['features']

def test_validate_detects_missing(tmp_path):
    root=tmp_path/'mc'
    minecraft_studio({'action':'create','project_path':str(root),'namespace':'r','profile':'datapack','confirmed':True})
    target=root/'datapack/data/r/function/load.mcfunction'; target.unlink()
    r=minecraft_studio({'action':'validate','project_path':str(root)})
    assert r['ok'] is False and r['missing']
