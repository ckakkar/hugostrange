# ArchViz Engine — Project Specification

**Working name:** hugostrange (package/CLI name; see §8)
**Owner:** Cyrus Kakkar / Inscribe Architects
**Status:** Phase 0.5 complete; Phase 1 code complete (segmentation model + render verification pending)
**Last updated:** 2026-07-08

---

## 0. One-line thesis

A pipeline that reconstructs a real, editable 3D scene graph from 2D architectural drafts (raster/PDF floor plans + elevations), path-traces it to photoreal renders via headless Blender/Cycles, and exposes every parameter of that scene through an MCP server so Claude can drive edits ("swap this facade to limestone," "raise the ceiling to 3.2m," "move the camera to a 3/4 aerial") as structured tool calls instead of re-prompting a diffusion model and hoping geometry holds.

**Non-negotiable architectural decision:** parametric reconstruction, not pure image-space diffusion. Diffusion/ControlNet is permitted only as a bounded material/texture-patch fallback on a *fixed* camera and *fixed* geometry — never as the source of truth for structure. This is the single decision every other choice in this doc downstream of it.

---

## 1. System boundaries

```
┌─────────────┐   ┌──────────────┐   ┌────────────────┐   ┌───────────────┐   ┌────────────┐
│  Ingestion   │→ │ Reconstruction│→ │ Scene Graph (USD)│→ │ Geometry Gen  │→ │  Render     │
│ (raster/PDF) │   │ (seg + OCR)  │   │  single source   │   │ (extrude/CSG) │   │ (Cycles)   │
└─────────────┘   └──────────────┘   │    of truth      │   └───────────────┘   └────────────┘
                                      └────────┬─────────┘
                                               │
                                    ┌──────────▼──────────┐
                                    │   MCP Edit Server    │ ←── Claude (NL → tool calls)
                                    │ move_wall/set_material│
                                    │ /add_furniture/etc.   │
                                    └──────────┬──────────┘
                                               │
                                    ┌──────────▼──────────┐
                                    │  react-three-fiber   │  live GL preview, no path-trace
                                    │  editor (Next.js)     │
                                    └──────────────────────┘
```

The scene graph (USD or a custom JSON schema) is the one artifact every other stage reads/writes. No component is allowed to bypass it — not the renderer, not the editor, not Claude. This is what makes "edit" a mutation instead of a regeneration.

---

## 2. Phased build plan

### Phase 0.5 — Parameter resolution (blocks Phase 1 geometry-gen)
Floor plans (and most elevations) don't encode every value the 3D reconstruction needs — height above all, but also sill heights, parapet height, slab thickness, roof pitch. Rather than silently defaulting these (which is how you get a technically-correct render that's dimensionally wrong), the pipeline surfaces a **resolution prompt** after segmentation and before geometry generation.

- [x] Segmentation output includes a `required_params` list: any value geometry-gen needs that wasn't derivable from the drawing (`hugostrange.resolution`; ceiling height, sills, slab thickness, roof pitch, north)
- [x] CLI/API surfaces this as a structured question set, not free text (`resolution.question_set`, `hugostrange params list`)
- [x] Answers are written into scene graph `metadata` before extrusion runs; `ensure_resolved` gates geometry-gen (raises `UnresolvedParamsError`)
- [x] Defaults are allowed as *suggestions* but never silently applied — `params accept-defaults` requires an explicit confirm and logs each acceptance in the edit_log
- [x] Same resolution path is reusable in Phase 2 — `resolve_param(actor=claude)` is the same API the MCP `resolve_param` tool will call
- **Exit criteria:** a floor plan with zero height information anywhere still produces a correctly-dimensioned model, because the pipeline stopped and asked instead of assuming 3000mm and moving on.

### Phase 1 — Floor-plan-only pipeline (no elevations, no Claude loop, no editor)
Goal: prove ingestion → geometry → render end to end on clean input before touching the hard problems.

- [x] PDF/raster ingestion: `pypdfium2` for PDF → raster; Pillow for PNG/JPEG (`hugostrange.ingestion`)
- [ ] Wall/room segmentation model: fine-tune SAM2 or a U-Net on CubiCasa5k (+ your own labeled Inscribe drawings) — **backend contract + FixtureBackend (hand-labeled JSON, doubles as training-data format) are in place; the model itself is not trained** (`segmentation/sam2_backend.py` is a stub)
- [x] Vectorization cleanup: snap near-parallel walls, close small polygon gaps, merge collinear segments (`hugostrange.vectorize`, shapely; Python chosen over Rust for Phase 1 — see §7)
- [x] Room-type classification: PaddleOCR backend (optional extra) + conservative layout heuristics (`hugostrange.classify`)
- [x] Scene graph schema v1 (see §3) populated from segmentation output (`segmentation/build.py`)
- [x] Geometry generation: extrude wall polylines, boolean-cut openings (manifold3d), flat/gable roof from footprint (`hugostrange.geometry`)
- [x] Headless Blender (`bpy`) scene assembly: `scripts/blender_render.py` — default palette, Nishita sky + sun, auto-framed camera, Cycles. **Written but not yet verified against a local Blender install**
- [x] Job queue: `supabase/migrations/0001_render_jobs.sql` + polling worker (`hugostrange.jobs.worker`, `hugostrange worker`). Needs a Supabase project + GPU box to go live
- **Exit criteria:** clean vector-quality floor plan in → correctly-scaled 3D massing + a recognizable (not yet polished) Cycles render out, sub-5-minute pipeline latency.

