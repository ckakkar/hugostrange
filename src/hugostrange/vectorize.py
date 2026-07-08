"""Vectorization cleanup for raw segmentation output.

Segmentation (and hand drafting) produces near-parallel walls, unclosed room
rings, and chains of nearly-collinear vertices. These passes normalize that
into clean polylines/polygons before the scene graph is populated.

All functions are pure: they take and return point lists in mm.
"""

from __future__ import annotations

import math

from shapely.geometry import Polygon

from hugostrange.schema.scene import Point2

DEFAULT_AXIS_SNAP_TOL_DEG = 3.0
DEFAULT_COLLINEAR_TOL_DEG = 1.0
DEFAULT_GAP_TOL_MM = 50.0
DEFAULT_DUPLICATE_TOL_MM = 1.0


def _dist(a: Point2, b: Point2) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def dedupe_points(points: list[Point2], tol: float = DEFAULT_DUPLICATE_TOL_MM) -> list[Point2]:
    """Drop consecutive points closer than ``tol``."""
    if not points:
        return []
    out = [points[0]]
    for p in points[1:]:
        if _dist(out[-1], p) > tol:
            out.append(p)
    return out


def merge_collinear(
    points: list[Point2], angle_tol_deg: float = DEFAULT_COLLINEAR_TOL_DEG
) -> list[Point2]:
    """Remove interior vertices where the direction change is below tolerance."""
    if len(points) <= 2:
        return list(points)
    out = [points[0]]
    for i in range(1, len(points) - 1):
        prev, cur, nxt = out[-1], points[i], points[i + 1]
        a1 = math.atan2(cur[1] - prev[1], cur[0] - prev[0])
        a2 = math.atan2(nxt[1] - cur[1], nxt[0] - cur[0])
        turn = abs(math.degrees(a2 - a1)) % 360.0
        turn = min(turn, 360.0 - turn)
        if turn > angle_tol_deg:
            out.append(cur)
    out.append(points[-1])
    return out


def snap_to_axes(
    points: list[Point2], angle_tol_deg: float = DEFAULT_AXIS_SNAP_TOL_DEG
) -> list[Point2]:
    """Snap segments that are nearly horizontal/vertical exactly onto the axis.

    Walks the polyline in order so corrections cascade; this is the "snap
    near-parallel walls" pass for the (dominant) orthogonal drafting case.
    """
    if len(points) < 2:
        return list(points)
    out: list[Point2] = [points[0]]
    for p in points[1:]:
        last = out[-1]
        dx, dy = p[0] - last[0], p[1] - last[1]
        angle = math.degrees(math.atan2(dy, dx)) % 180.0
        if min(angle, 180.0 - angle) <= angle_tol_deg:  # near-horizontal
            out.append((p[0], last[1]))
        elif abs(angle - 90.0) <= angle_tol_deg:  # near-vertical
            out.append((last[0], p[1]))
        else:
            out.append(p)
    return out


def close_ring(points: list[Point2], gap_tol: float = DEFAULT_GAP_TOL_MM) -> list[Point2]:
    """Close a small drafting gap in a ring: polygons are stored as open rings,
    so a trailing point within ``gap_tol`` of the first is dropped (it is the
    closure), and anything further away is kept as a real vertex."""
    if len(points) >= 3 and _dist(points[0], points[-1]) <= gap_tol:
        return points[:-1]
    return list(points)


def clean_polygon(
    points: list[Point2],
    *,
    gap_tol: float = DEFAULT_GAP_TOL_MM,
    axis_tol_deg: float = DEFAULT_AXIS_SNAP_TOL_DEG,
    collinear_tol_deg: float = DEFAULT_COLLINEAR_TOL_DEG,
) -> list[Point2]:
    """Full cleanup pass for a room/footprint polygon; validates via shapely."""
    pts = dedupe_points(points)
    pts = close_ring(pts, gap_tol)
    pts = snap_to_axes(pts, axis_tol_deg)
    pts = merge_collinear(pts, collinear_tol_deg)
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.geom_type != "Polygon":
        raise ValueError(f"Polygon cleanup produced degenerate geometry from {len(points)} points")
    return [(x, y) for x, y in poly.exterior.coords[:-1]]


def clean_polyline(
    points: list[Point2],
    *,
    axis_tol_deg: float = DEFAULT_AXIS_SNAP_TOL_DEG,
    collinear_tol_deg: float = DEFAULT_COLLINEAR_TOL_DEG,
) -> list[Point2]:
    """Full cleanup pass for a wall centreline."""
    pts = dedupe_points(points)
    pts = snap_to_axes(pts, axis_tol_deg)
    return merge_collinear(pts, collinear_tol_deg)
