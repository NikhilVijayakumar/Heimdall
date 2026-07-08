# Build Standards

## Title

Build Standards — Heimdall TAP

---

## System Overview

Heimdall follows a `src`-layout Python package managed by `uv` with `setuptools` as build backend. Code is formatted by `ruff` with 100-char line length, type-checked by `mypy` in strict mode, and tested by `pytest` with 85% coverage target. CI runs on GitHub Actions across Windows, macOS, and Linux.

---

## Purpose

Define the package structure, code style, linting, type-checking, build tooling, and CI/CD conventions for the Heimdall TAP project. Every contributor should produce code that is consistent, typed, linted, and testable without reference to personal preference.

## Package Structure

The project follows the `src` layout with `pyproject.toml` as the single configuration file.

```
heimdall/                     # Project root
├── pyproject.toml            # Dependencies, tool config, metadata
├── uv.lock                   # Deterministic dependency lockfile
├── src/
│   └── heimdall/             # Package root
│       ├── __init__.py
│       ├── __about__.py      # Version (single source of truth)
│       ├── cli/              # Typer CLI entrypoints
│       ├── adapters/         # Repository adapters (git, zip, folder)
│       ├── workspace/        # Workspace management
│       ├── audit/            # Audit pipeline and plugin API
│       ├── scoring/          # Absolute scoring, statistics, normalization, ranking
│       ├── reports/          # Report generators (markdown, html, json, csv)
│       ├── plugins/          # Plugin registry and loader
│       ├── models/           # Pydantic data models
│       ├── config/           # Configuration loading
│       └── assets/           # Bundled templates, schemas
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/             # Sample repositories for test
├── docs/
│   └── ...
├── scripts/                  # Dev/maintenance scripts (not shipped)
└── .github/
    └── workflows/            # CI/CD pipelines
```

**Rules:**
- Every Python module belongs under `src/heimdall/`. No top-level `.py` files except `pyproject.toml`.
- Test files mirror the `src` tree under `tests/`. A module at `src/heimdall/audit/pipeline.py` has tests at `tests/unit/audit/test_pipeline.py`.
- Fixtures live in the closest `conftest.py`, not in a global directory. Shared fixtures may live in `tests/unit/conftest.py` or `tests/integration/conftest.py`.
- `__about__.py` is the sole version authority; read via `importlib.metadata` or `__version__`.

## Code Standards

### Style Guide

- **Formatter:** `ruff format` with line length 100. No exceptions.
- **Naming:** `snake_case` for functions, variables, modules. `PascalCase` for classes and type aliases. `UPPER_CASE` for constants. Private members prefixed with single underscore.
- **Imports:** Grouped by stdlib, third-party, then local; sorted via `ruff check --select I`.
- **Comments:** Avoided in production code unless explaining a non-obvious tradeoff. No "doc-comment noise" (e.g., `# This function does X` when the signature and name already convey meaning). Module-level docstrings only for public API modules.
- **Line length:** 100 characters. No trailing whitespace. One blank line between top-level definitions, two between classes.
- **String quotes:** Double quotes (`"`) for all strings. Single quotes only when the string contains a double quote.

### Type Annotations

- Every public function and method must have type annotations on all parameters and return types.
- Private helper functions should also have annotations; `Any` is acceptable only for genuinely dynamic types (e.g., plugin `execute()` return).
- Use `from __future__ import annotations` at the top of every module to enable PEP 604 union syntax (`str | int` instead of `Optional[Union[str, int]]`).
- `TypedDict` for loosely structured dictionaries. `dataclass` or Pydantic `BaseModel` for structured data.
- Avoid `# type: ignore` unless unavoidable; when used, annotate the specific error code and reason.

### Error Handling

- Domain-specific exceptions inherit from a base `HeimdallError` defined in `heimdall.exceptions`.
- Never catch bare `Exception` or `BaseException`. Always specify the exception type.
- CLI commands catch known errors at the top level and display user-facing messages via `rich`. Unexpected errors propagate and produce a traceback for debugging.
- Validate external input (user config, repository contents) early with Pydantic models. Fail fast, fail clearly.

### Logging

- Use the `logging` stdlib module; never `print()`.
- Loggers named per module: `logging.getLogger(__name__)`.
- Levels: DEBUG for detailed diagnostic info, INFO for audit progress, WARNING for recoverable issues, ERROR for failures that stop a single audit, CRITICAL for platform-level failures.
- Structured log records preferred; JSON-format logging for CI environments.

## Linting

**Tool:** `ruff` (replaces flake8, isort, pycodestyle, pyflakes).

**Configuration in `pyproject.toml`:**

| Rule Set | Purpose |
|---|---|
| `F` | Pyflakes errors (undefined names, unused imports) |
| `E`, `W` | Pycodestyle violations |
| `I` | Import sorting |
| `N` | PEP 8 naming conventions |
| `D` | pydocstyle (selected rules only; no blanket D100-D107) |
| `UP` | Pyupgrade checks (Python 3.12+ idioms) |
| `B` | flake8-bugbear (potential bugs) |
| `SIM` | flake8-simplify (simplifiable expressions) |
| `ARG` | Unused function arguments |
| `RUF` | Ruff-specific rules (e.g., RUF100 for unused `# noqa`) |

**Commands:**
```bash
ruff check src/ tests/          # Lint all source and test files
ruff check src/ tests/ --fix    # Auto-fix safe violations
ruff format src/ tests/         # Format all files
```

**Pre-commit hook (optional but recommended):**
```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.7.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
```

