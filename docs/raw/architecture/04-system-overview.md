# System Overview — Heimdall: Technical Audit Platform (TAP)

> **Document ID:** TAP-SYSTEM-001  
> **Status:** Approved  
> **Version:** 1.0  

---

## Title

System Overview — Heimdall: Technical Audit Platform (TAP)

---

## System Overview

Heimdall TAP is an automated engineering audit platform built as a linear pipeline: CLI → Repository Adapter → Workspace → Audit Pipeline → Scoring Engine → Statistical Engine → Report Generator. Each stage has a single responsibility and communicates through typed data contracts. The pipeline is deterministic, offline-first, and extensible via plugins.

---

## Purpose

This document provides a high-level architectural overview of TAP. It describes how components interact, how data flows through the system, and the key design decisions that shape the architecture.

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────────────┐
│                           CLI (Typer)                               │
│              Entry point, configuration, command routing             │
└───────────────────────────┬─────────────────────────────────────────┘
                            │
                            ▼
┌─────────────────────────────────────────────────────────────────────┐
│                      Repository Adapter                             │
│              ┌───────────┬────┴────┬───────────────┐                 │
│              │           │         │               │                 │
│         GitRemote     ZIPFile   LocalFolder    GitHubAPI            │
│              │           │         │               │                 │
│              └───────────┴────┬────┴───────────────┘                 │
│                               │                                      │
│                      Common Repository Model                         │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                          Workspace                                   │
│              Normalized, isolated repository directory                │
│              Language detection, metadata, dependency scan           │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         Audit Pipeline                               │
│                                                                       │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│   │Infra     │  │Quality   │  │Testing   │  │Doc       │            │
│   │Plugin    │  │Plugin    │  │Plugin    │  │Plugin    │            │
│   └──────────┘  └──────────┘  └──────────┘  └──────────┘            │
│                                                                       │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐                           │
│   │Security  │  │MLOps     │  │Runtime   │                           │
│   │Plugin    │  │Plugin    │  │Plugin    │                           │
│   └──────────┘  └──────────┘  └──────────┘                           │
│                                                                       │
│   Each plugin produces AuditResult with structured evidence           │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         Scoring Engine                               │
│                                                                       │
│    Absolute Score Calculation per Pillar                              │
│    ┌────────────────────────────────────────────────────┐             │
│    │  Score = Σ(awarded points) / Σ(max possible) × 100 │             │
│    └────────────────────────────────────────────────────┘             │
│                                                                       │
│    Weights applied per competition configuration                      │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                       Statistical Engine                              │
│                                                                       │
│   For each pillar across all repositories:                            │
│                                                                       │
│   ┌─────────────────────────────────────────────────────────┐         │
│   │ Median → MAD → Robust Z-score → Bonus = 0.10×tanh(Z)  │         │
│   │ Bonus clamped to [-10%, +10%]                          │         │
│   │ Adjusted = Absolute × (1 + Bonus)                      │         │
│   └─────────────────────────────────────────────────────────┘         │
│                                                                       │
│   Produces relative bonuses independently per pillar                 │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        Report Generator                              │
│                                                                       │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐            │
│   │Markdown  │  │  HTML    │  │  JSON    │  │  CSV     │            │
│   └──────────┘  └──────────┘  └──────────┘  └──────────┘            │
│                                                                       │
│   Every report includes: scores, evidence, recommendations           │
└───────────────────────────────┬──────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         Ranking (Optional)                            │
│              Final technical score = Total Adjusted / 100 × 20        │
│              Competition mode only — not part of core audit           │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Component Responsibilities

### CLI

Entry point for all TAP operations. Built with Typer for autocomplete and beautiful help output. Handles argument parsing, configuration loading, and command routing. Delegates to the appropriate subsystem — does not contain business logic.

### Repository Adapter

Abstracts repository acquisition from source-specific details. Each adapter implementation (`GitRepository`, `ZipRepository`, `FolderRepository`) implements `prepare()`, `discover()`, `metadata()`, and `cleanup()`. After acquisition, all adapters produce an identical workspace — the audit engine never knows how the repository arrived.

### Workspace

A normalized, isolated directory containing the prepared repository. Responsible for:
- Language and framework detection
- Dependency installation and validation
- Metadata extraction
- Optional offline mode enforcement

The workspace is the contract between acquisition and auditing. Any repository, from any source, becomes the same structure inside the workspace.

### Audit Pipeline

Executes pillar-specific plugins sequentially against the workspace. Each plugin:
1. Receives the workspace path
2. Performs its engineering audit
3. Collects structured evidence
4. Returns an `AuditResult`

Plugins are isolated — they never communicate directly and have no access to scoring logic. The pipeline orchestrates execution order but does not interpret results.

### Scoring Engine

Computes absolute pillar scores from audit results. Purely mathematical — applies configured weights and rules to produce objective engineering scores. Independent of other repositories; answers "How good is this repository?" without reference to competitors.

### Statistical Engine

Computes relative scoring across all audited repositories. For each pillar:
1. Collects all absolute scores
2. Computes median and Median Absolute Deviation (MAD)
3. Calculates robust Z-score for each repository
4. Applies bounded bonus: `clamp(0.10 × tanh(Z), -10%, +10%)`
5. Produces adjusted pillar scores

This engine runs only after all repositories have been scored. Its results are additive, never subtractive — preserving the integrity of absolute scores.

### Report Generator

