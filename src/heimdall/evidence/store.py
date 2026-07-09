from __future__ import annotations

from collections import Counter
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, Field

from heimdall.models.enums import EvidenceType, Severity
from heimdall.models.evidence import Evidence


class EvidenceStore(BaseModel):
    items: list[Evidence] = Field(default_factory=list)

    # ── add ──────────────────────────────────────────────────────────────────

    def add(self, evidence: Evidence) -> Evidence:
        self.items.append(evidence)
        return evidence

    def add_batch(self, evidence_list: list[Evidence]) -> list[Evidence]:
        self.items.extend(evidence_list)
        return evidence_list

    # ── query ────────────────────────────────────────────────────────────────

    def all(self) -> list[Evidence]:
        return list(self.items)

    def by_type(self, type: EvidenceType) -> list[Evidence]:
        return [e for e in self.items if e.type == type]

    def by_severity(self, severity: Severity) -> list[Evidence]:
        return [e for e in self.items if e.severity == severity]

    def by_plugin(self, plugin: str) -> list[Evidence]:
        return [e for e in self.items if e.source_plugin == plugin]

    def by_pillar(self, pillar: str) -> list[Evidence]:
        return [e for e in self.items if e.source_pillar == pillar]

    def by_file(self, file_path: str) -> list[Evidence]:
        return [e for e in self.items if e.file_path == file_path]

    def by_category(self, category: str) -> list[Evidence]:
        return [e for e in self.items if e.category == category]

    def critical(self) -> list[Evidence]:
        return [e for e in self.items if e.severity == Severity.critical]

    def by_evidence_id(self, evidence_id: UUID) -> Evidence | None:
        for e in self.items:
            if e.evidence_id == evidence_id:
                return e
        return None

    # ── analysis ─────────────────────────────────────────────────────────────

    def count(self) -> int:
        return len(self.items)

    def severity_counts(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for e in self.items:
            counts[str(e.severity)] += 1
        return dict(counts)

    def type_counts(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for e in self.items:
            counts[str(e.type)] += 1
        return dict(counts)

    def plugin_counts(self) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for e in self.items:
            counts[e.source_plugin] += 1
        return dict(counts)

    def files_affected(self) -> list[str]:
        files: set[str] = set()
        for e in self.items:
            if e.file_path:
                files.add(e.file_path)
        return sorted(files)

    def categories(self) -> list[str]:
        seen: set[str] = set()
        for e in self.items:
            seen.add(e.category)
        return sorted(seen)

    # ── deduplication ────────────────────────────────────────────────────────

    def find_duplicates(self) -> list[list[Evidence]]:
        groups: dict[tuple[str, str, str, str], list[Evidence]] = {}
        for e in self.items:
            if e.duplicate_of is not None:
                continue
            key = (
                str(e.type),
                e.message,
                e.category,
                e.file_path or "",
            )
            groups.setdefault(key, []).append(e)

        return [g for g in groups.values() if len(g) > 1]

    def merge_duplicates(self) -> int:
        merged_count = 0
        for group in self.find_duplicates():
            primary = group[0]
            for duplicate in group[1:]:
                duplicate.duplicate_of = primary.evidence_id
                if duplicate.evidence_id not in primary.related_evidence:
                    primary.related_evidence.append(duplicate.evidence_id)
                if primary.evidence_id not in duplicate.related_evidence:
                    duplicate.related_evidence.append(primary.evidence_id)
                merged_count += 1
        return merged_count

    # ── serialization ────────────────────────────────────────────────────────

    def to_json(self) -> str:
        return self.model_dump_json(indent=2)

    def to_file(self, path: str | Path) -> Path:
        dest = Path(path)
        dest.write_text(self.to_json(), encoding="utf-8")
        return dest

    @classmethod
    def from_json(cls, data: str) -> EvidenceStore:
        return cls.model_validate_json(data)

    @classmethod
    def from_file(cls, path: str | Path) -> EvidenceStore:
        return cls.model_validate_json(Path(path).read_text(encoding="utf-8"))

    # ── clear ────────────────────────────────────────────────────────────────

    def clear(self) -> None:
        self.items.clear()
