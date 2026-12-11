"""Canonical 30-class Voxel51/FloorPlanCAD taxonomy constants and lookup helpers."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FloorPlanClassDef:
    """Definition of a single canonical FloorPlanCAD annotation class."""

    id: int
    name: str
    category_group: str
    is_stuff: bool
    display_color: str


CATEGORY_GROUPS: tuple[str, ...] = (
    "doors",
    "windows_openings",
    "stairs",
    "appliances",
    "furniture",
    "equipment",
    "structural",
)

# 28 countable "thing" classes + 2 "stuff" classes (wall, parking) = 30 total classes.
FLOORPLANCAD_CLASSES: tuple[FloorPlanClassDef, ...] = (
    # Doors (3)
    FloorPlanClassDef(1, "single_door", "doors", False, "#E11D48"),
    FloorPlanClassDef(2, "double_door", "doors", False, "#BE123C"),
    FloorPlanClassDef(3, "sliding_door", "doors", False, "#FB7185"),
    # Windows / openings (4)
    FloorPlanClassDef(4, "window", "windows_openings", False, "#0284C7"),
    FloorPlanClassDef(5, "bay_window", "windows_openings", False, "#0369A1"),
    FloorPlanClassDef(6, "blind_window", "windows_openings", False, "#38BDF8"),
    FloorPlanClassDef(7, "opening_symbol", "windows_openings", False, "#0EA5E9"),
    # Stairs (1)
    FloorPlanClassDef(8, "stair", "stairs", False, "#D97706"),
    # Appliances (3)
    FloorPlanClassDef(9, "gas_stove", "appliances", False, "#EA580C"),
    FloorPlanClassDef(10, "refrigerator", "appliances", False, "#F97316"),
    FloorPlanClassDef(11, "washing_machine", "appliances", False, "#FB923C"),
    # Furniture (11)
    FloorPlanClassDef(12, "sofa", "furniture", False, "#7C3AED"),
    FloorPlanClassDef(13, "bed", "furniture", False, "#6D28D9"),
    FloorPlanClassDef(14, "chair", "furniture", False, "#8B5CF6"),
    FloorPlanClassDef(15, "table", "furniture", False, "#A78BFA"),
    FloorPlanClassDef(16, "bedside_cupboard", "furniture", False, "#9333EA"),
    FloorPlanClassDef(17, "tv_cabinet", "furniture", False, "#A855F7"),
    FloorPlanClassDef(18, "half_height_cabinet", "furniture", False, "#C084FC"),
    FloorPlanClassDef(19, "high_cabinet", "furniture", False, "#5B21B6"),
    FloorPlanClassDef(20, "wardrobe", "furniture", False, "#4C1D95"),
    FloorPlanClassDef(21, "sink", "furniture", False, "#0D9488"),
    FloorPlanClassDef(22, "bath", "furniture", False, "#14B8A6"),
    # Equipment (6)
    FloorPlanClassDef(23, "bath_tub", "equipment", False, "#059669"),
    FloorPlanClassDef(24, "squat_toilet", "equipment", False, "#10B981"),
    FloorPlanClassDef(25, "urinal", "equipment", False, "#34D399"),
    FloorPlanClassDef(26, "toilet", "equipment", False, "#047857"),
    FloorPlanClassDef(27, "elevator", "equipment", False, "#4F46E5"),
    FloorPlanClassDef(28, "escalator", "equipment", False, "#6366F1"),
    # Structural / region "stuff" classes (2)
    FloorPlanClassDef(29, "wall", "structural", True, "#334155"),
    FloorPlanClassDef(30, "parking", "structural", True, "#64748B"),
)

FLOORPLANCAD_CLASS_BY_NAME: dict[str, FloorPlanClassDef] = {
    cls.name: cls for cls in FLOORPLANCAD_CLASSES
}
FLOORPLANCAD_CLASS_NAMES: frozenset[str] = frozenset(FLOORPLANCAD_CLASS_BY_NAME.keys())
STUFF_CLASS_NAMES: frozenset[str] = frozenset(
    cls.name for cls in FLOORPLANCAD_CLASSES if cls.is_stuff
)


def is_valid_class_name(name: str) -> bool:
    """Return True if name is one of the 30 canonical FloorPlanCAD classes."""
    return name in FLOORPLANCAD_CLASS_BY_NAME


def get_class_def(name: str) -> FloorPlanClassDef | None:
    """Return the FloorPlanClassDef for a canonical class name, or None."""
    return FLOORPLANCAD_CLASS_BY_NAME.get(name)
