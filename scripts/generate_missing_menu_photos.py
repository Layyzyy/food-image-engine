"""Resume local SDXL draft generation for menu rows without listed photos."""

import argparse
from collections import Counter
from dataclasses import asdict
import fcntl
import json
from pathlib import Path
import re
import subprocess
from uuid import uuid4

from sqlalchemy import text

from app.config import ROOT, Settings
from app.database.connection import make_engine, make_sessions
from app.database.models import Food
from app.services.catalog.master import identity_index
from app.services.generation.adapter import ComfyUIAdapter, GenerationRequest
from app.services.generation.benchmark import (
    CHECKPOINT, TERMINAL_STATES, atomic_json, digest_file, now, register_model, run_case,
)
from app.services.generation.prompts import BASE_NEGATIVE, food_prompts
from app.services.normalization.names import normalize_name
from edit_menu_photos import read_csv


DIETARY_LABELS = {"veg": "Vegetarian", "egg": "Egg", "non-veg": "Non-vegetarian"}
STYLED_SCENE = (
    "Editorial food photography on a finely textured matte stone tabletop, soft side "
    "window light, slightly folded natural linen at the outer edge and a subtle scattering "
    "of appropriate whole spices or herbs in the far corners. The named dish stays centered, "
    "its plate clearly separate from the backdrop props."
)


def style_pending_cases(manifest: dict) -> None:
    for case in manifest["cases"]:
        if case["status"] != "pending" or case.get("scene") == "styled":
            continue
        request = case["request"]
        positive = request["positive_prompt"]
        for phrase in ("warm neutral stone background, ", "warm neutral beige background, "):
            positive = positive.replace(phrase, "")
        positive = f"{positive}. {STYLED_SCENE}"
        request["positive_prompt"] = positive
        case["workflow"]["2"]["inputs"]["text"] = positive
        case["scene"] = "styled"


def create_cases(rows, sessions, adapter, name, resolution, steps):
    cases = []
    with sessions.begin() as session:
        session.execute(text("BEGIN IMMEDIATE"))
        catalog = identity_index(session)
        for number, row in enumerate(rows, 1):
            food_name = row["food_name"]
            key = normalize_name(food_name)
            category = row["category"]
            dietary_type = DIETARY_LABELS[row["dietary_label"]]
            found = catalog.get(key)
            food = found[0] if found else None
            if food is not None and food.dietary_type not in {dietary_type, "Unknown"}:
                cases.append({
                    "food_name": food_name, "category": category, "status": "identity_review_required",
                    "reason": "Menu and master dietary labels disagree",
                })
                continue
            if food is None:
                food = Food(
                    canonical_name=food_name, display_name=food_name, normalized_name=key,
                    category=category, dietary_type=dietary_type,
                    source="imported_unverified", needs_review=True,
                )
                session.add(food)
                session.flush()
                catalog[key] = (food, "canonical")
            if food.needs_review or food.dietary_type == "Unknown":
                positive = (
                    f"{food_name}, {dietary_type.lower()} Indian restaurant dish, {category.lower()}, "
                    "professional realistic food photography, natural texture, believable serving, "
                    "simple unbranded plate, warm neutral stone background, soft studio light, "
                    "centered composition, only the named food"
                )
                negative = BASE_NEGATIVE
                if dietary_type in {"Vegetarian", "Egg"}:
                    negative += ", meat, chicken, fish, seafood"
                if dietary_type == "Vegetarian":
                    negative += ", egg"
            else:
                positive, negative = food_prompts(food)
            slug = re.sub(r"[^a-z0-9]+", "_", key).strip("_")[:85]
            request = GenerationRequest(
                positive_prompt=positive, negative_prompt=negative, seed=2026122800 + number,
                width=resolution, height=resolution, steps=steps, guidance_scale=6.0,
                output_prefix=f"{name}/{number:03d}_{slug}",
            )
            cases.append({
                "number": number, "food_name": food_name, "food_id": food.food_id,
                "category": category, "menu_dietary_type": dietary_type,
                "image_id": str(uuid4()), "request_id": str(uuid4()),
                "request": asdict(request),
                "workflow": adapter.prepare(request), "status": "pending",
                "memory_samples": 0, "peak_process_rss_bytes": None, "minimum_system_available_bytes": None,
                "attempts": [],
            })
    return cases


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menu", type=Path)
    parser.add_argument("--resolution", type=int, default=640)
    parser.add_argument("--steps", type=int, default=14)
    parser.add_argument("--styled", action="store_true", help="Use textured tabletop settings for pending drafts")
    args = parser.parse_args()
    if args.resolution not in range(512, 1025, 8) or args.steps not in range(1, 41):
        parser.error("Use a resolution of 512–1024 divisible by 8, and 1–40 sampling steps")
    rows = read_csv(args.menu)
    if any(row["photo_indicator"] not in {"present", "absent"} or row["dietary_label"] not in DIETARY_LABELS for row in rows):
        parser.error("The menu requires a known photo indicator and dietary label for each item")
    missing = [row for row in rows if row["photo_indicator"] == "absent"]
    if not missing:
        print("All menu items have a listed photo.")
        return
    settings = Settings.load()
    name = re.sub(r"[^a-z0-9]+", "_", args.menu.stem.casefold()).strip("_") + "_generated"
    manifest_path = ROOT / "logs" / f"{name}.json"
    adapter = ComfyUIAdapter(settings.comfyui_url)
    if adapter.system_stats()["devices"][0]["type"] != "mps" or CHECKPOINT not in adapter.checkpoints():
        parser.error("The verified local SDXL checkpoint and Apple GPU must be available")
    revision = subprocess.check_output(["git", "-C", str(ROOT / ".comfyui"), "rev-parse", "HEAD"], text=True).strip()
    database = make_engine(settings.database_path)
    sessions = make_sessions(database)
    configuration = {"resolution": args.resolution, "steps": args.steps}
    menu_checksum = digest_file(args.menu)
    try:
        with manifest_path.with_suffix(".lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            model = register_model(sessions, ROOT / ".comfyui/models/checkpoints" / CHECKPOINT, revision)
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest["configuration"] != configuration or manifest["menu_sha256"] != menu_checksum:
                    raise ValueError("Resume with the same menu export and generation settings")
            else:
                manifest = {
                    "run_name": name, "created_at": now(), "menu_sha256": menu_checksum,
                    "menu_rows": len(rows), "configuration": configuration, "model": model,
                    "cases": create_cases(missing, sessions, adapter, name, args.resolution, args.steps),
                }
            if args.styled:
                style_pending_cases(manifest)
            atomic_json(manifest_path, manifest)
            for case in manifest["cases"]:
                if case["status"] in TERMINAL_STATES | {"identity_review_required", "failed"}:
                    continue
                try:
                    run_case(sessions, adapter, case, settings, manifest, manifest_path, None)
                except RuntimeError:
                    if case["status"] != "failed":
                        raise
                    print(f"Failed: {case['food_name']} — {case['error']}", flush=True)
            manifest.setdefault("completed_at", now())
            atomic_json(manifest_path, manifest)
            print(dict(Counter(case["status"] for case in manifest["cases"])), flush=True)
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
