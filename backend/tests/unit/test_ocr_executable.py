"""OCR executable discovery for local Windows installations and deployed hosts."""

from pathlib import Path

import pytest

from app.core.config import Settings
from app.services.extraction import ocr_extractor


@pytest.fixture(autouse=True)
def isolated_ocr_settings(monkeypatch):
    monkeypatch.setattr(
        ocr_extractor, "get_settings", lambda: Settings(_env_file=None, TESSERACT_CMD="")
    )
    monkeypatch.setattr(ocr_extractor.pytesseract.pytesseract, "tesseract_cmd", "tesseract")


def test_explicit_ocr_path_takes_precedence_over_path(tmp_path: Path, monkeypatch):
    executable = tmp_path / "custom" / "tesseract.exe"
    executable.parent.mkdir()
    executable.touch()
    monkeypatch.setattr(
        ocr_extractor.shutil, "which",
        lambda command: "/system/tesseract" if command == "tesseract" else None,
    )
    monkeypatch.setattr(
        ocr_extractor, "get_settings",
        lambda: Settings(_env_file=None, TESSERACT_CMD=str(executable)),
    )
    assert ocr_extractor._configure_tesseract() == str(executable)
    assert ocr_extractor.pytesseract.pytesseract.tesseract_cmd == str(executable)


def test_project_relative_ocr_path_resolves_from_repository(tmp_path: Path, monkeypatch):
    executable = tmp_path / ".tools" / "tesseract" / "tesseract.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.setattr(ocr_extractor, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(ocr_extractor.shutil, "which", lambda _command: None)
    monkeypatch.setattr(
        ocr_extractor, "get_settings",
        lambda: Settings(_env_file=None, TESSERACT_CMD=".tools/tesseract/tesseract.exe"),
    )
    assert ocr_extractor._configure_tesseract() == str(executable)


def test_local_installation_is_found_without_path(tmp_path: Path, monkeypatch):
    executable = tmp_path / "tesseract.exe"
    executable.touch()
    monkeypatch.setattr(ocr_extractor.shutil, "which", lambda _command: None)
    monkeypatch.setattr(ocr_extractor, "_WINDOWS_TESSERACT_CANDIDATES", (executable,))
    assert ocr_extractor._configure_tesseract() == str(executable)


def test_invalid_explicit_path_explains_configuration_error(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(ocr_extractor.shutil, "which", lambda _command: None)
    monkeypatch.setattr(
        ocr_extractor, "get_settings",
        lambda: Settings(_env_file=None, TESSERACT_CMD=str(tmp_path / "missing.exe")),
    )
    with pytest.raises(RuntimeError, match="TESSERACT_CMD does not point"):
        ocr_extractor._configure_tesseract()


def test_missing_installation_has_actionable_error(monkeypatch):
    monkeypatch.setattr(ocr_extractor.shutil, "which", lambda _command: None)
    monkeypatch.setattr(ocr_extractor, "_WINDOWS_TESSERACT_CANDIDATES", ())
    with pytest.raises(RuntimeError, match="TESSERACT_CMD"):
        ocr_extractor._configure_tesseract()
