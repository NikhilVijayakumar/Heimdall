# Prototype Plan — Minimal Viable Audit Pipeline

> **Document ID:** TAP-PROTO-001  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Prototype Plan — Minimal Viable Audit Pipeline

---

## System Overview

The prototype implements a simplified Heimdall pipeline: CLI → FolderRepository adapter → Workspace → [Infrastructure, Documentation, Testing] plugins → Scoring Engine → Markdown report generator. The pipeline is linear and single-threaded. Each plugin operates independently against the same workspace. Results flow forward: audit → score → report.

---

## Purpose

Define the minimal prototype that validates the core architectural decisions before full implementation. The prototype proves that plugin isolation, repository source abstraction, and the audit → score → report pipeline work end-to-end.

---

## Scope

The prototype validates core architectural decisions: plugin isolation, repository source abstraction, and the linear audit → score → report pipeline. It covers three audit pillars (Infrastructure, Documentation, Testing) with one repository source (local folder) and one report format (Markdown). Excluded: statistical engine, multi-repo comparison, competition ranking, network-dependent features, Docker sandboxing.

---

## Mock APIs

During prototype development, external tools that would be invoked by plugins are mocked:

| Tool | Mock Behavior |
|------|---------------|
| `docker build` | Returns success if a `Dockerfile` exists in workspace; no actual build |
| `pytest` | Returns pre-configured JUnit XML from fixture data; no actual test run |
| `coverage run` | Returns fixture coverage percentages |
| Git commands | Not implemented — FolderRepository only |

Mocks are replaced with real invocations in post-prototype phases.

---

## Data Model

The prototype implements four core Pydantic models:

```python
class Evidence(BaseModel):
    type: str
    description: str
    value: Any
    source: str
    severity: str

class AuditResult(BaseModel):
    plugin: str
    pillar: str
    absolute_score: float
    evidence: list[Evidence]
    status: str

class PillarScore(BaseModel):
    pillar: str
    absolute: float
    weight: float
    weighted: float

class Report(BaseModel):
    repository: str
    scores: list[PillarScore]
    evidence: list[Evidence]
    recommendations: list[str]
    generated_at: datetime
```

---

## User Experience

The prototype CLI provides a single command:

```bash
heimdall run <path> [--output ./reports]
```

Output is written to `reports/{dirname}/report.md`. The CLI shows progress for each phase: "Acquiring...", "Auditing infrastructure...", "Auditing documentation...", "Auditing testing...", "Scoring...", "Generating report...". Errors produce clear messages without tracebacks in normal operation.

---

## Workflow

```
1. User runs: heimdall run ./team-repo
2. CLI validates path exists
3. FolderRepository copies ./team-repo to workspace
4. Infrastructure plugin checks Dockerfile, Compose, offline script
5. Documentation plugin checks README, LICENSE, link validity
6. Testing plugin runs pytest, parses results
7. Scoring engine computes absolute scores
8. Markdown report generator writes report.md
9. CLI prints summary: "Report written to reports/team-repo/report.md"
```

---

## States

| State | Description |
|-------|-------------|
| `Pending` | CLI invoked, path validated |
| `Acquiring` | Repository source being prepared |
| `Auditing` | Plugins executing |
| `Scoring` | Absolute scores computed |
| `Reporting` | Report files being written |
| `Complete` | All output written, workspace cleaned up |
| `Failed` | Unrecoverable error (invalid path, workspace creation failure) |

Partial failures (plugin errors) do not transition to `Failed` — the pipeline continues with remaining plugins and produces a partial report.

---

## MVP Scope

The minimal prototype implements three pillars (Infrastructure, Documentation, Testing) with one repository source (local folder) and one report format (Markdown).

```
CLI → LocalFolder Adapter → Workspace → [Infra, Doc, Test] Plugins → Scoring → Markdown Report
```

### In Scope

| Component | Implementation |
|---|---|
| CLI entry point | Typer single command `heimdall run <path>` |
| Repository adapter | `FolderRepository` only (copy to workspace) |
| Workspace | Create temp dir, copy files, detect language |
| Infrastructure plugin | Check Dockerfile presence, Docker Compose, offline script |
| Documentation plugin | Check README, LICENSE, ARCHITECTURE presence |
| Testing plugin | Run `pytest`, parse JUnit output |
| Scoring engine | Compute absolute scores per pillar (hardcoded weights) |
| Report generator | Markdown output only |
| Evidence model | In-memory `Evidence` objects serialized to JSON |

### Out of Scope (Prototype)

| Component | Deferred To |
|---|---|
| Git / ZIP adapters | v0.2 |
| Security, Runtime, Engineering, MLOps plugins | v0.3 |
| Statistical engine (relative bonuses) | v0.4 |
| Relative bonus formula | v0.4 |
| HTML / JSON / CSV reports | v0.3 |
| Competition ranking | v0.4 |
| Plugin discovery (entry points) | v0.2 |
| Docker sandboxing for runtime | v0.3 |
| Configuration via YAML | v0.2 |

---

## Success Criteria

1. `heimdall run tests/fixtures/repos/minimal/` produces a Markdown report at `reports/minimal/report.md`
2. Report shows scores for Infrastructure, Documentation, Testing pillars
3. Each score is accompanied by evidence items
4. README.md missing scenario produces score of 0 for that criterion
5. Running against a repository with no Dockerfile still succeeds (graceful N/A)
6. All tests pass without network access

---

## Prototype Architecture

```
heimdall/
├── cli.py                    # Typer app
├── adapters/
│   └── folder.py             # FolderRepository
├── workspace.py              # Workspace management
├── audit/
│   ├── pipeline.py           # Audit pipeline orchestrator
│   ├── infrastructure.py     # InfrastructurePlugin
│   ├── documentation.py      # DocumentationPlugin
│   └── testing.py            # TestingPlugin
├── scoring/
│   └── absolute.py           # Absolute scoring engine
├── reports/
│   └── markdown.py           # MarkdownReportGenerator
├── models.py                 # Pydantic models (Evidence, AuditResult, Score, Report)
└── __init__.py
```

All code in a single package under `src/heimdall/`. Tests in `tests/`.

---

## Key Risks

| Risk | Mitigation |
|---|---|
| pytest subprocess may hang | Enforce 30s timeout on all subprocess calls |
| Large repositories slow discovery | Limit file scan to first 10,000 files |
| Docker not installed | Infrastructure plugin reports N/A gracefully |
| Filesystem permissions on temp dirs | Use `tmp_path` pattern, cleanup in `finally` |

---

## Test Strategy

- **Unit tests:** Each plugin tested with mock workspace; scoring tested with mock evidence
- **Integration test:** `FolderRepository → Workspace → full pipeline → Markdown report`
- **Smoke test:** CLI invocation with `CliRunner` against `tests/fixtures/repos/minimal/`
- **All tests offline:** No network, no Docker

---

## Next Steps After Prototype

1. Add Git and ZIP adapters
2. Add YAML configuration loading
3. Implement plugin discovery (entry points)
4. Add remaining audit plugins
5. Implement statistical engine
6. Add HTML, JSON, CSV reports
7. Build competition ranking layer