### Phase 2 — MCP editing layer + live preview
- [ ] MCP server exposing the scene graph mutation API (§4) — this is the deliverable that makes Claude a first-class editor, not a chatbot bolted on the side
- [ ] `react-three-fiber` editor: load scene graph as glTF for live GL preview, camera controls, selection/gizmo for manual override
- [ ] Diff/undo: every MCP mutation is a recorded transaction against the scene graph (event-sourced, not just current-state overwrite) — gives you free undo/redo and an audit trail of "what did the AI actually change"
- [ ] Render dispatch action: editor "Render" button enqueues a Cycles job at full quality; live preview stays real-time GL always
- **Exit criteria:** "make the kitchen island bigger and re-render" works end to end via Claude → MCP → geometry mutation → job → delivered image.

### Phase 3 — Elevation/facade constraints
- [ ] Elevation ingestion: same segmentation pipeline, but output is facade composition (window grid position/size, door placement, cornice/parapet lines, material call-outs from hatching/labels) — **not** an independent depth estimate
- [ ] Facade-to-volume alignment: map elevation window/door positions onto the wall segments already derived from the floor plan by matching wall length + orientation; flag mismatches for manual correction rather than silently guessing
- [ ] Material application from elevation hatching/annotation (OCR + a small classifier for common hatch patterns → material library lookup)
- **Exit criteria:** floor plan + matching elevation in → facade materials and openings correctly positioned on the 3D volume, no manual re-entry of window positions.

