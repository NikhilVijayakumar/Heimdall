from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from heimdall.models.enums import EvidenceType, Severity
from heimdall.models.reporting import ArtifactRef


class Evidence(BaseModel):
    evidence_id: UUID = Field(default_factory=uuid4)
    type: EvidenceType
    severity: Severity
    category: str
    source_plugin: str
    source_pillar: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    file_path: str | None = None
    line_number: int | None = None
    message: str
    value: float | None = None
    expected: float | None = None
    payload: dict[str, object] | None = None
    recommendation: str | None = None
    related_evidence: list[UUID] = Field(default_factory=list)
    duplicate_of: UUID | None = None


class AuditResult(BaseModel):
    plugin: str
    version: str
    pillar: str
    absolute_score: float = 0.0
    evidence_ids: list[UUID] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    artifact_refs: list[ArtifactRef] = Field(default_factory=list)
    rules_passed: int = 0
    rules_failed: int = 0
    execution_time_s: float = 0.0
