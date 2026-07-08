# Testing Standards

## Title

Testing Standards — Heimdall TAP

---

## System Overview

Heimdall uses `pytest` as its sole test framework with plugins for coverage (`pytest-cov`), parallel execution (`pytest-xdist`), mocking (`pytest-mock`), timeouts (`pytest-timeout`), and test ordering (`pytest-randomly`). Tests are organized as unit, integration, and smoke tests, all runnable offline without network access.

---

## Integration Contract

| Interface | Provider | Consumer | Contract |
|-----------|----------|----------|----------|
| Plugin unit tests | Test suite | Developer | `Workspace` fixture + `AuditPlugin` → `AuditResult` |
| Adapter integration | Test suite | Developer | Repository fixture → `Workspace` |
| CLI smoke test | Test suite | CI pipeline | `CliRunner.invoke()` → exit code + stdout |
| Coverage measurement | `pytest-cov` | CI gate | `--cov=src/heimdall/ --cov-fail-under=85` |

---

## Build Standards

Build tooling uses `pyproject.toml` with `setuptools`, versioning via `setuptools-scm`, dependency management via `uv`, linting via `ruff`, and type-checking via `mypy`. CI runs lint → type-check → test → build sequentially across OS matrix. Full standards in `docs/raw/engineering/05-02-build-standards.md`.

## Testing Standards

### Framework

**pytest** is the sole test framework. `unittest.TestCase` is not used.

**Required plugins (bundled in `pyproject.toml`):**

| Plugin | Purpose |
|---|---|
| `pytest` | Core framework |
| `pytest-cov` | Coverage measurement |
| `pytest-xdist` | Parallel test execution (`-n auto`) |
| `pytest-mock` | Built-in `mocker` fixture for monkey-patching |
| `pytest-timeout` | Fail tests exceeding a time budget |
| `pytest-randomly` | Randomize test order to detect hidden dependencies |

**Configuration in `pyproject.toml`:**

```toml
[tool.pytest.ini_options]
minversion = "8.0"
testpaths = ["tests"]
python_files = ["test_*.py"]
addopts = [
    "-ra",              # Show summary for all failures/errors/skips
    "--strict-config",  # Fail on unknown pytest.ini keys
    "--strict-markers", # Fail on unknown markers
    "--tb=short",       # Short tracebacks
    "-q",               # Quiet output (CI mode)
]
filterwarnings = ["error"]  # Turn warnings into errors
```

### Test Types

#### Unit Tests

**Scope:** Test a single function, method, or class in isolation. All external dependencies (filesystem, subprocess, network) are mocked.

**Target:** 100% of public functions and methods in `src/heimdall/` have at least one unit test covering the normal path. Error-handling branches must have separate tests.

**Characteristics:**
- No network access.
- No real filesystem writes outside a `tmp_path` fixture.
- No subprocess calls unless the function under test manages subprocesses (and even then, mock the subprocess).
- Fast — complete in <50 ms per test.

**Naming convention:** `tests/unit/<module_path>/test_<name>.py`.

**Example:**

```python
# tests/unit/config/test_loader.py

from heimdall.config.loader import load_config


def test_load_config_returns_model():
    config = load_config("tests/fixtures/config/valid.yaml")
    assert config.competition.name == "test-competition"
```

#### Integration Tests

**Scope:** Test a module's interaction with real filesystem, real subprocess calls (but local only), and real Pydantic serialization. No network calls. No Docker.

**Target:** Every audit plugin, scoring pipeline stage, and report generator has at least one integration test.

**Characteristics:**
- Use `tmp_path` for real file I/O.
- May invoke `git` on a pre-seeded test repository in `tests/fixtures/`.
- May extract a real `.zip` file from `tests/fixtures/`.
- No mocking of the module under test's own dependencies (mocked only for external services that would require network).
- Complete in <5 seconds per test.

**Naming convention:** `tests/integration/test_<name>.py` or `tests/integration/<module_path>/test_<name>.py`.

**Example:**

```python
# tests/integration/test_zip_adapter.py

from heimdall.adapters.zip import ZipRepository


def test_prepare_creates_workspace(tmp_path):
    adapter = ZipRepository("tests/fixtures/repos/sample.zip")
    workspace = adapter.prepare(tmp_path)
    assert (workspace / "README.md").exists()
    assert workspace.is_dir()
```

#### Smoke Tests

**Scope:** End-to-end tests that run the full CLI pipeline against a minimal fixture repository. Validates that all components wire together correctly.

**Target:** One smoke test per major CLI command (`heimdall run`, `heimdall score`, `heimdall report`, `heimdall compare`).

**Characteristics:**
- Run against a deliberately small fixture repository (a few files, one dependency, one test).
- Invoke the CLI via `Typer.testing.CliRunner`.
- Assert exit code 0 and expected output lines in stdout/stderr.
- Complete in <30 seconds per test.

**Naming convention:** `tests/integration/test_cli_smoke.py`.

**Example:**

