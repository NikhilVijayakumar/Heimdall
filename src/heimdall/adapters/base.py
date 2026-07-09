from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SourceMetadata:
    source_type: str
    source_uri: str
    file_count: int = 0
    dir_count: int = 0
    size_bytes: int = 0
    commit_hash: str | None = None
    branch: str | None = None
    plugins_detected: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


class RepositorySource(ABC):
    source_uri: str

    @abstractmethod
    def prepare(self, target_dir: Path) -> SourceMetadata:
        ...

    @abstractmethod
    def metadata(self) -> dict[str, object]:
        ...

    @abstractmethod
    def cleanup(self) -> None:
        ...

    def validate_target(self, target_dir: Path) -> None:
        if target_dir.exists():
            msg = f"Target directory {target_dir} already exists"
            raise FileExistsError(msg)
