from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

from heimdall.models.enums import DependencyKind


class AuditNode(BaseModel):
    id: str
    plugin_name: str
    plugin_version: str = "0.1.0"
    pillar: str
    required_capabilities: list[str] = Field(default_factory=list)
    optional_capabilities: list[str] = Field(default_factory=list)
    requires_plugins: list[str] = Field(default_factory=list)
    optional_plugins: list[str] = Field(default_factory=list)
    produces: list[str] = Field(default_factory=list)
    consumes: list[str] = Field(default_factory=list)
    timeout: int = 300
    memory_mb: int = 512
    needs_docker: bool = False
    needs_network: bool = False
    tags: list[str] = Field(default_factory=list)
    language_support: list[str] = Field(default_factory=list)
    experimental: bool = False


class DependencyEdge(BaseModel):
    from_node: str
    to_node: str
    kind: DependencyKind = DependencyKind.required


class AuditGraph(BaseModel):
    nodes: list[AuditNode] = Field(default_factory=list)
    edges: list[DependencyEdge] = Field(default_factory=list)
    entry_points: list[str] = Field(default_factory=list)
    metadata: dict[str, object] = Field(default_factory=dict)


class ExecutionLayer(BaseModel):
    layer_number: int
    parallel: bool = False
    nodes: list[str] = Field(default_factory=list)
    description: str = ""


class ExecutionGraph(BaseModel):
    layers: list[ExecutionLayer] = Field(default_factory=list)
    dependencies_resolved: bool = False
    parallel_groups: list[list[str]] = Field(default_factory=list)


class PluginDecision(BaseModel):
    plugin_name: str
    included: bool
    reason: str = ""
    required_capabilities: list[str] = Field(default_factory=list)
    matched_capabilities: list[str] = Field(default_factory=list)
    missing_capabilities: list[str] = Field(default_factory=list)
    required_plugins: list[str] = Field(default_factory=list)
    matched_plugins: list[str] = Field(default_factory=list)
    missing_plugins: list[str] = Field(default_factory=list)


class ExecutionPlan(BaseModel):
    repository_id: UUID
    audit_graph: AuditGraph | None = None
    execution_graph: ExecutionGraph | None = None
    decisions: list[PluginDecision] = Field(default_factory=list)
