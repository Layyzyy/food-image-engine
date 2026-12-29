"""Create reusable food-photography sets in local ComfyUI."""

import argparse
import json
from pathlib import Path
import time
from uuid import uuid4

from app.config import Settings
from app.services.generation.adapter import ComfyUIAdapter, GenerationRequest
from app.services.generation.benchmark import atomic_json, check_staging, inspect_image


SETS = {
    "spices": (
        "Warm matte sandstone with fine pores and natural mineral texture. Tiny clusters of "
        "whole cumin seeds and a single star anise tucked into the top left corner. "
        "Two small fresh coriander sprigs and a pinch of paprika at the bottom right edge."
    ),
    "herbs": (
        "Soft gray-green slate tabletop with subtle striations, a small fold of oatmeal linen "
        "along the upper right corner, two coriander sprigs and a few whole peppercorns "
        "barely entering from the lower left edge."
    ),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", choices=SETS, action="append")
    args = parser.parse_args()
    settings = Settings.load()
    adapter = ComfyUIAdapter(settings.comfyui_url)
    output = settings.staging_path / "backdrops"
    output.mkdir(parents=True, exist_ok=True)
    for index, (name, scene) in enumerate(SETS.items()):
        if args.style and name not in args.style:
            continue
        target = output / f"{name}.png"
        if target.exists():
            continue
        if adapter.queued_ids():
            raise RuntimeError("Wait for the active ComfyUI job to finish")
        check_staging(settings)
        positive = (
            "Top-down editorial food photography backdrop, square overhead flat lay, empty table set. "
            f"{scene} Large clear empty center, props stay at the outer corners. "
            "Natural diffused window light, gentle realistic shadows, contemporary Indian food styling."
        )
        negative = (
            "plate, bowl, main dish, cutlery, utensils, people, hands, writing, watermark, logo, "
            "large props, messy clutter, props in center, overhead decoration over center, shiny surface"
        )
        request = GenerationRequest(
            positive, negative, 1202839 + index, 768, 768, 18, 6.0, f"background_sets/{name}",
        )
        workflow = adapter.prepare(request)
        request_id = str(uuid4())
        print(f"Rendering backdrop {name}", flush=True)
        adapter.submit(workflow, request_id)
        deadline = time.monotonic() + 450
        while time.monotonic() < deadline:
            result = adapter.result(request_id)
            if result is None:
                time.sleep(2)
                continue
            if result.error or len(result.images) != 1:
                raise RuntimeError(result.error or "Expected exactly one backdrop")
            image = result.images[0]
            content = adapter.retrieve(image)
            validation = inspect_image(content, {"request": {"width": 768, "height": 768}})
            if not validation["passed"]:
                raise RuntimeError(f"Backdrop technical check failed: {validation}")
            target.write_bytes(content)
            atomic_json(target.with_suffix(".json"), {
                "workflow": workflow, "request_id": request_id,
                "generation_seconds": result.duration_seconds, "validation": validation,
            })
            print(json.dumps({"style": name, "file": str(target), "seconds": result.duration_seconds}), flush=True)
            break
        else:
            raise TimeoutError(f"Backdrop request still pending: {request_id}")


if __name__ == "__main__":
    main()
