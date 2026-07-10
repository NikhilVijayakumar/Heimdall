import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
import yaml

from heimdall.models import (
    ArtifactRef,
    ArtifactType,
    AuditConfig,
    AuditGraph,
    AuditMode,
    AuditNode,
    AuditProfile,
    AuditResult,
    AuditSession,
    CapabilityMap,
    DependencyEdge,
    DependencyKind,
    Evidence,
    EvidenceType,
    ExecutionGraph,
    ExecutionLayer,
    ExecutionPlan,
    Operator,
    OutputFormat,
    PillarScore,
    PillarStatistics,
    PluginDecision,
    PluginMetadata,
    RankingResult,
    Report,
    Repository,
    RepositoryState,
    RepositoryStatus,
    ScoreContribution,
    ScoringRule,
    Severity,
    SourceSpec,
    SourceType,
    Workspace,
)


class TestEnums:
    def test_evidence_type_values(self) -> None:
        assert EvidenceType.file_exists.value == "file_exists"
        assert EvidenceType.metric.value == "metric"

    def test_severity_values(self) -> None:
        assert list(Severity) == [
            Severity.info,
            Severity.warning,
            Severity.error,
            Severity.critical,
        ]

    def test_source_type_values(self) -> None:
        assert list(SourceType) == [SourceType.git, SourceType.zip, SourceType.folder]

    def test_audit_mode_values(self) -> None:
        assert list(AuditMode) == [AuditMode.single, AuditMode.competition]

    def test_operator_str(self) -> None:
        assert Operator.le == "<="
        assert Operator.exists == "exists"

    def test_output_format_values(self) -> None:
        assert list(OutputFormat) == [
            OutputFormat.markdown,
            OutputFormat.html,
            OutputFormat.json,
            OutputFormat.csv,
        ]


class TestEvidence:
    def test_minimal_evidence(self) -> None:
        ev = Evidence(
            type=EvidenceType.finding,
            severity=Severity.warning,
            category="style",
            source_plugin="test",
            source_pillar="testing",
            message="issue found",
        )
        assert isinstance(ev.evidence_id, UUID)
        assert isinstance(ev.timestamp, datetime)
        assert ev.file_path is None

    def test_full_evidence(self) -> None:
        ev = Evidence(
            type=EvidenceType.metric,
            severity=Severity.info,
            category="complexity",
            source_plugin="engineering",
            source_pillar="engineering",
            message="complexity score",
            file_path="src/main.py",
            line_number=42,
            value=5.0,
            expected=3.0,
            payload={"details": "ok"},
            recommendation="reduce complexity",
        )
        assert ev.file_path == "src/main.py"
        assert ev.line_number == 42
        assert ev.value == 5.0

    def test_json_roundtrip(self) -> None:
        ev = Evidence(
            type=EvidenceType.finding,
            severity=Severity.error,
            category="security",
            source_plugin="security",
            source_pillar="security",
            message="vuln",
        )
        data = json.loads(ev.model_dump_json())
        restored = Evidence.model_validate(data)
        assert restored.evidence_id == ev.evidence_id
        assert restored.type == ev.type
        assert restored.severity == ev.severity


class TestAuditResult:
    def test_defaults(self) -> None:
        r = AuditResult(plugin="test", version="1.0", pillar="test")
        assert r.absolute_score == 0.0
        assert r.evidence_ids == []
        assert r.rules_passed == 0

    def test_with_evidence(self) -> None:
        ev = Evidence(
            type=EvidenceType.finding,
            severity=Severity.warning,
            category="style",
            source_plugin="test",
            source_pillar="testing",
            message="msg",
        )
        r = AuditResult(
            plugin="test",
            version="1.0",
            pillar="testing",
            absolute_score=85.0,
            evidence=[ev],
            rules_passed=5,
        )
        assert r.absolute_score == 85.0
        assert len(r.evidence) == 1
        assert r.rules_passed == 5


