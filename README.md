# hugostrange

**2D architectural drafts in. An editable, photoreal 3D world out. No diffusion roulette.**

`hugostrange` reconstructs a real, parametric 3D scene graph from flat floor
plans and elevations, path-traces it to photoreal renders with headless
Blender/Cycles, and exposes every parameter of that scene to Claude through an
MCP server — so *"raise the ceiling to 3.2m"* or *"swap this facade to
limestone"* is a structured mutation against ground-truth geometry, not a
re-prompt into a diffusion model that will happily bend your walls.

Built by [Inscribe Architects](mailto:cyruskakkar@gmail.com) for real client
work: drawings that must stay dimensionally true through every revision round.

---

## The one decision everything else follows from

> **Parametric reconstruction, not image-space generation.**

Diffusion models make beautiful pictures of buildings that don't exist and
can't be edited. This pipeline instead recovers the *actual model* — rooms,
walls with thickness, openings with sills and swings — and treats it as the
single source of truth:

```
┌────────────┐   ┌───────────────┐   ┌──────────────────┐   ┌───────────────┐   ┌──────────┐
│ Ingestion  │ → │ Reconstruction│ → │   SCENE GRAPH    │ → │ Geometry gen  │ → │  Render  │
│ PDF/raster │   │  seg + OCR    │   │ single source of │   │ extrude + CSG │   │  Cycles  │
└────────────┘   └───────────────┘   │      truth       │   └───────────────┘   └──────────┘
                                     └────────┬─────────┘
                                              │
                                   ┌──────────▼──────────┐
                                   │   MCP edit server   │ ←  Claude: move_wall,
                                   │      (Phase 2)      │    set_material, …
                                   └─────────────────────┘
```

Nothing bypasses the scene graph — not the renderer, not the editor, not
Claude. That is what makes an "edit" a **mutation** instead of a
**regeneration**, and every mutation lands in an `edit_log` (who changed what,
when — human, pipeline, or Claude), so *"what changed between v3 and v4?"* has
an answer.

Diffusion survives in exactly one place: a bounded, masked material-patch
fallback on a fixed camera and fixed geometry (Phase 4). Never for structure.

## The pipeline refuses to guess

A floor plan doesn't tell you the ceiling height. Most tools silently assume
one and hand you a render that's confidently, invisibly wrong. Here, anything
the drawing doesn't encode becomes a **required param**, and geometry
generation is structurally incapable of running until every one is resolved:

```console
$ hugostrange ingest --fixture fixtures/demo_residence.json --project demo --out out/scene.json
Scene written: out/scene.json  (5 rooms, 4 walls, 11 openings)

                20 unresolved required param(s)
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ param                      ┃ unit ┃ suggestion ┃ source                 ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━┩
│ level.L1.height            │ mm   │       3000 │ not present in drawing │
│ opening.WIN1.sill_height   │ mm   │        900 │ not present in drawing │
│ site.north_orientation_deg │ deg  │          0 │ north arrow not marked │
│ …                          │      │            │                        │
└────────────────────────────┴──────┴────────────┴────────────────────────┘

$ hugostrange build out/scene.json
20 required param(s) unresolved: level.L1.height, …   # ← hard stop, not a warning

$ hugostrange params resolve out/scene.json level.L1.height 3200
$ hugostrange params accept-defaults out/scene.json    # explicit, logged, per-param confirm
$ hugostrange build out/scene.json --out out/model.glb
Model written: out/model.glb (10 solids)
```

Suggestions (NBC-typical values for Indian residential — 3000mm ceilings,
900mm sills) ride along as *suggestions*. They are never applied without a
confirm, and every acceptance is individually recorded. The same
`resolve_param` API is what Claude calls in Phase 2 when a mutation depends on
a value nobody has confirmed yet: it asks in chat instead of inventing a
number.

## Quickstart

```sh
uv sync --extra pdf          # core + PDF ingestion; needs Python ≥3.11

# End to end on the bundled hand-labeled fixture, with interactive prompts:
uv run hugostrange pipeline --fixture fixtures/demo_residence.json --project demo

# Or step by step:
uv run hugostrange ingest --fixture fixtures/demo_residence.json --out out/scene.json
uv run hugostrange params list out/scene.json
uv run hugostrange params accept-defaults out/scene.json
uv run hugostrange build out/scene.json --out out/model.glb
uv run hugostrange render out/scene.json out/model.glb --out out/render.png
```

Rendering needs Blender 4.x (`blender` on PATH, or `BLENDER=/path/to/binary`).
Everything upstream of the render — segmentation to watertight glb — runs with
zero external tools.

