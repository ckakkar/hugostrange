"""Phase 0.5 — parameter resolution.

Floor plans don't encode every value 3D reconstruction needs (heights above
all). This module computes the ``required_params`` list from the scene graph,
surfaces it as a structured question set, and blocks geometry generation until
every entry is resolved. Defaults (NBC-typical values for Indian residential)
are attached as *suggestions* and are never applied without an explicit
confirm — that is the whole point of this phase.

Param id grammar (dotted):
    level.<level_id>.height
    level.<level_id>.slab_thickness
    opening.<opening_id>.height
    opening.<opening_id>.sill_height          (windows only)
    roof.<level_id>.pitch_deg                 (gable/hip without pitch)
    site.north_orientation_deg
"""

from __future__ import annotations

from typing import Any

from hugostrange.errors import UnknownParamError, UnresolvedParamsError
from hugostrange.schema.scene import (
    Actor,
    OpeningType,
    RequiredParam,
    RoofType,
    Scene,
)

# NBC-typical suggestions for Indian residential work. Shown alongside the
# prompt; never written into the scene without an explicit confirm.
SUGGESTED_CEILING_HEIGHT_MM = 3000.0
SUGGESTED_SLAB_THICKNESS_MM = 150.0
SUGGESTED_DOOR_HEIGHT_MM = 2100.0
SUGGESTED_WINDOW_HEIGHT_MM = 1200.0
SUGGESTED_SILL_HEIGHT_MM = 900.0
SUGGESTED_ROOF_PITCH_DEG = 30.0
SUGGESTED_NORTH_DEG = 0.0

_NOT_IN_DRAWING = "not present in drawing"


def _needed_params(scene: Scene) -> list[RequiredParam]:
    """Compute, from current model state, every param geometry-gen still needs."""
    needs: list[RequiredParam] = []
    for level in scene.levels:
        if level.height is None:
            needs.append(
                RequiredParam(
                    param=f"level.{level.level_id}.height",
                    unit="mm",
                    default_suggestion=SUGGESTED_CEILING_HEIGHT_MM,
                    source=_NOT_IN_DRAWING,
                )
            )
        if level.slab_thickness is None:
            needs.append(
                RequiredParam(
                    param=f"level.{level.level_id}.slab_thickness",
                    unit="mm",
                    default_suggestion=SUGGESTED_SLAB_THICKNESS_MM,
                    source=_NOT_IN_DRAWING,
                )
            )
        for wall in level.walls:
            for opening in wall.openings:
                if opening.height is None:
                    suggestion = (
                        SUGGESTED_DOOR_HEIGHT_MM
                        if opening.type is OpeningType.DOOR
                        else SUGGESTED_WINDOW_HEIGHT_MM
                    )
                    needs.append(
                        RequiredParam(
                            param=f"opening.{opening.opening_id}.height",
                            unit="mm",
                            default_suggestion=suggestion,
                            source=_NOT_IN_DRAWING,
                        )
                    )
                if opening.type is OpeningType.WINDOW and opening.sill_height is None:
                    needs.append(
                        RequiredParam(
                            param=f"opening.{opening.opening_id}.sill_height",
                            unit="mm",
                            default_suggestion=SUGGESTED_SILL_HEIGHT_MM,
                            source=_NOT_IN_DRAWING,
                        )
                    )
        if (
            level.roof is not None
            and level.roof.type in (RoofType.GABLE, RoofType.HIP)
            and "pitch_deg" not in level.roof.params
        ):
            needs.append(
                RequiredParam(
                    param=f"roof.{level.level_id}.pitch_deg",
                    unit="deg",
                    default_suggestion=SUGGESTED_ROOF_PITCH_DEG,
                    source=_NOT_IN_DRAWING,
                )
            )
    if scene.site.north_orientation_deg is None:
        needs.append(
            RequiredParam(
                param="site.north_orientation_deg",
                unit="deg",
                default_suggestion=SUGGESTED_NORTH_DEG,
                source="north arrow not marked on drawing",
            )
        )
    return needs


