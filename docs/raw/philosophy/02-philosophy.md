# Philosophy — Heimdall: Technical Audit Platform (TAP)

> **Document ID:** TAP-PHILOSOPHY-001  
> **Status:** Approved  
> **Version:** 1.0 

---

## Title

Philosophy — Heimdall: Technical Audit Platform (TAP)

---

## System Overview

Heimdall TAP is built on a philosophy of objective, evidence-driven, and reproducible engineering evaluation. The platform operates as a linear pipeline — acquire, audit, evidence, score, analyze, report — where each phase has a single responsibility and communicates through typed contracts. Plugins are isolated; the core never depends on plugin internals. Scores are absolute (quality against a fixed standard) and relative (statistical comparison with robust normalization).

---

## Purpose

This document defines how TAP chooses to think, decide, and trade off competing concerns. It serves as a decision-making compass for architects, contributors, and integrators — ensuring that design choices remain coherent as the platform evolves.

---

## Principles

### Objective over Subjective

Modern software engineering should be evaluated through measurable engineering evidence rather than personal opinion. TAP replaces judgments like "the documentation looks good" with verifiable checks: Is documentation complete? Does testing pass? Is the runtime reproducible?

The platform asks evidence-based questions, not aesthetic ones.

### Evidence over Opinion

Every score produced by TAP must reference collected evidence. If a deduction cannot cite a specific file, metric, log, or finding, the deduction does not belong in the evaluation. Opinions are for human reviewers; TAP produces facts.

### Reproducible over Convenient

Determinism is non-negotiable. A repository audited today must receive the same score when audited next month. This means:
- No network-dependent checks without offline fallback
- No random or time-dependent scoring
- No reviewer-specific interpretation

### Modular over Monolithic

Each engineering concern lives in its own plugin. Plugins execute independently and never communicate directly. This allows new audit types to be introduced, existing ones to be removed, and individual pillars to be versioned — all without modifying the platform core.

### Configurable over Hardcoded

Weights, rules, thresholds, and bonuses are configuration, not code. Organizations configure evaluation rules while reusing the same audit engine. Competitions become configurations; engineering audits become reusable plugins.

### Deferred Architecture

Heimdall intentionally favors architectural simplicity over speculative extensibility. Features are introduced only when they solve demonstrated engineering problems. The platform avoids premature abstraction in areas where concrete usage patterns have not yet emerged.

Examples of deliberately deferred capabilities:

| Capability | Why Deferred | Trigger for Reconsideration |
|------------|-------------|----------------------------|
| Event-driven communication | Synchronous pipeline is simpler, debuggable, and sufficient for single-machine execution | Distributed execution across multiple hosts |
| Persistent database | Session JSON serialization achieves history and replay with zero dependencies | Multi-user web UI or long-running server mode |
| Cross-run caching | Premature optimization; no usage data to inform cache design | Repeated CI runs on identical repositories |
| Distributed execution | Single-machine pipeline is adequate for competition-scale workloads | Repository count exceeds 100 per run or audit duration exceeds platform limits |
| Repository indexing | Full-text search across repositories is not required for per-repo audit scoring | Large-scale repository browsing or trend analysis features |
| Real-time streaming | CLI progress display is sufficient; real-time results add protocol complexity | WebSocket-based dashboard or live competition display |

These capabilities remain part of the long-term roadmap but are intentionally excluded from the MVP architecture. Deferring them keeps the core platform lean, testable, and focused on its primary mission: deterministic engineering audit.

---

## Values

| Value | Manifestation |
|-------|---------------|
| **Transparency** | Every report answers five questions: What was evaluated? How? What evidence was collected? Why was this score assigned? How can the repository improve? |
| **Fairness** | All repositories are evaluated by the same rules regardless of source (Git, ZIP, folder). Git metadata is informational only — core scores never depend on commit history. |
| **Determinism** | Identical inputs produce identical outputs. No randomness, no reviewer bias, no temporal variance in core scoring. |
| **Extensibility** | The platform is a long-term engineering framework. Future domains (accessibility, API contracts, container security, IaC, LLM evaluation) must be addable without architectural changes. |
| **Simplicity** | Each phase has one responsibility. No phase performs work belonging to another phase. The pipeline is linear, observable, and debuggable. |

---

## Trade-offs

### Python over Rust / Go

| Dimension | Decision | Rationale |
|-----------|----------|-----------|
| Language | Python 3.12+ | Nearly every engineering analysis library already exists (GitPython, pytest, coverage, bandit, radon, numpy, scipy, pandas). Rust/Go would require rebuilding tooling. |
| Ecosystem speed | Sacrificed | Python is not the fastest language, but the audit pipeline is I/O-bound, not CPU-bound. Optimization happens at the architecture level, not the language level. |
| Package manager | uv | Faster than pip, reliable locking, simple. |

### Robust Z-score over Standard Deviation

| Dimension | Decision | Rationale |
|-----------|----------|-----------|
| Outlier detection | Median Absolute Deviation (MAD) + Robust Z-score | With small samples (e.g., 5 teams), standard deviation becomes unstable. MAD-based robust Z-score provides stable relative scoring even with few data points. |
| Bonus function | `clamp(0.10 × tanh(RobustZ), -10%, +10%)` | Smooth, continuous, no sudden jumps. Small performance differences produce negligible bonus; exceptional performance receives bounded reward. |

### Plugin Isolation over Direct Integration

| Concern | Decision | Rationale |
|---------|----------|-----------|
| Plugin communication | None — plugins never communicate directly | Prevents cross-plugin coupling. A security plugin failure never affects the documentation plugin. Each plugin executes in isolation. |
| Scoring access | Plugins have no access to scoring logic | Plugins produce `AuditResult` only. Scoring is a separate engine. This prevents audit logic from being influenced by scoring concerns. |

### Absolute + Relative Scoring Separation

| Dimension | Decision | Rationale |
|-----------|----------|-----------|
| Absolute score | Independent of competitors | Answers "How good is this repository?" regardless of who else participates. |
| Relative score | Computed after all audits complete | Answers "How exceptional is this repository compared with the competition?" Exists only as a bounded statistical bonus. |
| Separation | Always maintained | Prevents competition concerns from contaminating engineering audit quality. The platform can produce standalone engineering reports without any ranking logic. |