Produces human-readable and machine-readable outputs from scores and evidence. Supports Markdown, HTML, JSON, and CSV formats. Every report includes scores by pillar, collected evidence, and actionable improvement recommendations.

### Ranking (Optional)

Competition-specific layer that combines absolute scores and relative bonuses into a final ranking. Normalizes to a 20-point technical score. Not part of the core audit pipeline — enabled only in competition mode.

---

## Flow Description

1. **User invokes CLI** with target repositories and configuration
2. **Repository Adapter** acquires each repository from its source (Git clone, ZIP extract, folder copy)
3. **Workspace** is created and prepared — dependencies installed, metadata extracted
4. **Audit Pipeline** executes each plugin against the workspace, collecting evidence
5. **Scoring Engine** computes absolute pillar scores from audit results
6. **Statistical Engine** computes relative bonuses across all repositories
7. **Report Generator** produces outputs in requested formats
8. **Ranking** (optional) produces final competition rankings

Data flows linearly from acquisition through reporting. Each phase completes before the next begins. No phase performs work belonging to another phase.

---

## Key Design Decisions

### Repository Source Abstraction

```
Git ──┐
ZIP ──┼──► Repository Adapter ──► Workspace ──► Audit Engine
Folder ┘
```

The platform never requires Git. ZIP archives and local folders are first-class sources. Git provides richer metadata when available, but core engineering scores never depend on Git history. This decision removes the biggest limitation of source-coupled audit tools: repositories from different sources are evaluated identically.

### Plugin Isolation

Plugins execute independently and never communicate directly. This means:
- A failure in one plugin never affects others
- New plugins can be added without modifying existing ones
- Plugins can be developed, tested, and versioned independently
- The platform core remains stable as the plugin ecosystem grows

### Scoring Separate from Auditing

Audit plugins produce `AuditResult` objects containing evidence — never scores. The scoring engine is a separate component that interprets results according to configured rules and weights. This separation:
- Prevents audit logic from being influenced by scoring concerns
- Allows the same audit data to be scored differently for different contexts
- Enables standalone engineering reports without any scoring
- Makes the scoring system replaceable without touching audits

### Repository Independence

All repositories become identical inside the workspace. The audit engine never knows or cares:
- Whether the source was Git, ZIP, or folder
- Whether Git history is available
- Which operating system the source originated from

This guarantees identical evaluation regardless of submission format.

### Offline-First Design

Core audits never require network access. Dependency vulnerability scanning and other enhanced checks distinguish between offline-only and enhanced-online modes. The platform remains fully functional in air-gapped environments.

---

## Component Model

| Component | Responsibility | Boundaries |
|-----------|---------------|------------|
| **CLI** | Entry point, argument parsing, command routing | No business logic; delegates to subsystems |
| **Repository Adapter** | Acquire repository from source, normalize to workspace | Never audits or scores; produces only prepared workspace |
| **Workspace** | Language detection, dependency validation, metadata | Single repository, isolated directory, ephemeral |
| **Audit Pipeline** | Orchestrate plugin execution against workspace | Never interprets results; collects AuditResult only |
| **Scoring Engine** | Compute absolute pillar scores from audit results | Pure function; no I/O, no state, no plugin access |
| **Statistical Engine** | Cross-repository relative bonus computation | Runs after all scores; per-pillar independent |
| **Report Generator** | Produce output in requested formats | Receives scores and evidence; never re-audits |

---

## Communication

Components communicate through typed data contracts, never through shared state or direct method calls:

| Caller | Callee | Data Contract |
|--------|--------|---------------|
| CLI | Repository Adapter | `RepositorySourceConfig` → `Workspace` |
| CLI | Audit Pipeline | `Workspace` + plugin list → `AuditResult[]` |
| Audit Pipeline | Plugins | `Workspace` → `AuditResult` (per plugin) |
| CLI | Scoring Engine | `AuditResult[]` + config → `PillarScore[]` |
| CLI | Statistical Engine | `PillarScore[]` (all repos) → `PillarBonus[]` |
| CLI | Report Generator | `ReportContext` → `Report` |

No component calls another component's methods directly. The CLI orchestrates the pipeline in sequence.

---

## Data Flow

Data flows linearly through the pipeline. Each stage consumes the previous stage's output and produces input for the next:

```
CLI args + YAML config → SourceMetadata + AuditConfig
    ↓
Workspace (prepared repo with metadata)
    ↓
AuditResult[] (one per plugin, each with evidence list)
    ↓
PillarScore[] (absolute scores per pillar)
    ↓
PillarStatistics[] (cross-repository statistics, optional)
    ↓
Report (MD / HTML / JSON / CSV)
```

Data is immutable after each stage. Once a plugin produces an `AuditResult`, that result is never modified. The scoring engine reads but never writes audit data.

---

## Security

| Concern | Mitigation |
|---------|------------|
| Arbitrary code execution | All runtime audits execute in Docker sandbox with `--network=none`, resource limits, and hard kill timeout |
| Sensitive repository data | Workspaces are ephemeral; cleaned up after audit completes |
| Configuration injection | All YAML config validated through Pydantic strict mode before loading |
| Plugin isolation | Plugins run in same process but with isolated state; future versions may use subprocess isolation |
| Network access | Disabled by default in sandbox; opt-in only for dependency vulnerability scanning |
| Host system protection | CPU/memory limits enforced via Docker or `resource` module; timeouts on all subprocess calls |
