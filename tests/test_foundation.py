from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.cli import upgrade
from app.config import ROOT
from app.database.connection import make_engine, make_sessions
from app.database.models import Food, FoodAlias, FoodImage, FoodImportRow, ImageAsset, utc_now
from app.services.catalog.master import identity_index, seed_starter
from app.services.imports.food_csv import import_names, read_names
from app.services.normalization.names import normalize_name


@pytest.fixture
def catalog(tmp_path):
    path = tmp_path / "catalog.sqlite3"
    upgrade(path)
    engine = make_engine(path)
    sessions = make_sessions(engine)
    with sessions.begin() as session:
        seed_starter(session, ROOT / "datasets/starter_foods.csv")
    yield path, sessions
    engine.dispose()


def write_menu(path: Path, names: list[str]) -> Path:
    path.write_text("food_name\n" + "\n".join(names) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(("raw", "expected"), [
    ("  Panner Butter Msl  ", "paneer butter masala"),
    ("Chkn Biryani", "chicken biryani"),
    ("Veg. Fried Rice", "veg fried rice"),
    ("SPL IDLI", "special idli"),
    ("Masala Dosa (1 Pc)", "masala dosa 1 pc"),
    ("ಮಸಾಲೆ ದೋಸೆ", "ಮಸಾಲೆ ದೋಸೆ"),
    ("पाव भाजी", "पाव भाजी"),
])
def test_normalize(raw, expected):
    assert normalize_name(raw) == expected


@pytest.mark.parametrize("raw", ["", "!", " " * 2, "a" * 201])
def test_invalid_name(raw):
    with pytest.raises(ValueError):
        normalize_name(raw)


def test_curated_aliases_and_distinct_dishes(catalog):
    _, sessions = catalog
    with sessions() as session:
        index = identity_index(session)
        for alias in ("Masala Dose", "Masala Dosa (1 Pc)", "ಮಸಾಲೆ ದೋಸೆ"):
            food, method = index[normalize_name(alias)]
            assert food.canonical_name == "Masala Dosa"
            assert method == "alias"
        for left, right in [
            ("Chicken Biryani", "Veg Biryani"),
            ("Masala Dosa", "Plain Dosa"),
            ("Butter Naan", "Garlic Naan"),
            ("Paneer Tikka", "Paneer Tikka Masala"),
            ("Veg Fried Momos", "Veg Steamed Momos"),
            ("Egg Fried Rice", "Veg Fried Rice"),
            ("Hyderabadi Chicken Biryani", "Donne Chicken Biryani"),
        ]:
            assert index[normalize_name(left)][0].food_id != index[normalize_name(right)][0].food_id
        assert normalize_name("SPL IDLI") not in index
        assert normalize_name("Special Masala Dosa") not in index


def test_seed_idempotent_and_preserves_food_ids(catalog):
    _, sessions = catalog
    with sessions.begin() as session:
        before = {food.food_id for food in session.scalars(select(Food))}
        result = seed_starter(session, ROOT / "datasets/starter_foods.csv")
        after = {food.food_id for food in session.scalars(select(Food))}
        assert result["foods_created"] == result["aliases_added"] == 0
        assert before == after


def test_preview_read_only_and_import_persisted(catalog):
    path, sessions = catalog
    source = ROOT / "datasets/example_menu.csv"
    with sessions() as session:
        before = session.scalar(select(func.count()).select_from(Food))
        result = import_names(session, source, "drive", preview=True)
        assert result["summary"]["total_imported_food_items"] == 15
        assert result["summary"]["unique_food_items"] == 13
        assert result["summary"]["duplicate_items_skipped"] == 2
        assert result["summary"]["items_requiring_manual_review"] == 4
        assert result["summary"]["total_new_images_to_generate"] == 9
        assert result["summary"]["generation_jobs_created"] == 0
        assert session.scalar(select(func.count()).select_from(Food)) == before
        assert session.scalar(select(func.count()).select_from(FoodImportRow)) == 0
    with sessions.begin() as session:
        result = import_names(session, source, "drive", preview=False)
        assert result["provisional_foods_created"] == 4
    with sessions.begin() as session:
        repeated = import_names(session, source, "drive", preview=False)
        assert repeated["provisional_foods_created"] == 0
    reopened = make_engine(path)
    try:
        with make_sessions(reopened)() as session:
            assert session.scalar(select(func.count()).select_from(Food)) == before + 4
            assert session.scalar(select(func.count()).select_from(FoodImportRow)) == 30
            special = session.scalar(select(Food).where(Food.normalized_name == "special idli"))
            assert special.needs_review
            assert special.dietary_type == "Unknown"
            stored = session.scalars(select(FoodImportRow).where(FoodImportRow.original_name == "SPL IDLI")).all()
            assert all(row.food_id == special.food_id for row in stored)
    finally:
        reopened.dispose()


def test_concurrent_import_only_creates_one_provisional_food(catalog, tmp_path):
    _, sessions = catalog
    source = write_menu(tmp_path / "new.csv", ["Farzii Test Dish"])

    def run_import():
        with sessions.begin() as session:
            result = import_names(session, source, "drive", preview=False)
            return result["provisional_foods_created"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: run_import(), range(2))) == [0, 1]
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Food).where(Food.normalized_name == "farzii test dish")) == 1


