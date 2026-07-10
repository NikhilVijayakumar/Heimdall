import json
import os
import shutil
from pathlib import Path
from typing import cast

import typer
from dotenv import load_dotenv

from heimdall.config.profile import ProfileManager
from heimdall.evidence.store import EvidenceStore
from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.scoring import ScoringRule
from heimdall.models.session import AuditConfig, AuditSession, SourceSpec
from heimdall.reporting.generator import ReportGenerator
from heimdall.scoring.engine import ScoringEngine
from heimdall.scoring.ranking import RankingEngine
from heimdall.scoring.statistics import StatisticalEngine
from heimdall.session.orchestrator import SessionOrchestrator

load_dotenv()

app = typer.Typer(help="Heimdall - The AI-driven repository audit system.")

EXIT_OK = 0
EXIT_CONFIG_ERROR = 1
EXIT_AUDIT_ERROR = 2
EXIT_PARTIAL_FAILURE = 3


def _get_source_type(s: str) -> SourceType:
    if s.startswith("http://") or s.startswith("https://") or s.startswith("git@"):
        return SourceType.git
    if s.endswith(".zip"):
        return SourceType.zip
    return SourceType.folder


def _get_version() -> str:
    try:
        from importlib.metadata import version

        return version("heimdall")
    except Exception:
        return "0.1.0"


