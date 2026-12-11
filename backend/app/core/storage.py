"""Local filesystem storage initialization and path helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class StoragePaths:
    """Resolved local storage directories separating originals from derived outputs."""

    root: Path
    originals: Path
    processed: Path
    overlays: Path


def ensure_storage_directories(storage_root: str | Path) -> StoragePaths:
    """Create originals/, processed/, and overlays/ under storage_root if missing."""
    root = Path(storage_root).resolve()
    originals = root / "originals"
    processed = root / "processed"
    overlays = root / "overlays"

    for directory in (root, originals, processed, overlays):
        directory.mkdir(parents=True, exist_ok=True)

    return StoragePaths(
        root=root,
        originals=originals,
        processed=processed,
        overlays=overlays,
    )


def safe_storage_file(directory: Path, filename: str) -> Path:
    """Resolve a filename safely inside a target storage directory."""
    clean_name = Path(filename).name
    if not clean_name or clean_name in {".", ".."}:
        raise ValueError(f"Invalid storage filename: {filename!r}")
    return directory / clean_name


def resolve_drawing_file_path(
    file_path: str, storage_root: Path, repo_root: Path | None = None
) -> Path | None:
    """Resolve a stored drawing file path across storage_root and optional repo_root."""
    candidate = Path(file_path)
    if candidate.is_absolute() and candidate.is_file():
        return candidate
    in_storage = (storage_root / candidate).resolve()
    if in_storage.is_file():
        return in_storage
    if repo_root is not None:
        in_repo = (repo_root / candidate).resolve()
        if in_repo.is_file():
            return in_repo
    return None
