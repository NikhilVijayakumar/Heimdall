from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from heimdall.models.enums import AuditMode, RepositoryStatus
from heimdall.models.session import AuditConfig, AuditSession, SourceSpec
from heimdall.models.workspace import Repository, RepositoryState
from heimdall.session.models import LogEntry, LogLevel, PhaseTiming, RunMetrics


class SessionOrchestrator:
    def __init__(self) -> None:
        self._timings: list[PhaseTiming] = []
        self._current_phase: PhaseTiming | None = None

    def create(
        self, config: AuditConfig | None = None, sources: list[SourceSpec] | None = None
    ) -> AuditSession:
        sources = sources or []
        config = config or AuditConfig(sources=sources)

        mode = AuditMode.competition if len(sources) > 1 else AuditMode.single

        session = AuditSession(
            mode=config.mode if config.mode != AuditMode.single else mode,
            profile=config.profile,
            config=config,
            sources=sources,
            repositories={},
            metrics=RunMetrics(start_time=datetime.now(UTC)).model_dump(),
        )

        for src in sources:
            self.start_repository(session, src)

        self._log(
            session,
            LogLevel.info,
            "init",
            f"Session {session.session_id} created with {len(sources)} source(s)",
        )
        return session

    def start_repository(self, session: AuditSession, source: SourceSpec) -> Repository:
        repo_id = str(UUID(int=len(session.repositories) + 1))
        repo = Repository(
            source_type=source.source_type,
            source_uri=source.source_uri,
            metadata=dict(source.metadata),
            status=RepositoryStatus.pending,
        )
        state = RepositoryState(repository=repo)
        session.repositories[repo_id] = state.model_dump()
        session.metrics["repositories_total"] = len(session.repositories)

        self._log(session, LogLevel.info, "acquire", f"Repository {repo.source_uri} added")
        return repo

    def finalize_repository(self, session: AuditSession, repo_id: str) -> None:
        state_raw = session.repositories.get(repo_id)
        if state_raw is None:
            msg = f"Repository {repo_id} not found"
            raise ValueError(msg)

        state = RepositoryState.model_validate(state_raw)
        if state.repository.status != RepositoryStatus.completed:
            msg = f"Repository {repo_id} in state {state.repository.status}, expected completed"
            raise ValueError(msg)

        self._log(session, LogLevel.info, "finalize", f"Repository {repo_id} finalized")

    def complete(self, session: AuditSession) -> AuditSession:
        session.completed_at = datetime.now(UTC)

        metrics_dict = cast("dict[str, Any]", session.metrics)
        metrics = RunMetrics.model_validate(metrics_dict)
        metrics.end_time = session.completed_at
        metrics.wall_clock_s = session.duration_s
        session.metrics = metrics.model_dump()

        self._log(
            session,
            LogLevel.info,
            "complete",
            f"Session {session.session_id} completed in {session.duration_s:.2f}s",
        )
        return session

    def enrich(self, session: AuditSession, path: str, value: object) -> None:
        parts = path.split(".")
        current: dict[str, object] = session.enrichment
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            inner = current[part]
            if not isinstance(inner, dict):
                msg = f"Cannot traverse non-dict at '{part}'"
                raise TypeError(msg)
            current = inner

        key = parts[-1]
        if key in current:
            msg = f"Key '{key}' already exists at '{path}' — immutable enrichment forbids overwrite"
            raise ValueError(msg)
        current[key] = value

    def start_phase(self, session: AuditSession, phase: str) -> PhaseTiming:
        self._current_phase = PhaseTiming(phase=phase, start=datetime.now(UTC))
        self._timings.append(self._current_phase)
        self._log(session, LogLevel.info, phase, f"Phase '{phase}' started")
        return self._current_phase

    def end_phase(self, session: AuditSession, phase: str) -> PhaseTiming:
        if self._current_phase is None or self._current_phase.phase != phase:
            msg = f"No active phase '{phase}' to end"
            raise ValueError(msg)
        result = self._current_phase.stop()
        self._current_phase = None
        self._log(
            session, LogLevel.info, phase, f"Phase '{phase}' completed in {result.duration_s:.2f}s"
        )
        return result

    def get_timings(self) -> list[PhaseTiming]:
        return list(self._timings)

    def serialize(self, session: AuditSession, path: str | Path) -> Path:
        path = Path(path)
        path.write_text(session.model_dump_json(indent=2))
        self._log(session, LogLevel.info, "serialize", f"Session serialized to {path}")
        return path

    @staticmethod
    def _log(session: AuditSession, level: LogLevel, phase: str, message: str) -> None:
        entry = LogEntry(level=level, phase=phase, message=message)
        session.logs.append(entry.model_dump())
