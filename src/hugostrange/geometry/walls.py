"""Wall solids: buffer the centreline, extrude, boolean-cut openings."""

from __future__ import annotations

import math

import trimesh
from shapely.geometry import LineString, Polygon

from hugostrange.schema.scene import Opening, OpeningType, Wall

# Cutter boxes are made deeper than the wall so the boolean always punches
# fully through regardless of centreline buffering artefacts.
_CUT_DEPTH_FACTOR = 3.0


def wall_footprint(wall: Wall) -> Polygon:
    line = LineString(wall.polyline)
    return line.buffer(wall.thickness / 2.0, cap_style="flat", join_style="mitre")


def _opening_cutter(wall: Wall, opening: Opening) -> trimesh.Trimesh:
    if opening.height is None:
        raise ValueError(
            f"Opening {opening.opening_id!r} has no height — resolution must run first."
        )
    if opening.type is OpeningType.WINDOW and opening.sill_height is None:
        raise ValueError(
            f"Window {opening.opening_id!r} has no sill height — resolution must run first."
        )
    sill = opening.sill_height or 0.0  # doors sit on the floor

    line = LineString(wall.polyline)
    position = min(max(opening.position, 0.0), line.length)
    centre = line.interpolate(position)
    probe = 1.0  # mm each side to sample the local tangent
    before = line.interpolate(max(position - probe, 0.0))
    after = line.interpolate(min(position + probe, line.length))
    angle = math.atan2(after.y - before.y, after.x - before.x)

    box = trimesh.creation.box(
        extents=[opening.width, wall.thickness * _CUT_DEPTH_FACTOR, opening.height]
    )
    box.apply_transform(trimesh.transformations.rotation_matrix(angle, [0, 0, 1]))
    box.apply_translation([centre.x, centre.y, sill + opening.height / 2.0])
    return box


def wall_solid(wall: Wall, height: float) -> trimesh.Trimesh:
    """Extrude a wall to ``height`` mm and cut its door/window openings."""
    mesh = trimesh.creation.extrude_polygon(wall_footprint(wall), height)
    cutters = [_opening_cutter(wall, opening) for opening in wall.openings]
    if cutters:
        mesh = trimesh.boolean.difference([mesh, *cutters], engine="manifold")
    return mesh
