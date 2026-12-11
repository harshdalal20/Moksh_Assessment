"""Programmatic multi-format parser and raster preview renderer for PDF, SVG, DXF, and STEP."""

from __future__ import annotations

import io
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import ezdxf
import pymupdf as fitz
from PIL import Image, ImageDraw
from svgpathtools import parse_path

from app.services.extraction.coordinates import clamp_normalized_bbox
from app.services.ingestion.step_assembly import parse_step_assembly


@dataclass(frozen=True, slots=True)
class ProgrammaticTextElement:
    """Text entity extracted programmatically with normalized box and optional rotation."""

    text: str
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    rotation_deg: float = 0.0


@dataclass(frozen=True, slots=True)
class ProgrammaticBomNode:
    """Assembly/BOM item extracted programmatically (e.g., from STEP assemblies)."""

    item_number: int
    part_number: str
    description: str
    quantity: int
    material: str | None = None
    assembly_level: int = 0
    parent_item_number: int | None = None


@dataclass(slots=True)
class ParsedDocumentSheet:
    """Normalized representation of one rendered sheet from PDF, SVG, DXF, or STEP."""

    sheet_number: int
    total_sheets: int
    rendered_png_bytes: bytes
    width: int
    height: int
    channels: int = 3
    source_format: str = "pdf"
    vector_metadata: dict[str, Any] = field(default_factory=dict)
    text_elements: list[ProgrammaticTextElement] = field(default_factory=list)
    bom_nodes: list[ProgrammaticBomNode] = field(default_factory=list)


def _pil_to_png_bytes(img: Image.Image) -> tuple[bytes, int, int]:
    rgb = img.convert("RGB")
    buf = io.BytesIO()
    rgb.save(buf, format="PNG")
    return buf.getvalue(), rgb.width, rgb.height


def parse_pdf_document(raw_bytes: bytes) -> list[ParsedDocumentSheet]:
    """Parse all pages of a PDF using PyMuPDF, preserving vector text + rotation."""
    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Invalid or unreadable PDF file: {exc}") from exc

    try:
        if doc.page_count == 0:
            raise ValueError("Uploaded PDF contains 0 pages.")

        total_pages = doc.page_count
        sheets: list[ParsedDocumentSheet] = []

        for page_idx in range(total_pages):
            page = doc.load_page(page_idx)
            rect = page.rect
            page_w = max(1.0, float(rect.width))
            page_h = max(1.0, float(rect.height))

            # Render at ~144-216 DPI while capping extreme dimensions
            zoom = min(2.5, 2400.0 / max(page_w, page_h))
            zoom = max(1.5, zoom)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            png_bytes = pix.tobytes("png")

            text_elements: list[ProgrammaticTextElement] = []
            rotated_count = 0
            text_dict = page.get_text("dict")
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_text = "".join(str(s.get("text", "")) for s in spans).strip()
                    if not line_text:
                        continue
                    bbox = line.get("bbox")
                    if not bbox or len(bbox) != 4:
                        continue
                    x0, y0, x1, y1 = (float(v) for v in bbox)
                    nx, ny, nw, nh = clamp_normalized_bbox(
                        x0 / page_w,
                        y0 / page_h,
                        max(0.005, (x1 - x0) / page_w),
                        max(0.005, (y1 - y0) / page_h),
                    )
                    dx, dy = line.get("dir", (1.0, 0.0))
                    rot_deg = round(math.degrees(math.atan2(-float(dy), float(dx))), 1)
                    if abs(rot_deg) > 2.0:
                        rotated_count += 1
                    text_elements.append(
                        ProgrammaticTextElement(
                            text=line_text,
                            bbox_x=nx,
                            bbox_y=ny,
                            bbox_w=nw,
                            bbox_h=nh,
                            rotation_deg=rot_deg,
                        )
                    )

            vector_drawings = page.get_drawings()
            sheets.append(
                ParsedDocumentSheet(
                    sheet_number=page_idx + 1,
                    total_sheets=total_pages,
                    rendered_png_bytes=png_bytes,
                    width=pix.width,
                    height=pix.height,
                    channels=3,
                    source_format="pdf",
                    vector_metadata={
                        "format": "pdf",
                        "page_number": page_idx + 1,
                        "total_pages": total_pages,
                        "vector_text_lines": len(text_elements),
                        "rotated_text_lines": rotated_count,
                        "vector_paths": len(vector_drawings),
                        "has_vector_text": len(text_elements) > 0,
                    },
                    text_elements=text_elements,
                )
            )
        return sheets
    finally:
        doc.close()


