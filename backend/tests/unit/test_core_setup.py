"""Unit tests for core database, config, and storage helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.database import get_engine_kwargs, normalize_database_url
from app.core.storage import ensure_storage_directories, safe_storage_file


def test_normalize_database_url_converts_postgres_and_adds_sslmode() -> None:
    raw = "postgres://user:pass@aws-1-ap-southeast-2.pooler.supabase.com:5432/postgres"
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql+psycopg://")
    assert "sslmode=require" in normalized


def test_normalize_database_url_preserves_existing_sslmode() -> None:
    raw = "postgresql+psycopg://user:pass@db.example.supabase.co:5432/postgres?sslmode=verify-full"
    normalized = normalize_database_url(raw)
    assert normalized == raw


def test_get_engine_kwargs_for_supabase_pooler_and_sqlite() -> None:
    pooler_kwargs = get_engine_kwargs(
        "postgresql+psycopg://u:p@aws-1-ap-southeast-2.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    assert pooler_kwargs["pool_pre_ping"] is True
    assert pooler_kwargs["connect_args"] == {
        "connect_timeout": 5,
        "prepare_threshold": None,
    }
    assert pooler_kwargs["pool_timeout"] == 5

    sqlite_kwargs = get_engine_kwargs("sqlite:///./test.db")
    assert sqlite_kwargs["connect_args"] == {"check_same_thread": False}


def test_settings_loads_defaults_and_parses_cors(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "DATABASE_URL=postgresql+psycopg://u:p@localhost:5432/db",
                "STORAGE_ROOT=./custom_storage",
                "CORS_ORIGINS=http://localhost:5173, http://127.0.0.1:5173",
                "DEFAULT_USER_IDENTITY=test-reviewer",
                "FLOORPLANCAD_SUBSET_LIMIT=25",
            ]
        ),
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert settings.database_url == "postgresql+psycopg://u:p@localhost:5432/db"
    assert settings.cors_origins_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert settings.default_user_identity == "test-reviewer"
    assert settings.floorplancad_subset_limit == 25


def test_ensure_storage_directories_creates_subdirs(tmp_path: Path) -> None:
    storage_root = tmp_path / "storage"
    paths = ensure_storage_directories(storage_root)

    assert paths.root.is_dir()
    assert paths.originals.is_dir()
    assert paths.processed.is_dir()
    assert paths.overlays.is_dir()
    assert safe_storage_file(paths.originals, "../evil/plan.png") == paths.originals / "plan.png"

    with pytest.raises(ValueError):
        safe_storage_file(paths.originals, "")
