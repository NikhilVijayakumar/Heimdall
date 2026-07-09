from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from heimdall.models.enums import Operator


class ScoringRule(BaseModel):
    id: str
    description: str
    weight: float
    metric_ref: str
    operator: Operator
    target_value: str | float | list[float]
    evidence_category: str | None = None


class ScoreContribution(BaseModel):
    rule_id: str
    description: str
    weight: float
    condition_result: bool
    evidence_refs: list[UUID] = Field(default_factory=list)
    passed: bool = False


class PillarScore(BaseModel):
    pillar: str
    absolute: float = 0.0
    relative_bonus: float = 0.0
    adjusted: float = 0.0
    max_possible: float = 100.0
    weight: float = 1.0
    contributions: list[ScoreContribution] = Field(default_factory=list)


class PillarStatistics(BaseModel):
    pillar: str
    scores: list[float] = Field(default_factory=list)
    median: float = 0.0
    mean: float = 0.0
    mad: float = 0.0
    robust_z_scores: dict[str, float] = Field(default_factory=dict)
    n: int = 0
    spread_detected: bool = False


class RankingResult(BaseModel):
    repository_id: UUID
    total_absolute: float = 0.0
    total_adjusted: float = 0.0
    technical_score: float = 0.0
    pillar_bonuses: dict[str, float] = Field(default_factory=dict)
    final_position: int | None = None
