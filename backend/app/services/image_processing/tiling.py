"""High-resolution blueprint tiling, region cropping, and OpenCV table detection."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.services.extraction.coordinates import clamp_normalized_bbox


@dataclass(frozen=True, slots=True)
class RegionCrop:
    """Cropped region or tile from a drawing sheet with normalized full-sheet coordinates."""

    region_type: str  # "title_block" | "bom_table" | "tile"
    image_path: Path
    norm_x: float
    norm_y: float
    norm_w: float
    norm_h: float
    label: str = ""


def tile_to_sheet_bbox(
    local_x: float,
    local_y: float,
    local_w: float,
    local_h: float,
    region: RegionCrop,
) -> tuple[float, float, float, float]:
    """Map normalized [0, 1] coordinates inside a crop/tile back to full-sheet [0, 1]."""
    sheet_x = region.norm_x + local_x * region.norm_w
    sheet_y = region.norm_y + local_y * region.norm_h
    sheet_w = local_w * region.norm_w
    sheet_h = local_h * region.norm_h
    return clamp_normalized_bbox(sheet_x, sheet_y, sheet_w, sheet_h)


def detect_bom_table_bbox(image_bgr: np.ndarray) -> tuple[float, float, float, float] | None:
    """Locate a tabular BOM/parts-list grid via OpenCV horizontal/vertical line morphology."""
    height, width = image_bgr.shape[:2]
    if width < 100 or height < 100:
        return None

    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    thresh = cv2.adaptiveThreshold(
        ~gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 15, -2
    )

    horiz_len = max(25, width // 30)
    vert_len = max(25, height // 30)
    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_len, 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, vert_len))

    horiz = cv2.dilate(cv2.erode(thresh, horiz_kernel), horiz_kernel)
    vert = cv2.dilate(cv2.erode(thresh, vert_kernel), vert_kernel)
    grid = cv2.bitwise_or(horiz, vert)

    contours, _ = cv2.findContours(grid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best_bbox: tuple[float, float, float, float] | None = None
    best_area = 0.0
    total_area = float(width * height)

    for cnt in contours:
        x, y, w, h = cv2.boundingRect(cnt)
        area = float(w * h)
        if area < total_area * 0.015 or area > total_area * 0.65:
            continue
        # Check that both horizontal and vertical line pixels exist inside this box
        roi_h = cv2.countNonZero(horiz[y : y + h, x : x + w])
        roi_v = cv2.countNonZero(vert[y : y + h, x : x + w])
        if roi_h < 20 or roi_v < 20:
            continue
        # Prefer table-like regions (not bottom-right narrow strip unless sizable)
        if area > best_area:
            best_area = area
            best_bbox = clamp_normalized_bbox(
                x / width, y / height, w / width, h / height
            )

    return best_bbox


def _save_crop(
    image_bgr: np.ndarray,
    norm_bbox: tuple[float, float, float, float],
    dest_path: Path,
) -> tuple[float, float, float, float] | None:
    h, w = image_bgr.shape[:2]
    nx, ny, nw, nh = clamp_normalized_bbox(*norm_bbox)
    x0 = max(0, int(round(nx * w)))
    y0 = max(0, int(round(ny * h)))
    x1 = min(w, int(round((nx + nw) * w)))
    y1 = min(h, int(round((ny + nh) * h)))
    if x1 - x0 < 16 or y1 - y0 < 16:
        return None
    crop = image_bgr[y0:y1, x0:x1]
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest_path), crop)
    return x0 / w, y0 / h, (x1 - x0) / w, (y1 - y0) / h


def generate_high_res_crops_and_tiles(
    image_path: Path,
    processed_dir: Path,
    prefix: str,
    *,
    tile_threshold_px: int = 1600,
    overlap: float = 0.12,
) -> list[RegionCrop]:
    """Create targeted Title Block/BOM crops and overlapping tiles for large blueprints."""
    image_bgr = cv2.imread(str(image_path))
    if image_bgr is None:
        return []

    height, width = image_bgr.shape[:2]
    crops: list[RegionCrop] = []

    # 1. Title Block crop (standard engineering drawing bottom-right corner)
    tb_norm = (0.48, 0.66, 0.52, 0.34)
    tb_path = processed_dir / f"{prefix}_title_block.png"
    saved_tb = _save_crop(image_bgr, tb_norm, tb_path)
    if saved_tb is not None:
        crops.append(
            RegionCrop(
                region_type="title_block",
                image_path=tb_path,
                norm_x=saved_tb[0],
                norm_y=saved_tb[1],
                norm_w=saved_tb[2],
                norm_h=saved_tb[3],
                label="Title Block Region",
            )
        )

    # 2. BOM Table crop (OpenCV grid detector or upper-right/top-left fallback)
    detected_bom = detect_bom_table_bbox(image_bgr)
    bom_norm = detected_bom or (0.45, 0.0, 0.55, 0.55)
    bom_path = processed_dir / f"{prefix}_bom_table.png"
    saved_bom = _save_crop(image_bgr, bom_norm, bom_path)
    if saved_bom is not None:
        crops.append(
            RegionCrop(
                region_type="bom_table",
                image_path=bom_path,
                norm_x=saved_bom[0],
                norm_y=saved_bom[1],
                norm_w=saved_bom[2],
                norm_h=saved_bom[3],
                label="BOM / Table Region",
            )
        )

    # 3. High-resolution overlapping grid tiles for dense/large drawings
    max_dim = max(width, height)
    if max_dim >= tile_threshold_px:
        grid_n = 3 if max_dim >= 3200 else 2
        step = 1.0 / grid_n
        for row in range(grid_n):
            for col in range(grid_n):
                x0 = max(0.0, col * step - (overlap if col > 0 else 0.0))
                y0 = max(0.0, row * step - (overlap if row > 0 else 0.0))
                x1 = min(1.0, (col + 1) * step + (overlap if col < grid_n - 1 else 0.0))
                y1 = min(1.0, (row + 1) * step + (overlap if row < grid_n - 1 else 0.0))
                tile_path = processed_dir / f"{prefix}_tile_r{row}_c{col}.png"
                saved_tile = _save_crop(
                    image_bgr, (x0, y0, x1 - x0, y1 - y0), tile_path
                )
                if saved_tile is not None:
                    crops.append(
                        RegionCrop(
                            region_type="tile",
                            image_path=tile_path,
                            norm_x=saved_tile[0],
                            norm_y=saved_tile[1],
                            norm_w=saved_tile[2],
                            norm_h=saved_tile[3],
                            label=f"Tile ({row + 1},{col + 1})",
                        )
                    )

    return crops
