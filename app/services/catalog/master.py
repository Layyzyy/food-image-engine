"""Seed the curated starter catalog and look up exact identities."""

import csv
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database.models import DIETARY_TYPES, Food, FoodAlias
from app.services.normalization.names import normalize_name


STARTER_FIELDS = (
    "canonical_name", "aliases", "category", "subcategory", "cuisine",
    "regional_origin", "dietary_type", "primary_ingredients",
    "preparation_style", "serving_description",
)


def identity_index(session: Session) -> dict[str, tuple[Food, str]]:
    index = {
        food.normalized_name: (food, "canonical")
        for food in session.scalars(select(Food))
    }
    for alias in session.scalars(select(FoodAlias)):
        existing = index.get(alias.normalized_alias)
        if existing and existing[0].food_id != alias.food_id:
            raise ValueError(f"Conflicting identity for alias {alias.alias!r}")
        if not existing:
            index[alias.normalized_alias] = (alias.food, "alias")
    return index


def read_starter(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames or not set(STARTER_FIELDS) <= set(reader.fieldnames):
            raise ValueError("Starter dataset is missing required columns")
        rows = []
        for row in reader:
            if any(row.get(field) is None for field in STARTER_FIELDS):
                raise ValueError(f"Malformed starter dataset at line {reader.line_num}")
            if row["dietary_type"] not in DIETARY_TYPES:
                raise ValueError(f"Invalid dietary type at line {reader.line_num}")
            normalize_name(row["canonical_name"])
            rows.append({field: row[field].strip() for field in STARTER_FIELDS})
    return rows


def seed_starter(session: Session, path: Path) -> dict[str, int]:
    """Preserve existing master records and fail atomically on alias conflicts."""
    entries = read_starter(path)
    session.execute(text("BEGIN IMMEDIATE"))
    index = identity_index(session)
    created = 0
    aliases_added = 0
    for entry in entries:
        key = normalize_name(entry["canonical_name"])
        found = index.get(key)
        if found:
            food, method = found
            if method != "canonical":
                raise ValueError(f"Starter canonical name conflicts with alias: {entry['canonical_name']}")
            if food.source != "starter":
                continue
        else:
            metadata = {field: entry[field] for field in STARTER_FIELDS if field != "aliases"}
            food = Food(
                **metadata,
                normalized_name=key,
                display_name=entry["canonical_name"],
                source="starter",
                needs_review=entry["dietary_type"] == "Unknown",
            )
            session.add(food)
            session.flush()
            index[key] = (food, "canonical")
            created += 1

        for alias in filter(None, (value.strip() for value in entry["aliases"].split("|"))):
            alias_key = normalize_name(alias)
            found_alias = index.get(alias_key)
            if found_alias:
                if found_alias[0].food_id != food.food_id:
                    raise ValueError(f"Starter alias collides with another dish: {alias}")
                continue
            session.add(FoodAlias(food_id=food.food_id, alias=alias, normalized_alias=alias_key))
            index[alias_key] = (food, "alias")
            aliases_added += 1
    return {"starter_rows": len(entries), "foods_created": created, "aliases_added": aliases_added}
