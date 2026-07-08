"""Roof generation from the level footprint (spec Phase 1: flat / gable).

Hip roofs are explicitly deferred — the straight-skeleton computation they
need is not worth building until a project demands it.
"""

from __future__ import annotations

import math

import numpy as np
import trimesh
from shapely import union_all
from shapely.geometry import Polygon

from hugostrange.geometry.walls import wall_footprint
from hugostrange.schema.scene import Level, RoofType


def level_footprint(level: Level) -> Polygon:
    """Union of room polygons and wall footprints — the massing outline."""
    parts = [Polygon(room.polygon) for room in level.rooms]
    parts.extend(wall_footprint(wall) for wall in level.walls)
    if not parts:
        raise ValueError(f"Level {level.level_id!r} has no rooms or walls to derive a footprint")
    merged = union_all(parts).buffer(0)
    if merged.geom_type == "MultiPolygon":
        merged = max(merged.geoms, key=lambda g: g.area)
    return merged


def _flat_roof(footprint: Polygon, top_z: float, thickness: float) -> trimesh.Trimesh:
    mesh = trimesh.creation.extrude_polygon(footprint, thickness)
    mesh.apply_translation([0.0, 0.0, top_z])
    return mesh


def _gable_roof(footprint: Polygon, top_z: float, pitch_deg: float) -> trimesh.Trimesh:
    """Simple gable over the footprint's minimum rotated rectangle, ridge on
    the long axis."""
    rect = footprint.minimum_rotated_rectangle
    c = [np.array(p) for p in rect.exterior.coords[:4]]
    if np.linalg.norm(c[1] - c[0]) >= np.linalg.norm(c[2] - c[1]):
        eave_pairs = (c[0], c[1], c[2], c[3])  # long edges: c0-c1, c3-c2
    else:
        eave_pairs = (c[1], c[2], c[3], c[0])
    p0, p1, p2, p3 = eave_pairs
    ridge_a = (p1 + p2) / 2.0
    ridge_b = (p3 + p0) / 2.0
    half_span = float(np.linalg.norm(p2 - p1)) / 2.0
    rise = half_span * math.tan(math.radians(pitch_deg))

    v = np.array(
        [
            [*p0, top_z],
            [*p1, top_z],
            [*p2, top_z],
            [*p3, top_z],
            [*ridge_a, top_z + rise],
            [*ridge_b, top_z + rise],
        ]
    )
    faces = np.array(
        [
            [0, 1, 4], [0, 4, 5],  # slope over edge p0-p1
            [2, 3, 5], [2, 5, 4],  # slope over edge p2-p3
            [1, 2, 4],  # gable end at ridge_a
            [3, 0, 5],  # gable end at ridge_b
            [0, 2, 1], [0, 3, 2],  # underside
        ]
    )
    mesh = trimesh.Trimesh(vertices=v, faces=faces, process=True)
    mesh.fix_normals()
    return mesh


def roof_solid(level: Level) -> trimesh.Trimesh:
    """Build the level's roof at its ceiling height. Requires resolved params."""
    if level.roof is None:
        raise ValueError(f"Level {level.level_id!r} has no roof")
    if level.height is None or level.slab_thickness is None:
        raise ValueError(f"Level {level.level_id!r} heights unresolved — resolution must run first")
    footprint = level_footprint(level)
    if level.roof.type is RoofType.FLAT:
        return _flat_roof(footprint, level.height, level.slab_thickness)
    if level.roof.type is RoofType.GABLE:
        pitch = level.roof.params.get("pitch_deg")
        if pitch is None:
            raise ValueError("Gable roof has no pitch_deg — resolution must run first")
        return _gable_roof(footprint, level.height, pitch)
    raise NotImplementedError(
        "Hip roofs are deferred (needs straight-skeleton); use flat or gable."
    )
