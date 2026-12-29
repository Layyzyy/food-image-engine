"""Controlled ten-dish SDXL proof of concept with resumable provenance."""

from dataclasses import asdict
from datetime import datetime, timezone
import csv
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import time
from uuid import uuid4

from PIL import Image, ImageStat
from sqlalchemy import func, select, text

from app.config import ROOT, Settings
from app.database.connection import make_engine, make_sessions
from app.database.models import Food, FoodImage, ImageAsset, ModelRegistry
from app.services.generation.adapter import ComfyUIAdapter, GeneratedImage, GenerationRequest
from app.services.generation.prompts import food_prompts
from app.services.normalization.names import normalize_name


MODEL_NAME = "SDXL 1.0 Base"
MODEL_VERSION = "3506b228e6ab1717a22b9501ce32a2e9ebbd9ad5"
MODEL_LICENCE = "CreativeML Open RAIL++-M"
CHECKPOINT = "sd_xl_base_1.0.safetensors"
CHECKPOINT_SHA256 = "31e35c80fc4829d14f90153f4c74cd59c90b779f6afe05a74cd6120b893f7e5b"
MODEL_SOURCE = f"https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/resolve/{MODEL_VERSION}/{CHECKPOINT}"
RUN_NAME = "sdxl_base_initial_10"
MAX_CASES = 10
POLL_SECONDS = 3
MAX_CASE_SECONDS = 1200
RESERVED_OUTPUT_BYTES = 8 * 1024 * 1024
TERMINAL_STATES = {"generated", "validation_failed", "skipped_existing"}


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)


def register_model(sessions, path: Path, engine_revision: str) -> dict:
    if not path.is_file() or digest_file(path) != CHECKPOINT_SHA256:
        raise ValueError("The approved SDXL checkpoint is missing or its SHA-256 differs")
    values = {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "model_licence": MODEL_LICENCE,
        "source_url": MODEL_SOURCE,
        "checkpoint_filename": CHECKPOINT,
        "checkpoint_sha256": CHECKPOINT_SHA256,
        "local_checkpoint_path": str(path.resolve()),
        "file_size": path.stat().st_size,
        "engine_name": "ComfyUI",
        "engine_revision": engine_revision,
    }
    with sessions.begin() as session:
        session.execute(text("BEGIN IMMEDIATE"))
        existing = session.scalar(select(ModelRegistry).where(ModelRegistry.checkpoint_sha256 == CHECKPOINT_SHA256))
        if existing is None:
            existing = ModelRegistry(**values)
            session.add(existing)
            session.flush()
        else:
            existing.local_checkpoint_path = values["local_checkpoint_path"]
            existing.engine_revision = engine_revision
        return {"model_id": existing.model_id, **values}


def initial_manifest(sessions, adapter: ComfyUIAdapter, model: dict, system: dict, resolution: int, steps: int) -> dict:
    with (ROOT / "datasets/benchmark_foods.csv").open(encoding="utf-8", newline="") as file:
        names = [row["food_name"] for row in csv.DictReader(file)]
    if len(names) != MAX_CASES or len(set(names)) != MAX_CASES:
        raise ValueError("The approved benchmark must contain ten distinct food names")
    cases = []
    with sessions() as session:
        for number, name in enumerate(names, 1):
            food = session.scalar(select(Food).where(Food.normalized_name == normalize_name(name)))
            if food is None or food.needs_review:
                raise ValueError(f"Benchmark food is missing or needs review: {name}")
            positive, negative = food_prompts(food)
            slug = re.sub(r"[^a-z0-9]+", "_", food.canonical_name.lower()).strip("_")
            request = GenerationRequest(
                positive_prompt=positive, negative_prompt=negative, seed=2026122300 + number,
                width=resolution, height=resolution, steps=steps, guidance_scale=6.0,
                output_prefix=f"{RUN_NAME}/{slug}",
            )
            cases.append({
                "number": number,
                "food_id": food.food_id,
                "food_name": food.canonical_name,
                "image_id": str(uuid4()),
                "request_id": str(uuid4()),
                "request": asdict(request),
                "workflow": adapter.prepare(request),
                "status": "pending",
                "memory_samples": 0,
                "peak_process_rss_bytes": None,
                "minimum_system_available_bytes": None,
                "attempts": [],
            })
    return {
        "run_name": RUN_NAME,
        "created_at": now(),
        "model": model,
        "engine": {
            "comfyui_version": system["system"]["comfyui_version"],
            "pytorch_version": system["system"]["pytorch_version"],
            "device": system["devices"][0]["type"],
        },
        "configuration": {"resolution": resolution, "steps": steps, "sampler": "dpmpp_2m", "scheduler": "karras", "cfg": 6.0},
        "cases": cases,
    }