def test_reuse_preview_only_counts_verified_approved_master(catalog, tmp_path):
    _, sessions = catalog
    names = write_menu(tmp_path / "images.csv", ["Masala Dosa", "Masala Dose", "Plain Dosa", "Idli", "Rava Idli"])
    # These records test registry logic only. They represent no real images or uploads.
    with sessions.begin() as session:
        index = identity_index(session)
        approved = FoodImage(
            food_id=index["masala dosa"][0].food_id, version=1,
            image_source="ai_generated", approval_status="approved", approved_at=utc_now(), is_active=True,
        )
        pending = FoodImage(
            food_id=index["plain dosa"][0].food_id, version=1, image_source="ai_generated",
        )
        restaurant = FoodImage(
            food_id=index["idli"][0].food_id, version=1,
            image_source="restaurant_photo", approval_status="approved", approved_at=utc_now(), is_active=True,
        )
        awaiting_upload = FoodImage(
            food_id=index["rava idli"][0].food_id, version=1,
            image_source="ai_generated", approval_status="approved", approved_at=utc_now(), is_active=True,
        )
        session.add_all([approved, pending, restaurant, awaiting_upload])
        session.flush()
        for image in (approved, restaurant):
            session.add(ImageAsset(
                image_id=image.image_id, variant="app", image_filename="fixture.webp",
                upload_status="verified", google_drive_file_id=f"test-{image.image_id}",
                file_size=123, checksum="a" * 64, verified_at=utc_now(),
            ))
    with sessions() as session:
        preview = import_names(session, names, "drive", preview=True)
        assert preview["summary"]["existing_images_found"] == 1
        assert preview["summary"]["existing_images_pending_review_or_storage"] == 2
        assert preview["summary"]["total_new_images_to_generate"] == 1
        assert preview["rows"][0]["approved_image_id"] == preview["rows"][1]["approved_image_id"]
        assert preview["rows"][3]["approved_image_id"] is None


def test_image_constraints(catalog):
    _, sessions = catalog
    with sessions() as session:
        food_id = session.scalar(select(Food.food_id).where(Food.normalized_name == "masala dosa"))
    with pytest.raises(IntegrityError):
        with sessions.begin() as session:
            session.add(FoodImage(food_id=food_id, version=1, image_source="ai_generated", is_active=True))
    with sessions.begin() as session:
        image = FoodImage(food_id=food_id, version=1, image_source="ai_generated")
        session.add(image)
        session.flush()
        image_id = image.image_id
    with pytest.raises(IntegrityError):
        with sessions.begin() as session:
            session.add(ImageAsset(
                image_id=image_id, variant="app", image_filename="test.webp", upload_status="verified",
                google_drive_file_id="test-incomplete",
            ))
    with pytest.raises(IntegrityError):
        with sessions.begin() as session:
            session.add(FoodAlias(food_id="invalid", alias="test", normalized_alias="test"))


@pytest.mark.parametrize("content", [
    "wrong_header\nMasala Dosa\n",
    "food_name,name\nMasala Dosa,Masala Dosa\n",
    "food_name\n",
    "food_name\n!\n",
    "food_name\nMasala Dosa,extra\n",
])
def test_csv_validation(tmp_path, content):
    path = tmp_path / "bad.csv"
    path.write_text(content)
    with pytest.raises(ValueError):
        read_names(path)


def test_csv_row_limit(tmp_path):
    path = write_menu(tmp_path / "too_many.csv", ["Idli"] * 10_001)
    with pytest.raises(ValueError, match="row limit"):
        read_names(path)
