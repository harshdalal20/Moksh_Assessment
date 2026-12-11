"""Tesseract OCR extractor for engineering drawing title blocks, BOMs, and dimensions/GD&T."""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import cv2
import pytesseract
from pytesseract import Output

from app.core.config import REPO_ROOT, get_settings

_WINDOWS_TESSERACT_CANDIDATES = (
    Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
    Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    REPO_ROOT / ".tools" / "tesseract" / "tesseract.exe",
)


def _configure_tesseract() -> str:
    """Locate the Tesseract executable and configure pytesseract."""
    configured = get_settings().tesseract_cmd.strip()
    if configured:
        found = shutil.which(configured)
        candidate = Path(configured).expanduser()
        if not candidate.is_absolute():
            candidate = REPO_ROOT / candidate
        if not found and candidate.is_file():
            found = str(candidate)
        if not found:
            raise RuntimeError(
                "TESSERACT_CMD does not point to an installed Tesseract executable. "
                "Update TESSERACT_CMD or remove it to use automatic discovery."
            )
        pytesseract.pytesseract.tesseract_cmd = found
        return found

    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return found

    for candidate in _WINDOWS_TESSERACT_CANDIDATES:
        if candidate.is_file():
            cmd = str(candidate)
            pytesseract.pytesseract.tesseract_cmd = cmd
            return cmd

    raise RuntimeError(
        "Tesseract OCR executable was not found. Install Tesseract-OCR and ensure it is on PATH, "
        "or set TESSERACT_CMD in the backend environment to its executable path."
    )


@dataclass(slots=True)
class ExtractedTitleBlock:
    drawing_number: str
    title: str
    revision: str = "A"
    author: str | None = None
    date: str | None = None
    scale: str | None = None
    units: str | None = None


@dataclass(slots=True)
class ExtractedBomItem:
    item_number: int
    part_number: str
    description: str
    quantity: int
    material: str | None = None


@dataclass(slots=True)
class ExtractedAnnotation:
    annotation_type: Literal["dimension", "gdt", "note"]
    text: str
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float


@dataclass(slots=True)
class OcrExtractionResult:
    raw_text: str
    title_block: ExtractedTitleBlock | None = None
    bom_items: list[ExtractedBomItem] = field(default_factory=list)
    annotations: list[ExtractedAnnotation] = field(default_factory=list)


@dataclass(slots=True)
class _OcrLine:
    text: str
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float


_GDT_PATTERN = re.compile(
    r"(±|\+/-|GD&T|TOL|DATUM|FLATNESS|PERP|CONCENTRIC|PARALLEL|MAX|MIN|⊥|//|⌖)",
    re.IGNORECASE,
)
_DIMENSION_PATTERN = re.compile(
    r"(?:[ØR]\s*\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(?:mm|cm|m|in|inch|inches|°|deg)\b|\b\d+\s*[xX×]\s*[ØR]?\d+(?:\.\d+)?|\bM\d+(?:\.\d+)?\b)",
    re.IGNORECASE,
)
_DATE_PATTERN = re.compile(
    r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4})\b"
)
_SCALE_PATTERN = re.compile(r"\bSCALE\s*[:\-]?\s*(\d+\s*:\s*\d+)\b", re.IGNORECASE)
_UNITS_PATTERN = re.compile(
    r"\bUNITS?\s*[:\-]?\s*(MM|MILLIMETERS?|IN|INCH|INCHES|CM|M)\b", re.IGNORECASE
)
_BOM_ROW_PATTERN = re.compile(
    r"^\s*(\d{1,3})\s+([A-Z0-9][A-Z0-9\-_.]{1,30})\s+(.+?)\s+(\d{1,4})(?:\s+([A-Za-z0-9\-/ ]{2,30}))?\s*$"
)


def _group_ocr_lines(
    data: dict[str, list[object]], image_width: int, image_height: int
) -> list[_OcrLine]:
    """Group pytesseract word-level output into line-level text + normalized bboxes."""
    grouped: dict[tuple[int, int, int], list[tuple[int, int, int, int, str]]] = {}
    n_boxes = len(data.get("text", []))
    for i in range(n_boxes):
        raw_word = str(data["text"][i] or "").strip()
        if not raw_word:
            continue
        conf = float(data["conf"][i]) if str(data["conf"][i]) != "-1" else -1.0
        if conf < 15:
            continue
        key = (
            int(data["block_num"][i]),
            int(data["par_num"][i]),
            int(data["line_num"][i]),
        )
        left = int(data["left"][i])
        top = int(data["top"][i])
        width = int(data["width"][i])
        height = int(data["height"][i])
        grouped.setdefault(key, []).append((left, top, width, height, raw_word))

    lines: list[_OcrLine] = []
    safe_w = max(1, image_width)
    safe_h = max(1, image_height)
    for words in grouped.values():
        text = " ".join(w[4] for w in words).strip()
        if not text:
            continue
        min_x = min(w[0] for w in words)
        min_y = min(w[1] for w in words)
        max_x = max(w[0] + w[2] for w in words)
        max_y = max(w[1] + w[3] for w in words)
        lines.append(
            _OcrLine(
                text=text,
                bbox_x=max(0.0, min(1.0, min_x / safe_w)),
                bbox_y=max(0.0, min(1.0, min_y / safe_h)),
                bbox_w=max(0.0, min(1.0, (max_x - min_x) / safe_w)),
                bbox_h=max(0.0, min(1.0, (max_y - min_y) / safe_h)),
            )
        )
    return lines


