"""Preview and persist a name-only CSV without submitting generation jobs."""

import csv
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database.models import Food, FoodImage, ImageAsset, FoodImport, FoodImportRow
from app.services.catalog.master import identity_index
from app.services.normalization.names import display_name, normalize_name


MAX_ROWS = 10_000
MAX_BYTES = 10 * 1024 * 1024
NAME_HEADERS = {"name", "food_name", "canonical_name", "menu_item", "item_name"}


@dataclass
class ImportedName:
    row_number: int
    original_name: str
    normalized_name: str


@dataclass
class PreviewRow:
    row_number: int
    original_name: str
    normalized_name: str
    canonical_name: str
    food_id: str | None
    matching_method: str
    duplicate: bool
    needs_review: bool
    approved_image_id: str | None
    existing_image_pending: bool


def read_names(path: Path) -> list[ImportedName]:
    if path.suffix.lower() != ".csv":
        raise ValueError("Phase 1 requires a CSV file")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("CSV exceeds the 10 MiB upload limit")
    imported = []
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, strict=True)
        fields = reader.fieldnames or []
        candidates = [field for field in fields if field.strip().lower() in NAME_HEADERS]
        if len(candidates) != 1:
            raise ValueError("CSV must have exactly one recognized food name column")
        column = candidates[0]
        for row in reader:
            if None in row or row[column] is None:
                raise ValueError(f"Malformed CSV row {reader.line_num}")
            if len(imported) >= MAX_ROWS:
                raise ValueError(f"CSV exceeds the {MAX_ROWS:,} row limit")
            original = row[column]
            try:
                key = normalize_name(original)
            except ValueError as exc:
                raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
            imported.append(ImportedName(reader.line_num, original, key))
    if not imported:
        raise ValueError("CSV contains no food names")
    return imported


def available_images(session: Session, storage_mode: str) -> dict[str, str]:
    query = (
        select(FoodImage.food_id, FoodImage.image_id, ImageAsset)
        .join(ImageAsset, ImageAsset.image_id == FoodImage.image_id)
        .where(
            FoodImage.is_active.is_(True),
            FoodImage.approval_status == "approved",
            FoodImage.image_source.in_(("ai_generated", "licensed_photo")),
            ImageAsset.variant == "app",
        )
    )
    result = {}
    for food_id, image_id, asset in session.execute(query):
        if asset.upload_status == "verified" and asset.google_drive_file_id:
            result[food_id] = image_id
        elif storage_mode == "local" and asset.upload_status == "local_only" and asset.local_image_path:
            path = Path(asset.local_image_path)
            if path.is_file() and path.stat().st_size == asset.file_size and asset.file_size > 0:
                result[food_id] = image_id
    return result


def preview_names(
    session: Session, names: list[ImportedName], storage_mode: str,
) -> tuple[dict, list[PreviewRow]]:
    index = identity_index(session)
    images = available_images(session, storage_mode)
    existing_versions = set(session.scalars(
        select(FoodImage.food_id).where(
            FoodImage.image_source.in_(("ai_generated", "licensed_photo")),
            FoodImage.approval_status != "rejected",
        )
    ))
    seen = set()
    rows = []
    for entry in names:
        found = index.get(entry.normalized_name)
        if found:
            food, method = found
            identity = ("food", food.food_id)
            canonical = food.canonical_name
            food_id = food.food_id
            review = food.needs_review
            image_id = images.get(food_id) if not review else None
            existing_pending = food_id in existing_versions and image_id is None
        else:
            identity = ("unknown", entry.normalized_name)
            canonical = display_name(entry.normalized_name)
            food_id = None
            method = "unresolved"
            review = True
            image_id = None
            existing_pending = False
        rows.append(PreviewRow(
            entry.row_number, entry.original_name, entry.normalized_name,
            canonical, food_id, method, identity in seen, review, image_id, existing_pending,
        ))
        seen.add(identity)
    first_rows = [row for row in rows if not row.duplicate]
    existing = sum(row.approved_image_id is not None for row in first_rows)
    review = sum(row.needs_review for row in first_rows)
    missing = len(first_rows) - existing
    awaiting_image = sum(row.existing_image_pending for row in first_rows)
    candidates = sum(
        not (row.approved_image_id or row.needs_review or row.existing_image_pending)
        for row in first_rows
    )
    summary = {
        "total_imported_food_items": len(rows),
        "unique_food_items": len(first_rows),
        "existing_images_found": existing,
        "duplicate_items_skipped": len(rows) - len(first_rows),
        "missing_images": missing,
        "items_requiring_manual_review": review,
        "existing_images_pending_review_or_storage": awaiting_image,
        "total_new_images_to_generate": candidates,
        "estimated_generation_time_seconds": None,
        "generation_jobs_created": 0,
    }
    return summary, rows


def import_names(session: Session, path: Path, storage_mode: str, *, preview: bool) -> dict:
    names = read_names(path)
    # Serialize catalog mutations, including two simultaneous imports of a new name.
    if not preview:
        session.execute(text("BEGIN IMMEDIATE"))
    summary, rows = preview_names(session, names, storage_mode)
    if preview:
        return {"mode": "preview", "summary": summary, "rows": [asdict(row) for row in rows]}

    run = FoodImport(source_name=path.name, row_count=len(rows))
    session.add(run)
    session.flush()
    new_foods = {}
    for row in rows:
        if row.food_id is None:
            if row.normalized_name not in new_foods:
                food = Food(
                    canonical_name=row.canonical_name,
                    normalized_name=row.normalized_name,
                    display_name=row.canonical_name,
                    dietary_type="Unknown",
                    source="imported_unverified",
                    needs_review=True,
                )
                session.add(food)
                session.flush()
                new_foods[row.normalized_name] = food.food_id
            row.food_id = new_foods[row.normalized_name]
        session.add(FoodImportRow(
            import_id=run.import_id,
            row_number=row.row_number,
            original_name=row.original_name,
            normalized_name=row.normalized_name,
            food_id=row.food_id,
            matching_method=row.matching_method,
            needs_review=row.needs_review,
            duplicate=row.duplicate,
        ))
    return {
        "mode": "import",
        "import_id": run.import_id,
        "provisional_foods_created": len(new_foods),
        "summary": summary,
        "rows": [asdict(row) for row in rows],
    }
