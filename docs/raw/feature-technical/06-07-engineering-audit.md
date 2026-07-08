# 06-07 Engineering Audit

**Phase:** Engineering Audit → Engineering Quality

---

## Purpose

Evaluate internal code quality through static analysis metrics: complexity, maintainability, duplication, dead code, type coverage, and lint compliance. These metrics are language-agnostic where possible or Python-specific where depth is needed.

---

## Audit Scope

| Category | Checks |
|---|---|
| Cyclomatic complexity | Per-function complexity via `radon` (Python) or `lizard` (multi-language). Threshold: >10 flagged, >20 critical. |
| Dead code | Unused imports, unreachable branches, unused variables (`vulture` for Python). |
| Maintainability index | Per-module MI score via `radon`. Scale: 0–100. |
| Duplicated code | Line-level duplication detection via `pylint` duplicate checker or `simian` / `pmd-cpd` for multi-language. |
| Type hints | Ratio of annotated functions / total functions. Python `*.py` only. |
| Lint compliance | `pylint` score (0–10), `ruff` violations, `flake8` violations. |
| File-level metrics | Lines of code per file, comment ratio, blank line ratio. |

**Exclusions:** Generated code, vendored dependencies, minified files, and lock files are excluded from all metrics.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Complexity by function | `{"file": str, "function": str, "complexity": int}[]` | `radon cc` or `lizard` |
| High complexity count | `int` (≥10) | Threshold filter |
| Critical complexity count | `int` (≥20) | Threshold filter |
| Maintainability index per module | `{"file": str, "mi": float}[]` | `radon mi` |
| Dead code findings | `{"file": str, "line": int, "symbol": str}[]` | `vulture` |
| Duplicated lines | `int` (total) and `float` (%) | Dedup tool output |
| Type-annotated functions | `int` (annotated / total) | AST parse |
| Lint score | `float` (0–10) | `pylint` / `ruff` |
| Lint violations by severity | `{"convention": int, "refactor": int, "warning": int, "error": int}` | Lint output |
| Total source files | `int` | File count (excluded lists applied) |
| Total lines of code | `int` | SLOC count |
| Comment ratio | `float` (%) | `radon` or manual parse |

Evidence is written to `evidence/engineering.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Mean cyclomatic complexity ≤ 5 | 20% | ≤5 = full; ≤10 = half; >10 = zero |
| Maintainability index mean ≥ 65 | 20% | ≥65 = full; ≥50 = half; <50 = zero |
| Duplicated code < 5% | 15% | <5% = full; 5–15% = pro-rata; >15% = zero |
| Dead code count = 0 | 10% | 0 = full; each finding = −2% |
| Type hint ratio ≥ 50% | 15% | Pro-rata of annotated / total |
| Lint score ≥ 8.0 | 20% | `score / 10 × 20`, capped at 20 |

**Penalties:**

| Finding | Deduction |
|---|---|
| Any file with complexity > 50 | −5% per file, capped at −20% |
| Zero comment ratio (0% comments) | −5% |
| Lint score < 4.0 | −15% |

**Score range:** 0–100 per engineering pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | `python` flag gates Python-specific tools |
| `radon` | Cyclomatic complexity, maintainability index |
| `vulture` | Dead code detection (Python) |
| `lizard` | Multi-language complexity |
| `pylint` / `ruff` | Lint compliance |
| `ast` (stdlib) | Type hint ratio computation |
| `os` / `pathlib` | File traversal and exclusion filtering |

**Offline mode:** All tools run fully offline. No network is required.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Engineering plugin** | Runs static analysis tools and computes code quality metrics |
| **Discovery** | Provides python capability flag for Python-specific tools |
| **Workspace** | Provides source files for analysis |
| **radon** | Cyclomatic complexity and maintainability index |
| **vulture** | Dead code detection (Python) |
| **lizard** | Multi-language complexity analysis |
| **pylint / ruff** | Lint compliance scoring |
| **Scoring Engine** | Applies metric thresholds and computes pillar score |

---

## Component Interactions

The Engineering plugin invokes multiple static analysis tools (radon, vulture, lizard, pylint/ruff) against the workspace source files. Each tool runs independently and produces structured output that the plugin parses and aggregates. Tools are selected based on Discovery capabilities (e.g., Python tools only if Python detected). Results are consolidated into a single AuditResult with per-metric evidence.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Complexity by function | radon / Engineering plugin | Scoring Engine |
| Maintainability index | radon / Engineering plugin | Scoring Engine |
| Dead code findings | vulture / Engineering plugin | Scoring Engine, Report Generator |
| Duplicated lines | Dedup tool / Engineering plugin | Scoring Engine |
| Type hint ratio | AST parse / Engineering plugin | Scoring Engine |
| Lint score | pylint/ruff / Engineering plugin | Scoring Engine |
