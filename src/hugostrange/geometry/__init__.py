"""Geometry generation: scene graph -> 3D solids (Python core; hot paths can
move behind this interface to Rust later without touching callers)."""

from hugostrange.geometry.build import build_scene_geometry, export_model, node_name
from hugostrange.geometry.floors import floor_slab
from hugostrange.geometry.roof import level_footprint, roof_solid
from hugostrange.geometry.walls import wall_footprint, wall_solid

__all__ = [
    "build_scene_geometry",
    "export_model",
    "floor_slab",
    "level_footprint",
    "node_name",
    "roof_solid",
    "wall_footprint",
    "wall_solid",
]
