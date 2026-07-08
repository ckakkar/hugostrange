import pytest

from hugostrange.vectorize import (
    clean_polygon,
    clean_polyline,
    close_ring,
    dedupe_points,
    merge_collinear,
    snap_to_axes,
)


def test_dedupe_points_drops_near_duplicates():
    pts = [(0.0, 0.0), (0.5, 0.0), (100.0, 0.0), (100.4, 0.3)]
    assert dedupe_points(pts) == [(0.0, 0.0), (100.0, 0.0)]


def test_merge_collinear_removes_straight_interior_vertices():
    pts = [(0.0, 0.0), (500.0, 2.0), (1000.0, 0.0), (1000.0, 1000.0)]
    out = merge_collinear(pts)
    assert out == [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0)]


def test_merge_collinear_keeps_real_corners():
    pts = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)]
    assert merge_collinear(pts) == pts


def test_snap_to_axes_squares_up_nearly_orthogonal_segments():
    pts = [(0.0, 0.0), (1000.0, 12.0), (995.0, 1000.0)]
    out = snap_to_axes(pts)
    assert out == [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0)]


def test_snap_to_axes_leaves_diagonals_alone():
    pts = [(0.0, 0.0), (1000.0, 1000.0)]
    assert snap_to_axes(pts) == pts


def test_close_ring_drops_explicit_closure_point():
    pts = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (10.0, 5.0)]
    assert close_ring(pts) == pts[:-1]


def test_close_ring_keeps_distant_final_vertex():
    pts = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)]
    assert close_ring(pts) == pts


def test_clean_polygon_normalizes_noisy_rectangle():
    noisy = [
        (0.0, 0.0),
        (500.0, 1.0),  # collinear noise
        (1000.0, 2.0),  # slightly off-axis
        (1002.0, 1000.0),
        (0.0, 998.0),
        (3.0, 4.0),  # near-closure gap
    ]
    out = clean_polygon(noisy)
    assert len(out) == 4


def test_clean_polygon_rejects_degenerate_input():
    with pytest.raises(ValueError):
        clean_polygon([(0.0, 0.0), (1000.0, 0.0), (2000.0, 0.0)])


def test_clean_polyline_full_pass():
    pts = [(0.0, 0.0), (0.2, 0.1), (500.0, 3.0), (1000.0, 0.0)]
    assert clean_polyline(pts) == [(0.0, 0.0), (1000.0, 0.0)]
