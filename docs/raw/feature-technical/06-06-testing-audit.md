# 06-06 Testing Audit

**Phase:** Engineering Audit → Testing

---

## Purpose

Evaluate the repository's test suite quality, coverage, and test selection hygiene. The audit distinguishes between unit tests, integration tests, and smoke tests, and identifies skipped or disabled tests as potential quality concerns.

---

## Audit Scope

| Category | Checks |
|---|---|
| pytest detection | `pytest` in dependencies, `conftest.py`, `pytest.ini`, `pyproject.toml` `[tool.pytest.ini_options]` |
| Test runner presence | Scripts (`pytest`, `unittest`, `nose`, `tox`, `nox`, `Makefile` with `test` target) |
| Coverage tool detection | `.coveragerc`, `coverage` in deps, `pyproject.toml` `[tool.coverage]` |
| Coverage measurement | Run `coverage run -m pytest` and collect line/branch coverage percentage |
| Smoke tests | Files named `test_smoke*`, `smoke_test*`, or tests with `smoke` marker |
| Integration tests | Tests in `tests/integration/` or marked `integration` |
| Unit tests | Tests in `tests/unit/` or marked `unit` (default: all tests not otherwise classified) |
| Skipped tests | Tests decorated with `@pytest.mark.skip`, `@unittest.skip`, or conditionally skipped (`skipif`) |
| Test execution results | Pass / fail / error / xfail counts |
| Test duration | Total wall-clock time, slowest test |

**Exclusions:** Non-Python testing frameworks are detected but not executed. Only pytest-based test suites are run and measured for coverage.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Test framework detected | `str` or `null` | Discovery |
| Coverage tool detected | `bool` | Discovery |
| Line coverage | `float` (%) | `coverage.json` report |
| Branch coverage | `float` (%) | `coverage.json` report |
| Total tests | `int` | Pytest collection count |
| Passed / failed / errored | `int` each | Pytest result |
| Skipped tests | `{"count": int, "reasons": string[]}` | Pytest skip collection |
| Smoke test count | `int` | Filename / marker matching |
| Integration test count | `int` | Directory / marker matching |
| Unit test count | `int` | Fallthrough classification |
| Test duration | `float` (seconds) | Wall-clock measurement |
| Slowest test | `{"name": str, "duration": float}` | Pytest duration report |
| Test collection failures | `string[]` | Import errors during collection |

Evidence is written to `evidence/testing.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Tests exist (≥1 discovered) | 10% | Any test = full |
| Line coverage percentage | 30% | `(coverage / target) × 30`, capped. Target: 80% default |
| Branch coverage percentage | 15% | `(branch_cov / target) × 15`, capped. Target: 60% default |
| Test pass rate | 25% | `(passed / total_run) × 25`. Zero if collection failed |
| Skipped test ratio ≤ 10% | 10% | `≤10%` = full; each percent over = −1% |
| Has smoke tests | 5% | ≥1 smoke test = full |
| Has integration tests | 5% | ≥1 integration test = full |

**Penalties:**

| Finding | Deduction |
|---|---|
| Test collection fails (import error) | −20% and tests not run |
| No test files found | Pillar score = 0 |
| Coverage tool absent | Coverage criteria scored as 0 |
| Skipped tests without documented reason | −2% per undocumented skip |
| Test duration exceeds 5 minutes | −10% |

**Score range:** 0–100 per testing pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | `pytest`, `coverage` capability flags |
| `pytest` | Test collection and execution |
| `coverage` (via `coverage run`) | Line and branch coverage measurement |
| `pytest-json` or `pytest-junit` | Structured result output |

**Isolation:** Tests run inside the workspace environment. No network access unless explicitly configured. A timeout of 300 seconds is enforced per test execution.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Testing plugin** | Discovers test framework, runs tests, measures coverage |
| **Discovery** | Provides pytest, coverage capability flags |
| **Workspace** | Provides repository for test execution |
| **Coverage tool** | Measures line and branch coverage during test run |
| **Scoring Engine** | Applies weights for pass rate, coverage, test classification |

---

## Component Interactions

The Testing plugin first detects the test framework via Discovery capabilities. It then runs the test suite (pytest), collects JUnit-style results, and optionally runs coverage measurement. The plugin classifies tests as unit, integration, or smoke based on directory structure or markers. Results — including pass/fail counts, coverage percentages, and test classification — are returned as a single AuditResult.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Test framework detection | Testing plugin (memory) | Report Generator |
| Test execution results | Testing plugin (memory) | Scoring Engine |
| Coverage percentages | Coverage tool / Testing plugin | Scoring Engine |
| Test classification counts | Testing plugin (memory) | Scoring Engine, Report Generator |
| Slowest test identification | Testing plugin (memory) | Report Generator (recommendations) |
