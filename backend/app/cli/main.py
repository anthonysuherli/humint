from pathlib import Path
from typing import Optional

import typer

from app.store.project_store import ProjectStore
from app.config import settings

app = typer.Typer(name="delapan", help="Project-scoped knowledge base")
project_app = typer.Typer(help="Manage projects")
exploration_app = typer.Typer(help="Manage explorations")
app.add_typer(project_app, name="project")
app.add_typer(exploration_app, name="exploration")


def _get_store_dir() -> Path:
    return Path(settings.store_base_dir)


def _store() -> ProjectStore:
    return ProjectStore(base_dir=_get_store_dir())


# --- Project commands ---


@project_app.command("create")
def project_create(
    name: str,
    description: Optional[str] = typer.Option(None, "--description", "-d"),
):
    """Create a new project."""
    store = _store()
    try:
        project = store.create_project(name, description)
        typer.echo(f"Created project: {project.name} (id={project.id})")
    except ValueError as e:
        typer.echo(f"Error: {e}", err=True)
        raise typer.Exit(code=1)


@project_app.command("list")
def project_list():
    """List all projects."""
    store = _store()
    projects = store.list_projects()
    if not projects:
        typer.echo("No projects found.")
        return
    for p in projects:
        desc = f" - {p.description}" if p.description else ""
        typer.echo(f"  {p.name}{desc}")


# --- Exploration commands ---


@exploration_app.command("list")
def exploration_list(project_name: str):
    """List explorations for a project."""
    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)
    explorations = store.list_explorations(project_name)
    if not explorations:
        typer.echo("No explorations yet.")
        return
    for e in explorations:
        typer.echo(f"  [{e.id}] {e.prompt} ({e.status}, {e.finding_count} findings)")


@exploration_app.command("show")
def exploration_show(project_name: str, exploration_id: str):
    """Show details of an exploration."""
    store = _store()
    try:
        exp = store.get_exploration(project_name, exploration_id)
    except FileNotFoundError:
        typer.echo("Error: Exploration not found", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Exploration: {exp.id}")
    typer.echo(f"Prompt: {exp.prompt}")
    typer.echo(f"Status: {exp.status}")
    typer.echo(f"Findings: {exp.finding_count}")
    if exp.sources:
        typer.echo(f"Sources ({len(exp.sources)}):")
        for s in exp.sources:
            crawled = " [crawled]" if s.was_crawled else ""
            typer.echo(f"  - {s.url}{crawled}")


# --- Explore command (top-level) ---


@app.command("explore")
def explore(
    project_name: str,
    prompt: str,
):
    """Run an exploration against a project's knowledge base."""
    import asyncio

    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)

    from app.engine.exploration import ExplorationEngine
    engine = ExplorationEngine(store=store)

    async def _run():
        async def _progress(status: str):
            typer.echo(f"  [{status}]")
        return await engine.run(project_name, prompt, on_progress=_progress)

    typer.echo(f"Exploring: {prompt}")
    exploration = asyncio.run(_run())
    typer.echo(f"Done! {exploration.finding_count} findings saved. (id={exploration.id})")


# --- Findings command (top-level) ---


@app.command("findings")
def findings_cmd(
    project_name: str,
    category: Optional[str] = typer.Option(None, "--category", "-c"),
    query: Optional[str] = typer.Option(None, "--query", "-q"),
):
    """Query the knowledge base for a project."""
    store = _store()
    try:
        store.get_project(project_name)
    except FileNotFoundError:
        typer.echo(f"Error: Project '{project_name}' not found", err=True)
        raise typer.Exit(code=1)

    results = store.search_findings(project_name, query=query, category=category)
    if not results:
        typer.echo("No findings found.")
        return
    for f in results:
        tags = f" [{', '.join(f.tags)}]" if f.tags else ""
        typer.echo(f"  [{f.category}] {f.title} (confidence={f.confidence:.1f}){tags}")
