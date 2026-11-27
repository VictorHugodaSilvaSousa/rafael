from config_helpers import runtime_source
from pathlib import Path

import pytest

from actions import media_pipeline


def test_create_image_is_local_and_analyzable(tmp_path: Path):
    output = tmp_path / "arte.png"
    result = media_pipeline.create_image(
        prompt="dragão azul em uma cidade futurista",
        output_path=str(output),
        width=640,
        height=360,
        title="Rafael",
        subtitle="Modo local",
    )
    assert result["ok"] is True
    assert result["mode"] == "local"
    assert output.exists() and output.stat().st_size > 0
    analyzed = media_pipeline.analyze_media(str(output))
    assert analyzed["ok"] is True
    assert analyzed["kind"] == "image"
    assert analyzed["width"] == 640
    assert analyzed["height"] == 360


def test_create_image_rejects_unsafe_extension_and_protected_overwrite(tmp_path: Path):
    unsupported = media_pipeline.create_image("teste", str(tmp_path / "arte.exe"))
    assert unsupported["ok"] is False
    output = tmp_path / "arte.png"
    assert media_pipeline.create_image("primeira", str(output))["ok"] is True
    blocked = media_pipeline.create_image("segunda", str(output), overwrite=True, confirmed=False)
    assert blocked["ok"] is False
    assert "confirmed=true" in blocked["message"]
    replaced = media_pipeline.create_image("segunda", str(output), overwrite=True, confirmed=True)
    assert replaced["ok"] is True


@pytest.mark.skipif(media_pipeline.cv2 is None, reason="OpenCV não instalado no perfil atual")
def test_create_video_from_local_images_and_analyze(tmp_path: Path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"
    assert media_pipeline.create_image("primeiro quadro", str(first), 320, 240)["ok"] is True
    assert media_pipeline.create_image("segundo quadro", str(second), 320, 240)["ok"] is True
    output = tmp_path / "video.mp4"
    result = media_pipeline.create_video(
        prompt="slideshow de teste",
        output_path=str(output),
        image_paths=[str(first), str(second)],
        seconds=1,
        fps=6,
        width=320,
        height=240,
    )
    assert result["ok"] is True, result
    assert result["frames"] == 6
    assert output.exists() and output.stat().st_size > 0
    analyzed = media_pipeline.analyze_media(str(output), sample_seconds=0.5)
    assert analyzed["ok"] is True
    assert analyzed["kind"] == "video"
    assert analyzed["width"] == 320
    assert analyzed["height"] == 240
    assert analyzed["frame_count"] >= 1


@pytest.mark.skipif(media_pipeline.cv2 is None, reason="OpenCV não instalado no perfil atual")
def test_create_video_can_generate_a_local_fallback_frame(tmp_path: Path):
    output = tmp_path / "fallback.avi"
    result = media_pipeline.create_video(
        prompt="paisagem noturna local",
        output_path=str(output),
        seconds=1,
        fps=6,
        width=320,
        height=240,
    )
    assert result["ok"] is True, result
    assert result["source_count"] == 1
    assert output.exists() and output.stat().st_size > 0


def test_create_video_rejects_missing_input_image(tmp_path: Path):
    result = media_pipeline.create_video(
        prompt="teste",
        output_path=str(tmp_path / "video.mp4"),
        image_paths=[str(tmp_path / "nao_existe.png")],
    )
    if media_pipeline.cv2 is None:
        assert result["ok"] is False
        assert "OpenCV" in result["message"]
    else:
        assert result["ok"] is False
        assert "inválida" in result["message"]


def test_media_tools_catalog_and_dispatcher_expose_creation_actions():
    main_path = Path(__file__).resolve().parents[1] / "main.py"
    text = runtime_source(main_path.parent)
    assert '"name": "media_tools"' in text
    assert "create_image" in text
    assert "create_video" in text
    assert 'elif name == "media_tools"' in text
    assert "confirmed=true" in text


def test_media_pipeline_has_no_code_execution_or_shell_calls():
    source = Path(media_pipeline.__file__).read_text(encoding="utf-8")
    assert "shell=True" not in source
    assert "os.system(" not in source
    assert "subprocess." not in source
    assert "eval(" not in source
