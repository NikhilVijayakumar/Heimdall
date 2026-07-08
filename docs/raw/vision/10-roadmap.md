# 10: Roadmap

## Vision

Heimdall will become a universal engineering evaluation platform. Instead of building repository-specific scoring scripts for each competition, organizations configure evaluation rules while reusing the same audit engine. Competitions become configurations. Engineering audits become reusable plugins. Reports become standardized. Scoring becomes reproducible. Engineering quality becomes measurable.

---

## Problem

Technical competitions today evaluate repositories through committee review. This produces subjective, inconsistent, and non-reproducible scores. Hidden engineering debt goes undetected. Scores lack supporting evidence, leaving repository owners unable to improve.

---

## Solution

Heimdall replaces subjective review with automated, pillar-based engineering audits. Each repository is evaluated across seven independent engineering domains. Every score is backed by collected evidence. Competition scoring is a configuration, not a separate system.

---

## Target Audience

- Technical competition organizers seeking fair, reproducible scoring
- Engineering teams conducting internal code quality reviews
- Academic institutions grading student projects
- Hackathon organizers evaluating time-constrained submissions
- Organizations monitoring engineering health across projects

---

## Current State

Heimdall is an automated engineering sentinel — a platform for evaluating software repositories using objective, reproducible, evidence-driven analysis.

The core architecture is defined:

- Repository adapters (Git, ZIP, folder)
- Audit pipeline with plugin isolation
- Absolute scoring per pillar
- Statistical grading with Robust Z-score
- Relative bonus with bounded tanh formula
- Multi-format report generation (Markdown, HTML, JSON, CSV)
- Competition scoring as a configuration, not a separate system

## Short-Term (Next 3 Months)

### CI/CD Integration

| Integration | Status | Priority |
|-------------|--------|----------|
| GitHub Actions — run audit on PR / push | Planned | High |
| GitLab CI — merge request integration | Planned | High |
| Azure DevOps — pipeline task | Planned | Medium |
| Jenkins — freestyle / pipeline plugin | Planned | Medium |

Each integration follows the same pattern:

1. Receive repository URL (and optional credentials).
2. Run Heimdall audit.
3. Post report as CI artifact.
4. Optionally block PR if technical score below threshold.

### External Tool Imports

| Tool | Purpose | Priority |
|------|---------|----------|
| SonarQube | Import existing static analysis | Medium |
| SARIF | Import/export structured findings | Medium |

### Quality of Life

| Feature | Priority |
|---------|----------|
| Badge generation (shield.io style) — `technical_score` → SVG | Medium |
| Parallel audit execution (per-plugin) | Medium |
| Audit caching (skip re-run if workspace unchanged) | Low |

## Medium-Term (3–9 Months)

### Trend Analysis

Track engineering quality over time across multiple audit runs.

- Store historical `AuditResult` snapshots
- Per-pillar trend charts
- Detect regressions and improvements
- Alert when score drops below threshold

### Historical Comparisons

Compare current audit against previous runs.

- Diff view: what changed between audit v1 and v2
- Which rules regressed
- Which recommendations were resolved
- Evidence delta

### Multi-Competition Support

Run multiple competition configurations against the same audit results.

- Different weight sets
- Different bonus caps
- Different pillar selection
- A/B comparison of scoring rules

## Long-Term (9+ Months)

### New Audit Modules

| Module | Domain | Description |
|--------|--------|-------------|
| Accessibility | Web | WCAG compliance checks, a11y audit |
| API Contracts | Backend | OpenAPI/Swagger validation, contract testing |
| Container Security | Infra | Trivy, Docker scan, image hardening |
| Infrastructure as Code | IaC | Terraform lint, Pulumi analysis, CloudFormation validation |
| Cloud Readiness | Cloud | Cost analysis, region config, HA setup |
| Performance Profiling | Runtime | Profiling flamegraphs, hot spots, memory leaks |
| Architecture Validation | Design | Layering violations, circular deps, pattern enforcement |
| LLM Evaluation | AI | Output quality, hallucination rate, prompt injection resistance |
| Prompt Engineering | AI | Prompt structure, token efficiency, versioning |
| AI Safety | AI | Guardrails, content filters, bias detection |
| Model Explainability | AI | SHAP/LIME integration, feature attribution, interpretability |
| Reproducibility | Research | Random seed tracking, deterministic builds, dependency pinning |

Each module ships as a plugin. No platform changes required.

### Platform Features

| Feature | Description |
|---------|-------------|
| PDF report generation | Formal print-ready reports (via WeasyPrint or Playwright) |
| Web dashboard | Historical views, multi-team comparison UI |
| API server | REST API for remote audit triggering |
| Federation | Compare teams across competitions |
| Plugin marketplace | Community plugin registry |

## Non-Goals (Intentionally Excluded)

| Feature | Reasoning |
|---------|-----------|
| Real-time monitoring | Heimdall is an audit tool, not a monitoring system |
| Deployment pipeline | CI integrations trigger audits, Heimdall does not deploy |
| Source code hosting | No repository hosting, only analysis |
| Secrets management | Audits detect secrets, do not store or rotate them |
| Manual review workflow | Evidence is automated; human review is out of scope |

## How to Contribute

1. Pick an item from this roadmap.
2. Open an issue describing the proposed change.
3. Implement as a plugin (for audit modules) or as a platform extension.
4. Submit with tests and example output.

The plugin system ensures most new capabilities ship without modifying core platform code.

## Summary

Heimdall's roadmap prioritizes depth over breadth:

1. Core audit quality first (short-term).
2. Historical intelligence second (medium-term).
3. New audit domains third (long-term).

CI integrations come early because they make Heimdall useful immediately. Trend analysis comes next because it makes Heimdall valuable continuously. New audit modules come last because they depend on a stable, proven platform.