def _run_audit(
    sources: list[SourceSpec],
    profile_name: str,
    mode: AuditMode,
    output_dir: Path | None,
    cache_dir: str | None = None,
) -> int:
    try:
        profile = ProfileManager.get_profile(profile_name)
    except Exception as e:
        typer.secho(f"Config error: {e}", fg=typer.colors.RED)
        return EXIT_CONFIG_ERROR

    config = AuditConfig(
        sources=sources,
        profile=profile.name,
        mode=mode,
        output_dir=str(output_dir) if output_dir else "./output",
        cache_dir=cache_dir,
    )

    orchestrator = SessionOrchestrator()
    session = orchestrator.create(config, sources)

    from heimdall.adapters.base import RepositorySource
    from heimdall.adapters.folder import FolderAdapter
    from heimdall.adapters.git import GitAdapter
    from heimdall.adapters.zip_source import ZipAdapter
    from heimdall.executor.runner import GraphExecutor
    from heimdall.models.evidence import AuditResult
    from heimdall.planner.builder import AuditGraphBuilder, ExecutionGraphBuilder
    from heimdall.planner.registry import PluginRegistry
    from heimdall.plugins.discovery import DiscoveryScanner
    from heimdall.sdk.plugin import BasePlugin

    has_failures = False

    try:
        from rich.progress import Progress, SpinnerColumn, TextColumn

        use_progress = True
    except ImportError:
        use_progress = False

    repo_items = list(session.repositories.items())

    if use_progress:
        progress = Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
        )
        progress.start()
    else:
        progress = None

    try:
        for idx, (repo_id, repo_state) in enumerate(repo_items):
            repo_uri = ""
            source_type = "folder"
            source_uri = ""
            if isinstance(repo_state, dict):
                evidence_store = EvidenceStore()
                repo_state["evidence_store"] = evidence_store
                repo_state["artifact_store"] = None
                repo_data = repo_state.get("repository", {})
                if isinstance(repo_data, dict):
                    repo_uri = repo_data.get("source_uri", "")
                    source_type = repo_data.get("source_type", "folder")
                    source_uri = repo_data.get("source_uri", "")
                    repo_state["source_type"] = source_type
            else:
                evidence_store = EvidenceStore()
                repo_state.evidence_store = evidence_store
                repo_state.artifact_store = None
                repo_uri = getattr(repo_state.repository, "source_uri", "")
                source_type = getattr(repo_state.repository, "source_type", "folder").value
                source_uri = getattr(repo_state.repository, "source_uri", "")

            task_desc = f"[{idx + 1}/{len(repo_items)}] {repo_uri or repo_id}"
            if progress:
                task = progress.add_task(task_desc, total=None)

            typer.secho(f"\n--- Processing: {repo_uri or repo_id} ---", fg=typer.colors.CYAN)

            # 1. Acquire workspace — use local clone or clone via git
            cache_root = Path(cache_dir) if cache_dir else Path.cwd() / ".heimdall_cache"
            cache_root.mkdir(parents=True, exist_ok=True)

            def _repo_dir_from_url(url: str) -> str:
                for sep in ("/", ":"):
                    if sep in url:
                        url = url.rsplit(sep, 1)[-1]
                return url.removesuffix(".git")

            acquired = False
            ws_path: Path
            try:
                adapter: RepositorySource
                if source_type == "git":
                    local_dir = _repo_dir_from_url(source_uri)
                    local_path = cache_root / local_dir
                    if local_path.is_dir():
                        # Use pre-existing local clone directly — no copy needed
                        typer.secho(f"  Using cached clone: {local_path}", fg=typer.colors.GREEN)
                        ws_path = local_path
                        acquired = True
                    else:
                        # Clone fresh into named dir
                        ws_path = local_path
                        if ws_path.exists():
                            shutil.rmtree(ws_path)
                        adapter = GitAdapter(source_uri, shallow=True)
                        adapter.prepare(ws_path)
                        adapter.cleanup()
                        acquired = True
                elif source_type == "zip":
                    ws_path = cache_root / repo_id
                    if ws_path.exists():
                        shutil.rmtree(ws_path)
                    adapter = ZipAdapter(source_uri)
                    adapter.prepare(ws_path)
                    adapter.cleanup()
                    acquired = True
                else:
                    # Local folder — use directly
                    ws_path = Path(source_uri)
                    acquired = ws_path.is_dir()
                    if not acquired:
                        raise FileNotFoundError(f"Local folder not found: {source_uri}")
            except Exception as e:
                typer.secho(f"  Acquire failed for {source_uri}: {e}", fg=typer.colors.RED)
                if isinstance(repo_state, dict):
                    repo_state["status"] = "failed"
                else:
                    repo_state.repository.status = "failed"
                has_failures = True

            if not acquired:
                if progress:
                    progress.remove_task(task)
                continue

            if isinstance(repo_state, dict):
                repo_state["workspace"] = str(ws_path)
                repo_state["status"] = "acquired"
            else:
                repo_state.workspace = ws_path
                repo_state.repository.status = "acquired"

            # 2. Discover capabilities
            try:
                scanner = DiscoveryScanner(ws_path)
                capabilities = scanner.scan()
                if isinstance(repo_state, dict):
                    repo_state["capabilities"] = capabilities.model_dump()
                else:
                    repo_state.capabilities = capabilities
            except Exception as e:
                typer.secho(f"  Discovery failed: {e}", fg=typer.colors.YELLOW)
                if isinstance(repo_state, dict):
                    repo_state["capabilities"] = {}
                else:
                    repo_state.capabilities = None

            # 3. Plan (build audit graph)
            registry = PluginRegistry()
            plugin_metadata_map = {}
            _plugin_modules = [
                ("discovery", "DiscoveryPlugin"),
                ("documentation", "DocumentationPlugin"),
                ("engineering", "EngineeringPlugin"),
                ("infrastructure", "InfrastructurePlugin"),
                ("mlops", "MLOpsPlugin"),
                ("runtime", "RuntimePlugin"),
                ("security", "SecurityPlugin"),
                ("testing", "TestingPlugin"),
            ]
            for mod_name, cls_name in _plugin_modules:
                mod = __import__(f"heimdall.plugins.{mod_name}", fromlist=[cls_name])
                plugin_cls = getattr(mod, cls_name)
                if hasattr(plugin_cls, "metadata"):
                    registry.register(plugin_cls.metadata)
                    plugin_metadata_map[plugin_cls.metadata.name] = plugin_cls

            if isinstance(repo_state, dict):
                capabilities_obj = repo_state.get("capabilities", {})
            else:
                capabilities_obj = getattr(repo_state, "capabilities", None) or {}

            from heimdall.models.workspace import CapabilityMap

            cm = CapabilityMap(**(capabilities_obj if isinstance(capabilities_obj, dict) else {}))

            audit_graph, decisions = AuditGraphBuilder(registry).build_graph(cm)
            exec_graph = ExecutionGraphBuilder().build_execution_graph(audit_graph)

            if isinstance(repo_state, dict):
                repo_state["audit_graph"] = audit_graph.model_dump()
                repo_state["execution_plan"] = exec_graph.model_dump()
            else:
                repo_state.audit_graph = audit_graph.model_dump()
                repo_state.execution_plan = exec_graph.model_dump()

            # 4. Execute plugins — create a single-repo scoped session so plugins
            # always operate on the correct workspace (they use next(iter(session.repositories)))
            scoped_session = AuditSession(
                mode=AuditMode.single,
                profile=session.profile,
                config=session.config,
                sources=[],
                repositories={repo_id: repo_state},
                metrics=session.metrics,
            )

            def _make_runner(
                _map: dict[str, type[BasePlugin]],
                _session: AuditSession,
            ):
                def _run(plugin_name: str, _timeout: int = 300) -> AuditResult:
                    cls = _map.get(plugin_name)
                    if cls is None:
                        return AuditResult(
                            plugin=plugin_name,
                            version="0.1.0",
                            pillar="unknown",
                            absolute_score=0.0,
                        )
                    plugin = cls()
                    return plugin.run_lifecycle(_session)

                return _run

            plugin_runner = _make_runner(plugin_metadata_map, scoped_session)

            executor = GraphExecutor(
                runner=plugin_runner,
                evidence_store=evidence_store,
                max_parallel=4,
            )

            try:
                results = executor.execute(exec_graph)
                for node_id, result in results.items():
                    from heimdall.models.evidence import AuditResult

                    if isinstance(result, AuditResult):
                        if isinstance(repo_state, dict):
                            results_dict = cast(
                                dict[str, object], repo_state.setdefault("audit_results", {})
                            )
                            results_dict[node_id] = result.model_dump()
                        else:
                            repo_state.audit_results[node_id] = result.model_dump()
            except Exception as e:
                typer.secho(f"  Execution error: {e}", fg=typer.colors.YELLOW)
                has_failures = True

            if progress:
                progress.remove_task(task)

        # 5. Scoring — aggregate plugin absolute_scores directly into pillar_scores.
        # Plugins already compute the absolute score (0-10) per pillar.
        # The YAML rules-based ScoringEngine re-evaluates evidence presence which
        # gives incorrect 100% when plugins write any log (even "not found" logs).
        for _repo_id_str, repo_state in session.repositories.items():
            if isinstance(repo_state, dict):
                audit_results = repo_state.get("audit_results", {})
            else:
                audit_results = getattr(repo_state, "audit_results", {})

            pillar_scores: dict[str, dict[str, object]] = {}
            for plugin_name, result_data in audit_results.items():
                if isinstance(result_data, dict):
                    pillar = result_data.get("pillar", plugin_name)
                    absolute = float(result_data.get("absolute_score", 0.0))
                else:
                    pillar = getattr(result_data, "pillar", plugin_name)
                    absolute = float(getattr(result_data, "absolute_score", 0.0))

                # Scale 0-10 plugin score to 0-100 for consistency with ranking math
                pillar_scores[str(pillar)] = {
                    "pillar": str(pillar),
                    "absolute": round(absolute * 10.0, 2),   # 0-10 → 0-100
                    "weight": profile.weights.get(str(pillar), 1.0),
                }

            if isinstance(repo_state, dict):
                repo_state["pillar_scores"] = pillar_scores
            else:
                repo_state.pillar_scores = pillar_scores

        # 6. Statistics
        StatisticalEngine.compute_session_statistics(session)

        # 7. Ranking
        RankingEngine.rank_session(session, profile)

        # 8. Complete session first so Duration is accurate in the report
        orchestrator.complete(session)

        # 9. Reporting
        ReportGenerator.generate_all(session)

        # Print output
        ReportGenerator.print_leaderboard(session)
        markdown_report = session.reports.get("markdown", "")
        typer.echo(markdown_report)

        # Save reports
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)
            for fmt, ext in [
                ("markdown", "md"),
                ("json", "json"),
                ("html", "html"),
                ("csv", "csv"),
            ]:
                content = session.reports.get(fmt)
                if content:
                    path = output_dir / f"{session.session_id}.{ext}"
                    path.write_text(cast(str, content))
            typer.echo(f"\nReports saved to {output_dir}")

        return EXIT_PARTIAL_FAILURE if has_failures else EXIT_OK

    except Exception as e:
        typer.secho(f"Audit error: {e}", fg=typer.colors.RED)
        return EXIT_AUDIT_ERROR
    finally:
        if progress:
            progress.stop()


