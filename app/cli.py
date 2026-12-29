"""Small command-line entry point for the verified catalog foundation."""

import argparse
import csv
import json
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.config import ROOT, Settings
from app.database.connection import make_engine, make_sessions
from app.database.models import Food, FoodAlias, FoodImage, FoodImportRow
from app.services.catalog.master import seed_starter
from app.services.imports.food_csv import import_names


def upgrade(database_path: Path) -> None:
    engine = make_engine(database_path)
    try:
        with engine.connect() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.set_main_option("script_location", str(ROOT / "migrations"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="farzii", description=__doc__)
    root.add_argument("--database", type=Path, help="Override the configured SQLite path")
    commands = root.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Apply database migrations")
    seed = commands.add_parser("seed", help="Load the starter dataset without overwriting existing foods")
    seed.add_argument("--file", type=Path, default=ROOT / "datasets" / "starter_foods.csv")
    importer = commands.add_parser("import-csv", help="Import or preview names, without generating images")
    importer.add_argument("file", type=Path)
    importer.add_argument("--preview", action="store_true")
    commands.add_parser("stats", help="Show actual catalog and image record counts")
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        settings = Settings.load()
        database_path = args.database or settings.database_path
        if args.command == "init-db":
            upgrade(database_path)
            output = {"database": str(database_path), "migration": "head"}
        else:
            if not database_path.is_file():
                raise ValueError("Database is missing. Run farzii init-db first.")
            engine = make_engine(database_path)
            try:
                with make_sessions(engine).begin() as session:
                    if args.command == "seed":
                        output = seed_starter(session, args.file)
                    elif args.command == "import-csv":
                        output = import_names(session, args.file, settings.storage_mode, preview=args.preview)
                    else:
                        output = {
                            "foods": session.scalar(select(func.count()).select_from(Food)),
                            "aliases": session.scalar(select(func.count()).select_from(FoodAlias)),
                            "foods_requiring_review": session.scalar(select(func.count()).select_from(Food).where(Food.needs_review.is_(True))),
                            "image_versions": session.scalar(select(func.count()).select_from(FoodImage)),
                            "approved_images": session.scalar(select(func.count()).select_from(FoodImage).where(FoodImage.approval_status == "approved")),
                            "imported_rows": session.scalar(select(func.count()).select_from(FoodImportRow)),
                        }
            finally:
                engine.dispose()
        print(json.dumps(output, ensure_ascii=False, indent=2))
    except (ValueError, OSError, UnicodeError, csv.Error, SQLAlchemyError) as exc:
        print(f"Farzii: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
