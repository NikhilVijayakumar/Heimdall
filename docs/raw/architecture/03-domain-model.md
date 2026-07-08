# Domain Model — Heimdall: Technical Audit Platform (TAP)

> **Document ID:** TAP-DOMAIN-001  
> **Status:** Approved  
> **Version:** 1.0  

---

## Title

Domain Model — Heimdall: Technical Audit Platform (TAP)

---

## Purpose

This document defines the core concepts, terminology, and lifecycle models that constitute the TAP domain. Understanding these terms is prerequisite to working with any part of the platform — configuration, plugin development, scoring, or reporting.

---

## Concepts

### TAP (Technical Audit Platform)

The system as a whole. An automated engineering audit platform that evaluates software repositories through objective, reproducible, evidence-driven analysis. TAP orchestrates repository acquisition, engineering audits, evidence collection, scoring, statistical analysis, and reporting into a coherent evaluation pipeline.

### Audit

A single evaluation pass over a repository within a specific engineering pillar. An audit executes a plugin against a prepared workspace, collects structured evidence, and produces an `AuditResult`. Audits are the atomic unit of evaluation in TAP.

### Evidence

A structured record of a specific engineering finding. Evidence may include file paths, command output, metric values, execution logs, benchmark results, coverage reports, security findings, or runtime statistics. Every awarded or deducted point in TAP references one or more evidence items.

```
{
  "type": "missing_file",
  "path": "README.md",
  "severity": "error",
  "message": "Repository root contains no README.md",
  "recommendation": "Add a README.md documenting project purpose and setup"
}
```

### Score

A numeric value representing engineering quality within a pillar or across the entire evaluation. TAP maintains two scoring dimensions:

| Score Type | Description |
|------------|-------------|
| **Absolute Score** | Independent engineering quality per pillar. Never depends on competitor repositories. |
| **Relative Score** | Statistical comparison across all audited repositories. Computed after all audits complete. Applied as a bounded bonus per pillar. |

### Pillar

An independent engineering domain evaluated by TAP. Each pillar has its own audit rules, plugins, evidence, scoring, and statistical comparison. Pillars are evaluated independently to prevent strengths in one area from masking weaknesses elsewhere.

| Pillar | Identifier |
|--------|------------|
| Infrastructure | `infrastructure` |
| Engineering Quality | `engineering` |
| Testing | `testing` |
| Documentation | `documentation` |
| Security | `security` |
| MLOps | `mlops` |
| Runtime | `runtime` |

### Plugin

An independent, isolated module that performs a specific engineering audit. Every plugin implements the `AuditPlugin` interface:

```
interface AuditPlugin:
    execute(workspace: Workspace) -> AuditResult
```

Plugins execute independently, never communicate directly, and have no access to scoring logic. New engineering audits are introduced by adding plugins, never by modifying the platform core.

### Workspace

A normalized, isolated directory containing a prepared repository. After acquisition, all repositories — regardless of source — become identical workspaces. The audit engine never knows whether the original source was Git, ZIP, or a local folder.

### Repository Source

The origin of a repository before acquisition. TAP abstracts repository sources through a common interface:

```
interface RepositorySource:
    prepare() -> Workspace
    discover() -> Metadata
    metadata() -> SourceMetadata
    cleanup()
```

Implemented by:

| Source | Adapter |
|--------|---------|
| Git remote URL | `GitRepository` |
| ZIP archive | `ZipRepository` |
| Local directory | `FolderRepository` |

### Adapter

A component that converts a specific repository source into a normalized workspace. Adapters isolate the platform from source-specific concerns — cloning, authentication, extraction, temporary file management.

---

## Lifecycle

### Repository Lifecycle

Each repository passing through TAP follows a linear, single-responsibility lifecycle:

```
 Acquisition
      │
      ▼
 Preparation
      │
      ▼
   Audit
      │
      ▼
 Evidence Collection
      │
      ▼
   Scoring
      │
      ▼
 Statistical Analysis
      │
      ▼
   Reporting
      │
      ▼
   Ranking
```

| Phase | Responsibility | Output |
|-------|---------------|--------|
| **Acquisition** | Obtain repository from source (clone, extract, copy) | Raw repository directory |
| **Preparation** | Normalize, validate, install dependencies, detect language/framework | Prepared workspace with metadata |
| **Audit** | Execute pillar-specific plugins against workspace | Collection of `AuditResult` |
| **Evidence Collection** | Aggregate, validate, and structure all evidence from audits | Structured evidence set |
| **Scoring** | Compute absolute pillar scores using configured rules and weights | Absolute scores per pillar |
| **Statistical Analysis** | Compute cross-repository statistics (MAD, robust Z-score, relative bonus) | Relative bonuses per pillar |
| **Reporting** | Generate human-readable and machine-readable outputs | Markdown, HTML, JSON, CSV reports |
| **Ranking** | Combine absolute scores and relative bonuses into final competition ranking | Ordered competition results |

