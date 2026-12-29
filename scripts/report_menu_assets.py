"""Build a menu-wide asset status CSV and local photo review sheets."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.config import ROOT, Settings
from edit_menu_photos import read_csv


def load_json(path: Path, fallback):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else fallback


def draw_label(draw, label, x, y, max_width, font):
    while label and draw.textlength(label, font=font) > max_width:
        label = label[:-2].strip() + "…"
    draw.text((x, y), label, font=font, fill="#242424")


def review_sheet(rows: list[dict], path: Path, title: str, *, pairs: bool) -> None:
    tile, margin, columns, row_height = 130, 17, (3 if pairs else 5), 170
    cell_width = 2 * tile + 7 if pairs else tile
    height = 58 + ((len(rows) + columns - 1) // columns) * row_height
    sheet = Image.new("RGB", (columns * (cell_width + margin) + margin, height), "#f4f1ec")
    draw = ImageDraw.Draw(sheet)
    title_font = ImageFont.load_default(size=21)
    font = ImageFont.load_default(size=13)
    draw.text((margin, 12), title, font=title_font, fill="#242424")
    for index, row in enumerate(rows):
        x = margin + index % columns * (cell_width + margin)
        y = 56 + index // columns * row_height
        paths = [row["source_photo"], row["edited_photo"]] if pairs else [row["generated_photo"]]
        for column, image_path in enumerate(paths):
            offset = x + column * (tile + 7)
            if not image_path:
                draw.rectangle((offset, y, offset + tile, y + tile), fill="#dedbd7")
                draw.text((offset + 10, y + 54), "Mask review", font=font, fill="#242424")
                continue
            with Image.open(image_path) as image:
                thumb = ImageOps.contain(image.convert("RGB"), (tile, tile))
            sheet.paste(thumb, (offset + (tile - thumb.width) // 2, y + (tile - thumb.height) // 2))
        draw_label(draw, row["food_name"], x, y + tile + 7, cell_width, font)
    sheet.save(path, quality=91, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("menu", type=Path)
    args = parser.parse_args()
    staging = Settings.load().staging_path
    name = re.sub(r"[^a-z0-9]+", "_", args.menu.stem.casefold()).strip("_")
    photo_dir = staging / "restaurant_photos" / args.menu.stem
    edits = load_json(photo_dir / "styled_results.json", None)
    if edits is None:
        edits = load_json(photo_dir / "edit_results.json", {})
    generated = load_json(ROOT / "logs" / f"{name}_generated.json", {})
    generated = {item["food_name"]: item for item in generated.get("cases", [])}
    styled_drafts = load_json(photo_dir / "styled_drafts.json", {})
    output = staging / "previews" / name
    output.mkdir(parents=True, exist_ok=True)
    report = []
    for item in read_csv(args.menu):
        edit = edits.get(item["food_name"], {})
        draft = generated.get(item["food_name"], {})
        has_photo = item["photo_indicator"] == "present"
        report.append({
            **item,
            "asset_status": (edit.get("status", "photo_edit_pending") if has_photo else draft.get("status", "generation_pending")),
            "approval_status": edit.get("status", "") if has_photo else draft.get("approval_status", ""),
            "source_photo": edit.get("local_source_path", ""),
            "source_url": edit.get("source_url", ""),
            "edited_photo": edit.get("output_path", ""),
            "generated_photo": styled_drafts.get(item["food_name"], draft.get("path", "")),
            "generation_seconds": draft.get("generation_seconds", ""),
            "review_note": (
                edit.get("error") or edit.get("review_note") or draft.get("error") or draft.get("reason") or ""
            ),
        })
    with (output / "asset_status.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(report)
    photo_rows = [row for row in report if row["source_photo"]]
    draft_rows = [row for row in report if row["generated_photo"]]
    for index in range(0, len(photo_rows), 18):
        review_sheet(
            photo_rows[index:index + 18], output / f"edited_{1 + index // 18:02}.jpg",
            "Menu thumbnails | source left, background edit right", pairs=True,
        )
    for index in range(0, len(draft_rows), 25):
        review_sheet(
            draft_rows[index:index + 25], output / f"drafts_{1 + index // 25:02}.jpg",
            "SDXL representative drafts | pending approval", pairs=False,
        )
    print(dict(Counter(row["asset_status"] for row in report)))
    print(f"Outputs: {output}")


if __name__ == "__main__":
    main()