### Phase 4 — Polish & production hardening
- [ ] Furniture/fixture asset library (curated glTF, licensed or self-modeled) with room-type-driven default placement + manual override
- [ ] Material library expansion (PBR texture sets: stone, wood, glass, metal — organized by your Inscribe project palette)
- [ ] Diffusion-based material patch fallback (SDXL + ControlNet-tile, applied only within a masked region on a *fixed* camera/geometry render, for cases procedural material swap isn't enough — e.g., custom cladding texture with no PBR equivalent)
- [ ] Batch rendering: multiple camera angles (elevation, top-down/layout view, 3/4 aerial, interior walkthrough stills) from one scene graph in one job
- [ ] Client-facing delivery: watermarked preview + full-res on approval, versioned per revision round

---

## 3. Scene graph schema (v1)

Recommend USD over a bespoke JSON schema **if** Blender/Omniverse interop matters to you long-term (it does, given Blender is the render backend) — USD gives native round-tripping. If you want tighter control and don't need external DCC interop, a custom JSON schema is lower overhead to iterate on early. Suggested v1 (works as either):

```
Scene
├── metadata: { project_id, source_files[], scale_reference, units,
│               required_params: [ { param, unit, default_suggestion, source, resolved: bool, value? } ] }
├── site: { footprint, north_orientation, terrain_ref? }
├── levels: [
│    { level_id, elevation_z, height,
│      rooms: [ { room_id, polygon, room_type, floor_material } ],
│      walls: [ { wall_id, polyline, thickness, height_override?,
│                  openings: [ { type: door|window, position, width, height, swing } ] } ],
│      roof?: { type: flat|gable|hip, params }
│    }
│  ]
├── materials: [ { material_id, pbr_textures: {albedo, normal, roughness, ao}, source: procedural|elevation_derived } ]
├── furniture: [ { asset_id, transform, room_id } ]
├── cameras: [ { camera_id, type: elevation|top|perspective|aerial, transform, fov } ]
└── edit_log: [ { timestamp, actor: human|claude, mutation, params } ]
```

The `edit_log` is not optional — it's what makes the Claude-driven edits auditable and reversible, and it's what you'd show a client if they ask "wait, what changed between v3 and v4."

---

## 4. MCP tool surface (Phase 2 target)

| Tool | Params | Effect |
|---|---|---|
| `move_wall` | `wall_id, new_polyline` | Mutates wall geometry, re-triggers dependent room polygon recompute |
| `resize_opening` | `opening_id, width, height` | Resizes door/window, validates against wall bounds |
| `set_material` | `target_id (wall/room/facade), material_id` | Reassigns material reference |
| `add_furniture` | `asset_id, room_id, transform?` | Places asset, defaults to room-type heuristic position if transform omitted |
| `set_room_height` | `room_id or level_id, height` | Overrides default level height |
| `set_camera` | `camera_id?, type, transform` | Adds/updates a camera; `type` drives default framing (top view = orthographic, elevation = orthographic front-on) |
| `regenerate_render` | `camera_id, quality: draft|final` | Enqueues a Cycles job, returns job_id for polling |
| `get_scene_state` | — | Returns current scene graph (Claude reads before deciding a mutation) |
| `get_unresolved_params` | — | Returns any `required_params` entries with `resolved: false` — Claude checks this before a mutation that depends on one |
| `resolve_param` | `param, value` | Writes a confirmed value into `metadata.required_params`, marks resolved |
| `undo_last` | `n?` | Reverts last n edit_log entries |

Claude's system prompt for this MCP integration should instruct: **always call `get_scene_state` before a structural mutation**, never assume geometry from conversation memory alone — the scene graph is the ground truth, not the chat history. Additionally: **if a mutation depends on a param in `get_unresolved_params`, ask the user for the value via chat and call `resolve_param` before proceeding — never substitute the `default_suggestion` without an explicit confirm.** This is the same "stop and ask" contract as Phase 0.5, just triggered mid-edit instead of at ingestion.

---

## 5. Tech stack decisions

| Layer | Choice | Why |
|---|---|---|
| Segmentation | SAM2 fine-tune or U-Net, PyTorch | Best available for architectural line-drawing segmentation; CubiCasa5k is the standard base dataset |
| OCR | PaddleOCR | Materially better than Tesseract on small/rotated CAD label text |
| Geometry core | Rust (`parry3d`, `nalgebra`) or Python (`trimesh`, `shapely`) | Rust if you want this in your primary systems language and perf matters at scale; Python if you want to move fast in Phase 1 and port later |
| Scene format | USD (preferred) or custom JSON | USD for native Blender/Omniverse interop |
| Renderer | Headless Blender + Cycles (`bpy`) | Fully scriptable, every param exposed to code — no hand-authored `.blend` files |
| Live preview | `react-three-fiber` + Next.js | Real-time GL, decoupled from expensive path-trace jobs |
| Job queue | Supabase table + GPU worker polling | You already run Supabase infra (Layered Living); reuse the pattern |
| Editing interface | MCP server | Same integration pattern as your existing Vercel/Supabase MCP connectors |
| Fallback material patch | SDXL + ControlNet-tile | Bounded, masked, fixed-camera only — never for structure |

---

## 6. Hard problems (flagged explicitly, not glossed over)

1. **Segmentation quality on messy/hand-drafted input is the single biggest failure surface.** Zero-shot SAM2 on a scanned hand-drafted plan will not be production quality — budget real fine-tuning time and expect to build your own labeled dataset from Inscribe's own drawings, not just CubiCasa5k.
2. **Elevation → volume alignment is a geometric matching problem, not a generative one.** Do not scope "lift elevation to 3D via monocular depth/NeRF" into any phase — treat elevation strictly as a constraint layer on floor-plan-derived volume (see Phase 3). Flag mismatches for manual correction rather than silently resolving them.
3. **Furniture/room placement will always need manual override.** Heuristic defaults (room-type → likely furniture set → likely position) get you 70% there; don't chase full automation here, it's not where the value is.
4. **Render job latency is a UX problem, not just infra.** Cycles at final quality is minutes, not seconds — the live GL preview in Phase 2 exists specifically so structural edits don't feel gated on render time.

---

## 7. Open decisions

- ~~USD vs. custom JSON for the scene graph~~ — **decided 2026-07-05: typed JSON (pydantic), USD as a planned export adapter** (see `schema/scene.py`)
- ~~Rust vs. Python for the geometry-gen layer~~ — **decided: Python (trimesh/shapely/manifold3d) for Phase 1; port hot paths to Rust later if perf demands**
- GPU hosting: your own box vs. rented cloud GPU instance for the Cycles render worker — **still open**; the worker (`hugostrange worker`) runs anywhere Blender + the service key exist
- Segmentation training data: CubiCasa5k alone, or invest in labeling a first batch of real Inscribe drawings — **still open**; the FixtureBackend JSON format is the labeling target either way

---

## 8. Naming
Package/CLI shipped as **hugostrange** (DC villain-arc convention, sibling to Brainiac). Earlier candidates for reference: Metropolis, Palimpsest, Blueprint Zero, Brainiac-Vis.