def staging_usage(root: Path) -> int:
    return sum(path.stat().st_size for path in root.rglob("*") if path.is_file() and not path.is_symlink())


def check_staging(settings: Settings) -> None:
    if staging_usage(settings.staging_path) + RESERVED_OUTPUT_BYTES > settings.temp_limit_mb * 1024 * 1024:
        raise RuntimeError("Temporary staging limit reached. Preserve pending files and resume after storage is available.")


def memory_sample(case: dict, adapter: ComfyUIAdapter, pid: int | None) -> None:
    if pid:
        result = subprocess.run(
            ["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, check=False,
        )
        if result.returncode == 0 and result.stdout.strip().isdigit():
            rss = int(result.stdout.strip()) * 1024
            case["peak_process_rss_bytes"] = max(case["peak_process_rss_bytes"] or 0, rss)
    try:
        available = int(adapter.system_stats()["system"]["ram_free"])
        previous = case["minimum_system_available_bytes"]
        case["minimum_system_available_bytes"] = available if previous is None else min(previous, available)
        case["memory_samples"] += 1
    except (OSError, RuntimeError, ValueError, KeyError):
        pass


def output_path(output_root: Path, image: GeneratedImage, case: dict) -> Path:
    if image.file_type != "output" or Path(image.filename).name != image.filename:
        raise ValueError("Unexpected ComfyUI output reference")
    expected = Path(case["request"]["output_prefix"])
    if image.subfolder != str(expected.parent) or not image.filename.startswith(expected.name + "_"):
        raise ValueError("ComfyUI output does not belong to this benchmark case")
    path = (output_root / image.subfolder / image.filename).resolve()
    if not path.is_relative_to(output_root.resolve()) or path.suffix.lower() != ".png":
        raise ValueError("ComfyUI output escaped the managed benchmark directory")
    return path


def inspect_image(content: bytes, case: dict) -> dict:
    try:
        with Image.open(BytesIO(content)) as image:
            expected = (case["request"]["width"], case["request"]["height"])
            dimensions = image.size
            if image.format != "PNG" or dimensions != expected:
                raise ValueError(f"Expected PNG with dimensions {expected}, received {image.format} {dimensions}")
            image.verify()
        with Image.open(BytesIO(content)) as image:
            brightness = ImageStat.Stat(image.convert("L"))
            mean = brightness.mean[0]
            deviation = brightness.stddev[0]
        good = 5 < mean < 250 and deviation > 2
        return {
            "passed": good,
            "format": "PNG",
            "width": dimensions[0],
            "height": dimensions[1],
            "luminance_mean": round(mean, 2),
            "luminance_stddev": round(deviation, 2),
            "error": None if good else "Image appears blank or extremely dark/bright",
        }
    except (OSError, ValueError) as exc:
        return {"passed": False, "error": str(exc)}


def recovered_image(output_root: Path, case: dict) -> GeneratedImage | None:
    """Recover an owned PNG only when its embedded workflow matches this request."""
    prefix = Path(case["request"]["output_prefix"])
    directory = output_root / prefix.parent
    candidates = list(directory.glob(prefix.name + "_*.png"))
    if len(candidates) > 1:
        raise RuntimeError(f"Multiple outputs found for {case['food_name']}; resolve before continuing")
    if not candidates:
        return None
    path = candidates[0]
    with Image.open(path) as image:
        embedded = json.loads(image.info.get("prompt", "{}"))
    if embedded != case["workflow"]:
        raise RuntimeError(f"Existing image for {case['food_name']} has a different workflow")
    return GeneratedImage(path.name, str(prefix.parent), "output")


def pending_existing_image(sessions, case: dict) -> str | None:
    with sessions() as session:
        return session.scalar(
            select(FoodImage.image_id).where(
                FoodImage.food_id == case["food_id"],
                FoodImage.image_id != case["image_id"],
                FoodImage.image_source.in_(("ai_generated", "licensed_photo")),
                FoodImage.approval_status != "rejected",
            ).limit(1)
        )


def persist_image(sessions, case: dict, path: Path, checksum: str, details: dict) -> None:
    with sessions.begin() as session:
        session.execute(text("BEGIN IMMEDIATE"))
        image = session.get(FoodImage, case["image_id"])
        if image is not None:
            asset = session.scalar(select(ImageAsset).where(
                ImageAsset.image_id == image.image_id, ImageAsset.variant == "original",
            ))
            if image.food_id != case["food_id"] or asset is None or asset.checksum != checksum:
                raise ValueError("Stored benchmark image does not match the generated output")
            return
        existing = session.scalar(select(FoodImage.image_id).where(
            FoodImage.food_id == case["food_id"],
            FoodImage.image_source.in_(("ai_generated", "licensed_photo")),
            FoodImage.approval_status != "rejected",
        ).limit(1))
        if existing:
            raise RuntimeError("Another master image exists. Keep this output staged for manual reconciliation.")
        version = session.scalar(select(func.max(FoodImage.version)).where(FoodImage.food_id == case["food_id"])) or 0
        image = FoodImage(
            image_id=case["image_id"], food_id=case["food_id"], version=version + 1,
            image_source="ai_generated", model_name=MODEL_NAME, model_version=MODEL_VERSION,
            model_licence=MODEL_LICENCE, image_licence="Generated under the SDXL model terms",
            generation_prompt=case["request"]["positive_prompt"],
            negative_prompt=case["request"]["negative_prompt"], generation_seed=str(case["request"]["seed"]),
            workflow_json=json.dumps(case["workflow"], ensure_ascii=False),
            generation_status="generated" if details["passed"] else "validation_failed",
            approval_status="pending_review", is_active=False,
        )
        session.add(image)
        session.flush()
        session.add(ImageAsset(
            image_id=image.image_id, variant="original", image_filename=path.name,
            local_image_path=str(path), file_size=path.stat().st_size, checksum=checksum,
            upload_status="pending",
        ))


def finish_case(sessions, adapter: ComfyUIAdapter, case: dict, output_root: Path,
                image: GeneratedImage, generation_seconds: float | None) -> None:
    path = output_path(output_root, image, case)
    content = adapter.retrieve(image)
    checksum = hashlib.sha256(content).hexdigest()
    if not path.is_file() or digest_file(path) != checksum:
        raise RuntimeError("The API-retrieved image differs from the managed local output")
    details = inspect_image(content, case)
    persist_image(sessions, case, path, checksum, details)
    case.update(
        status="generated" if details["passed"] else "validation_failed",
        completed_at=now(), path=str(path), filename=path.name, sha256=checksum,
        file_size=len(content), technical_check=details, generation_seconds=generation_seconds,
        approval_status="pending_review", upload_status="pending",
    )


def wait_for_case(sessions, adapter: ComfyUIAdapter, case: dict, settings: Settings,
                  manifest: dict, manifest_path: Path, pid: int | None) -> None:
    output_root = settings.staging_path / "comfy-output"
    deadline = time.monotonic() + MAX_CASE_SECONDS
    missing_polls = 0
    while time.monotonic() < deadline:
        result = adapter.result(case["request_id"])
        memory_sample(case, adapter, pid)
        if result is not None:
            if result.error:
                case.update(status="failed", error=result.error, generation_seconds=result.duration_seconds, completed_at=now())
                atomic_json(manifest_path, manifest)
                raise RuntimeError(f"{case['food_name']}: {result.error}")
            if len(result.images) != 1:
                raise RuntimeError(f"Expected one output, received {len(result.images)}")
            finish_case(sessions, adapter, case, output_root, result.images[0], result.duration_seconds)
            return
        if case["request_id"] in adapter.queued_ids():
            missing_polls = 0
        else:
            missing_polls += 1
            if missing_polls >= 3:
                image = recovered_image(output_root, case)
                if image is None:
                    raise RuntimeError("Submitted request is missing from ComfyUI; investigate before retrying to prevent duplicates")
                finish_case(sessions, adapter, case, output_root, image, None)
                return
        atomic_json(manifest_path, manifest)
        time.sleep(POLL_SECONDS)
    raise TimeoutError("Generation is still outstanding. Resume the same benchmark; do not submit another request.")


def run_case(sessions, adapter: ComfyUIAdapter, case: dict, settings: Settings,
             manifest: dict, path: Path, server_pid: int | None) -> None:
    if case["status"] == "pending":
        existing_id = pending_existing_image(sessions, case)
        if existing_id:
            case.update(status="skipped_existing", existing_image_id=existing_id)
            atomic_json(path, manifest)
            return
        if adapter.queued_ids():
            raise RuntimeError("The local ComfyUI queue is busy; wait before beginning a new benchmark request")
        check_staging(settings)
        started_at = now()
        case["attempts"].append({"request_id": case["request_id"], "started_at": started_at})
        case.update(status="submitting", started_at=started_at)
        atomic_json(path, manifest)
        adapter.submit(case["workflow"], case["request_id"])
        case["status"] = "submitted"
        atomic_json(path, manifest)
    print(f"Generating {case['number']}/{len(manifest['cases'])}: {case['food_name']} ({case['request_id']})", flush=True)
    wait_for_case(sessions, adapter, case, settings, manifest, path, server_pid)
    atomic_json(path, manifest)
    print(
        f"{case['status']}: {case['food_name']} | {case['generation_seconds']} seconds | {case['file_size']} bytes",
        flush=True,
    )


def run_benchmark(settings: Settings, *, resolution: int, steps: int, server_pid: int | None) -> dict:
    if resolution < 512 or resolution > 1024 or resolution % 8 or steps < 1 or steps > 40:
        raise ValueError("Use a square 512–1024 resolution divisible by 8, and 1–40 steps")
    checkpoint_path = ROOT / ".comfyui/models/checkpoints" / CHECKPOINT
    adapter = ComfyUIAdapter(settings.comfyui_url)
    environment = adapter.system_stats()
    if environment["devices"][0]["type"] != "mps":
        raise RuntimeError("The benchmark must run on the Apple MPS device")
    if CHECKPOINT not in adapter.checkpoints():
        raise RuntimeError("ComfyUI has not detected the approved SDXL checkpoint")
    engine_revision = subprocess.check_output(["git", "-C", str(ROOT / ".comfyui"), "rev-parse", "HEAD"], text=True).strip()
    manifest_path = ROOT / "logs" / f"{RUN_NAME}.json"
    manifest_path.parent.mkdir(exist_ok=True)
    with (manifest_path.parent / f"{RUN_NAME}.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        engine = make_engine(settings.database_path)
        try:
            sessions = make_sessions(engine)
            model = register_model(sessions, checkpoint_path, engine_revision)
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest["configuration"]["resolution"] != resolution or manifest["configuration"]["steps"] != steps:
                    raise ValueError("Resume using the saved benchmark configuration")
                if manifest["run_name"] != RUN_NAME or len(manifest["cases"]) != MAX_CASES:
                    raise ValueError("The saved benchmark does not match the approved ten-case run")
            else:
                manifest = initial_manifest(sessions, adapter, model, environment, resolution, steps)
                atomic_json(manifest_path, manifest)
            for case in manifest["cases"]:
                if case["status"] in TERMINAL_STATES:
                    continue
                if case["status"] == "failed":
                    raise RuntimeError(f"Inspect the recorded failed benchmark attempt: {case['food_name']}")
                run_case(sessions, adapter, case, settings, manifest, manifest_path, server_pid)
            manifest.setdefault("completed_at", now())
            atomic_json(manifest_path, manifest)
            return manifest
        finally:
            engine.dispose()
