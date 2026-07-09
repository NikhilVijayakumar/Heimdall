# Audit Session — Heimdall TAP

> **Document ID:** TAP-DESIGN-002  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Audit Session — Heimdall TAP

---

## Purpose

Define the central runtime object that carries all audit state through the pipeline. The AuditSession is the backbone of every Heimdall run — it is created at startup, enriched by each phase, and serialized when complete.

---

## Design Principles

- **Single source of truth:** All audit state lives in the session. No phase maintains independent state.
- **Immutable enrichment:** Phases add data to the session but never remove or modify existing data.
- **Reproducible:** A fully populated session can reconstruct the entire audit — input, execution plan, results, scores, reports.
- **Observable:** The session carries logs, timing, and metrics for every phase.
- **Serializable:** The session can be saved to disk (JSON/msgpack) for debugging, replay, or history.

---

## Session Model

```python
class AuditSession(BaseModel):
    # Identity
    session_id: UUID
    created_at: datetime
    mode: ExecutionMode           # single | competition | batch | watch | ci | library
    profile: AuditProfile         # hackathon | competition | research | enterprise | security

    # Input
    config: AuditConfig           # Full resolved configuration
    sources: list[RepositorySourceConfig]

    # Per-repository state (one entry per repository)
    repositories: dict[UUID, RepositoryState]

    # Cross-repository state (populated after all repos scored)
    statistics: dict[str, PillarStatistics]  # pillar -> statistics
    rankings: list[RankingPosition]

    # Run metadata
    logs: list[LogEntry]
    metrics: RunMetrics
    errors: list[AuditError]

    # Output
    reports: dict[str, Report]    # format -> Report
```

```python
class RepositoryState(BaseModel):
    repository: Repository
    workspace: Workspace | None
    capabilities: CapabilityMap | None
    execution_plan: ExecutionPlan | None
    audit_results: dict[str, AuditResult]   # plugin_name -> result
    evidence_store: EvidenceStore            # centralized evidence
    pillar_scores: dict[str, PillarScore]   # pillar -> score
    session_logs: list[LogEntry]
    timing: PhaseTiming
```

---

## Session Lifecycle

```
session = AuditSession.create(config, sources)
    │
    ▼
[for each repository]
    │
    ├── session.start_repository(repo)
    │   ├── adapter.prepare()     → session.repositories[id].workspace
    │   ├── discovery.execute()   → session.repositories[id].capabilities
    │   ├── planner.build_plan()  → session.repositories[id].execution_plan
    │   ├── pipeline.execute()    → session.repositories[id].audit_results
    │   │                          + session.repositories[id].evidence_store
    │   ├── scoring.compute()     → session.repositories[id].pillar_scores
    │   └── session.finalize_repository()
    │
    ▼
[if competition mode: cross-repo statistics]
    │
    ├── statistics.compute()      → session.statistics
    │
    ▼
[generate reports]
    │
    ├── reports.generate()        → session.reports
    │
    ▼
session.complete()
```

Each phase reads from and writes to the session. No phase calls another phase's internals.

---

## Key Design Decisions

### Why a single session object instead of passing models?

Without a session, every function signature looks like:

```python
def run_pipeline(workspace, plugins, config, logger) -> tuple[list[AuditResult], list[LogEntry]]
```

With a session:

```python
def run_pipeline(session: AuditSession) -> None:
    # session already has workspace, config, logger
    # session.repositories[id].audit_results gets populated
```

The session eliminates parameter proliferation, provides a natural place for cross-cutting concerns (logging, metrics, error handling), and makes the entire audit a single serializable unit.

### Why immutable enrichment?

If any phase could overwrite another phase's data, debugging becomes impossible. Immutability guarantees that:

- Evidence collected during audit cannot be altered by scoring
- Logs from one phase cannot be erased by a subsequent phase
- The session at any point is a valid snapshot of progress

### Why per-repository state?

A competition run audits N repositories. Each has its own workspace, capabilities, results, and scores. Grouping by repository within the session keeps the data model flat and navigable rather than requiring cross-referencing by ID.

---

## Component Relationships

| Component | Reads From Session | Writes To Session |
|-----------|-------------------|-------------------|
| CLI | mode, profile, config | session_id, created_at |
| Repository Adapter | sources | repositories[id].repository, repositories[id].workspace |
| Discovery Plugin | repositories[id].workspace | repositories[id].capabilities |
| Execution Planner | repositories[id].capabilities | repositories[id].execution_plan |
| Audit Pipeline | repositories[id].workspace, execution_plan | repositories[id].audit_results, evidence_store |
| Scoring Engine | repositories[id].audit_results | repositories[id].pillar_scores |
| Statistical Engine | all repositories[id].pillar_scores | statistics |
| Report Generator | repositories, statistics | reports |

---

## Communication

Phases communicate through the session only. No phase imports another phase's module directly. The CLI orchestrates the sequence:

```
CLI → calls phase functions with session → phase mutates session → next phase
```

This is not a message bus or event system — it is sequential enrichment of a shared data structure.

---

## Data Flow

```
Session Creation
    │
    ▼
Repository Acquisition    ──► repositories[id].workspace
    │
    ▼
Capability Discovery      ──► repositories[id].capabilities
    │
    ▼
Execution Plan Build      ──► repositories[id].execution_plan
    │
    ▼
Plugin Execution          ──► repositories[id].audit_results
                          ──► repositories[id].evidence_store
    │
    ▼
Absolute Scoring          ──► repositories[id].pillar_scores
    │
    ▼
Cross-Repo Statistics     ──► statistics
    │
    ▼
Report Generation         ──► reports
    │
    ▼
Session Complete
```

---

## UX Principles

- **Invisible architecture:** The AuditSession is never exposed to users. It is an internal construct.
- **Fail transparently:** When a session phase fails, the error is logged and surfaced in reports — not silently swallowed.
- **Progress observability:** Session state transitions are logged so CLI progress display can reflect real phase boundaries.

---

## Accessibility

- Session logs use structured formatting (JSON) for machine parsing
- Error messages avoid technical jargon where possible
- Session serialization uses standard formats (JSON, msgpack) compatible with common tooling

---

## Security

| Concern | Mitigation |
|---------|------------|
| Session data leakage | Session serialized to ephemeral temp directory; deleted on `complete()` |
| In-memory credentials | `RepositorySourceConfig` marked sensitive; excluded from serialization |
| Concurrent access | Sessions are single-threaded; no locking needed |
| Session replay attack | Serialized sessions include `session_id` + `created_at` + config hash; external systems validate authenticity |

---

## User Experience

The session is invisible to the end user. It is an internal architectural concept. Users interact with the CLI and receive reports — they never see or manipulate AuditSession directly.

---

## Workflow

1. CLI creates `AuditSession` with config and sources
2. For each source: acquire → discover → plan → audit → score (session enriched incrementally)
3. If multi-repo: compute cross-repo statistics
4. Generate reports from session
5. Session is serialized to output directory (for replay/debug)
6. Session is finalized (cleanup, temp file removal)

---

## States

| State | Description |
|-------|-------------|
| `Created` | Session initialized with config and sources; no work started |
| `Acquiring` | Repository adapters running |
| `Discovering` | Capability discovery in progress |
| `Planning` | Execution plan being built |
| `Auditing` | Plugins executing |
| `Scoring` | Absolute scores being computed |
| `Analyzing` | Cross-repository statistics running |
| `Reporting` | Reports being generated |
| `Completed` | All phases finished successfully |
| `Failed` | Irrecoverable error during any phase |
