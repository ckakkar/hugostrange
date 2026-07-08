"""Assemble the full 3D model from a scene graph.

``ensure_resolved`` is called first: geometry generation is structurally
incapable of running on a scene with unresolved required params (the Phase 0.5
contract). Node names are stable, double-underscore-separated ids
(``wall__L1__W3``) so the Blender assembly script and the Phase 2 editor can
map meshes back to scene-graph entities.
"""

from __future__ import annotations

from pathlib import Path

import trimesh

from hugostrange.geometry.floors import floor_slab
from hugostrange.geometry.roof import roof_solid
from hugostrange.geometry.walls import wall_solid
from hugostrange.resolution import ensure_resolved
from hugostrange.schema.scene import Scene


def node_name(kind: str, *ids: str) -> str:
    return "__".join([kind, *ids])


def build_scene_geometry(scene: Scene) -> trimesh.Scene:
    ensure_resolved(scene)
    model = trimesh.Scene()
    for level in scene.levels:
        assert level.height is not None and level.slab_thickness is not None
        offset = [0.0, 0.0, level.elevation_z]
        for wall in level.walls:
            mesh = wall_solid(wall, wall.height_override or level.height)
            mesh.apply_translation(offset)
            name = node_name("wall", level.level_id, wall.wall_id)
            model.add_geometry(mesh, node_name=name, geom_name=name)
        for room in level.rooms:
            mesh = floor_slab(room, level.slab_thickness)
            mesh.apply_translation(offset)
            name = node_name("floor", level.level_id, room.room_id)
            model.add_geometry(mesh, node_name=name, geom_name=name)
        if level.roof is not None:
            mesh = roof_solid(level)
            mesh.apply_translation(offset)
            name = node_name("roof", level.level_id)
            model.add_geometry(mesh, node_name=name, geom_name=name)
    return model


def export_model(model: trimesh.Scene, path: str | Path) -> Path:
    """Export to glTF binary (.glb) or OBJ, by extension."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    model.export(path)
    return path