def collect_required_params(scene: Scene) -> list[RequiredParam]:
    """Refresh ``metadata.required_params`` against current model state.

    Resolved entries are kept for the audit trail; unresolved entries whose
    target has since been set directly are dropped; newly-needed params are
    appended. Returns the unresolved entries.
    """
    needed = {p.param: p for p in _needed_params(scene)}
    kept: list[RequiredParam] = []
    for entry in scene.metadata.required_params:
        if entry.resolved:
            kept.append(entry)
        elif entry.param in needed:
            kept.append(entry)
            del needed[entry.param]
    kept.extend(p for p in needed.values() if not any(k.param == p.param for k in kept))
    scene.metadata.required_params = kept
    return scene.unresolved_params


def question_set(scene: Scene) -> list[dict[str, Any]]:
    """The structured question set surfaced to CLI/API/Claude — never free text."""
    return [
        {
            "param": p.param,
            "unit": p.unit,
            "default_suggestion": p.default_suggestion,
            "source": p.source,
        }
        for p in collect_required_params(scene)
    ]


def _apply_param(scene: Scene, param_id: str, value: float) -> None:
    """Write a resolved value onto the model field the param id points at."""
    parts = param_id.split(".")
    if parts == ["site", "north_orientation_deg"]:
        scene.site.north_orientation_deg = value
        return
    if len(parts) != 3:
        raise UnknownParamError(f"Malformed param id: {param_id!r}")
    scope, target_id, field = parts
    if scope == "level":
        level = scene.find_level(target_id)
        if level is None:
            raise UnknownParamError(f"No level {target_id!r} for param {param_id!r}")
        if field == "height":
            level.height = value
        elif field == "slab_thickness":
            level.slab_thickness = value
        else:
            raise UnknownParamError(f"Unknown level field in param {param_id!r}")
    elif scope == "opening":
        found = scene.find_opening(target_id)
        if found is None:
            raise UnknownParamError(f"No opening {target_id!r} for param {param_id!r}")
        _, _, opening = found
        if field == "height":
            opening.height = value
        elif field == "sill_height":
            opening.sill_height = value
        else:
            raise UnknownParamError(f"Unknown opening field in param {param_id!r}")
    elif scope == "roof":
        level = scene.find_level(target_id)
        if level is None or level.roof is None:
            raise UnknownParamError(f"No roof on level {target_id!r} for param {param_id!r}")
        level.roof.params[field] = value
    else:
        raise UnknownParamError(f"Unknown param scope in {param_id!r}")


def resolve_param(scene: Scene, param_id: str, value: float, actor: Actor = Actor.HUMAN) -> None:
    """Confirm a value for one required param: apply it, mark resolved, log the edit."""
    entry = next((p for p in scene.metadata.required_params if p.param == param_id), None)
    if entry is None:
        raise UnknownParamError(
            f"{param_id!r} is not in required_params. "
            f"Open params: {[p.param for p in scene.unresolved_params]}"
        )
    _apply_param(scene, param_id, value)
    entry.resolved = True
    entry.value = value
    scene.log_edit(actor, "resolve_param", {"param": param_id, "value": value})


def accept_all_defaults(scene: Scene, actor: Actor = Actor.HUMAN) -> list[str]:
    """Resolve every open param with its suggestion — an *explicit* bulk confirm.

    This exists so the CLI's ``--yes`` flag and Claude's "user said use defaults"
    path are still recorded per-param in the edit log. It must never be called
    without a human-visible confirmation upstream.
    """
    resolved: list[str] = []
    for param in list(collect_required_params(scene)):
        if param.default_suggestion is None:
            continue
        resolve_param(scene, param.param, param.default_suggestion, actor=actor)
        resolved.append(param.param)
    return resolved


def ensure_resolved(scene: Scene) -> None:
    """Gate for geometry generation: raise if anything is still unresolved."""
    unresolved = collect_required_params(scene)
    if unresolved:
        raise UnresolvedParamsError(unresolved)
