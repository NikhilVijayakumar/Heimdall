from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from heimdall.models.enums import AuditMode, SourceType
from heimdall.models.scoring import RankingResult


class SourceSpec(BaseModel):
    source_type: SourceType
    source_uri: str
    metadata: dict[str, str] = Field(default_factory=dict)


class AuditConfig(BaseModel):
    sources: list[SourceSpec] = Field(default_factory=list)
    profile: str = "competition"
    mode: AuditMode = AuditMode.single
    output_dir: str = "./output"
    cache_dir: str | None = None


class AuditSession(BaseModel):
    session_id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    mode: AuditMode = AuditMode.single
    profile: str = "competition"
    config: AuditConfig | None = None
    sources: list[SourceSpec] = Field(default_factory=list)
    repositories: dict[str, dict[str, object]] = Field(default_factory=dict)
    statistics: dict[str, dict[str, object]] = Field(default_factory=dict)
    rankings: list[RankingResult] = Field(default_factory=list)
    logs: list[dict[str, object]] = Field(default_factory=list)
    metrics: dict[str, object] = Field(default_factory=dict)
    enrichment: dict[str, object] = Field(default_factory=dict)
    errors: list[dict[str, object]] = Field(default_factory=list)
    reports: dict[str, object] = Field(default_factory=dict)
    completed_at: datetime | None = None

    @classmethod
    def create(
        cls,
        config: AuditConfig | None = None,
        sources: list[SourceSpec] | None = None,
    ) -> AuditSession:
        from heimdall.session.orchestrator import SessionOrchestrator

        return SessionOrchestrator().create(config, sources)

    @property
    def duration_s(self) -> float:
        if self.completed_at is None:
            return 0.0
        return (self.completed_at - self.created_at).total_seconds()

    def to_debug_json(self) -> dict[str, object]:
        excluded = {"config", "sources"}
        return {k: v for k, v in self.model_dump(mode="json").items() if k not in excluded}
