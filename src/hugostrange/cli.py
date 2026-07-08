"""hugostrange CLI — drive the Phase 1 pipeline from the terminal.

The Phase 0.5 contract is enforced here exactly as in the library: unresolved
required params are surfaced as a structured question set, suggestions are
shown but never applied without an explicit confirm, and ``build`` refuses to
run until everything is resolved.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from hugostrange.errors import (
    BlenderNotFoundError,
    SegmentationUnavailableError,
    UnresolvedParamsError,
)
from hugostrange.render.settings import RenderQuality
from hugostrange.schema.scene import Actor, Scene

app = typer.Typer(
    name="hugostrange",
    help="Parametric 3D reconstruction from 2D architectural drafts.",
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
)
params_app = typer.Typer(help="Phase 0.5 required-param resolution.", no_args_is_help=True)
app.add_typer(params_app, name="params")

console = Console()
err_console = Console(stderr=True)


def _load_scene(path: Path) -> Scene:
    if not path.exists():
        err_console.print(f"[red]Scene file not found:[/red] {path}")
        raise typer.Exit(1)
    return Scene.load(path)


def _params_table(scene: Scene) -> Table | None:
    from hugostrange.resolution import question_set

    questions = question_set(scene)
    if not questions:
        return None
    table = Table(title=f"{len(questions)} unresolved required param(s)")
    table.add_column("param", style="bold")
    table.add_column("unit")
    table.add_column("suggestion", justify="right")
    table.add_column("source", style="dim")
    for q in questions:
        suggestion = "" if q["default_suggestion"] is None else f"{q['default_suggestion']:g}"
        table.add_row(q["param"], q["unit"], suggestion, q["source"])
    return table


def _segment(drawing: Path | None, fixture: Path | None):
    from hugostrange.segmentation import FixtureBackend, SAM2Backend

    image = None
    if drawing is not None:
        from hugostrange.ingestion import load_pages

        pages = load_pages(drawing)
        image = pages[0]
        if len(pages) > 1:
            console.print(f"[yellow]{len(pages)} pages found; using page 1 only.[/yellow]")
    if fixture is not None:
        return FixtureBackend(fixture).segment(image)
    if image is None:
        err_console.print("[red]A DRAWING file is required when no --fixture is given.[/red]")
        raise typer.Exit(2)
    return SAM2Backend().segment(image)


@app.command()
def ingest(
    drawing: Annotated[
        Path | None,
        typer.Argument(help="Floor plan (.pdf/.png/.jpg). Optional when --fixture is given."),
    ] = None,
    fixture: Annotated[
        Path | None,
        typer.Option(help="Hand-labeled segmentation JSON (FixtureBackend format)."),
    ] = None,
    project: Annotated[str, typer.Option(help="Project id written into scene metadata.")] = "",
    out: Annotated[Path, typer.Option(help="Scene graph output path.")] = Path("out/scene.json"),
    mm_per_px: Annotated[
        float | None, typer.Option(help="Scale override (mm per pixel).")
    ] = None,
    level_id: str = "L1",
) -> None:
    """Segment a drawing into a scene graph and report what still needs resolving."""
    from hugostrange.segmentation import build_scene

    if drawing is None and fixture is None:
        err_console.print("[red]Provide a DRAWING, a --fixture, or both.[/red]")
        raise typer.Exit(2)
    if not project:
        source = drawing or fixture
        assert source is not None
        project = source.stem

    try:
        seg = _segment(drawing, fixture)
    except SegmentationUnavailableError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from None

    scene = build_scene(
        seg,
        project_id=project,
        source_file=str(drawing or fixture),
        mm_per_px=mm_per_px,
        level_id=level_id,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    scene.save(out)

    level = scene.levels[0]
    openings = sum(len(w.openings) for w in level.walls)
    console.print(
        f"[green]Scene written:[/green] {out}  "
        f"({len(level.rooms)} rooms, {len(level.walls)} walls, {openings} openings)"
    )
    rooms = Table(title="Rooms")
    rooms.add_column("id", style="bold")
    rooms.add_column("type")
    for room in level.rooms:
        rooms.add_row(room.room_id, room.room_type.value)
    console.print(rooms)

    table = _params_table(scene)
    scene.save(out)  # collect_required_params may have refreshed the list
    if table is not None:
        console.print(table)
        console.print(
            "Resolve before building:  [bold]hugostrange params resolve "
            f"{out} <param> <value>[/bold]  (or `params accept-defaults {out}`)"
        )


@params_app.command("list")
def params_list(scene_path: Path) -> None:
    """Show the structured question set of unresolved required params."""
    scene = _load_scene(scene_path)
    table = _params_table(scene)
    scene.save(scene_path)
    if table is None:
        console.print("[green]All required params resolved.[/green]")
    else:
        console.print(table)


@params_app.command("resolve")
def params_resolve(scene_path: Path, param: str, value: float) -> None:
    """Confirm a value for one required param."""
    from hugostrange.errors import UnknownParamError
    from hugostrange.resolution import collect_required_params, resolve_param

    scene = _load_scene(scene_path)
    collect_required_params(scene)
    try:
        resolve_param(scene, param, value, actor=Actor.HUMAN)
    except UnknownParamError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from None
    scene.save(scene_path)
    remaining = len(scene.unresolved_params)
    console.print(f"[green]Resolved[/green] {param} = {value:g} ({remaining} remaining)")


@params_app.command("accept-defaults")
def params_accept_defaults(
    scene_path: Path,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation prompt.")] = False,
) -> None:
    """Resolve every open param with its suggestion — an explicit bulk confirm."""
    from hugostrange.resolution import accept_all_defaults

    scene = _load_scene(scene_path)
    table = _params_table(scene)
    if table is None:
        console.print("[green]All required params resolved.[/green]")
        return
    console.print(table)
    if not yes and not typer.confirm("Apply every suggestion above?"):
        raise typer.Exit(1)
    resolved = accept_all_defaults(scene, actor=Actor.HUMAN)
    scene.save(scene_path)
    console.print(f"[green]Resolved {len(resolved)} param(s) with suggested values.[/green]")
    if scene.unresolved_params:
        console.print(
            f"[yellow]{len(scene.unresolved_params)} param(s) had no suggestion and "
            "still need `params resolve`.[/yellow]"
        )


@app.command()
def build(
    scene_path: Path,
    out: Annotated[Path, typer.Option(help="Model output (.glb or .obj).")] = Path(
        "out/model.glb"
    ),
) -> None:
    """Generate 3D geometry from a fully-resolved scene graph."""
    from hugostrange.geometry.build import build_scene_geometry, export_model

    scene = _load_scene(scene_path)
    try:
        model = build_scene_geometry(scene)
    except UnresolvedParamsError as exc:
        err_console.print(f"[red]{exc}[/red]")
        table = _params_table(scene)
        if table is not None:
            err_console.print(table)
        raise typer.Exit(1) from None
    path = export_model(model, out)
    console.print(f"[green]Model written:[/green] {path} ({len(model.geometry)} solids)")


@app.command()
def render(
    scene_path: Path,
    glb: Path,
    out: Annotated[Path, typer.Option(help="Rendered image path (.png).")] = Path(
        "out/render.png"
    ),
    quality: RenderQuality = RenderQuality.DRAFT,
    camera_id: Annotated[str | None, typer.Option(help="Scene camera to use.")] = None,
) -> None:
    """Path-trace a still with headless Blender/Cycles."""
    from hugostrange.render.dispatch import render as dispatch_render

    try:
        path = dispatch_render(scene_path, glb, out, quality=quality, camera_id=camera_id)
    except BlenderNotFoundError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from None
    console.print(f"[green]Render written:[/green] {path}")


@app.command()
def pipeline(
    drawing: Annotated[Path | None, typer.Argument()] = None,
    fixture: Annotated[Path | None, typer.Option()] = None,
    project: str = "",
    out_dir: Annotated[Path, typer.Option(help="Directory for all outputs.")] = Path("out"),
    mm_per_px: Annotated[float | None, typer.Option()] = None,
    do_render: Annotated[
        bool, typer.Option("--render/--no-render", help="Render after geometry.")
    ] = True,
    quality: RenderQuality = RenderQuality.DRAFT,
) -> None:
    """Full pipeline: ingest → resolve params interactively → geometry → render."""
    from hugostrange.geometry.build import build_scene_geometry, export_model
    from hugostrange.render.dispatch import render as dispatch_render
    from hugostrange.resolution import collect_required_params, resolve_param
    from hugostrange.segmentation import build_scene

    if drawing is None and fixture is None:
        err_console.print("[red]Provide a DRAWING, a --fixture, or both.[/red]")
        raise typer.Exit(2)
    if not project:
        source = drawing or fixture
        assert source is not None
        project = source.stem

    try:
        seg = _segment(drawing, fixture)
    except SegmentationUnavailableError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from None
    scene = build_scene(
        seg, project_id=project, source_file=str(drawing or fixture), mm_per_px=mm_per_px
    )

    # Phase 0.5, interactively: every value is typed or explicitly accepted.
    unresolved = collect_required_params(scene)
    if unresolved:
        console.print(f"[bold]{len(unresolved)} value(s) not present in the drawing.[/bold]")
        for param in list(unresolved):
            value = typer.prompt(
                f"{param.param} [{param.unit}] ({param.source})",
                default=param.default_suggestion,
                type=float,
            )
            resolve_param(scene, param.param, float(value), actor=Actor.HUMAN)

    scene_path = out_dir / "scene.json"
    scene_path.parent.mkdir(parents=True, exist_ok=True)
    scene.save(scene_path)
    console.print(f"[green]Scene written:[/green] {scene_path}")

    model = build_scene_geometry(scene)
    glb_path = export_model(model, out_dir / "model.glb")
    console.print(f"[green]Model written:[/green] {glb_path} ({len(model.geometry)} solids)")

    if not do_render:
        return
    try:
        image = dispatch_render(scene_path, glb_path, out_dir / "render.png", quality=quality)
    except BlenderNotFoundError as exc:
        err_console.print(f"[yellow]Skipping render:[/yellow] {exc}")
        return
    console.print(f"[green]Render written:[/green] {image}")


@app.command()
def worker(
    poll_interval: Annotated[float, typer.Option(help="Seconds between queue polls.")] = 5.0,
    once: Annotated[
        bool, typer.Option("--once", help="Process one job (or none) and exit.")
    ] = False,
) -> None:
    """Run the Supabase render-job queue worker (requires the `jobs` extra)."""
    try:
        from hugostrange.jobs.worker import run_worker
    except ImportError as exc:
        err_console.print(f"[red]{exc}[/red]")
        raise typer.Exit(1) from None
    run_worker(poll_interval=poll_interval, once=once)


if __name__ == "__main__":
    app()