@app.command("audit")
def audit(
    source: str = typer.Argument(..., help="Path or URI to the repository"),  # noqa: B008
    profile: str = typer.Option("default", "--profile", "-p", help="Audit profile to use"),  # noqa: B008
    output: Path = typer.Option(None, "--output", "-o", help="Directory to save reports"),  # noqa: B008
) -> None:
    """Run an audit on a single repository."""
    source_spec = SourceSpec(source_type=_get_source_type(source), source_uri=source)
    exit_code = _run_audit([source_spec], profile, AuditMode.single, output)
    raise typer.Exit(code=exit_code)


@app.command("compete")
def compete(
    sources: list[str] = typer.Argument(..., help="Paths or URIs to the repositories"),  # noqa: B008
    profile: str = typer.Option("competition", "--profile", "-p", help="Audit profile to use"),  # noqa: B008
    output: Path = typer.Option(None, "--output", "-o", help="Directory to save reports"),  # noqa: B008
) -> None:
    """Run a competitive audit on multiple repositories."""
    source_specs = [SourceSpec(source_type=_get_source_type(s), source_uri=s) for s in sources]
    exit_code = _run_audit(source_specs, profile, AuditMode.competition, output)
    raise typer.Exit(code=exit_code)


@app.command("batch")
def batch() -> None:
    """
    Run audits iteratively based on a JSON configuration file.
    The path to the JSON file must be provided via the HEIMDALL_BATCH_CONFIG environment variable.
    """
    config_path = os.getenv("HEIMDALL_BATCH_CONFIG")
    if not config_path:
        typer.secho(
            "Error: HEIMDALL_BATCH_CONFIG environment variable is not set.", fg=typer.colors.RED
        )
        raise typer.Exit(code=EXIT_CONFIG_ERROR)

    path = Path(config_path)
    if not path.exists():
        typer.secho(f"Error: Config file not found at {path}", fg=typer.colors.RED)
        raise typer.Exit(code=EXIT_CONFIG_ERROR)

    try:
        batch_config = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        typer.secho(f"Error parsing JSON: {e}", fg=typer.colors.RED)
        raise typer.Exit(code=EXIT_CONFIG_ERROR) from e

    repositories = batch_config.get("repositories", [])
    output_dir = batch_config.get("output_dir", "./output")
    profile = batch_config.get("profile", "default")
    cache_dir = batch_config.get("cache_dir", None)

    if not repositories:
        typer.secho("No repositories found in the configuration JSON.", fg=typer.colors.YELLOW)
        raise typer.Exit(code=EXIT_OK)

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
            metadata = {k: str(v) for k, v in repo.items() if k not in ("uri", "url", "git_repo")}
            source_specs.append(
                SourceSpec(source_type=_get_source_type(uri), source_uri=uri, metadata=metadata)
            )
        else:
            typer.secho(f"Skipping unknown repository type: {repo}", fg=typer.colors.YELLOW)

    if not source_specs:
        typer.secho("No valid repositories parsed.", fg=typer.colors.YELLOW)
        raise typer.Exit(code=EXIT_OK)

    typer.secho(
        f"\nStarting batch audit for {len(source_specs)} repositories in competition mode...",
        fg=typer.colors.CYAN,
        bold=True,
    )
    exit_code = _run_audit(source_specs, profile, AuditMode.competition, out_path, cache_dir)
    raise typer.Exit(code=exit_code)