def _extract_field(lines: list[_OcrLine], labels: tuple[str, ...]) -> str | None:
    label_regex = re.compile(
        r"(?:" + "|".join(re.escape(lbl) for lbl in labels) + r")\s*[:\-]?\s*(.+)$",
        re.IGNORECASE,
    )
    for line in lines:
        match = label_regex.search(line.text)
        if match:
            value = match.group(1).strip(" :-|")
            if value:
                return value
    return None


def _parse_title_block(lines: list[_OcrLine], filename: str) -> ExtractedTitleBlock:
    drawing_number = _extract_field(
        lines, ("DWG NO.", "DWG NO", "DRAWING NO.", "DRAWING NO", "PART NO", "DOC NO")
    )
    title = _extract_field(lines, ("TITLE", "DESCRIPTION", "PART NAME"))
    revision = _extract_field(lines, ("REV.", "REV", "REVISION")) or "A"
    author = _extract_field(lines, ("DRAWN BY", "AUTHOR", "DESIGNED BY", "BY"))

    date_val = _extract_field(lines, ("DATE",))
    if not date_val:
        for line in lines:
            m = _DATE_PATTERN.search(line.text)
            if m:
                date_val = m.group(1)
                break

    scale_val = None
    units_val = None
    for line in lines:
        if scale_val is None:
            m_scale = _SCALE_PATTERN.search(line.text)
            if m_scale:
                scale_val = m_scale.group(1).replace(" ", "")
        if units_val is None:
            m_units = _UNITS_PATTERN.search(line.text)
            if m_units:
                units_val = m_units.group(1).upper()

    stem = Path(filename).stem
    return ExtractedTitleBlock(
        drawing_number=(drawing_number or stem)[:64],
        title=(title or (lines[0].text if lines else stem))[:255],
        revision=revision[:16],
        author=author[:128] if author else None,
        date=date_val[:32] if date_val else None,
        scale=scale_val[:32] if scale_val else None,
        units=units_val[:32] if units_val else None,
    )


def _parse_bom_items(lines: list[_OcrLine]) -> list[ExtractedBomItem]:
    items: list[ExtractedBomItem] = []
    seen_items: set[tuple[int, str]] = set()
    for line in lines:
        match = _BOM_ROW_PATTERN.match(line.text)
        if not match:
            continue
        item_num = int(match.group(1))
        part_num = match.group(2).strip()
        desc = match.group(3).strip()
        qty = int(match.group(4))
        material = match.group(5).strip() if match.group(5) else None
        key = (item_num, part_num)
        if key in seen_items or item_num <= 0 or qty <= 0:
            continue
        seen_items.add(key)
        items.append(
            ExtractedBomItem(
                item_number=item_num,
                part_number=part_num[:64],
                description=desc[:255],
                quantity=qty,
                material=material[:128] if material else None,
            )
        )
    return items


def _classify_annotations(lines: list[_OcrLine]) -> list[ExtractedAnnotation]:
    annotations: list[ExtractedAnnotation] = []
    for line in lines:
        if _GDT_PATTERN.search(line.text):
            ann_type: Literal["dimension", "gdt", "note"] = "gdt"
        elif _DIMENSION_PATTERN.search(line.text):
            ann_type = "dimension"
        else:
            ann_type = "note"

        annotations.append(
            ExtractedAnnotation(
                annotation_type=ann_type,
                text=line.text,
                bbox_x=line.bbox_x,
                bbox_y=line.bbox_y,
                bbox_w=line.bbox_w,
                bbox_h=line.bbox_h,
            )
        )
    return annotations


def extract_engineering_fields_with_ocr(
    image_path: Path,
    filename: str,
) -> OcrExtractionResult:
    """Run Tesseract OCR on an engineering drawing and parse title block, BOM, and annotations."""
    _configure_tesseract()

    image = cv2.imread(str(image_path))
    if image is None:
        raise ValueError(f"Unable to read image at '{image_path}' for OCR.")

    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Upscale smaller images for better Tesseract accuracy on fine CAD text
    scale_factor = 1
    if max(width, height) < 1400:
        scale_factor = 2
        gray = cv2.resize(
            gray,
            (width * scale_factor, height * scale_factor),
            interpolation=cv2.INTER_CUBIC,
        )

    ocr_data = pytesseract.image_to_data(
        gray,
        config="--oem 3 --psm 6",
        output_type=Output.DICT,
    )
    lines = _group_ocr_lines(
        ocr_data,
        image_width=width * scale_factor,
        image_height=height * scale_factor,
    )
    raw_text = "\n".join(line.text for line in lines)

    title_block = _parse_title_block(lines, filename=filename) if lines else None
    bom_items = _parse_bom_items(lines)
    annotations = _classify_annotations(lines)

    return OcrExtractionResult(
        raw_text=raw_text,
        title_block=title_block,
        bom_items=bom_items,
        annotations=annotations,
    )
