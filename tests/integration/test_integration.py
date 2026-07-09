import pytest
from pathlib import Path
from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.session import AuditConfig, SourceSpec
from heimdall.session.orchestrator import SessionOrchestrator
from heimdall.config.profile import ProfileManager
from heimdall.scoring.engine import ScoringEngine
from heimdall.scoring.statistics import StatisticalEngine
from heimdall.scoring.ranking import RankingEngine
from heimdall.reporting.generator import ReportGenerator

def test_full_session_lifecycle(tmp_path: Path) -> None:
    # Setup two mock repository paths
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    repo1.mkdir()
    repo2.mkdir()
    
    # 1. Config & Sources
    sources = [
        SourceSpec(source_type=SourceType.folder, source_uri=str(repo1)),
        SourceSpec(source_type=SourceType.folder, source_uri=str(repo2)),
    ]
    
    profile = ProfileManager.get_profile("competition")
    config = AuditConfig(
        sources=sources,
        profile=profile.name,
        mode=AuditMode.competition
    )
    
    # 2. Acquire -> Workspace (via Orchestrator)
    orchestrator = SessionOrchestrator()
    session = orchestrator.create(config, sources)
    
    assert len(session.repositories) == 2
    assert session.mode == AuditMode.competition
    
    # (Mock execution here: plugins, evidence, scoring normally happen in a graph)
    # We proceed to scoring with empty evidence (which evaluates to 0.0)
    scoring_engine = ScoringEngine(rules=[])
    scoring_engine.score(session, profile)
    
    # 3. Statistics
    StatisticalEngine.compute_session_statistics(session)
    
    # 4. Ranking
    RankingEngine.rank_session(session, profile)
    
    # 5. Reporting
    ReportGenerator.generate_all(session)
    orchestrator.complete(session)
    
    # Assertions
    assert session.completed_at is not None
    assert "markdown" in session.reports
    assert "json" in session.reports
    
    markdown_report = session.reports["markdown"]
    assert "Heimdall Audit Report" in markdown_report
    assert "competition" in markdown_report