```python
# tests/integration/test_cli_smoke.py

from typer.testing import CliRunner
from heimdall.cli import app

runner = CliRunner()


def test_run_audit_on_minimal_repo():
    result = runner.invoke(app, ["run", "tests/fixtures/repos/minimal/"])
    assert result.exit_code == 0
    assert "Audit complete" in result.stdout
```

### Coverage Requirements

**Target:** 85% line coverage for `src/heimdall/`.

**Measured by:** `pytest-cov` with `--cov=src/heimdall/`.

**Configuration:**

```toml
[tool.coverage.run]
source = ["src/heimdall"]
omit = ["*/__about__.py", "*/__init__.py", "*/_version.py"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "if __name__ == .__main__.:",
    "raise NotImplementedError",
    "if TYPE_CHECKING:",
]
```

**Rules:**
- Every PR must not reduce total coverage.
- New code must have ≥85% coverage. Exceptions require explicit reasoning in the PR description.
- Lines that cannot be tested (e.g., `if sys.platform == "win32"` branches that require a non-Windows OS) are excluded via `pragma: no cover` with a comment explaining why.

### Test Organization

```
tests/
├── conftest.py             # Root fixtures (shared across all test types)
├── unit/
│   ├── conftest.py         # Unit-test-specific fixtures
│   ├── adapters/
│   │   ├── test_git.py
│   │   ├── test_zip.py
│   │   └── test_folder.py
│   ├── audit/
│   │   ├── test_pipeline.py
│   │   └── test_plugin_api.py
│   ├── scoring/
│   │   ├── test_absolute.py
│   │   ├── test_statistics.py
│   │   └── test_normalization.py
│   ├── reports/
│   │   ├── test_markdown.py
│   │   ├── test_html.py
│   │   ├── test_json.py
│   │   └── test_csv.py
│   ├── config/
│   │   └── test_loader.py
│   └── models/
│       └── test_evidence.py
├── integration/
│   ├── conftest.py         # Integration-test-specific fixtures
│   ├── test_zip_adapter.py
│   ├── test_audit_pipeline.py
│   ├── test_scoring_engine.py
│   ├── test_report_generator.py
│   └── test_cli_smoke.py
└── fixtures/
    ├── repos/
    │   ├── minimal/        # Small Python project with one test
    │   ├── sample.zip      # Pre-built archive
    │   └── git-repo/       # Pre-seeded git repository
    ├── config/
    │   ├── valid.yaml
    │   └── invalid.yaml
    └── templates/
        └── report.md.j2    # Sample Jinja2 template
```

**Fixtures in `conftest.py` follow these conventions:**

```python
# tests/conftest.py

import pytest


@pytest.fixture
def sample_repo_path():
    """Return the path to a minimal fixture repository."""
    return Path(__file__).parent / "fixtures" / "repos" / "minimal"
```

**Marker conventions (defined in `pyproject.toml`):**

```toml
[tool.pytest.ini_options]
markers = [
    "slow: tests that take >5 seconds to run",
    "smoke: end-to-end smoke tests",
    "online: tests that require network access (must opt in)",
    "docker: tests that require Docker (must opt in)",
]
```

Run smoke and slow tests explicitly:
```bash
pytest -m smoke             # Smoke tests only
pytest -m "not slow"        # Quick check during development
```

### Offline Testing Approach

The project commits to offline-first development and testing.

**Rules:**

1. **No network access in tests.** Tests that require network must be marked `@pytest.mark.online` and are skipped by default. Run explicitly with `pytest -m online`.

2. **Fixture repositories are committed to the repository.** Every test uses a pre-built fixture (directory, `.zip` file, or pre-seeded `.git` directory) under `tests/fixtures/`. No test downloads a repository from GitHub.

3. **Mock external APIs.** If a module queries an external API (e.g., dependency vulnerability feed), the test mocks that call. The mock returns a static response that exercises the same code paths.

4. **No Docker dependency in unit or integration tests.** Docker-dependent tests are marked `@pytest.mark.docker` and run in a separate CI job.

5. **`uv sync --frozen` before testing.** Tests always use the locked environment. No implicit dependency resolution.

6. **`tmp_path` for all file output.** Tests never write outside `tmp_path`. No hardcoded temp directories.

7. **Timeouts on every test.** Default timeout: 30 seconds per test (pytest-timeout). Slow tests use `@pytest.mark.timeout(120)`.

**CI test execution:**

```bash
# Default (no network, no Docker)
uv run pytest tests/ -m "not online and not docker"

# Full suite (including online and Docker tests)
uv run pytest tests/
```

This ensures that every contributor can run the default test suite in an air-gapped environment and get a passing result.

---

## Engineering Principles

The testing standards above follow Heimdall's engineering principles: offline-first (no network in tests), deterministic (locked environments), isolation (test types separated, mocks for external services). Covered in `docs/raw/philosophy/02-philosophy.md`.

---

## Technology Selection

The testing stack uses `pytest` (framework), `pytest-cov` (coverage), `pytest-xdist` (parallel), `pytest-mock` (mocking), `pytest-timeout` (timeout enforcement), and `pytest-randomly` (order randomization). Full technology rationale in `docs/raw/engineering/05-01-technology-selection.md`.