class TestWorkspace:
    def test_defaults(self) -> None:
        ws = Workspace(
            root=Path("/tmp"),
            source_path=Path("/tmp/src"),
            working_dir=Path("/tmp/work"),
            cache_dir=Path("/tmp/cache"),
            evidence_dir=Path("/tmp/ev"),
            artifacts_dir=Path("/tmp/art"),
            logs_dir=Path("/tmp/logs"),
        )
        assert ws.root == Path("/tmp")
        assert ws.capability_map.python is False
        assert isinstance(ws.created_at, datetime)

    def test_cleanup(self) -> None:
        ws = Workspace(
            root=Path("/tmp"),
            source_path=Path("/tmp/src"),
            working_dir=Path("/tmp/work"),
            cache_dir=Path("/tmp/cache"),
            evidence_dir=Path("/tmp/ev"),
            artifacts_dir=Path("/tmp/art"),
            logs_dir=Path("/tmp/logs"),
        )
        ws.cleanup()


class TestRepository:
    def test_minimal(self) -> None:
        repo = Repository(
            source_type=SourceType.git, source_uri="https://github.com/example/repo.git"
        )
        assert isinstance(repo.id, UUID)
        assert repo.status == RepositoryStatus.pending

    def test_json_roundtrip(self) -> None:
        repo = Repository(source_type=SourceType.folder, source_uri="/tmp/repo")
        data = json.loads(repo.model_dump_json())
        restored = Repository.model_validate(data)
        assert restored.id == repo.id


class TestCapabilityMap:
    def test_all_false_by_default(self) -> None:
        cm = CapabilityMap()
        assert all(not v for v in cm.model_dump().values())

    def test_set_capability(self) -> None:
        cm = CapabilityMap(python=True, docker=True)
        assert cm.python is True
        assert cm.docker is True
        assert cm.node is False


class TestGraph:
    def test_audit_node_defaults(self) -> None:
        n = AuditNode(id="node1", plugin_name="test", pillar="testing")
        assert n.timeout == 300
        assert n.needs_docker is False
        assert n.required_capabilities == []

    def test_dependency_edge(self) -> None:
        e = DependencyEdge(from_node="a", to_node="b")
        assert e.kind == DependencyKind.required

    def test_audit_graph(self) -> None:
        g = AuditGraph()
        assert g.nodes == []
        assert g.entry_points == []

    def test_execution_layer(self) -> None:
        layer = ExecutionLayer(layer_number=0, nodes=["a", "b"], description="init")
        assert layer.parallel is False

    def test_execution_graph(self) -> None:
        g = ExecutionGraph()
        assert g.dependencies_resolved is False

    def test_plugin_decision_defaults(self) -> None:
        d = PluginDecision(plugin_name="test", included=True, reason="all good")
        assert d.matched_capabilities == []

    def test_execution_plan(self) -> None:
        plan = ExecutionPlan(repository_id=UUID("00000000-0000-0000-0000-000000000001"))
        assert plan.decisions == []


class TestScoring:
    def test_scoring_rule(self) -> None:
        rule = ScoringRule(
            id="r1",
            description="test",
            weight=10.0,
            metric_ref="test.metric",
            operator=Operator.le,
            target_value=5.0,
        )
        assert rule.operator == "<="

    def test_score_contribution(self) -> None:
        c = ScoreContribution(rule_id="r1", description="test", weight=10.0, condition_result=True)
        assert c.passed is False

    def test_pillar_score_defaults(self) -> None:
        ps = PillarScore(pillar="testing")
        assert ps.absolute == 0.0
        assert ps.max_possible == 100.0

    def test_pillar_statistics(self) -> None:
        ps = PillarStatistics(pillar="testing", scores=[10.0, 20.0, 30.0])
        assert ps.n == 0  # not computed yet
        assert ps.spread_detected is False

    def test_ranking_result(self) -> None:
        rr = RankingResult(repository_id=UUID("00000000-0000-0000-0000-000000000001"))
        assert rr.final_position is None


