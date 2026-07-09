from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from pydantic import BaseModel, Field

from heimdall.models.enums import ArtifactType


class ArtifactRef(BaseModel):
    name: str
    path: str
    type: ArtifactType
    source_plugin: str
    description: str = ""
    size_bytes: int = 0


class Report(BaseModel):
    repository_id: UUID
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    scores: dict[str, float] = Field(default_factory=dict)
    total_absolute: float = 0.0
    total_adjusted: float = 0.0
    technical_score: float = 0.0
    evidence_summary: dict[str, object] = Field(default_factory=dict)
    ranking: int | None = None
    artifact_refs: dict[str, list[ArtifactRef]] = Field(default_factory=dict)
    configuration: dict[str, object] = Field(default_factory=dict)