def _parse_svg_number(val: str | None, default: float) -> float:
    if not val:
        return default
    cleaned = re.sub(r"[^0-9.\-+eE]", "", val)
    try:
        parsed = float(cleaned)
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _extract_svg_rotation(transform: str | None) -> float:
    if not transform:
        return 0.0
    m = re.search(r"rotate\(\s*([-+]?\d+(?:\.\d+)?)", transform)
    return float(m.group(1)) if m else 0.0


def parse_svg_document(raw_bytes: bytes) -> list[ParsedDocumentSheet]:
    """Parse an SVG vector CAD drawing and render a high-resolution PNG preview."""
    try:
        root = ET.fromstring(raw_bytes.decode("utf-8", errors="replace"))
    except ET.ParseError as exc:
        raise ValueError(f"Invalid SVG XML file: {exc}") from exc

    view_box = root.attrib.get("viewBox")
    vb_x, vb_y = 0.0, 0.0
    vb_w = _parse_svg_number(root.attrib.get("width"), 1000.0)
    vb_h = _parse_svg_number(root.attrib.get("height"), 800.0)
    if view_box:
        parts = [p for p in re.split(r"[\s,]+", view_box.strip()) if p]
        if len(parts) == 4:
            try:
                vb_x, vb_y, vb_w, vb_h = (float(p) for p in parts)
                vb_w = max(1.0, vb_w)
                vb_h = max(1.0, vb_h)
            except ValueError:
                pass

    canvas_w = 1400
    canvas_h = max(400, min(2000, int(round(canvas_w * (vb_h / vb_w)))))
    img = Image.new("RGB", (canvas_w, canvas_h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    def map_pt(x: float, y: float) -> tuple[float, float]:
        return (
            ((x - vb_x) / vb_w) * canvas_w,
            ((y - vb_y) / vb_h) * canvas_h,
        )

    text_elements: list[ProgrammaticTextElement] = []
    path_count = 0
    line_count = 0
    rotated_count = 0

    for elem in root.iter():
        tag = elem.tag.split("}")[-1].lower()
        if tag == "line":
            x1 = _parse_svg_number(elem.attrib.get("x1"), 0.0)
            y1 = _parse_svg_number(elem.attrib.get("y1"), 0.0)
            x2 = _parse_svg_number(elem.attrib.get("x2"), 0.0)
            y2 = _parse_svg_number(elem.attrib.get("y2"), 0.0)
            draw.line([map_pt(x1, y1), map_pt(x2, y2)], fill=(30, 41, 59), width=2)
            line_count += 1
        elif tag == "rect":
            x = _parse_svg_number(elem.attrib.get("x"), 0.0)
            y = _parse_svg_number(elem.attrib.get("y"), 0.0)
            w = _parse_svg_number(elem.attrib.get("width"), 0.0)
            h = _parse_svg_number(elem.attrib.get("height"), 0.0)
            if w > 0 and h > 0:
                p0 = map_pt(x, y)
                p1 = map_pt(x + w, y + h)
                draw.rectangle([p0, p1], outline=(30, 41, 59), width=2)
                path_count += 1
        elif tag == "circle":
            cx = _parse_svg_number(elem.attrib.get("cx"), 0.0)
            cy = _parse_svg_number(elem.attrib.get("cy"), 0.0)
            r = _parse_svg_number(elem.attrib.get("r"), 0.0)
            if r > 0:
                p0 = map_pt(cx - r, cy - r)
                p1 = map_pt(cx + r, cy + r)
                draw.ellipse([p0, p1], outline=(30, 41, 59), width=2)
                path_count += 1
        elif tag == "path" and elem.attrib.get("d"):
            try:
                parsed_path = parse_path(elem.attrib["d"])
                path_count += 1
                for seg in parsed_path:
                    pts = []
                    for step in range(9):
                        c = seg.point(step / 8.0)
                        pts.append(map_pt(c.real, c.imag))
                    if len(pts) >= 2:
                        draw.line(pts, fill=(15, 23, 42), width=2)
            except Exception:
                continue
        elif tag == "text":
            txt = "".join(elem.itertext()).strip()
            if not txt:
                continue
            tx = _parse_svg_number(elem.attrib.get("x"), vb_x + vb_w * 0.05)
            ty = _parse_svg_number(elem.attrib.get("y"), vb_y + vb_h * 0.05)
            rot = _extract_svg_rotation(elem.attrib.get("transform"))
            if abs(rot) > 2.0:
                rotated_count += 1
            px_pt = map_pt(tx, ty)
            draw.text((px_pt[0], max(0.0, px_pt[1] - 12)), txt, fill=(15, 23, 42))
            nx, ny, nw, nh = clamp_normalized_bbox(
                (tx - vb_x) / vb_w,
                max(0.0, (ty - vb_y) / vb_h - 0.025),
                min(0.4, max(0.04, len(txt) * 0.01)),
                0.03,
            )
            text_elements.append(
                ProgrammaticTextElement(
                    text=txt,
                    bbox_x=nx,
                    bbox_y=ny,
                    bbox_w=nw,
                    bbox_h=nh,
                    rotation_deg=rot,
                )
            )

    png_bytes, out_w, out_h = _pil_to_png_bytes(img)
    return [
        ParsedDocumentSheet(
            sheet_number=1,
            total_sheets=1,
            rendered_png_bytes=png_bytes,
            width=out_w,
            height=out_h,
            channels=3,
            source_format="svg",
            vector_metadata={
                "format": "svg",
                "view_box": [vb_x, vb_y, vb_w, vb_h],
                "path_count": path_count,
                "line_count": line_count,
                "vector_text_lines": len(text_elements),
                "rotated_text_lines": rotated_count,
                "has_vector_text": len(text_elements) > 0,
            },
            text_elements=text_elements,
        )
    ]


def parse_dxf_document(raw_bytes: bytes) -> list[ParsedDocumentSheet]:
    """Parse a 2D CAD DXF file with ezdxf and render modelspace geometry to PNG."""
    try:
        text_stream = io.StringIO(raw_bytes.decode("utf-8", errors="replace"))
        doc = ezdxf.read(text_stream)
    except Exception as exc:
        raise ValueError(f"Invalid or unsupported DXF file: {exc}") from exc

    msp = doc.modelspace()
    pts_x: list[float] = []
    pts_y: list[float] = []
    lines_to_draw: list[tuple[tuple[float, float], tuple[float, float]]] = []
    circles_to_draw: list[tuple[float, float, float]] = []
    raw_texts: list[tuple[str, float, float, float]] = []
    layers: set[str] = set()
    entity_counts: dict[str, int] = {}

    def record_pt(x: float, y: float) -> None:
        pts_x.append(x)
        pts_y.append(y)

    for entity in msp:
        etype = entity.dxftype()
        entity_counts[etype] = entity_counts.get(etype, 0) + 1
        layer = getattr(entity.dxf, "layer", "0")
        layers.add(str(layer))

        if etype == "LINE":
            s = entity.dxf.start
            e = entity.dxf.end
            record_pt(s.x, s.y)
            record_pt(e.x, e.y)
            lines_to_draw.append(((s.x, s.y), (e.x, e.y)))
        elif etype == "LWPOLYLINE":
            poly_pts = [(float(p[0]), float(p[1])) for p in entity.get_points()]
            for p in poly_pts:
                record_pt(p[0], p[1])
            for i in range(len(poly_pts) - 1):
                lines_to_draw.append((poly_pts[i], poly_pts[i + 1]))
            if entity.closed and len(poly_pts) >= 2:
                lines_to_draw.append((poly_pts[-1], poly_pts[0]))
        elif etype == "CIRCLE":
            c = entity.dxf.center
            r = float(entity.dxf.radius)
            record_pt(c.x - r, c.y - r)
            record_pt(c.x + r, c.y + r)
            circles_to_draw.append((c.x, c.y, r))
        elif etype in {"TEXT", "MTEXT"}:
            ins = entity.dxf.insert
            txt = (
                entity.plain_text()
                if hasattr(entity, "plain_text")
                else str(getattr(entity.dxf, "text", ""))
            ).strip()
            rot = float(getattr(entity.dxf, "rotation", 0.0) or 0.0)
            if txt:
                record_pt(ins.x, ins.y)
                raw_texts.append((txt, ins.x, ins.y, rot))
        elif etype == "INSERT":
            for attrib in getattr(entity, "attribs", []):
                txt = str(getattr(attrib.dxf, "text", "") or "").strip()
                ins = attrib.dxf.insert
                rot = float(getattr(attrib.dxf, "rotation", 0.0) or 0.0)
                if txt:
                    record_pt(ins.x, ins.y)
                    raw_texts.append((txt, ins.x, ins.y, rot))

    min_x = min(pts_x) if pts_x else 0.0
    max_x = max(pts_x) if pts_x else 100.0
    min_y = min(pts_y) if pts_y else 0.0
    max_y = max(pts_y) if pts_y else 100.0
    span_x = max(1e-3, max_x - min_x)
    span_y = max(1e-3, max_y - min_y)

    canvas_w = 1400
    canvas_h = max(600, min(1800, int(round(canvas_w * (span_y / span_x)))))
    pad = 48.0
    img = Image.new("RGB", (canvas_w, canvas_h), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    def to_px(x: float, y: float) -> tuple[float, float]:
        nx = (x - min_x) / span_x
        # DXF Y-axis points up -> invert for image Y-down coordinates
        ny = 1.0 - (y - min_y) / span_y
        return (
            pad + nx * (canvas_w - 2 * pad),
            pad + ny * (canvas_h - 2 * pad),
        )

    for p0, p1 in lines_to_draw:
        draw.line([to_px(*p0), to_px(*p1)], fill=(30, 41, 59), width=2)
    for cx, cy, r in circles_to_draw:
        p0 = to_px(cx - r, cy + r)
        p1 = to_px(cx + r, cy - r)
        draw.ellipse([p0, p1], outline=(30, 41, 59), width=2)

    text_elements: list[ProgrammaticTextElement] = []
    rotated_count = 0
    for txt, tx, ty, rot in raw_texts:
        if abs(rot) > 2.0:
            rotated_count += 1
        px_x, px_y = to_px(tx, ty)
        draw.text((px_x, max(4.0, px_y - 10)), txt, fill=(15, 23, 42))
        nx, ny, nw, nh = clamp_normalized_bbox(
            px_x / canvas_w,
            max(0.0, (px_y - 12) / canvas_h),
            min(0.4, max(0.04, len(txt) * 0.009)),
            0.03,
        )
        text_elements.append(
            ProgrammaticTextElement(
                text=txt,
                bbox_x=nx,
                bbox_y=ny,
                bbox_w=nw,
                bbox_h=nh,
                rotation_deg=rot,
            )
        )

    png_bytes, out_w, out_h = _pil_to_png_bytes(img)
    return [
        ParsedDocumentSheet(
            sheet_number=1,
            total_sheets=1,
            rendered_png_bytes=png_bytes,
            width=out_w,
            height=out_h,
            channels=3,
            source_format="dxf",
            vector_metadata={
                "format": "dxf",
                "dxf_version": doc.dxfversion,
                "layers": sorted(layers),
                "entity_counts": entity_counts,
                "vector_text_lines": len(text_elements),
                "rotated_text_lines": rotated_count,
                "has_vector_text": len(text_elements) > 0,
            },
            text_elements=text_elements,
        )
    ]


def parse_step_document(raw_bytes: bytes, filename: str) -> list[ParsedDocumentSheet]:
    """Parse an ISO-10303-21 ASCII STEP 3D CAD file for assembly tree, geometry, and preview."""
    text = raw_bytes.decode("utf-8", errors="replace")
    if "ISO-10303-21" not in text and "STEP" not in text.upper():
        raise ValueError("Invalid STEP file: missing ISO-10303-21 header.")

    products = re.findall(
        r"#(\d+)\s*=\s*PRODUCT\s*\(\s*'([^']*)'\s*,\s*'([^']*)'", text, re.IGNORECASE
    )
    assembly_rows, assembly_link_count = parse_step_assembly(text)
    step_number = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    points_raw = re.findall(
        rf"CARTESIAN_POINT\s*\(\s*'(?:[^']|'')*'\s*,\s*\(\s*({step_number})\s*,\s*({step_number})\s*,\s*({step_number})\s*\)\s*\)",
        text,
        re.IGNORECASE,
    )
    brep_count = len(re.findall(r"MANIFOLD_SOLID_BREP\s*\(", text, re.IGNORECASE))
    face_count = len(re.findall(r"ADVANCED_FACE\s*\(", text, re.IGNORECASE))
    cylinder_count = len(re.findall(r"CYLINDRICAL_SURFACE\s*\(", text, re.IGNORECASE))

    pts = [(float(x), float(y), float(z)) for x, y, z in points_raw]
    if pts:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        zs = [p[2] for p in pts]
        bounds = {
            "x_min": min(xs),
            "x_max": max(xs),
            "y_min": min(ys),
            "y_max": max(ys),
            "z_min": min(zs),
            "z_max": max(zs),
        }
    else:
        bounds = {}

    bom_nodes = [ProgrammaticBomNode(**row) for row in assembly_rows]

    # Render an orthographic XY + XZ projection preview with STEP geometry summary
    canvas_w, canvas_h = 1200, 800
    img = Image.new("RGB", (canvas_w, canvas_h), color=(248, 250, 252))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, canvas_w - 20, canvas_h - 20], outline=(148, 163, 184), width=2)
    draw.text((40, 36), f"3D STEP CAD Summary: {filename}", fill=(15, 23, 42))
    draw.text(
        (40, 62),
        f"Products: {len(products)} | Assembly Links: {assembly_link_count} | "
        f"Solids (BREP): {brep_count} | Faces: {face_count} | Cylinders: {cylinder_count}",
        fill=(51, 65, 85),
    )

    if pts:
        span_x = max(1e-3, bounds["x_max"] - bounds["x_min"])
        span_y = max(1e-3, bounds["y_max"] - bounds["y_min"])
        draw.rectangle([40, 100, 1140, 620], fill=(255, 255, 255), outline=(203, 213, 225), width=1)
        for px, py, _pz in pts[:2000]:
            sx = 70 + ((px - bounds["x_min"]) / span_x) * 1020
            sy = 590 - ((py - bounds["y_min"]) / span_y) * 460
            draw.ellipse([sx - 3, sy - 3, sx + 3, sy + 3], fill=(37, 99, 235))

    text_elements: list[ProgrammaticTextElement] = []
    if bounds:
        ext_text = (
            f"3D Bounding Box: X={bounds['x_max'] - bounds['x_min']:.2f}, "
            f"Y={bounds['y_max'] - bounds['y_min']:.2f}, "
            f"Z={bounds['z_max'] - bounds['z_min']:.2f}"
        )
        draw.text((40, 650), ext_text, fill=(15, 23, 42))
        text_elements.append(
            ProgrammaticTextElement(
                text=ext_text,
                bbox_x=0.03,
                bbox_y=0.80,
                bbox_w=0.60,
                bbox_h=0.05,
                rotation_deg=0.0,
            )
        )

    png_bytes, out_w, out_h = _pil_to_png_bytes(img)
    return [
        ParsedDocumentSheet(
            sheet_number=1,
            total_sheets=1,
            rendered_png_bytes=png_bytes,
            width=out_w,
            height=out_h,
            channels=3,
            source_format="step",
            vector_metadata={
                "format": "step",
                "product_count": len(products),
                "assembly_links": assembly_link_count,
                "brep_solids": brep_count,
                "advanced_faces": face_count,
                "cylindrical_surfaces": cylinder_count,
                "cartesian_points": len(pts),
                "bounds_3d": bounds,
                "has_vector_text": True,
            },
            text_elements=text_elements,
            bom_nodes=bom_nodes,
        )
    ]


def parse_multiformat_document(raw_bytes: bytes, ext: str, filename: str) -> list[ParsedDocumentSheet]:
    """Dispatch PDF, SVG, DXF, or STEP parsing to the appropriate programmatic parser."""
    normalized = ext.lower()
    if normalized == ".pdf":
        return parse_pdf_document(raw_bytes)
    if normalized == ".svg":
        return parse_svg_document(raw_bytes)
    if normalized == ".dxf":
        return parse_dxf_document(raw_bytes)
    if normalized in {".step", ".stp"}:
        return parse_step_document(raw_bytes, filename=filename)
    raise ValueError(f"Unsupported CAD/document extension: {ext}")
