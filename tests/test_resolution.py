import pytest

from hugostrange.errors import UnknownParamError, UnresolvedParamsError
from hugostrange.resolution import (
    SUGGESTED_CEILING_HEIGHT_MM,
    accept_all_defaults,
    collect_required_params,
    ensure_resolved,
    question_set,
    resolve_param,
)
from hugostrange.schema.scene import Roof, RoofType


def test_fresh_scene_surfaces_expected_params(demo_scene):
    params = {p.param for p in collect_required_params(demo_scene)}
    assert "level.L1.height" in params
    assert "level.L1.slab_thickness" in params
    assert "site.north_orientation_deg" in params
    # 5 doors + 6 windows need heights; windows also need sills.
    assert sum(1 for p in params if p.endswith(".height") and p.startswith("opening.")) == 11
    assert sum(1 for p in params if p.endswith(".sill_height")) == 6


def test_question_set_is_structured(demo_scene):
    questions = question_set(demo_scene)
    assert all({"param", "unit", "default_suggestion", "source"} <= set(q) for q in questions)
    height_q = next(q for q in questions if q["param"] == "level.L1.height")
    assert height_q["default_suggestion"] == SUGGESTED_CEILING_HEIGHT_MM
    assert height_q["unit"] == "mm"


def test_resolve_param_applies_value_and_logs(demo_scene):
    collect_required_params(demo_scene)
    resolve_param(demo_scene, "level.L1.height", 3200.0)
    level = demo_scene.find_level("L1")
    assert level is not None and level.height == 3200.0
    entry = next(p for p in demo_scene.metadata.required_params if p.param == "level.L1.height")
    assert entry.resolved and entry.value == 3200.0
    assert demo_scene.edit_log[-1].mutation == "resolve_param"


def test_resolve_unknown_param_raises(demo_scene):
    collect_required_params(demo_scene)
    with pytest.raises(UnknownParamError):
        resolve_param(demo_scene, "level.L9.height", 3000.0)
    with pytest.raises(UnknownParamError):
        resolve_param(demo_scene, "bogus", 1.0)


def test_geometry_gate_blocks_until_resolved(demo_scene):
    with pytest.raises(UnresolvedParamsError):
        ensure_resolved(demo_scene)
    accept_all_defaults(demo_scene)
    ensure_resolved(demo_scene)  # no raise
    assert demo_scene.unresolved_params == []


def test_directly_set_field_drops_stale_unresolved_entry(demo_scene):
    collect_required_params(demo_scene)
    level = demo_scene.find_level("L1")
    assert level is not None
    level.height = 3100.0  # e.g. a Phase 2 mutation set it directly
    params = {p.param for p in collect_required_params(demo_scene)}
    assert "level.L1.height" not in params


def test_resolved_entries_are_kept_for_audit(demo_scene):
    collect_required_params(demo_scene)
    resolve_param(demo_scene, "level.L1.height", 3200.0)
    collect_required_params(demo_scene)
    audit = [p for p in demo_scene.metadata.required_params if p.param == "level.L1.height"]
    assert len(audit) == 1 and audit[0].resolved


def test_gable_roof_without_pitch_needs_param(demo_scene):
    level = demo_scene.find_level("L1")
    assert level is not None
    level.roof = Roof(type=RoofType.GABLE)
    params = {p.param for p in collect_required_params(demo_scene)}
    assert "roof.L1.pitch_deg" in params
    resolve_param(demo_scene, "roof.L1.pitch_deg", 25.0)
    assert level.roof.params["pitch_deg"] == 25.0
