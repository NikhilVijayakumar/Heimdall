import typer
import os
from pathlib import Path
from typing import List

from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.session import AuditConfig, SourceSpec
from heimdall.session.orchestrator import SessionOrchestrator
from heimdall.config.profile import ProfileManager
from heimdall.scoring.engine import ScoringEngine
from heimdall.scoring.statistics import StatisticalEngine
from heimdall.scoring.ranking import RankingEngine
from heimdall.reporting.generator import ReportGenerator
from heimdall.evidence.store import EvidenceStore

from dotenv import load_dotenv
load_dotenv()

app = typer.Typer(help="Heimdall - The AI-driven repository audit system.")

def _get_source_type(s: str) -> SourceType:
    if s.startswith("http://") or s.startswith("https://") or s.startswith("git@"):
        return SourceType.git
    if s.endswith(".zip"):
        return SourceType.zip
    return SourceType.folder

def _run_audit(
    sources: List[SourceSpec], 
    profile_name: str, 
    mode: AuditMode,
    output_dir: Path | None,
    cache_dir: str | None = None
) -> None:
    # Load profile
    profile = ProfileManager.get_profile(profile_name)
    
    config = AuditConfig(
        sources=sources,
        profile=profile.name,
        mode=mode,
        output_dir=str(output_dir) if output_dir else "./output",
        cache_dir=cache_dir
    )
    
    orchestrator = SessionOrchestrator()
    session = orchestrator.create(config, sources)
    
    # Initialize evidence stores
    for repo_id, repo_state in session.repositories.items():
        if isinstance(repo_state, dict):
            repo_state["evidence_store"] = EvidenceStore()
        else:
            repo_state.evidence_store = EvidenceStore()
            
    # Normally: Run discovery -> planner -> executor here
    # For now, we proceed to scoring directly
    
    # 1. Scoring
    scoring_engine = ScoringEngine(rules=[])
    scoring_engine.score(session, profile)
    
    # 2. Statistics
    StatisticalEngine.compute_session_statistics(session)
    
    # 3. Ranking
    RankingEngine.rank_session(session, profile)
    
    # 4. Reporting
    ReportGenerator.generate_all(session)
    
    orchestrator.complete(session)
    
    # Print Markdown to console
    markdown_report = session.reports.get("markdown", "")
    typer.echo(markdown_report)
    
    # Save reports if output dir is specified
    if output_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
        md_path = output_dir / f"{session.session_id}.md"
        json_path = output_dir / f"{session.session_id}.json"
        
        if "markdown" in session.reports:
            md_path.write_text(session.reports["markdown"])
        if "json" in session.reports:
            json_path.write_text(session.reports["json"])
            
        typer.echo(f"\nReports saved to {output_dir}")


@app.command("audit")
def audit(
    source: str = typer.Argument(..., help="Path or URI to the repository"),
    profile: str = typer.Option("default", "--profile", "-p", help="Audit profile to use"),
    output: Path = typer.Option(None, "--output", "-o", help="Directory to save reports")
) -> None:
    """Run an audit on a single repository."""
    source_spec = SourceSpec(source_type=_get_source_type(source), source_uri=source)
    _run_audit([source_spec], profile, AuditMode.single, output)


@app.command("compete")
def compete(
    sources: List[str] = typer.Argument(..., help="Paths or URIs to the repositories"),
    profile: str = typer.Option("competition", "--profile", "-p", help="Audit profile to use"),
    output: Path = typer.Option(None, "--output", "-o", help="Directory to save reports")
) -> None:
    """Run a competitive audit on multiple repositories."""
    source_specs = [SourceSpec(source_type=_get_source_type(s), source_uri=s) for s in sources]
    _run_audit(source_specs, profile, AuditMode.competition, output)


@app.command("batch")
def batch() -> None:
    """
    Run audits iteratively based on a JSON configuration file.
    The path to the JSON file must be provided via the HEIMDALL_BATCH_CONFIG environment variable.
    """
    import json
    
    config_path = os.getenv("HEIMDALL_BATCH_CONFIG")
    if not config_path:
        typer.secho("Error: HEIMDALL_BATCH_CONFIG environment variable is not set.", fg=typer.colors.RED)
        raise typer.Exit(code=1)
        
    path = Path(config_path)
    if not path.exists():
        typer.secho(f"Error: Config file not found at {path}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
        
    try:
        with open(path, "r") as f:
            batch_config = json.load(f)
    except json.JSONDecodeError as e:
        typer.secho(f"Error parsing JSON: {e}", fg=typer.colors.RED)
        raise typer.Exit(code=1)
        
    repositories = batch_config.get("repositories", [])
    output_dir = batch_config.get("output_dir", "./output")
    profile = batch_config.get("profile", "default")
    cache_dir = batch_config.get("cache_dir", None)
    
    if not repositories:
        typer.secho("No repositories found in the configuration JSON.", fg=typer.colors.YELLOW)
        return
        
    out_path = Path(output_dir)
    source_specs = []

    for repo in repositories:
        if isinstance(repo, str):
            source_specs.append(SourceSpec(source_type=_get_source_type(repo), source_uri=repo))
        elif isinstance(repo, dict):
            uri = repo.get("uri") or repo.get("url") or repo.get("git_repo")
            if not uri:
                typer.secho(f"Skipping malformed repository entry: {repo}", fg=typer.colors.YELLOW)
                continue
            
            # Use all other keys as metadata
            metadata = {k: str(v) for k, v in repo.items() if k not in ("uri", "url", "git_repo")}
            source_specs.append(SourceSpec(
                source_type=_get_source_type(uri),
                source_uri=uri,
                metadata=metadata
            ))
        else:
            typer.secho(f"Skipping unknown repository type: {repo}", fg=typer.colors.YELLOW)

    if not source_specs:
        typer.secho("No valid repositories parsed.", fg=typer.colors.YELLOW)
        return
        
    typer.secho(f"\nStarting batch audit for {len(source_specs)} repositories in competition mode...", fg=typer.colors.CYAN, bold=True)
    try:
        _run_audit(source_specs, profile, AuditMode.competition, out_path, cache_dir)
    except Exception as e:
        typer.secho(f"Batch audit failed: {e}", fg=typer.colors.RED)


@app.command("list-plugins")
def list_plugins() -> None:
    """List all available plugins in the registry."""
    from heimdall.planner.registry import PluginRegistry
    from heimdall.models.plugin import PluginMetadata
    
    registry = PluginRegistry()
    registry.register(PluginMetadata(name="discovery", display_name="Discovery", pillar="discovery", description="Discovers repository structure"))
    registry.register(PluginMetadata(name="testing", display_name="Testing", pillar="testing", description="Evaluates test suites"))
    
    typer.echo("Available Plugins:")
    for plugin in registry.get_plugins():
        typer.echo(f"  - {plugin.name}: {plugin.description}")


@app.command("list-profiles")
def list_profiles() -> None:
    """List all built-in audit profiles."""
    from heimdall.config.profile import ProfileManager
    
    typer.echo("Available Profiles:")
    built_in_dir = ProfileManager.get_built_in_dir()
    if built_in_dir.exists():
        for file in built_in_dir.glob("*.yaml"):
            try:
                profile = ProfileManager.get_profile(file.stem)
                typer.echo(f"  - {profile.name}: {profile.display_name}")
            except Exception as e:
                typer.echo(f"  - {file.stem}: [Error loading: {e}]")


if __name__ == "__main__":
    app()
