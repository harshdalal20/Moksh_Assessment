"""Unit tests for multi-format PDF/SVG/DXF/STEP parsing and high-res tiling/cropping."""

from __future__ import annotations

import io
from pathlib import Path

import cv2
import ezdxf
import pymupdf as fitz
import numpy as np

from app.services.image_processing.tiling import (
    RegionCrop,
    detect_bom_table_bbox,
    generate_high_res_crops_and_tiles,
    tile_to_sheet_bbox,
)
from app.services.ingestion.vector_parser import (
    parse_dxf_document,
    parse_pdf_document,
    parse_step_document,
    parse_svg_document,
)


def _make_multipage_pdf_bytes() -> bytes:
    doc = fitz.open()
    page1 = doc.new_page(width=600, height=400)
    page1.insert_text((50, 80), "DWG NO: MT-PDF-001", fontsize=12)
    page1.insert_text((200, 200), "65.0 mm", fontsize=11, rotate=90)
    page1.draw_rect(fitz.Rect(40, 40, 560, 360))

    page2 = doc.new_page(width=600, height=400)
    page2.insert_text((60, 100), "SHEET 2 BOM CONTINUATION", fontsize=12)
    return doc.tobytes()


def test_parse_multipage_pdf_extracts_sheets_and_rotated_text() -> None:
    pdf_bytes = _make_multipage_pdf_bytes()
    sheets = parse_pdf_document(pdf_bytes)

    assert len(sheets) == 2
    assert sheets[0].sheet_number == 1
    assert sheets[0].total_sheets == 2
    assert sheets[1].sheet_number == 2
    assert sheets[0].source_format == "pdf"
    assert sheets[0].vector_metadata["rotated_text_lines"] >= 1
    assert any("MT-PDF-001" in t.text for t in sheets[0].text_elements)
    assert any(abs(t.rotation_deg) >= 85.0 for t in sheets[0].text_elements)
    assert sheets[0].rendered_png_bytes.startswith(b"\x89PNG")


def test_parse_svg_and_dxf_extract_geometry_and_text() -> None:
    svg_bytes = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">'
        b'<rect x="20" y="20" width="360" height="260" />'
        b'<path d="M 40 40 L 200 40 L 200 180 Z" />'
        b'<text x="50" y="60" transform="rotate(45 50 60)">120.0 mm</text>'
        b"</svg>"
    )
    svg_sheets = parse_svg_document(svg_bytes)
    assert len(svg_sheets) == 1
    assert svg_sheets[0].source_format == "svg"
    assert svg_sheets[0].vector_metadata["path_count"] >= 2
    assert svg_sheets[0].text_elements[0].rotation_deg == 45.0
    assert svg_sheets[0].rendered_png_bytes.startswith(b"\x89PNG")

    dxf_doc = ezdxf.new("R2010")
    msp = dxf_doc.modelspace()
    msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "OUTLINE"})
    msp.add_circle((50, 50), 15, dxfattribs={"layer": "HOLES"})
    msp.add_text("Ø15.0 +/- 0.05", dxfattribs={"insert": (55, 55), "rotation": 90})
    buf = io.StringIO()
    dxf_doc.write(buf)
    dxf_sheets = parse_dxf_document(buf.getvalue().encode("utf-8"))

    assert len(dxf_sheets) == 1
    assert dxf_sheets[0].source_format == "dxf"
    assert "OUTLINE" in dxf_sheets[0].vector_metadata["layers"]
    assert dxf_sheets[0].vector_metadata["rotated_text_lines"] == 1
    assert any("15.0" in t.text for t in dxf_sheets[0].text_elements)


def test_parse_step_extracts_3d_bounds_and_assembly_hierarchy() -> None:
    step_text = "\n".join(
        [
            "ISO-10303-21;",
            "HEADER;",
            "ENDSEC;",
            "DATA;",
            "#10=PRODUCT('ASM-100','Main Bracket Assembly','',(#1));",
            "#11=PRODUCT('PLT-101','Base Plate','',(#1));",
            "#12=NEXT_ASSEMBLY_USAGE_OCCURRENCE('NAUO1','child','desc',#10,#11,$);",
            "#20=MANIFOLD_SOLID_BREP('Body1',#30);",
            "#21=CARTESIAN_POINT('p1',(0.0,0.0,0.0));",
            "#22=CARTESIAN_POINT('p2',(120.0,65.0,15.0));",
            "ENDSEC;",
            "END-ISO-10303-21;",
        ]
    ).encode("utf-8")

    sheets = parse_step_document(step_text, "bracket.step")
    assert len(sheets) == 1
    sheet = sheets[0]
    assert sheet.source_format == "step"
    assert sheet.vector_metadata["product_count"] == 2
    assert sheet.vector_metadata["brep_solids"] == 1
    assert len(sheet.bom_nodes) == 2
    assert sheet.bom_nodes[0].assembly_level == 0
    assert sheet.bom_nodes[1].assembly_level == 1
    assert sheet.bom_nodes[1].parent_item_number == 1


def test_step_bounds_accept_integer_trailing_decimal_and_scientific_coordinates():
    step = b"""ISO-10303-21; DATA;
    #1=CARTESIAN_POINT('',(0.,-.5,1E-3));
    #2=CARTESIAN_POINT('',(120.,6.5E1,15));
    ENDSEC; END-ISO-10303-21;"""
    sheet = parse_step_document(step, 'coordinates.step')[0]
    assert sheet.vector_metadata['cartesian_points'] == 2
    assert sheet.vector_metadata['bounds_3d'] == {
        'x_min': 0.0, 'x_max': 120.0,
        'y_min': -0.5, 'y_max': 65.0,
        'z_min': 0.001, 'z_max': 15.0,
    }


def test_tiling_and_bom_grid_detection_and_coordinate_mapping(tmp_path: Path) -> None:
    img = np.full((1800, 2400, 3), 255, dtype=np.uint8)
    # Draw a gridded BOM table in top-right quadrant
    cv2.rectangle(img, (1200, 100), (2200, 600), (0, 0, 0), 3)
    for y in (200, 300, 400, 500):
        cv2.line(img, (1200, y), (2200, y), (0, 0, 0), 2)
    for x in (1400, 1700, 2000):
        cv2.line(img, (x, 100), (x, 600), (0, 0, 0), 2)

    img_path = tmp_path / "large_blueprint.png"
    cv2.imwrite(str(img_path), img)

    detected = detect_bom_table_bbox(img)
    assert detected is not None
    assert detected[0] >= 0.45 and detected[1] <= 0.15

    crops = generate_high_res_crops_and_tiles(
        img_path, tmp_path / "processed", prefix="bp1"
    )
    types = {c.region_type for c in crops}
    assert {"title_block", "bom_table", "tile"} <= types
    assert sum(1 for c in crops if c.region_type == "tile") == 4  # 2x2 tiles

    # Verify coordinate mapping back to full sheet
    sample_region = RegionCrop(
        region_type="tile",
        image_path=img_path,
        norm_x=0.5,
        norm_y=0.5,
        norm_w=0.5,
        norm_h=0.5,
    )
    sx, sy, sw, sh = tile_to_sheet_bbox(0.2, 0.4, 0.2, 0.1, sample_region)
    assert abs(sx - 0.6) < 1e-6
    assert abs(sy - 0.7) < 1e-6
    assert abs(sw - 0.1) < 1e-6
    assert abs(sh - 0.05) < 1e-6
