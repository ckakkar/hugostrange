"""Floor slabs per room, extruded downward so finished floor sits at z=0."""

from __future__ import annotations

import trimesh
from shapely.geometry import Polygon

from hugostrange.schema.scene import Room


def floor_slab(room: Room, slab_thickness: float) -> trimesh.Trimesh:
    mesh = trimesh.creation.extrude_polygon(Polygon(room.polygon), slab_thickness)
    mesh.apply_translation([0.0, 0.0, -slab_thickness])
    return mesh