---

## Key Entities

### Repository

```
Repository {
  id: UUID
  source_type: Git | Zip | Folder
  source_uri: string
  workspace_path: Path
  metadata: RepositoryMetadata
  status: Pending | Acquired | Prepared | Audited | Scored | Reported | Failed
}
```

Represents a software repository being evaluated. Holds source provenance, lifecycle status, and a reference to its prepared workspace.

### AuditResult

```
AuditResult {
  plugin_id: string
  pillar: Pillar
  status: Passed | Failed | Skipped | Error
  evidence: List<Evidence>
  summary: string
  duration_ms: int
}
```

The output of a single plugin execution. Contains all collected evidence, execution status, and a human-readable summary. Never contains scores.

### Evidence

```
Evidence {
  type: string
  severity: Info | Warning | Error
  category: string
  path: optional<Path>
  message: string
  value: optional<float>
  recommendation: optional<string>
  payload: optional<Dict>
}
```

A single engineering finding with structured metadata. May reference a file, contain a measured value, or provide diagnostic context. Every deduction in TAP references one or more evidence items.

### Score

```
Score {
  pillar: Pillar
  absolute: float
  relative_bonus: float
  adjusted: float
  max_possible: float
  weight: float
  contributions: List<ScoreContribution>
}
```

Computed score for a single pillar, broken into absolute and relative components. The `adjusted` value is `absolute × (1 + relative_bonus)`. Contributions track which audit rules produced which point allocations.

### Report

```
Report {
  repository_id: UUID
  timestamp: DateTime
  scores: Dict<Pillar, Score>
  total_absolute: float
  total_adjusted: float
  technical_score: float
  evidence_summary: List<Evidence>
  ranking: optional<RankingPosition>
  configuration: ReportConfig
}
```

The final output of a TAP evaluation. Contains all pillar scores, total scores, evidence summary, and optional ranking information. Can be serialized to Markdown, HTML, JSON, or CSV.

---

## System Overview

TAP is a pipeline of independent stages: CLI → Repository Adapter → Workspace → Audit Pipeline → Scoring Engine → Statistical Engine → Report Generator → Ranking (optional). Each stage produces typed outputs consumed by the next. The pipeline is linear, single-responsibility, and observable.

---

## Component Model

| Component | Input | Output | Pure? |
|-----------|-------|--------|-------|
| CLI | User args + YAML config | `AuditConfig` + `RepoSourceConfig[]` | No (I/O) |
| RepositoryAdapter | Source URI + auth | `Workspace` | No (I/O) |
| Workspace | Raw repo directory | Prepared repo + `RepositoryMetadata` | No (I/O) |
| AuditPipeline | Workspace + plugins | `AuditResult[]` | No (I/O) |
| ScoringEngine | `AuditResult[]` + weights | `PillarScore[]` | Yes |
| StatisticalEngine | `PillarScore[]` (all repos) | `PillarStatistics[]` | Yes |
| ReportGenerator | `ReportContext` | Report files | No (I/O) |

Pure components have no side effects and are deterministically testable. I/O components are testable with fixture repositories.

---

## Communication

All inter-component communication uses Pydantic-validated data models. No component shares memory, state, or database connections. The CLI orchestrates the sequence:

1. `config.load()` → `AuditConfig`
2. `adapter.prepare(source)` → `Workspace`
3. `pipeline.run(workspace)` → `AuditResult[]`
4. `scoring.compute(results)` → `PillarScore[]`
5. `statistics.compute(all_scores)` → `PillarStatistics[]`
6. `reports.generate(context)` → file output

Each step is synchronous and blocking. The pipeline does not proceed until the current step completes.

---

## Data Flow

```
Raw Repository ──► Workspace ──► AuditResult[] ──► PillarScore[] ──► Report
     ▲                  │               │                │
     │                  ▼               ▼                ▼
 Source           Metadata          Evidence         Statistics
(Git/ZIP/Folder)  (capabilities)   (files/metrics)   (MAD/Z-score/bonus)
```

Data flows forward only. No stage writes to a previous stage's data. Evidence created during audit is immutable for the remainder of the pipeline.

---

## Security

- Audit plugins are read-only: they inspect the workspace but never modify it
- Runtime audits execute in isolated Docker sandboxes with disabled networking, memory limits, CPU quotas, and hard timeouts
- Configuration files are validated through Pydantic strict mode — type confusion attacks are blocked at load time
- Workspace directories use system temporary directories with restricted permissions
- Git credentials (if supplied) are held in memory only, never persisted to disk
- Plugin discovery scans only registered entry points or explicit registrations — no dynamic loading from untrusted paths
