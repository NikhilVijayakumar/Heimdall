from __future__ import annotations

from pydantic import BaseModel, Field

from heimdall.models.enums import OutputFormat


class AuditProfile(BaseModel):
    name: str
    display_name: str = ""
    version: str = "0.1.0"
    description: str = ""
    extends: str | None = None
    enabled_plugins: list[str] = Field(default_factory=list)
    disabled_plugins: list[str] = Field(default_factory=list)
    plugin_config: dict[str, object] = Field(default_factory=dict)
    weights: dict[str, float] = Field(default_factory=dict)
    thresholds: dict[str, object] = Field(default_factory=dict)
    bonus_cap: float = 0.2
    ranking_normalization: float = 20.0
    timeout_multiplier: float = 1.0
    parallel_execution: bool = True
    fail_on_first_error: bool = False
    output_formats: list[OutputFormat] = Field(default_factory=lambda: [OutputFormat.markdown])
    include_evidence: bool = True
    include_recommendations: bool = True
