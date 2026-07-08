# 06-02 Documentation Audit

**Phase:** Engineering Audit → Documentation

---

## Purpose

Evaluate repository documentation completeness, structural correctness, and link integrity. Documentation is scored on presence of required files, internal and external link validity, and coverage of essential topics.

---

## Audit Scope

| Document | Required? | Detection |
|---|---|---|
| README (`README.md`, `README.rst`, `README`) | Required | Root-level match (case-insensitive) |
| Architecture (`ARCHITECTURE.md`, `docs/architecture.md`) | Recommended | Glob match |
| Installation (`INSTALL.md`, `docs/installation.md`) | Recommended | Glob match |
| Training (`TRAINING.md`, `docs/training.md`) | Conditional | Required if MLOps capabilities detected |
| Inference (`INFERENCE.md`, `docs/inference.md`) | Conditional | Required if prediction entry point exists |
| API (`API.md`, `docs/api.md`, `openapi.yaml`, `swagger.json`) | Recommended | Glob match |
| License (`LICENSE`, `LICENSE.md`, `LICENSE.txt`) | Required | Root-level match (case-insensitive) |
| Contributing (`CONTRIBUTING.md`, `docs/contributing.md`) | Recommended | Glob match |

**Broken links:** All Markdown files are scanned for `[text](url)` patterns. Internal links are resolved against the workspace file tree. External links are validated by HTTP HEAD request (online mode only; offline mode reports them as unchecked).

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Required document checklist | `{"README": bool, "LICENSE": bool, ...}` | File existence per glob |
| Recommended document checklist | `{"ARCHITECTURE": bool, ...}` | File existence per glob |
| Total document count | `int` | Count of all documentation files |
| Missing required documents | `string[]` | Required docs not found |
| Broken internal links | `{"file": str, "link": str, "line": int}[]` | Markdown link parse + file resolution |
| Broken external links | `{"file": str, "link": str, "status": int}[]` | HTTP HEAD (online) or `"unchecked"` (offline) |
| Total links checked | `int` | Aggregate count |
| Valid internal links | `int` | Links resolved to existing files |
| README sections detected | `string[]` | Heading extraction from README |

Evidence is written to `evidence/documentation.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Required documents exist | 40% | All required = full, each missing → −8% per doc |
| Recommended documents | 20% | Pro-rata of found / expected recommended docs |
| Internal link integrity | 20% | `(valid / total_internal) × 20` |
| External link integrity | 10% | `(valid / total_external) × 10` (online) or 0 (offline note) |
| README section depth | 10% | ≥3 sections = full, 1–2 = half, 0 = zero |

**Penalties:**

| Finding | Deduction |
|---|---|
| Empty README (≤10 tokens) | −15% of document score |
| README contains placeholder text (`TODO`, `FIXME`, `Coming Soon`) | −5% per occurrence, capped at −15% |
| License file is not OSI-approved | −10% |

**Score range:** 0–100 per documentation pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | Determines conditional document expectations |
| Workspace file tree | Internal link resolution |
| `requests` / `urllib` | External link HEAD requests (online mode) |
| `re` | Markdown link extraction |
| `markdown-it` or `mistune` (optional) | Structured Markdown parsing |

**Online mode** requires network access for external link validation. Offline mode skips external validation and notes it in the evidence.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Documentation plugin** | Executes audit rules, collects evidence |
| **Discovery** | Provides language capabilities for conditional document expectations |
| **Workspace** | Provides file tree for document existence checks and link resolution |
| **Report Generator** | Consumes evidence for output formatting |

---

## Component Interactions

The Documentation plugin reads the workspace file tree and parses Markdown files. It queries Discovery capabilities to determine conditional expectations (e.g., TRAINING.md required only if MLOps capabilities detected). No other plugin is consulted. The plugin produces evidence consumed by the Scoring Engine and Report Generator.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| File existence results | Documentation plugin (memory) | Scoring Engine, Report Generator |
| Link validation results | Documentation plugin (memory) | Scoring Engine, Report Generator |
| README section analysis | Documentation plugin (memory) | Report Generator (recommendations) |
| Conditional expectations | Discovery (capability map) | Documentation plugin |
