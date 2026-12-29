"""Batch ComfyUI background edits from a verified browser photo bundle."""

import argparse
from collections import Counter
import csv
import fcntl
import json
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

from app.config import ROOT, Settings
from app.services.generation.benchmark import atomic_json, digest_file
from edit_reference_background import edit_photo


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menu", type=Path)
    parser.add_argument("photo_map", type=Path)
    parser.add_argument("browser_manifest", type=Path)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--backdrops", type=Path, help="Directory containing the approved spices.png and herbs.png sets")
    args = parser.parse_args()
    settings = Settings.load()
    photos = {row["food_name"]: row["source_filename"] for row in read_csv(args.photo_map)}
    expected = {row["food_name"] for row in read_csv(args.menu) if row["photo_indicator"] == "present"}
    if expected != photos.keys():
        parser.error("The photo map does not match the photo-bearing menu items")
    manifest = json.loads(args.browser_manifest.read_text(encoding="utf-8"))
    source = {Path(asset["path"]).name: asset for asset in manifest["assets"]}
    run = settings.staging_path / "restaurant_photos" / args.menu.stem
    run.mkdir(parents=True, exist_ok=True)
    report_path = run / ("styled_results.json" if args.backdrops else "edit_results.json")
    earlier_path = run / "edit_results.json"
    earlier = json.loads(earlier_path.read_text()) if args.backdrops and earlier_path.exists() else {}
    if args.backdrops and not all((args.backdrops / f"{name}.png").is_file() for name in ("spices", "herbs")):
        parser.error("The styled run requires both backdrop images")
    with (run / "edit.lock").open("a+") as lock, TemporaryDirectory() as temporary:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        results = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
        tool = Path(temporary) / "foreground_mask"
        subprocess.run(["swiftc", str(ROOT / "scripts/foreground_mask.swift"), "-o", str(tool)], check=True)
        for index, (name, filename) in enumerate(photos.items(), 1):
            if name in results and (results[name]["status"] == "pending_review" or not args.retry_failed):
                continue
            asset = source[filename]
            browser_copy = Path(asset["path"]).resolve()
            if not browser_copy.is_relative_to(args.browser_manifest.parent.resolve()):
                raise ValueError("Browser photo path is outside the authorized asset bundle")
            slug = re.sub(r"[^a-z0-9]+", "_", name.casefold()).strip("_")[:60] or "food"
            photo = run / f"{slug}{browser_copy.suffix}"
            if photo.exists():
                if digest_file(photo) != digest_file(browser_copy):
                    raise ValueError(f"Filename collision for {name}")
            else:
                shutil.copyfile(browser_copy, photo)
            before = earlier.get(name, {})
            mask = Path(before["mask_path"]) if before.get("mask_path") else None
            lower = name.casefold()
            herb_style = any(word in lower for word in ("raita", "curd", "salad", "soup", "kulcha", "naan", "roti", "paratha"))
            backdrop = args.backdrops / ("herbs.png" if herb_style else "spices.png") if args.backdrops else None
            try:
                result = edit_photo(
                    settings, photo, mask, "#eee8df", mask_tool=tool, backdrop=backdrop,
                    namespace="styled_menu_photos" if backdrop else "reference_edits",
                )
            except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as error:
                result = {"status": "mask_review_required", "error": str(error)}
            results[name] = {
                **result, "source_url": asset["url"], "local_source_path": str(photo),
                "review_note": before.get("review_note", ""),
            }
            atomic_json(report_path, results)
            print(f"{index}/{len(photos)} {result['status']} {name}", flush=True)
    print(dict(Counter(result["status"] for result in results.values())), flush=True)


if __name__ == "__main__":
    main()
