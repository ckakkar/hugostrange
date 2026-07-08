"""Build a scene graph from segmentation output.

Converts pixel space -> plan mm space (scale + y-flip), runs vectorization
cleanup, classifies rooms from OCR'd labels, and finishes with the Phase 0.5
required-params pass — so a scene fresh out of ingestion already knows what
it needs to ask before geometry generation may run.
"""

from __future__ import annotations

from hugostrange.classify import TextLabel, classify_rooms
from hugostrange.resolution import collect_required_params
from hugostrange.schema.scene import (
    Actor,
    Level,
    Opening,
    OpeningType,
    Roof,
    RoofType,
    Room,
    ScaleReference,
    Scene,
    SceneMetadata,
    Site,
    Wall,
)
from hugostrange.segmentation.types import PointPx, SegmentationResult
from hugostrange.vectorize import clean_polygon, clean_polyline


def build_scene(
    seg: SegmentationResult,
    *,
    project_id: str,
    source_file: str,
    mm_per_px: float | None = None,
    level_id: str = "L1",
    roof_type: RoofType = RoofType.FLAT,
) -> Scene:
    """Populate scene graph v1 from one segmented floor-plan page.

    ``mm_per_px`` overrides any scale the backend derived; one of the two must
    be present. A floor plan alone implies a flat-roofed massing unless told
    otherwise (``roof_type``) — elevations refine this in Phase 3.
    """
    scale = mm_per_px if mm_per_px is not None else seg.mm_per_px
    if scale is None:
        raise ValueError(
            "No scale available: segmentation derived none and mm_per_px was not provided."
        )
    height_px = seg.image_size_px[1]

    def to_mm(p: PointPx) -> tuple[float, float]:
        # Scale and flip raster y-down into plan y-up.
        return (p[0] * scale, (height_px - p[1]) * scale)

    rooms = [
        Room(room_id=f"R{i + 1}", polygon=clean_polygon([to_mm(p) for p in sr.polygon_px]))
        for i, sr in enumerate(seg.rooms)
    ]
    labels = [
        TextLabel(text=st.text, position=to_mm(st.position_px)) for st in seg.texts
    ]
    classify_rooms(rooms, labels)

    walls = [
        Wall(
            wall_id=f"W{i + 1}",
            polyline=clean_polyline([to_mm(p) for p in sw.centerline_px]),
            thickness=sw.thickness_px * scale,
        )
        for i, sw in enumerate(seg.walls)
    ]

    door_count = window_count = 0
    for so in seg.openings:
        if so.wall_index >= len(walls):
            raise ValueError(f"Opening references wall index {so.wall_index} of {len(walls)}")
        if so.kind is OpeningType.DOOR:
            door_count += 1
            opening_id = f"D{door_count}"
        else:
            window_count += 1
            opening_id = f"WIN{window_count}"
        walls[so.wall_index].openings.append(
            Opening(
                opening_id=opening_id,
                type=so.kind,
                # Arc length is invariant under uniform scale; the y-flip reverses
                # winding but not distances measured from the polyline start.
                position=so.offset_px * scale,
                width=so.width_px * scale,
                swing=so.swing,
            )
        )

    scene = Scene(
        metadata=SceneMetadata(
            project_id=project_id,
            source_files=[source_file],
            scale_reference=ScaleReference(mm_per_px=scale),
        ),
        site=Site(),
        levels=[
            Level(
                level_id=level_id,
                rooms=rooms,
                walls=walls,
                roof=Roof(type=roof_type),
            )
        ],
    )
    scene.log_edit(
        Actor.PIPELINE,
        "ingest",
        {
            "source_file": source_file,
            "mm_per_px": scale,
            "rooms": len(rooms),
            "walls": len(walls),
            "openings": door_count + window_count,
        },
    )
    collect_required_params(scene)
    return scene
