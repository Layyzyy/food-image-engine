from io import BytesIO
from PIL import Image
import pytest
from sqlalchemy import func, select

from app.cli import upgrade
from app.config import ROOT
from app.database.connection import make_engine, make_sessions
from app.database.models import Food, FoodImage, ImageAsset
from app.services.catalog.master import seed_starter
from app.services.generation.adapter import ComfyUIAdapter, GeneratedImage, GenerationRequest
from app.services.generation.benchmark import (
    initial_manifest, inspect_image, output_path, pending_existing_image, persist_image,
)
from app.services.generation.prompts import food_prompts


@pytest.fixture
def sessions(tmp_path):
    database = tmp_path / "benchmark.sqlite3"
    upgrade(database)
    engine = make_engine(database)
    factory = make_sessions(engine)
    with factory.begin() as session:
        seed_starter(session, ROOT / "datasets/starter_foods.csv")
    yield factory
    engine.dispose()


def test_workflow_is_local_and_single_image():
    adapter = ComfyUIAdapter("http://127.0.0.1:8188")
    request = GenerationRequest("positive", "negative", 12345, 1024, 1024, 20, 6.0, "trial/dosa")
    workflow = adapter.prepare(request)
    assert workflow["1"]["inputs"]["ckpt_name"] == "sd_xl_base_1.0.safetensors"
    assert workflow["4"]["inputs"] == {"width": 1024, "height": 1024, "batch_size": 1}
    assert workflow["5"]["inputs"]["seed"] == 12345
    assert workflow["2"]["inputs"]["text"] == "positive"
    assert workflow["7"]["inputs"]["filename_prefix"] == "trial/dosa"
    with pytest.raises(ValueError):
        ComfyUIAdapter("https://example.com")


def test_dietary_prompt(sessions):
    with sessions() as session:
        dosa = session.scalar(select(Food).where(Food.normalized_name == "masala dosa"))
        good, negative = food_prompts(dosa)
        assert "potato" in good
        assert "chicken" in negative
        chicken = session.scalar(select(Food).where(Food.normalized_name == "chicken biryani"))
        good, negative = food_prompts(chicken)
        assert "chicken" in good.lower()
        assert "chicken" not in negative
        unknown = session.scalar(select(Food).where(Food.dietary_type == "Unknown"))
        with pytest.raises(ValueError, match="Review"):
            food_prompts(unknown)


def test_manifest_budget_and_idempotent_registry(sessions, tmp_path):
    adapter = ComfyUIAdapter("http://127.0.0.1:8188")
    manifest = initial_manifest(
        sessions, adapter, {"model_id": "fixture"},
        {"system": {"comfyui_version": "fixture", "pytorch_version": "fixture"}, "devices": [{"type": "mps"}]},
        1024, 20,
    )
    cases = manifest["cases"]
    assert len(cases) == 10
    assert len({case["request"]["seed"] for case in cases}) == 10
    assert len({case["request_id"] for case in cases}) == 10
    case = cases[0]
    assert pending_existing_image(sessions, case) is None
    # A file fixture tests persistence only. No image inference or upload is simulated as success.
    path = tmp_path / "fixture.png"
    path.write_bytes(b"fixture")
    persist_image(sessions, case, path, "a" * 64, {"passed": True})
    persist_image(sessions, case, path, "a" * 64, {"passed": True})
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(FoodImage)) == 1
        asset = session.scalar(select(ImageAsset))
        image = session.scalar(select(FoodImage))
        assert image.approval_status == "pending_review"
        assert not image.is_active
        assert asset.upload_status == "pending"
        assert asset.google_drive_file_id is None
    other_case = {**case, "image_id": "different-image"}
    assert pending_existing_image(sessions, other_case) == case["image_id"]


def test_output_path_validation(tmp_path):
    case = {"request": {"output_prefix": "trial/dosa"}}
    assert output_path(tmp_path, GeneratedImage("dosa_00001_.png", "trial", "output"), case) == (
        tmp_path / "trial/dosa_00001_.png"
    )
    with pytest.raises(ValueError):
        output_path(tmp_path, GeneratedImage("../dosa_00001_.png", "trial", "output"), case)
    with pytest.raises(ValueError):
        output_path(tmp_path, GeneratedImage("dosa_00001_.png", "another", "output"), case)


def test_technical_png_checks():
    case = {"request": {"width": 64, "height": 64}}
    image = Image.new("RGB", (64, 64), "black")
    image.paste("orange", (0, 0, 32, 64))
    buffer = BytesIO()
    image.save(buffer, "PNG")
    assert inspect_image(buffer.getvalue(), case)["passed"]
    assert not inspect_image(b"corrupt image", case)["passed"]
    empty = BytesIO()
    Image.new("RGB", (64, 64), "white").save(empty, "PNG")
    assert not inspect_image(empty.getvalue(), case)["passed"]


def test_comfy_history_parsing(monkeypatch):
    adapter = ComfyUIAdapter("http://127.0.0.1:8188")
    entry = {
        "job": {
            "status": {"status_str": "success", "completed": True, "messages": [
                ["execution_start", {"timestamp": 1000}],
                ["execution_success", {"timestamp": 42000}],
            ]},
            "outputs": {"7": {"images": [{"filename": "dosa_00001_.png", "subfolder": "trial", "type": "output"}]}},
        },
    }
    monkeypatch.setattr(adapter, "_request", lambda path: entry)
    result = adapter.result("job")
    assert result.duration_seconds == 41.0
    assert len(result.images) == 1
    assert result.error is None
