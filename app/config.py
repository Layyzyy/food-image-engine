"""Project-local configuration. Credentials belong outside version control."""

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]


def project_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    database_path: Path
    storage_mode: str
    drive_expected_email: str
    drive_root_id: str
    drive_root_name: str
    temp_limit_mb: int
    staging_path: Path
    ollama_url: str
    embedding_model: str
    comfyui_url: str

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(ROOT / ".env")
        storage_mode = os.getenv("FARZII_STORAGE_MODE", "drive")
        if storage_mode not in {"drive", "local"}:
            raise ValueError("FARZII_STORAGE_MODE must be 'drive' or 'local'")
        temp_limit_mb = int(os.getenv("FARZII_TEMP_LIMIT_MB", "500"))
        if temp_limit_mb <= 0:
            raise ValueError("FARZII_TEMP_LIMIT_MB must be positive")
        return cls(
            database_path=project_path(os.getenv("FARZII_DATABASE_PATH", "storage/farzii.sqlite3")),
            storage_mode=storage_mode,
            drive_expected_email=os.getenv("FARZII_DRIVE_EXPECTED_EMAIL", "").strip(),
            drive_root_id=os.getenv("FARZII_DRIVE_ROOT_ID", "").strip(),
            drive_root_name=os.getenv("FARZII_DRIVE_ROOT_NAME", "Farzii_AI_Food_Image_Engine"),
            temp_limit_mb=temp_limit_mb,
            staging_path=project_path(os.getenv("FARZII_STAGING_PATH", "storage/staging")),
            ollama_url=os.getenv("FARZII_OLLAMA_URL", "http://127.0.0.1:11434"),
            embedding_model=os.getenv("FARZII_EMBEDDING_MODEL", "mxbai-embed-large:latest"),
            comfyui_url=os.getenv("FARZII_COMFYUI_URL", "http://127.0.0.1:8188"),
        )
