"""Summarize actual benchmark outputs and create a local visual review sheet."""

import csv
import json
from pathlib import Path
from statistics import mean, median

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.config import ROOT, Settings
from app.services.generation.benchmark import RUN_NAME, atomic_json, digest_file


def build_contact_sheet(cases: list[dict], destination: Path) -> None:
    tile = 325
    margin = 18
    label_height = 46
    columns = 5
    rows = (len(cases) + columns - 1) // columns
    sheet = Image.new(
        "RGB",
        (columns * (tile + margin) + margin, rows * (tile + margin + label_height) + margin),
        "#f4f1ec",
    )
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 18)
    except OSError:
        font = ImageFont.load_default(size=18)
    for index, case in enumerate(cases):
        x = margin + index % columns * (tile + margin)
        y = margin + index // columns * (tile + margin + label_height)
        path = case.get("path")
        if path:
            with Image.open(path) as image:
                preview = ImageOps.contain(image.convert("RGB"), (tile, tile))
                sheet.paste(preview, (x + (tile - preview.width) // 2, y + (tile - preview.height) // 2))
        else:
            draw.rectangle((x, y, x + tile, y + tile), fill="#dfdbd3")
            draw.text((x + 18, y + tile // 2), case["status"], font=font, fill="#262626")
        draw.text((x, y + tile + 10), case["food_name"], font=font, fill="#171717")
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=90, optimize=True)


def main() -> None:
    settings = Settings.load()
    manifest_path = ROOT / "logs" / f"{RUN_NAME}.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases = manifest["cases"]
    for case in cases:
        if "path" in case:
            path = Path(case["path"])
            if not path.resolve().is_relative_to(settings.staging_path.resolve()) or digest_file(path) != case["sha256"]:
                raise ValueError(f"Benchmark output has changed: {case['food_name']}")
    outputs = [case for case in cases if "path" in case]
    times = [case["generation_seconds"] for case in outputs if case.get("generation_seconds") is not None]
    passed = sum(bool(case["technical_check"]["passed"]) for case in outputs)
    attempted = sum(bool(case["attempts"]) for case in cases)
    peak_values = [case["peak_process_rss_bytes"] for case in cases if case["peak_process_rss_bytes"] is not None]
    available_values = [case["minimum_system_available_bytes"] for case in cases if case["minimum_system_available_bytes"] is not None]
    summary = {
        "run_name": RUN_NAME,
        "cases": len(cases),
        "attempted_cases": attempted,
        "generated_outputs": len(outputs),
        "generation_success_rate": len(outputs) / attempted if attempted else None,
        "technical_checks_passed": passed,
        "average_generation_seconds": mean(times) if times else None,
        "median_generation_seconds": median(times) if times else None,
        "total_recorded_generation_seconds": sum(times),
        "peak_sampled_process_rss_bytes": max(peak_values) if peak_values else None,
        "minimum_sampled_system_available_bytes": min(available_values) if available_values else None,
        "total_original_bytes": sum(case["file_size"] for case in outputs),
        "approved_images": sum(case.get("approval_status") == "approved" for case in outputs),
        "configuration": manifest["configuration"],
    }
    fields = [
        "food_name", "status", "generation_seconds", "file_size", "peak_process_rss_bytes",
        "minimum_system_available_bytes", "memory_samples", "technical_pass", "approval_status", "upload_status",
        "filename", "sha256", "seed",
    ]
    metrics_path = ROOT / "logs" / f"{RUN_NAME}_metrics.csv"
    with metrics_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        for case in cases:
            row = {field: case.get(field) for field in fields}
            row["technical_pass"] = case.get("technical_check", {}).get("passed")
            row["seed"] = case["request"]["seed"]
            writer.writerow(row)
    atomic_json(ROOT / "logs" / f"{RUN_NAME}_summary.json", summary)
    build_contact_sheet(cases, settings.staging_path / "previews" / f"{RUN_NAME}.jpg")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