**Why a fixture?** The production segmentation model (a SAM2/U-Net fine-tune
on CubiCasa5k + labeled Inscribe drawings) isn't trained yet — zero-shot
segmentation on scanned hand-drafted plans is nowhere near production quality,
and pretending otherwise is how archviz tools die. Until it lands, hand-labeled
JSON fixtures drive the pipeline; the same format doubles as the training-data
labeling target, so no labeling work is throwaway.

## What's in the scene graph

Typed, strict JSON (pydantic v2 — unknown keys are errors, hand-edits fail
loudly). Millimetres everywhere. USD export is a planned adapter, not the
source of truth.

```jsonc
{
  "metadata": { "project_id": "demo", "scale_reference": { "mm_per_px": 10.0 },
                "required_params": [ /* the ask-don't-guess ledger */ ] },
  "levels": [{
    "level_id": "L1", "height": 3200.0, "slab_thickness": 150.0,
    "rooms":  [{ "room_id": "R2", "polygon": [...], "room_type": "kitchen" }],
    "walls":  [{ "wall_id": "W1", "polyline": [...], "thickness": 200.0,
                 "openings": [{ "opening_id": "D1", "type": "door",
                                "position": 30500.0, "width": 1000.0, "swing": "right_in" }] }],
    "roof":   { "type": "flat" }
  }],
  "edit_log": [{ "timestamp": "…", "actor": "claude", "mutation": "resolve_param",
                 "params": { "param": "level.L1.height", "value": 3200 } }]
}
```

## Map of the code

| Path | What it does |
|---|---|
| `src/hugostrange/schema/scene.py` | Scene graph v1 — the single source of truth |
| `src/hugostrange/ingestion.py` | PDF (pypdfium2) / raster → RGB page arrays |
| `src/hugostrange/segmentation/` | Backend protocol · FixtureBackend · SAM2 stub · scene builder (px → mm, y-flip) |
| `src/hugostrange/vectorize.py` | Snap near-parallel walls, close ring gaps, merge collinear runs |
| `src/hugostrange/classify/` | PaddleOCR label reading + deliberately conservative layout heuristics |
| `src/hugostrange/resolution.py` | Phase 0.5: required-param collection, question sets, the resolve gate |
| `src/hugostrange/geometry/` | Wall extrusion, manifold boolean opening cuts, floor slabs, flat/gable roofs |
| `src/hugostrange/render/` | Headless Blender discovery + subprocess dispatch, quality presets |
| `scripts/blender_render.py` | Runs *inside* Blender: materials by node name, Nishita sky, auto-framed camera, Cycles |
| `src/hugostrange/jobs/` | Supabase `render_jobs` polling worker (race-safe conditional claim) |
| `supabase/migrations/` | `render_jobs` table DDL |
| `fixtures/demo_residence.json` | Hand-labeled 5-room demo plan — pipeline harness *and* labeling format spec |

## Roadmap

- [x] **Phase 0.5 — parameter resolution.** The stop-and-ask contract. *A plan with zero height information still produces a correctly-dimensioned model, because the pipeline asked.*
- [x] **Phase 1 — floor-plan → massing → render.** Everything above. Remaining: train the segmentation model; verify the Blender script against a live install; stand up the Supabase queue on a GPU box.
- [ ] **Phase 2 — MCP edit server + live preview.** `move_wall`, `resize_opening`, `set_material`, `regenerate_render`… over the scene graph; react-three-fiber GL editor so edits never wait on a path trace. Event-sourced undo for free.
- [ ] **Phase 3 — elevations as constraints.** Facade openings and materials mapped onto floor-plan-derived volume by geometric matching. Explicitly *not* monocular depth or NeRF; mismatches get flagged, not silently resolved.
- [ ] **Phase 4 — production.** Furniture library, PBR material palettes, the one sanctioned diffusion patch, batch cameras, watermarked client delivery.

Full specification, hard-problem inventory, and decision log: [CLAUDE.md](CLAUDE.md).

## Development

```sh
uv run pytest                     # 56 tests: geometry booleans to CLI contracts
uv run ruff check src tests scripts
uv run mypy
```

Optional extras: `--extra ocr` (PaddleOCR), `--extra ml` (torch, for the
segmentation fine-tune), `--extra jobs` (Supabase worker).

---

*Named for Professor Hugo Strange — the Gotham psychiatrist who reconstructed
the complete picture from evidence everyone else had already seen. This tool
does the same to floor plans.*