@app.command("list-plugins")
def list_plugins() -> None:
    """List all available plugins in the registry."""
    from heimdall.planner.registry import PluginRegistry

    registry = PluginRegistry()
    _plugin_modules = [
        ("discovery", "DiscoveryPlugin"),
        ("documentation", "DocumentationPlugin"),
        ("engineering", "EngineeringPlugin"),
        ("infrastructure", "InfrastructurePlugin"),
        ("mlops", "MLOpsPlugin"),
        ("runtime", "RuntimePlugin"),
        ("security", "SecurityPlugin"),
        ("testing", "TestingPlugin"),
    ]
    for mod_name, cls_name in _plugin_modules:
        mod = __import__(f"heimdall.plugins.{mod_name}", fromlist=[cls_name])
        plugin_cls = getattr(mod, cls_name)
        if hasattr(plugin_cls, "metadata"):
            registry.register(plugin_cls.metadata)

    typer.echo("Available Plugins:")
    for plugin in registry.get_plugins():
        typer.echo(f"  - {plugin.name} ({plugin.pillar}): {plugin.description}")


@app.command("list-profiles")
def list_profiles() -> None:
    """List all built-in audit profiles."""
    typer.echo("Available Profiles:")
    built_in_dir = ProfileManager.get_built_in_dir()
    if built_in_dir.exists():
        for file in sorted(built_in_dir.glob("*.yaml")):
            try:
                profile = ProfileManager.get_profile(file.stem)
                typer.echo(f"  - {profile.name}: {profile.display_name}")
            except Exception as e:
                typer.echo(f"  - {file.stem}: [Error loading: {e}]")


@app.command("version")
def version_cmd() -> None:
    """Show the Heimdall version."""
    typer.echo(f"Heimdall version {_get_version()}")


if __name__ == "__main__":
    app()
