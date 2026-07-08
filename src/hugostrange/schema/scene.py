"""Scene graph schema v1 — the single source of truth for the whole pipeline.

Every stage (segmentation, geometry generation, rendering, the Phase 2 MCP edit
server, the react-three-fiber editor) reads and writes this structure and only
this structure. No component may bypass it: that is what makes an "edit" a
mutation instead of a regeneration.

Canonical serialization is typed JSON (pydantic). USD export is a planned
adapter, not the source of truth (decision locked 2026-07-05).

Units: millimetres for all lengths, degrees for all angles, unless a
``RequiredParam.unit`` says otherwise. Coordinates are y-up-north plan space:
x east, y north, z up.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"

Point2 = tuple[float, float]
Point3 = tuple[float, float, float]


class StrictModel(BaseModel):
    """Base model: unknown keys are errors, so hand-edited scene files fail loudly."""

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# Metadata & Phase 0.5 parameter resolution
# ---------------------------------------------------------------------------


class Units(StrEnum):
    MM = "mm"


class RequiredParam(StrictModel):
    """A value geometry-gen needs that was not derivable from the drawing.

    ``default_suggestion`` is shown to the user as a suggestion (e.g. NBC-typical
    values for Indian residential) but is never applied without an explicit
    confirm — see hugostrange.resolution.
    """

    param: str  # structured id, e.g. "level.L1.height" or "opening.OP2.sill_height"
    unit: str  # "mm" or "deg"
    default_suggestion: float | None = None
    source: str = "not present in drawing"
    resolved: bool = False
    value: float | None = None


class ScaleReference(StrictModel):
    """How segmentation pixel space maps to millimetres."""

    mm_per_px: float = Field(gt=0)
    basis: str = "declared"  # e.g. "declared", "dimension line", "known door width"


class SceneMetadata(StrictModel):
    project_id: str
    source_files: list[str] = Field(default_factory=list)
    scale_reference: ScaleReference | None = None
    units: Units = Units.MM
    schema_version: str = SCHEMA_VERSION
    required_params: list[RequiredParam] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Site & levels
# ---------------------------------------------------------------------------


class Site(StrictModel):
    footprint: list[Point2] | None = None
    north_orientation_deg: float | None = None  # 0 = plan +y is true north
    terrain_ref: str | None = None


class RoomType(StrEnum):
    BEDROOM = "bedroom"
    KITCHEN = "kitchen"
    BATHROOM = "bathroom"
    LIVING = "living"
    DINING = "dining"
    STUDY = "study"
    BALCONY = "balcony"
    TERRACE = "terrace"
    UTILITY = "utility"
    POOJA = "pooja"
    STORE = "store"
    GARAGE = "garage"
    CORRIDOR = "corridor"
    STAIRWELL = "stairwell"
    FOYER = "foyer"
    UNKNOWN = "unknown"


class Room(StrictModel):
    room_id: str
    polygon: list[Point2] = Field(min_length=3)  # open ring, mm; closure implied
    room_type: RoomType = RoomType.UNKNOWN
    floor_material: str | None = None  # material_id reference


class OpeningType(StrEnum):
    DOOR = "door"
    WINDOW = "window"


class SwingDirection(StrEnum):
    LEFT_IN = "left_in"
    LEFT_OUT = "left_out"
    RIGHT_IN = "right_in"
    RIGHT_OUT = "right_out"


class Opening(StrictModel):
    """A door or window cut into a wall.

    ``position`` is the arc-length distance in mm from the wall polyline's first
    vertex to the opening's centre. ``height``/``sill_height`` left as None are
    surfaced as required params by the resolution pass — never silently defaulted.
    Doors have an implicit sill of 0.
    """

    opening_id: str
    type: OpeningType
    position: float = Field(ge=0)
    width: float = Field(gt=0)
    height: float | None = Field(default=None, gt=0)
    sill_height: float | None = Field(default=None, ge=0)
    swing: SwingDirection | None = None


class Wall(StrictModel):
    wall_id: str
    polyline: list[Point2] = Field(min_length=2)  # centreline, mm
    thickness: float = Field(gt=0)
    height_override: float | None = Field(default=None, gt=0)
    openings: list[Opening] = Field(default_factory=list)


class RoofType(StrEnum):
    FLAT = "flat"
    GABLE = "gable"
    HIP = "hip"


class Roof(StrictModel):
    type: RoofType = RoofType.FLAT
    # e.g. {"pitch_deg": 30.0, "overhang": 450.0}; gable/hip without pitch_deg
    # becomes a required param.
    params: dict[str, float] = Field(default_factory=dict)


class Level(StrictModel):
    level_id: str
    elevation_z: float = 0.0  # mm above project origin
    height: float | None = Field(default=None, gt=0)  # floor-to-ceiling; None => required param
    slab_thickness: float | None = Field(default=None, gt=0)  # None => required param
    rooms: list[Room] = Field(default_factory=list)
    walls: list[Wall] = Field(default_factory=list)
    roof: Roof | None = None


# ---------------------------------------------------------------------------
# Materials, furniture, cameras
# ---------------------------------------------------------------------------


class PBRTextureSet(StrictModel):
    albedo: str | None = None
    normal: str | None = None
    roughness: str | None = None
    ao: str | None = None


class MaterialSource(StrEnum):
    PROCEDURAL = "procedural"
    ELEVATION_DERIVED = "elevation_derived"


class Material(StrictModel):
    material_id: str
    name: str | None = None
    pbr_textures: PBRTextureSet = Field(default_factory=PBRTextureSet)
    source: MaterialSource = MaterialSource.PROCEDURAL


class Transform(StrictModel):
    position: Point3 = (0.0, 0.0, 0.0)
    rotation_z_deg: float = 0.0
    scale: float = 1.0


class FurnitureItem(StrictModel):
    asset_id: str
    transform: Transform = Field(default_factory=Transform)
    room_id: str | None = None


class CameraType(StrEnum):
    ELEVATION = "elevation"
    TOP = "top"
    PERSPECTIVE = "perspective"
    AERIAL = "aerial"


class Camera(StrictModel):
    camera_id: str
    type: CameraType = CameraType.AERIAL
    position: Point3 | None = None  # None => renderer auto-frames from scene bounds
    look_at: Point3 | None = None
    fov_deg: float = 50.0


# ---------------------------------------------------------------------------
# Edit log — every mutation is recorded; this is what makes Claude-driven
# edits auditable and reversible.
# ---------------------------------------------------------------------------


class Actor(StrEnum):
    HUMAN = "human"
    CLAUDE = "claude"
    PIPELINE = "pipeline"


class EditLogEntry(StrictModel):
    timestamp: datetime
    actor: Actor
    mutation: str
    params: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Scene root
# ---------------------------------------------------------------------------


class Scene(StrictModel):
    metadata: SceneMetadata
    site: Site = Field(default_factory=Site)
    levels: list[Level] = Field(default_factory=list)
    materials: list[Material] = Field(default_factory=list)
    furniture: list[FurnitureItem] = Field(default_factory=list)
    cameras: list[Camera] = Field(default_factory=list)
    edit_log: list[EditLogEntry] = Field(default_factory=list)

    # -- lookups ------------------------------------------------------------

    def find_level(self, level_id: str) -> Level | None:
        return next((lv for lv in self.levels if lv.level_id == level_id), None)

    def find_wall(self, wall_id: str) -> tuple[Level, Wall] | None:
        for level in self.levels:
            for wall in level.walls:
                if wall.wall_id == wall_id:
                    return level, wall
        return None

    def find_room(self, room_id: str) -> tuple[Level, Room] | None:
        for level in self.levels:
            for room in level.rooms:
                if room.room_id == room_id:
                    return level, room
        return None

    def find_opening(self, opening_id: str) -> tuple[Level, Wall, Opening] | None:
        for level in self.levels:
            for wall in level.walls:
                for opening in wall.openings:
                    if opening.opening_id == opening_id:
                        return level, wall, opening
        return None

    @property
    def unresolved_params(self) -> list[RequiredParam]:
        return [p for p in self.metadata.required_params if not p.resolved]

    # -- edit log -----------------------------------------------------------

    def log_edit(self, actor: Actor, mutation: str, params: dict[str, Any]) -> None:
        self.edit_log.append(
            EditLogEntry(
                timestamp=datetime.now(UTC),
                actor=actor,
                mutation=mutation,
                params=params,
            )
        )

    # -- persistence ----------------------------------------------------------

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.to_json() + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> Scene:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))
