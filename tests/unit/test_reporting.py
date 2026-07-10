import pytest
import json
from uuid import UUID, uuid4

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
    assert "config" not in data
    assert "sources" not in data
    assert "mode" in data


def test_generate_markdown_empty() -> None:
    session = AuditSession()
    md = ReportGenerator.generate_markdown(session)

    assert "Heimdall" in md
    assert str(session.session_id) in md
    assert "No rankings available." in md


def test_generate_markdown_populated() -> None:
    session = AuditSession(mode=AuditMode.competition)
    repo_id = uuid4()

    state = RepositoryState(
        repository=Repository(
            source_type=SourceType.folder, source_uri="/1", metadata={"team": "test-repo"}
        )
    )
    session.repositories = {str(repo_id): state}

    session.statistics = {
        "engineering": {"pillar": "engineering", "mean": 50.0, "median": 40.0, "mad": 10.0, "n": 1}
    }

    session.rankings = [
        RankingResult(
            repository_id=repo_id,
            total_absolute=80.0,
            total_adjusted=85.0,
            technical_score=85.0,
            pillar_bonuses={"engineering": 5.0},
            final_position=1,
        )
    ]

    md = ReportGenerator.generate_markdown(session)

    assert "test-repo" in md
    assert "Engineering" in md
    assert "50.0" in md


def test_generate_html() -> None:
    session = AuditSession(mode=AuditMode.competition)
    repo_id = uuid4()
    state = RepositoryState(
        repository=Repository(
            source_type=SourceType.folder, source_uri="/1", metadata={"team": "test-repo"}
        )
    )
    session.repositories = {str(repo_id): state}
    session.statistics = {"engineering": {"mean": 50.0, "median": 40.0, "mad": 10.0, "n": 1}}
    session.rankings = [
        RankingResult(
            repository_id=repo_id,
            total_absolute=80.0,
            total_adjusted=85.0,
            technical_score=85.0,
            pillar_bonuses={"engineering": 5.0},
            final_position=1,
        )
    ]

    html = ReportGenerator.generate_html(session)
    assert "<!DOCTYPE html>" in html
    assert "Heimdall" in html
    assert "test-repo" in html
    assert "85.00" in html


def test_generate_html_no_jinja() -> None:
    session = AuditSession()
    html = ReportGenerator.generate_html(session)
    assert "<!DOCTYPE html>" in html


def test_generate_csv() -> None:
    session = AuditSession(mode=AuditMode.competition)
    repo_id = uuid4()
    state = RepositoryState(
        repository=Repository(
            source_type=SourceType.folder, source_uri="/1", metadata={"team": "Team A"}
        )
    )
    state.pillar_scores = {
        "engineering": {"absolute": 80.0, "weight": 1.0, "relative_bonus": 0.1, "adjusted": 88.0}
    }
    session.repositories = {str(repo_id): state}
    session.rankings = [
        RankingResult(
            repository_id=repo_id,
            total_absolute=80.0,
            total_adjusted=88.0,
            technical_score=88.0,
            pillar_bonuses={"engineering": 0.1},
            final_position=1,
        )
    ]

    csv_output = ReportGenerator.generate_csv(session)
    assert "Position" in csv_output
    assert "Team A" in csv_output
    assert "engineering" in csv_output
    assert "80.0" in csv_output


def test_generate_all() -> None:
    session = AuditSession()
    ReportGenerator.generate_all(session)

    assert "json" in session.reports
    assert "markdown" in session.reports
    assert "html" in session.reports
    assert "csv" in session.reports
    assert session.reports["json"].startswith("{")
    assert "Heimdall" in session.reports["markdown"]
    assert "<!DOCTYPE html>" in session.reports["html"]
