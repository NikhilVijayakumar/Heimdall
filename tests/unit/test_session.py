import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from heimdall.models import AuditConfig, AuditSession, SourceSpec, SourceType
from heimdall.models.enums import AuditMode
from heimdall.session import LogEntry, LogLevel, PhaseTiming, RunMetrics, SessionOrchestrator


class TestLogEntry:
    def test_defaults(self) -> None:
        entry = LogEntry(level=LogLevel.info, phase="test", message="hello")
        assert entry.level == LogLevel.info
        assert isinstance(entry.timestamp, datetime)

    def test_invalid_level(self) -> None:
        with pytest.raises(ValidationError):
            LogEntry(level="invalid", phase="test", message="x")

    def test_extra_field(self) -> None:
        entry = LogEntry(
            level=LogLevel.error, phase="execute", message="fail", extra={"error": "timeout"}
        )
        assert entry.extra == {"error": "timeout"}


class TestPhaseTiming:
    def test_defaults(self) -> None:
        pt = PhaseTiming(phase="discover", start=datetime.now(UTC))
        assert pt.end is None
        assert pt.duration_s == 0.0

    def test_stop_sets_end_and_duration(self) -> None:
        import time

        pt = PhaseTiming(phase="discover", start=datetime.now(UTC))
        time.sleep(0.01)
        pt.stop()
        assert pt.end is not None
        assert pt.duration_s > 0.0

    def test_stop_returns_self(self) -> None:
        pt = PhaseTiming(phase="test", start=datetime.now(UTC))
        result = pt.stop()
        assert result is pt


class TestRunMetrics:
    def test_defaults(self) -> None:
        m = RunMetrics()
        assert m.repositories_total == 0
        assert m.wall_clock_s == 0.0

    def test_json_roundtrip(self) -> None:
        m = RunMetrics(plugins_executed=10, total_evidence=42)
        data = json.loads(m.model_dump_json())
        restored = RunMetrics.model_validate(data)
        assert restored.plugins_executed == 10
        assert restored.total_evidence == 42


class TestSessionOrchestrator:
    def test_create_defaults(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        assert isinstance(session, AuditSession)
        assert session.mode == AuditMode.single
        assert len(session.repositories) == 0
        assert len(session.logs) >= 1

    def test_create_with_sources(self) -> None:
        orch = SessionOrchestrator()
        sources = [
            SourceSpec(source_type=SourceType.git, source_uri="https://github.com/example/a.git"),
            SourceSpec(source_type=SourceType.git, source_uri="https://github.com/example/b.git"),
        ]
        session = orch.create(sources=sources)
        assert session.mode == AuditMode.competition
        assert len(session.repositories) == 2

    def test_create_with_single_source(self) -> None:
        orch = SessionOrchestrator()
        sources = [SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo")]
        session = orch.create(sources=sources)
        assert session.mode == AuditMode.single

    def test_create_with_config(self) -> None:
        orch = SessionOrchestrator()
        config = AuditConfig(profile="hackathon", output_dir="/tmp/output")
        session = orch.create(config=config)
        assert session.profile == "hackathon"

    def test_start_repository(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        source = SourceSpec(source_type=SourceType.folder, source_uri="/tmp/test-repo")
        orch.start_repository(session, source)
        assert len(session.repositories) == 1

    def test_start_repository_updates_metrics(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.start_repository(
            session, SourceSpec(source_type=SourceType.folder, source_uri="/tmp/a")
        )
        orch.start_repository(
            session, SourceSpec(source_type=SourceType.folder, source_uri="/tmp/b")
        )
        assert session.metrics["repositories_total"] == 2

    def test_finalize_repository_validates_status(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.start_repository(
            session, SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo")
        )
        repo_id = next(iter(session.repositories))
        with pytest.raises(ValueError, match="expected completed"):
            orch.finalize_repository(session, repo_id)

    def test_finalize_nonexistent_repository(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        with pytest.raises(ValueError, match="not found"):
            orch.finalize_repository(session, "nonexistent")

    def test_complete_sets_timestamps(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        assert session.completed_at is None
        orch.complete(session)
        assert session.completed_at is not None
        assert session.metrics["end_time"] is not None
        assert session.metrics["wall_clock_s"] >= 0.0

    def test_full_lifecycle(self) -> None:
        orch = SessionOrchestrator()
        sources = [
            SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo1"),
            SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo2"),
        ]
        session = orch.create(sources=sources)
        assert session.mode == AuditMode.competition
        assert len(session.repositories) == 2
        assert len(session.logs) >= 1

        orch.complete(session)
        assert session.completed_at is not None
        assert session.metrics["wall_clock_s"] >= 0.0

    def test_serialize(self, tmp_path: Path) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        out = tmp_path / "session.json"
        result = orch.serialize(session, out)
        assert result == out
        assert out.exists()
        data = json.loads(out.read_text())
        assert data["session_id"] == str(session.session_id)

    def test_session_create_classmethod(self) -> None:
        sources = [SourceSpec(source_type=SourceType.folder, source_uri="/tmp/repo")]
        session = AuditSession.create(sources=sources)
        assert isinstance(session, AuditSession)
        assert len(session.repositories) == 1


class TestEnrichment:
    def test_enrich_adds_value(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.enrich(session, "discovery.result", {"files": 100})
        assert session.enrichment["discovery"] == {"result": {"files": 100}}

    def test_enrich_rejects_overwrite(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.enrich(session, "discovery.result", {"files": 100})
        with pytest.raises(ValueError, match="already exists"):
            orch.enrich(session, "discovery.result", {"files": 200})

    def test_enrich_rejects_non_dict_traversal(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.enrich(session, "discovery.files", 100)
        with pytest.raises(TypeError, match="Cannot traverse"):
            orch.enrich(session, "discovery.files.nested", "x")


class TestPhases:
    def test_start_and_end_phase(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        timing = orch.start_phase(session, "discovery")
        assert timing.phase == "discovery"
        assert timing.end is None
        result = orch.end_phase(session, "discovery")
        assert result.end is not None
        assert result.duration_s >= 0.0

    def test_end_phase_without_start_fails(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        with pytest.raises(ValueError, match="No active phase"):
            orch.end_phase(session, "nonexistent")

    def test_end_wrong_phase_fails(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.start_phase(session, "plan")
        with pytest.raises(ValueError, match="No active phase"):
            orch.end_phase(session, "execute")

    def test_get_timings(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.start_phase(session, "phase1")
        orch.end_phase(session, "phase1")
        orch.start_phase(session, "phase2")
        orch.end_phase(session, "phase2")
        timings = orch.get_timings()
        assert len(timings) == 2
        assert timings[0].phase == "phase1"
        assert timings[1].phase == "phase2"

    def test_logging_during_phases(self) -> None:
        orch = SessionOrchestrator()
        session = orch.create()
        orch.start_phase(session, "acquire")
        orch.end_phase(session, "acquire")
        log_phases = [e["phase"] for e in session.logs]
        assert "acquire" in log_phases
        assert len(log_phases) >= 3  # init, start acquire, end acquire
