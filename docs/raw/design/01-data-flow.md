# Data Flow Design — Heimdall TAP

> **Document ID:** TAP-DESIGN-001  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Data Flow Design — Heimdall TAP

---

## Purpose

Document how data flows through the Heimdall system — from CLI invocation to final report. This covers the lifecycle of a single audit run, the data structures passed between stages, and the persistence model.

---

## Audit Run Lifecycle

```
CLI Input
   │
   ▼
Configuration Load
   │
   ▼
Repository Acquisition ──► Source Metadata
   │
   ▼
Workspace Preparation ──► Workspace Metadata
   │
   ▼
Audit Pipeline ──► AuditResult[]
   │
   ▼
Scoring Engine ──► PillarScore[]
   │
   ▼
Statistical Engine ──► PillarBonus[]  (multi-repo only)
   │
   ▼
Report Generation ──► Report (MD / HTML / JSON / CSV)
```

---

## Data Structures at Each Stage

### CLI Input → Configuration

```python
class AuditConfig(BaseModel):
    sources: list[RepositorySourceConfig]
    competition: CompetitionConfig | None
    output_dir: Path
    report_formats: list[ReportFormat]
    plugins: list[str]  # explicit plugin includes/excludes
```

### Configuration → Acquisition

```python
class RepositorySourceConfig(BaseModel):
    source_type: Literal["git", "zip", "folder"]
    uri: str
    auth_token: str | None = None
    branch: str | None = None
```

### Acquisition → Workspace

```python
class SourceMetadata(BaseModel):
    source_type: str
    uri: str
    resolved_path: Path
    commit_sha: str | None = None
    branch: str | None = None
    acquired_at: datetime
```

### Workspace → Audit Pipeline

```python
class Workspace(BaseModel):
    root: Path
    metadata: RepositoryMetadata

class RepositoryMetadata(BaseModel):
    capabilities: set[str]
    languages: dict[str, int]  # extension → line count
    framework: str | None
    entry_point: Path | None
```

### Audit Pipeline → Scoring

```python
class AuditResult(BaseModel):
    plugin: str
    version: str
    pillar: str
    absolute_score: float  # 0–100
    evidence: list[Evidence]
    rules_passed: int
    rules_failed: int
    execution_time_s: float
    status: Literal["passed", "failed", "skipped", "error"]
```

### Scoring → Statistical Engine

```python
class PillarScore(BaseModel):
    pillar: str
    absolute: float  # 0–100
    weight: float  # competition-configurable
    weighted: float  # absolute × weight / 100
```

### Statistical Engine → Report

```python
class PillarStatistics(BaseModel):
    pillar: str
    median: float
    mad: float
    robust_z: float
    bonus: float  # -0.10 to +0.10
    adjusted: float  # absolute × (1 + bonus)
```

### Report Generator → Output

```python
class Report(BaseModel):
    repository: SourceMetadata
    scores: dict[str, PillarScore]
    statistics: dict[str, PillarStatistics] | None
    evidence: list[Evidence]
    recommendations: list[str]
    technical_score: float | None
    generated_at: datetime
```

---

## Persistence Model

During an audit run, all data lives in memory. After scoring, the report generator writes to disk:

```
{output_dir}/
├── {team}/
│   ├── report.md
│   ├── report.html
│   ├── report.json
│   ├── evidence/
│   │   ├── infrastructure.json
│   │   ├── documentation.json
│   │   ├── testing.json
│   │   ├── security.json
│   │   ├── runtime.json
│   │   ├── engineering.json
│   │   └── mlops.json
│   └── workspace/         # (optional, for debugging)
└── competition_scores.csv  (aggregate, if competition mode)
```

JSON reports are designed for long-term storage in CI artifact archives.

---

## Error Flow

```
Plugin execution error
        │
        ▼
AuditResult with status=error
Evidence captures exception message
        │
        ▼
Scoring assigns 0 for that pillar
        │
        ▼
Report notes pillar as "error — see evidence"
        │
        ▼
Pipeline continues (other pillars unaffected)
```

An error in one pillar never blocks others. The report clearly distinguishes between:
- **N/A** — audit not applicable (capability not detected)
- **Skipped** — audit applicable but not run (config exclusion)
- **Error** — audit applicable but crashed
- **Failed** — audit ran but rules were not met

---

## System Overview

Heimdall's data flow follows a linear pipeline: CLI → Configuration → Repository Acquisition → Workspace Preparation → Audit Pipeline → Scoring Engine → Statistical Engine → Report Generation → Output Files. Each stage produces typed data consumed by the next. Data flows forward only; no stage modifies a previous stage's output.

---

## User Experience

The CLI provides a single entry point (`heimdall run`) that accepts repository paths and optional configuration. Progress is displayed for each pipeline stage. Reports are written to a configurable output directory. The user experience is designed for both interactive terminal use and CI automation.

---

## Workflow

1. User invokes CLI with repository target and optional config path
2. CLI loads and validates configuration
3. Repository Adapter acquires repository from source (Git/ZIP/Folder)
4. Workspace is prepared with language detection and dependency validation
5. Audit Pipeline executes plugins against workspace
6. Scoring Engine computes absolute pillar scores
7. Statistical Engine computes relative bonuses (multi-repo mode)
8. Report Generator writes output files in requested formats
9. CLI prints summary and exit status

---

## States

| State | Description |
|-------|-------------|
| `Pending` | CLI invoked, configuration loaded |
| `Acquiring` | Repository source being cloned/extracted/copied |
| `Preparing` | Workspace being set up, dependencies resolved |
| `Auditing` | Plugins executing against workspace |
| `Scoring` | Absolute and relative scores computed |
| `Reporting` | Output files being written |
| `Complete` | All output written, cleanup done |
| `Failed` | Unrecoverable error during pipeline |

---

## Design Principles

| Principle | Application |
|-----------|-------------|
| **Separation of concerns** | Each pipeline stage has one responsibility; no stage performs work belonging to another |
| **Immutability** | Data passed between stages is never modified after creation |
| **Fail-isolated** | An error in one pillar never blocks another; errors are captured as evidence |
| **Deterministic data flow** | Identical inputs produce identical data flow; no branching based on external state |
| **Observability** | Every stage produces structured output that can be inspected independently |

---

## UX Principles

| Principle | Implementation |
|-----------|---------------|
| **Progressive disclosure** | CLI provides simple default (`heimdall run <path>`) with advanced flags for power users |
| **Transparency** | Every report answers the five audit questions; no hidden scoring logic |
| **Feedback** | CLI shows real-time progress during audit pipeline execution |
| **Recoverability** | Failed audits produce partial reports showing what succeeded before the failure |
| **Consistency** | Same data model across all report formats; same questions answered regardless of format |

---

## Accessibility

| Concern | Approach |
|---------|----------|
| **CLI output** | Terminal output uses `rich` with color coding; all information also available in plain text via JSON/CSV reports |
| **HTML reports** | Semantic HTML structure, proper heading hierarchy, alt text on visual elements, keyboard-navigable |
| **Color independence** | Score indicators use labels and icons alongside color (e.g., "✓ Pass" not just green text) |
| **Screen reader support** | Markdown and HTML reports use proper heading levels and list structures for screen reader navigation |
| **Report formats** | Machine-readable formats (JSON, CSV) ensure accessibility for automated consumption |