class TestPlugin:
    def test_plugin_metadata_defaults(self) -> None:
        pm = PluginMetadata(name="test", display_name="Test Plugin", pillar="testing")
        assert pm.version == "0.1.0"
        assert pm.required_capabilities == []

    def test_json_roundtrip(self) -> None:
        pm = PluginMetadata(name="test", display_name="Test", pillar="testing")
        data = json.loads(pm.model_dump_json())
        restored = PluginMetadata.model_validate(data)
        assert restored.name == pm.name


class TestProfile:
    def test_audit_profile_defaults(self) -> None:
        p = AuditProfile(name="test")
        assert p.bonus_cap == 0.2
        assert p.parallel_execution is True
        assert p.output_formats == [OutputFormat.markdown]

    def test_json_roundtrip(self) -> None:
        p = AuditProfile(name="competition", display_name="Competition", parallel_execution=True)
        data = json.loads(p.model_dump_json())
        restored = AuditProfile.model_validate(data)
        assert restored.name == "competition"


class TestSession:
    def test_audit_config_defaults(self) -> None:
        c = AuditConfig()
        assert c.profile == "competition"
        assert c.mode == AuditMode.single

    def test_source_spec(self) -> None:
        s = SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo")
        assert s.source_uri == "/tmp/repo"

    def test_audit_session_defaults(self) -> None:
        s = AuditSession()
        assert isinstance(s.session_id, UUID)
        assert s.mode == AuditMode.single
        assert s.duration_s == 0.0
        assert s.completed_at is None

    def test_duration(self) -> None:
        from datetime import timedelta

        s = AuditSession(completed_at=datetime.now(UTC) + timedelta(seconds=1))
        assert s.duration_s > 0.0

    def test_to_debug_json_excludes_sensitive(self) -> None:
        s = AuditSession(
            config=AuditConfig(
                sources=[SourceSpec(source_type=SourceType.folder, source_uri="/secret")]
            )
        )
        debug = s.to_debug_json()
        assert "config" not in debug
        assert "sources" not in debug
        assert "session_id" in debug

    def test_full_yaml_roundtrip(self) -> None:
        s = AuditSession()
        ys = yaml.dump(s.model_dump(mode="json"), default_flow_style=False)
        loaded = yaml.safe_load(ys)
        restored = AuditSession.model_validate(loaded)
        assert restored.session_id == s.session_id


class TestReport:
    def test_artifact_ref_defaults(self) -> None:
        ar = ArtifactRef(
            name="report.xml", path="/tmp/report.xml", type=ArtifactType.xml, source_plugin="test"
        )
        assert ar.size_bytes == 0

    def test_report_defaults(self) -> None:
        r = Report(repository_id=UUID("00000000-0000-0000-0000-000000000001"))
        assert r.total_absolute == 0.0
        assert r.ranking is None


class TestStrictValidation:
    def test_rejects_wrong_type(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            Evidence(
                type="invalid",
                severity="bad",
                category="x",
                source_plugin="x",
                source_pillar="x",
                message="x",
            )

    def test_rejects_invalid_operator(self) -> None:
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            ScoringRule(
                id="r1",
                description="test",
                weight=1.0,
                metric_ref="m",
                operator="wrong",
                target_value=1.0,
            )

    def test_accepts_valid_operator(self) -> None:
        rule = ScoringRule(
            id="r1", description="test", weight=1.0, metric_ref="m", operator="<=", target_value=1.0
        )
        assert rule.operator == Operator.le


class TestRepositoryState:
    def test_defaults(self) -> None:
        repo = Repository(source_type=SourceType.folder, source_uri="/tmp/repo")
        rs = RepositoryState(repository=repo)
        assert rs.pillar_scores == {}
        assert rs.workspace is None
