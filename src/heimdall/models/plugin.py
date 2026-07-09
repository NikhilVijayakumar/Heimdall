from __future__ import annotations

from pydantic import BaseModel, Field


class PluginMetadata(BaseModel):
    name: str
    display_name: str
    version: str = "0.1.0"
    sdk_version: str = "0.1.0"
    description: str = ""
    author: str = ""
    homepage: str = ""
    pillar: str = ""
    required_capabilities: list[str] = Field(default_factory=list)
    optional_capabilities: list[str] = Field(default_factory=list)
    requires_plugins: list[str] = Field(default_factory=list)
    optional_plugins: list[str] = Field(default_factory=list)
    produces: list[str] = Field(default_factory=list)
    consumes: list[str] = Field(default_factory=list)
    timeout_seconds: int = 300
    memory_mb: int = 512
    needs_docker: bool = False
    needs_network: bool = False
    needs_subprocess: bool = False
    tags: list[str] = Field(default_factory=list)
    language_support: list[str] = Field(default_factory=list)
    experimental: bool = False
