# Evidence Engine — Heimdall TAP

> **Document ID:** TAP-DESIGN-004  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Evidence Engine — Heimdall TAP

---

## Purpose

Define how Heimdall collects, stores, deduplicates, and queries evidence across all audit plugins. The Evidence Engine replaces per-plugin ad-hoc evidence with a centralized subsystem that provides uniform collection, cross-referencing, and query capabilities.

---

## Design Principles

- **Centralized:** All evidence flows through a single store, not scattered per-plugin.
- **Immutable:** Once recorded, evidence is never modified — only appended or queried.
- **Typed:** Every evidence item has a strict schema with semantic type, severity, and source.
- **Queryable:** The store supports filtering by type, severity, plugin, pillar, path, and time.
- **Deduplicable:** Identical evidence from multiple sources is merged with cross-references.

---

## Evidence Model

```python
class Evidence(BaseModel):
    evidence_id: UUID
    type: EvidenceType          # enum: file_exists, metric, log, finding, benchmark, error
    severity: EvidenceSeverity  # enum: info, warning, error, critical
    category: str               # e.g. "complexity", "coverage", "secrets"
    source_plugin: str          # Plugin name that produced this evidence
    source_pillar: str          # Pillar identifier
    timestamp: datetime

    # Context
    file_path: Path | None      # File this evidence relates to
    line_number: int | None     # Line number within file
    message: str                # Human-readable description
    value: float | None         # Measured value (for metrics)
    expected: float | None      # Expected/threshold value (for comparisons)

    # Structured data
    payload: dict | None        # Arbitrary structured data (JSON-serializable)
    recommendation: str | None  # How to fix the finding

    # Cross-references
    related_evidence: list[UUID]  # Evidence IDs that relate to this item
    duplicate_of: UUID | None     # If this is a duplicate, link to canonical
```

```python
class EvidenceType(str, enum):
    file_exists       = "file_exists"
    file_content      = "file_content"
    metric            = "metric"
    log               = "log"
    finding           = "finding"
    benchmark         = "benchmark"
    error             = "error"
    warning           = "warning"
    info              = "info"
```

```python
class EvidenceSeverity(str, enum):
    info    = "info"
    warning = "warning"
    error   = "error"
    critical = "critical"
```

---

## Evidence Store

```python
class EvidenceStore(BaseModel):
    repository_id: UUID
    items: list[Evidence]

    def add(self, evidence: Evidence) -> None
    def add_batch(self, items: list[Evidence]) -> None

    # Query
    def by_type(self, type: EvidenceType) -> list[Evidence]
    def by_severity(self, severity: EvidenceSeverity) -> list[Evidence]
    def by_plugin(self, plugin: str) -> list[Evidence]
    def by_pillar(self, pillar: str) -> list[Evidence]
    def by_file(self, path: Path) -> list[Evidence]
    def by_category(self, category: str) -> list[Evidence]
    def critical(self) -> list[Evidence]     # severity >= error
    def all(self) -> list[Evidence]

    # Analysis
    def count(self) -> int
    def severity_counts(self) -> dict[EvidenceSeverity, int]
    def type_counts(self) -> dict[EvidenceType, int]
    def plugin_counts(self) -> dict[str, int]
    def files_affected(self) -> set[Path]
    def categories(self) -> set[str]

    # Deduplication
    def find_duplicates(self, evidence: Evidence) -> list[Evidence]
    def merge_duplicates(self) -> int   # Returns number of merges

    # Serialization
    def to_json(self) -> str
    def to_file(self, path: Path) -> None
```

---

## Evidence Builder (Helper)

The SDK provides a builder for plugins to create evidence without constructing raw models:

```python
class EvidenceBuilder:
    def __init__(self, plugin_name: str, pillar: str):
        self.plugin_name = plugin_name
        self.pillar = pillar
        self.items: list[Evidence] = []

    def finding(self, message: str, category: str,
                severity: EvidenceSeverity = "error",
                file_path: Path | None = None,
                recommendation: str | None = None,
                payload: dict | None = None) -> "EvidenceBuilder":
        ...

    def metric(self, name: str, value: float,
               expected: float | None = None,
               category: str = "metric",
               file_path: Path | None = None) -> "EvidenceBuilder":
        ...

    def file_check(self, path: Path, exists: bool,
                   category: str = "file_check") -> "EvidenceBuilder":
        ...

    def log(self, message: str, severity: EvidenceSeverity = "info",
            payload: dict | None = None) -> "EvidenceBuilder":
        ...

    def error(self, message: str, exception: Exception | None = None,
              file_path: Path | None = None) -> "EvidenceBuilder":
        ...

    def benchmark(self, name: str, value: float, unit: str,
                  file_path: Path | None = None) -> "EvidenceBuilder":
        ...

    def build(self) -> list[Evidence]:
        return self.items
```

---

## Deduplication Strategy

Evidence is deduplicated in the store, not at the plugin level:

```python
def find_duplicates(self, evidence: Evidence) -> list[Evidence]:
    # Match by: same type + same category + same file_path + same message
    return [
        e for e in self.items
        if e.type == evidence.type
        and e.category == evidence.category
        and e.file_path == evidence.file_path
        and e.message == evidence.message
        and e.evidence_id != evidence.evidence_id
    ]
```

When duplicates are found, the new item is linked to the canonical original via `duplicate_of`. The canonical evidence's `related_evidence` list accumulates the duplicates.

---

## Evidence Lifecycle

```
Plugin execute()
    │
    ▼
Plugin uses EvidenceBuilder to record findings
    │
    ▼
EvidenceBuilder produces list[Evidence]
    │
    ▼
Plugin returns AuditResult with evidence list
    │
    ▼
Pipeline calls session.repositories[id].evidence_store.add_batch(evidence)
    │
    ▼
EvidenceStore deduplicates and stores
    │
    ▼
Scoring Engine queries evidence_store by pillar/category
    │
    ▼
Report Generator reads evidence_store for report content
```

---

## Integration with AuditResult

```python
class AuditResult(BaseModel):
    plugin: str
    version: str
    pillar: str
    absolute_score: float
    evidence_ids: list[UUID]      # References to evidence_store items
    evidence: list[Evidence]      # Inline evidence (convenience for new items)
    rules_passed: int
    rules_failed: int
    execution_time_s: float
```

The `evidence_ids` field references items already in the evidence store (for cross-referencing). The `evidence` field carries new evidence items that the pipeline adds to the store. This dual approach allows plugins to both reference existing evidence and create new evidence.

---

## Component Relationships

| Component | Evidence Role |
|-----------|--------------|
| Plugin | Creates evidence via EvidenceBuilder |
| Audit Pipeline | Writes plugin evidence to EvidenceStore |
| Evidence Store | Deduplicates, stores, queries |
| Scoring Engine | Reads evidence to validate deductions |
| Report Generator | Reads evidence for report content |
| AuditSession | Owns the EvidenceStore per repository |

---

## Communication

Plugins create evidence via the SDK's `EvidenceBuilder`. The pipeline writes evidence to the store. The scoring engine and report generator query the store. Evidence flows unidirectionally — plugins never read from the store during execution.

---

## Data Flow

```
Plugin EvidenceBuilder
    │  list[Evidence]
    ▼
Audit Pipeline
    │  add_batch()
    ▼
EvidenceStore
    │
    ├── Deduplicate (find_duplicates → merge)
    ├── Store in session
    │
    ▼
Scoring Engine ──► query by pillar/category
    │
    ▼
Report Generator ──► query for report content
```

---

## UX Principles

- **Transparent deductions:** Every lost point references specific evidence. Users see exactly what was found and why points were deducted.
- **Actionable output:** Evidence includes recommendations so users know how to fix issues, not just what is broken.
- **No information overload:** Reports summarize evidence by severity and category. Users drill down only when interested.

---

## Accessibility

- Evidence messages use clear, plain language
- Severity levels follow standard conventions (info, warning, error, critical)
- Evidence payloads are JSON-serializable and compatible with standard analysis tools

---

## Security

| Concern | Mitigation |
|---------|------------|
| Evidence injection | Evidence validated by Pydantic before store accepts it |
| Evidence size explosion | Max evidence items per plugin (configurable, default 1000) |
| Sensitive data in evidence | Payload fields are JSON-serializable and sanitized by plugin |
| Evidence tampering | Store is append-only; modification requires session replay |
