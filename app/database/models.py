"""Phase 1 relational models for the master registry and import provenance."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String,
    Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


DIETARY_TYPES = ("Vegetarian", "Non-vegetarian", "Egg", "Vegan", "Unknown")
FOOD_SOURCES = ("starter", "imported_unverified", "manual", "restaurant_verified")
IMAGE_VARIANTS = ("original", "master", "app", "thumbnail")
REPRESENTATIVE_NOTICE = "Representative image. Actual dish may vary."


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Timestamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class Food(Timestamped, Base):
    __tablename__ = "foods"
    __table_args__ = (
        CheckConstraint("dietary_type IN ('Vegetarian','Non-vegetarian','Egg','Vegan','Unknown')", name="ck_food_dietary"),
        CheckConstraint("source IN ('starter','imported_unverified','manual','restaurant_verified')", name="ck_food_source"),
    )

    food_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    canonical_name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(300), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(100), default="")
    subcategory: Mapped[str] = mapped_column(String(100), default="")
    cuisine: Mapped[str] = mapped_column(String(100), default="")
    regional_origin: Mapped[str] = mapped_column(String(100), default="")
    dietary_type: Mapped[str] = mapped_column(String(20), default="Unknown")
    primary_ingredients: Mapped[str] = mapped_column(Text, default="")
    preparation_style: Mapped[str] = mapped_column(Text, default="")
    serving_description: Mapped[str] = mapped_column(Text, default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(30), default="imported_unverified")
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    aliases: Mapped[list["FoodAlias"]] = relationship(
        back_populates="food", cascade="all, delete-orphan", lazy="selectin",
    )


class FoodAlias(Timestamped, Base):
    __tablename__ = "food_aliases"

    alias_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    food_id: Mapped[str] = mapped_column(ForeignKey("foods.food_id"), index=True)
    alias: Mapped[str] = mapped_column(String(200))
    normalized_alias: Mapped[str] = mapped_column(String(300), unique=True)

    food: Mapped[Food] = relationship(back_populates="aliases")


class ModelRegistry(Timestamped, Base):
    """Installed image checkpoint with independently verified provenance."""

    __tablename__ = "model_registry"
    __table_args__ = (
        CheckConstraint("file_size > 0", name="ck_model_file_size"),
    )

    model_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    model_name: Mapped[str] = mapped_column(String(200))
    model_version: Mapped[str] = mapped_column(String(200))
    model_licence: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text)
    checkpoint_filename: Mapped[str] = mapped_column(String(255))
    checkpoint_sha256: Mapped[str] = mapped_column(String(64), unique=True)
    local_checkpoint_path: Mapped[str] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(BigInteger)
    engine_name: Mapped[str] = mapped_column(String(50))
    engine_revision: Mapped[str] = mapped_column(String(100))


class FoodImage(Timestamped, Base):
    """One image version. Each file rendition has an independent asset record."""

    __tablename__ = "food_images"
    __table_args__ = (
        UniqueConstraint("food_id", "version", name="uq_image_food_version"),
        CheckConstraint("version >= 1", name="ck_image_version"),
        CheckConstraint("image_source IN ('ai_generated','licensed_photo','restaurant_photo')", name="ck_image_source"),
        CheckConstraint("approval_status IN ('pending_review','approved','rejected')", name="ck_image_approval"),
        CheckConstraint("NOT is_active OR (approval_status = 'approved' AND approved_at IS NOT NULL)", name="ck_active_image_approved"),
        Index("uq_food_active_image", "food_id", unique=True, sqlite_where=text("is_active = 1"), postgresql_where=text("is_active")),
    )

    image_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    food_id: Mapped[str] = mapped_column(ForeignKey("foods.food_id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    image_source: Mapped[str] = mapped_column(String(30))
    image_licence: Mapped[str] = mapped_column(Text, default="")
    model_name: Mapped[str] = mapped_column(String(200), default="")
    model_version: Mapped[str] = mapped_column(String(200), default="")
    model_licence: Mapped[str] = mapped_column(Text, default="")
    generation_prompt: Mapped[str] = mapped_column(Text, default="")
    negative_prompt: Mapped[str] = mapped_column(Text, default="")
    generation_seed: Mapped[str | None] = mapped_column(String(32))
    workflow_json: Mapped[str] = mapped_column(Text, default="")
    generation_status: Mapped[str] = mapped_column(String(30), default="generated")
    approval_status: Mapped[str] = mapped_column(String(20), default="pending_review")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    representative_notice: Mapped[str] = mapped_column(Text, default=REPRESENTATIVE_NOTICE)

    assets: Mapped[list["ImageAsset"]] = relationship(
        back_populates="image", cascade="all, delete-orphan", lazy="selectin",
    )


class ImageAsset(Timestamped, Base):
    __tablename__ = "image_assets"
    __table_args__ = (
        UniqueConstraint("image_id", "variant", name="uq_image_variant"),
        CheckConstraint("variant IN ('original','master','app','thumbnail')", name="ck_asset_variant"),
        CheckConstraint("upload_status IN ('pending','uploading','verified','failed','local_only')", name="ck_asset_upload"),
        CheckConstraint("file_size >= 0", name="ck_asset_bytes"),
        CheckConstraint("upload_status <> 'verified' OR (google_drive_file_id IS NOT NULL AND verified_at IS NOT NULL AND checksum <> '' AND file_size > 0)", name="ck_asset_remote_verified"),
    )

    asset_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    image_id: Mapped[str] = mapped_column(ForeignKey("food_images.image_id"), index=True)
    variant: Mapped[str] = mapped_column(String(20))
    image_filename: Mapped[str] = mapped_column(String(255))
    local_image_path: Mapped[str | None] = mapped_column(Text)
    google_drive_file_id: Mapped[str | None] = mapped_column(String(250), unique=True)
    google_drive_folder_id: Mapped[str | None] = mapped_column(String(250))
    google_drive_view_url: Mapped[str | None] = mapped_column(Text)
    production_image_url: Mapped[str | None] = mapped_column(Text)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str] = mapped_column(String(64), default="")
    upload_status: Mapped[str] = mapped_column(String(20), default="pending")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    image: Mapped[FoodImage] = relationship(back_populates="assets")


class FoodImport(Timestamped, Base):
    __tablename__ = "food_imports"

    import_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_name: Mapped[str] = mapped_column(String(255))
    row_count: Mapped[int] = mapped_column(Integer)


class FoodImportRow(Base):
    __tablename__ = "food_import_rows"
    __table_args__ = (
        UniqueConstraint("import_id", "row_number", name="uq_import_row"),
    )

    row_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    import_id: Mapped[str] = mapped_column(ForeignKey("food_imports.import_id"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    original_name: Mapped[str] = mapped_column(String(200))
    normalized_name: Mapped[str] = mapped_column(String(300))
    food_id: Mapped[str] = mapped_column(ForeignKey("foods.food_id"), index=True)
    matching_method: Mapped[str] = mapped_column(String(30))
    needs_review: Mapped[bool] = mapped_column(Boolean)
    duplicate: Mapped[bool] = mapped_column(Boolean)