## Type Checking

**Tool:** `pyright` (Pylance/Pyright) or `mypy`.

**Goal:** `--strict` mode for all production code. `--strict` disabled for tests where dynamic fixtures make strict typing impractical.

**Configuration in `pyproject.toml` (mypy):**

```toml
[tool.mypy]
strict = true
python_version = "3.12"
warn_unused_configs = true
disallow_any_unimported = true
disallow_any_expr = true
disallow_any_decorated = true
disallow_any_explicit = true
no_implicit_optional = true
warn_redundant_casts = true
warn_return_any = true
warn_unreachable = true
```

**Exceptions:**
- Test files (`tests/`) — mypy not enforced.
- Plugin interface stubs (`plugins/*.pyi`) — relaxed where dynamic dispatch is required.
- Scripts in `scripts/` — not type-checked.

**Command:**
```bash
mypy src/         # Type-check production code
mypy src/ --strict  # Explicit strict mode
```

## Build Tooling

**Build backend:** `setuptools` with `pyproject.toml`.

**Configuration in `pyproject.toml`:**

```toml
[build-system]
requires = ["setuptools>=75.0", "setuptools-scm"]
build-backend = "setuptools.build_meta"

[project]
name = "heimdall"
dynamic = ["version"]
requires-python = ">=3.12"

[tool.setuptools_scm]
```

**Version management:** `setuptools-scm` derives version from Git tags. Tag `v0.1.0` produces package version `0.1.0`. No `VERSION` file or manual version bumps.

**Dependencies managed via:** `uv add`, `uv remove`, `uv sync`. Direct edits to `pyproject.toml` only for structural changes (build system, tool config).

**Build commands:**

```bash
uv build                  # Build sdist and wheel
uv sync                   # Sync environment from lockfile
uv lock                   # Regenerate lockfile after dependency changes
```

**Package entry point (CLI):**

```toml
[project.scripts]
heimdall = "heimdall.cli:app"
```

## CI/CD Approach

**Platform:** GitHub Actions.

**Pipeline triggers:**
- Pull requests to `main`, `develop` — lint, type-check, test.
- Push to `main` — lint, type-check, test, build package.
- Tag `v*` — publish release to GitHub Releases (and optionally PyPI).

**CI workflow steps:**

1. Checkout repository.
2. Install `uv` (using `astral-sh/setup-uv`).
3. `uv sync --frozen` — install locked dependencies.
4. `ruff check src/` — lint check.
5. `mypy src/` — type check.
6. `uv run pytest tests/` — run all tests.
7. `uv build` — build sdist and wheel.
8. (On tag) Upload to GitHub Releases.

**Matrix strategy:**
- OS: `windows-latest`, `ubuntu-latest`, `macos-latest`.
- Python: `3.12`, `3.13` (latest supported).
- Fail fast: `false` — detect OS-specific issues in a single run.

**Environment variables:**
```yaml
env:
  PYTHONUNBUFFERED: "1"
  UV_SYSTEM_PYTHON: "true"
```

**Caching:**
- `uv` cache persisted between runs (`.cache/uv`).
- Python interpreter not cached; re-installed per run for correctness.

## Pre-Commit and Automation

Optional pre-commit hooks (not enforced, not required):

- `ruff check --fix`
- `ruff-format`
- `check-yaml`
- `end-of-file-fixer`
- `trailing-whitespace`

No commit hooks that run type-checking or tests (too slow for interactive workflow). CI enforces those gates.

---

## Engineering Principles

The build standards above are derived from Heimdall's core engineering principles: offline-first builds, deterministic dependency resolution, strict typing, and lint-driven code quality. These principles are detailed in `docs/raw/philosophy/02-philosophy.md`.

---

## Technology Selection

The technology stack that these build standards support:

- **Language:** Python 3.12+ — ecosystem depth, cross-platform, fast enough for batch audit workloads
- **Package manager:** uv — deterministic locking, fast resolution
- **CLI:** Typer — zero-boilerplate CLI from type annotations
- **Data models:** Pydantic v2 — validation, serialization, strict typing
- **Statistics:** NumPy, SciPy — robust statistical computation
- **Git:** GitPython, dulwich — Git access without shelling out

Full rationale for each choice is documented in `docs/raw/engineering/05-01-technology-selection.md`.

---

## Testing Standards

Tests are organized as unit, integration, and smoke tests under the `tests/` directory. All tests run offline without network access. Target coverage is 85%. The test framework is `pytest` with plugins for coverage, mocking, timeouts, and parallel execution.

Full testing standards are documented in `docs/raw/engineering/05-03-testing-standards.md`.

---

## Build Standards

This document defines Heimdall's build standards: `ruff` for formatting and linting, `mypy` for strict type checking, `uv` for deterministic dependency management, `setuptools` with `pyproject.toml` for build configuration, and GitHub Actions for CI across three OS platforms.

---

## Integration Contract

| Interface | Provider | Consumer | Contract |
|-----------|----------|----------|----------|
| Code formatting | `ruff format` | Developer / CI | Ruff 100-char line length, no exceptions |
| Linting | `ruff check` | Developer / CI | Ruff rule sets F, E, W, I, N, D, UP, B, SIM, ARG, RUF |
| Type checking | `mypy --strict` | Developer / CI | Strict mode for `src/`, relaxed for `tests/` |
| Build | `uv build` | CI / Release | sdist + wheel via setuptools |
| Version | `setuptools-scm` | Build | Derived from Git tags automatically |
