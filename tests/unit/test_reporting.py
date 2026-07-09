import pytest
import json
from uuid import uuid4

from heimdall.reporting.generator import ReportGenerator
from heimdall.models.session import AuditSession
from heimdall.models.workspace import RepositoryState, Repository
from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.scoring import RankingResult


def test_generate_json() -> None:
    session = AuditSession()
    json_str = ReportGenerator.generate_json(session)
    data = json.loads(json_str)
    
    assert "session_id" in data
    assert "config" not in data # should be excluded
    assert "sources" not in data # should be excluded
    assert "mode" in data
    
def test_generate_markdown_empty() -> None:
    session = AuditSession()
    md = ReportGenerator.generate_markdown(session)
    
    assert "Heimdall Audit Report" in md
    assert str(session.session_id) in md
    assert "No rankings available." in md
    assert "No statistics available." in md

def test_generate_markdown_populated() -> None:
    session = AuditSession(mode=AuditMode.competition)
    repo_id = uuid4()
    
    state = RepositoryState(repository=Repository(source_type=SourceType.folder, source_uri="/1", metadata={"name": "test-repo"}))
    session.repositories = {str(repo_id): state}
    
    session.statistics = {
        "engineering": {
            "pillar": "engineering",
            "mean": 50.0,
            "median": 40.0,
            "mad": 10.0,
            "n": 1
        }
    }
    
    session.rankings = [
        RankingResult(
            repository_id=repo_id,
            total_absolute=80.0,
            total_adjusted=85.0,
            technical_score=85.0,
            pillar_bonuses={"engineering": 5.0},
            final_position=1
        )
    ]
    
    md = ReportGenerator.generate_markdown(session)
    
    # Check leaderboard
    assert "test-repo" in md
    assert "85.00" in md # Technical score
    assert "80.00" in md # Base Score
    assert "+5.00" in md # Total bonus
    
    # Check statistics
    assert "Engineering" in md
    assert "**Mean:** 50.00" in md
    assert "**Median:** 40.00" in md
    assert "**MAD:** 10.00" in md

def test_generate_all() -> None:
    session = AuditSession()
    ReportGenerator.generate_all(session)
    
    assert "json" in session.reports
    assert "markdown" in session.reports
    assert session.reports["json"].startswith("{")
    assert "# Heimdall Audit Report" in session.reports["markdown"]
