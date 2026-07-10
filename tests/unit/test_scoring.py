import pytest
from uuid import uuid4

from heimdall.scoring.engine import ScoringEngine, ScoringEngineError
from heimdall.models.scoring import ScoringRule
from heimdall.models.enums import Operator, EvidenceType, Severity, SourceType
from heimdall.evidence.store import EvidenceStore
from heimdall.models.evidence import Evidence
from heimdall.models.session import AuditSession
from heimdall.models.workspace import RepositoryState, Repository
from heimdall.models.profile import AuditProfile


def test_validate_weights() -> None:
    # Valid weights
    ScoringEngine(
        [
            ScoringRule(
                id="1",
                description="",
                weight=50,
                metric_ref="p1.m1",
                operator=Operator.exists,
                target_value=0,
            ),
            ScoringRule(
                id="2",
                description="",
                weight=50,
                metric_ref="p1.m2",
                operator=Operator.exists,
                target_value=0,
            ),
        ]
    )

    # Invalid weights
    with pytest.raises(ScoringEngineError, match="do not sum to 100"):
        ScoringEngine(
            [
                ScoringRule(
                    id="1",
                    description="",
                    weight=50,
                    metric_ref="p1.m1",
                    operator=Operator.exists,
                    target_value=0,
                ),
            ]
        )


def test_from_yaml() -> None:
    yaml_content = """
rules:
  - id: "r1"
    description: "test rule"
    weight: 100
    metric_ref: "testing.coverage"
    operator: ">="
    target_value: 80.0
"""
    engine = ScoringEngine.from_yaml(yaml_content)
    assert len(engine.rules) == 1
    assert engine.rules[0].id == "r1"
    assert engine.rules[0].operator == Operator.ge


def test_evaluate_rule_exists() -> None:
    engine = ScoringEngine(
        [
            ScoringRule(
                id="r1",
                description="",
                weight=100,
                metric_ref="p.m",
                operator=Operator.exists,
                target_value=0,
            )
        ]
    )

    assert engine._evaluate_rule(engine.rules[0], []) == False

    ev = Evidence(
        type=EvidenceType.finding,
        severity=Severity.info,
        category="p.m",
        source_plugin="",
        source_pillar="",
        message="",
    )
    assert engine._evaluate_rule(engine.rules[0], [ev]) == True


def test_evaluate_rule_not_exists() -> None:
    engine = ScoringEngine(
        [
            ScoringRule(
                id="r1",
                description="",
                weight=100,
                metric_ref="p.m",
                operator=Operator.not_exists,
                target_value=0,
            )
        ]
    )

    assert engine._evaluate_rule(engine.rules[0], []) == True

    ev = Evidence(
        type=EvidenceType.finding,
        severity=Severity.info,
        category="p.m",
        source_plugin="",
        source_pillar="",
        message="",
    )
    assert engine._evaluate_rule(engine.rules[0], [ev]) == False


def test_evaluate_rule_comparisons() -> None:
    rule_ge = ScoringRule(
        id="1",
        description="",
        weight=100,
        metric_ref="p.m",
        operator=Operator.ge,
        target_value=10.0,
    )
    rule_le = ScoringRule(
        id="2",
        description="",
        weight=100,
        metric_ref="p.m",
        operator=Operator.le,
        target_value=10.0,
    )
    rule_between = ScoringRule(
        id="3",
        description="",
        weight=100,
        metric_ref="p.m",
        operator=Operator.between,
        target_value=[5.0, 15.0],
    )

    engine = ScoringEngine([rule_ge])

    ev_val = Evidence(
        type=EvidenceType.metric,
        severity=Severity.info,
        category="p.m",
        source_plugin="",
        source_pillar="",
        message="",
        value=12.0,
    )
    assert engine._evaluate_rule(rule_ge, [ev_val]) == True
    assert engine._evaluate_rule(rule_le, [ev_val]) == False
    assert engine._evaluate_rule(rule_between, [ev_val]) == True

    ev_low = Evidence(
        type=EvidenceType.metric,
        severity=Severity.info,
        category="p.m",
        source_plugin="",
        source_pillar="",
        message="",
        value=2.0,
    )
    assert engine._evaluate_rule(rule_between, [ev_low]) == False


def test_score_session() -> None:
    engine = ScoringEngine(
        [
            ScoringRule(
                id="1",
                description="",
                weight=40,
                metric_ref="engineering.m1",
                operator=Operator.ge,
                target_value=10,
            ),
            ScoringRule(
                id="2",
                description="",
                weight=60,
                metric_ref="engineering.m2",
                operator=Operator.exists,
                target_value=0,
            ),
            ScoringRule(
                id="3",
                description="",
                weight=100,
                metric_ref="security.s1",
                operator=Operator.not_exists,
                target_value=0,
            ),
        ]
    )

    repo_id = uuid4()
    session = AuditSession()
    session.repositories = {
        str(repo_id): RepositoryState(
            repository=Repository(name="test", source_type=SourceType.folder, source_uri="/tmp"),
            evidence_store=EvidenceStore(
                items=[
                    Evidence(
                        type=EvidenceType.metric,
                        severity=Severity.info,
                        category="engineering.m1",
                        source_plugin="",
                        source_pillar="",
                        message="",
                        value=15.0,
                    ),
                ]
            ),
        )
    }

    engine.score(session)

    repo_state = session.repositories[str(repo_id)]
    scores = repo_state.pillar_scores

    assert "engineering" in scores
    assert scores["engineering"].absolute == 40.0  # 40 out of 100

    assert "security" in scores
    assert scores["security"].absolute == 100.0  # 100 out of 100


def test_score_with_profile_override() -> None:
    engine = ScoringEngine(
        [
            ScoringRule(
                id="1",
                description="",
                weight=100,
                metric_ref="engineering.m1",
                operator=Operator.ge,
                target_value=10,
            ),
            ScoringRule(
                id="3",
                description="",
                weight=100,
                metric_ref="security.s1",
                operator=Operator.not_exists,
                target_value=0,
            ),
        ]
    )

    # We want to skip security entirely by setting its weight to 0.0
    profile = AuditProfile(name="test", weights={"engineering": 2.0, "security": 0.0})

    repo_id = uuid4()
    session = AuditSession()
    session.repositories = {
        str(repo_id): RepositoryState(
            repository=Repository(name="test", source_type=SourceType.folder, source_uri="/tmp"),
            evidence_store=EvidenceStore(
                items=[
                    Evidence(
                        type=EvidenceType.metric,
                        severity=Severity.info,
                        category="engineering.m1",
                        source_plugin="",
                        source_pillar="",
                        message="",
                        value=15.0,
                    ),
                ]
            ),
        )
    }

    engine.score(session, profile=profile)

    scores = session.repositories[str(repo_id)].pillar_scores

    assert "engineering" in scores
    assert scores["engineering"].absolute == 100.0
    assert scores["engineering"].weight == 2.0

    # Security pillar should be skipped
    assert "security" not in scores
