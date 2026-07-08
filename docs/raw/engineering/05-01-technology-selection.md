# Technology Selection

## Title

Technology Selection — Heimdall TAP

---

## System Overview

Heimdall is built on Python 3.12+ with a plugin-based audit pipeline, Pydantic-validated data models, YAML configuration, and deterministic dependency management via uv. Technology choices prioritize offline-first operation, cross-platform compatibility, and ecosystem depth for engineering analysis.

---

## Purpose

Document every technology choice in the Heimdall TAP stack, including selection rationale, known constraints, and how each tool supports the core goals of offline-first, reproducible engineering audits.

## Technology Selection

### Language: Python 3.12+

**What:** Python 3.12+ is the sole implementation language.

**Why:**
- Nearly every engineering analysis library already exists in the Python ecosystem (GitPython, pytest, coverage, bandit, radon, numpy, scipy, rich, typer).
- Cross-platform by default — runs on Windows, macOS, and Linux without porting.
- Fast enough for CLI-driven batch analysis of repository directories; performance bottlenecks are I/O and subprocess execution, not Python runtime speed.
- Excellent Git tooling (GitPython, dulwich) that avoids shelling out to `git`.
- Mature statistics and numerical analysis stack (NumPy, SciPy) required for robust Z-score relative grading.
- If this were Rust or Go, most of the project effort would go toward rebuilding tooling that already exists in Python.

**Constraints:**
- Python 3.12+ required for `pathlib` improvements, `tomllib` (stdlib TOML parser), and better type-annotation support. Older runtimes are unsupported.
- Global Interpreter Lock (GIL) limits CPU-bound parallel audit execution; mitigated by `concurrent.futures.ProcessPoolExecutor` for per-plugin process isolation.
- Startup latency (~100-200ms) is acceptable for batch audit workloads but unsuitable for real-time or streaming evaluation.

---

### Package Manager: uv

**What:** `uv` manages virtual environments, dependency resolution, and locking.

**Why:**
- Dramatically faster than `pip` for resolution and installation (Rust-native).
- Reliable deterministic locking via `uv.lock` — critical for reproducible audit environments.
- Simpler CLI than Poetry/Pipenv with fewer moving parts.
- Supports `pyproject.toml`-based project configuration natively.

**Constraints:**
- Newer tool; community adoption is growing but ecosystem plugins (e.g., `pre-commit` hooks for `uv` lock files) are less mature than `pip` equivalents.
- Requires explicit CI configuration; most hosted runners have `uv` pre-installed only on recent images.
- Falls back to `pip`-compatible index behavior; custom index configurations must be tested explicitly.

---

### CLI: Typer

**What:** Typer provides the command-line interface.

**Why:**
- Generates CLI argument parsing, help text, and autocomplete from Python type annotations with zero boilerplate.
- Integrates natively with `rich` for colored, formatted terminal output.
- Supports subcommands natively — each audit phase (run, score, report, compare) maps to a Typer subcommand.

**Constraints:**
- Deeply nested subcommand trees can produce verbose help output; requires deliberate CLI design to keep discoverable.
- Async command support exists but is opt-in; sync commands are simpler and sufficient for batch audit workflows.

---

### Configuration: YAML

**What:** All platform configuration uses YAML files.

**Why:**
- Human-editable without tooling.
- Supports multi-document files, anchors, and aliases for DRY configuration.
- Readable and writable via `PyYAML` / `ruamel.yaml`.
- Example files: `weights.yaml`, `rules.yaml`, `thresholds.yaml`, `security.yaml`, `documentation.yaml`.

**Constraints:**
- YAML's type-coercion rules can cause subtle bugs (e.g., `on` parsed as boolean `True`); all configuration must be loaded through Pydantic models that enforce strict typing.
- No standard schema-verification tool in the stdlib; relies on Pydantic validation at load time.
- Large YAML files (thousands of lines) are less readable than TOML; kept small per file via modular configuration.

---

### Data Models: Pydantic

**What:** Pydantic v2 defines all data models — audit results, evidence, scores, configuration, plugin manifests.

**Why:**
- Compile-time and runtime validation via type annotations.
- First-class JSON, YAML, and dict serialization/deserialization.
- Strict mode prevents silent type coercion bugs.
- Nested model support mirrors the structured evidence model (audit → pillar → check → evidence).
- `BaseModel` provides `model_dump()` and `model_validate()` for transparent serialization across plugin boundaries.

**Constraints:**
- Pydantic v2 is a C-extension library; binary wheels must match the target platform. Pure-Python fallback exists but is slower.
- Deeply nested models with ` discriminated unions` can increase cognitive load; kept flat per audit plugin.

---

### Statistics: NumPy, SciPy

**What:** NumPy and SciPy provide numerical and statistical computation.

**Why:**
- NumPy handles array operations for score aggregation across repositories and pillars.
- SciPy provides `median_abs_deviation`, `zscore`, `norm.ppf`, and confidence-interval functions out of the box.
- Robust Z-score (using MAD instead of standard deviation) is the core relative-grading algorithm — both libraries implement it without custom math.
- Avoiding these libraries would require reimplementing well-tested statistical routines.

**Constraints:**
- Binary dependencies (BLAS/LAPACK) required; wheel availability is good on all major platforms but adds ~20-40 MB per installation.
- NumPy arrays are memory-contiguous; score vectors are small (dozens of repositories) so memory is not a concern.
- SciPy release cycle may lag behind Python release cycle; tested against the platform's pinned Python version.

---

### Git: GitPython, dulwich

**What:** GitPython (primary) and dulwich (fallback) provide Git repository access.

**Why:**
- GitPython provides a high-level, Pythonic API for cloning, inspecting commits, branches, tags, and blame without shelling out.
- dulwich is a pure-Python Git implementation that works when `git` is not installed and GitPython's C extensions are unavailable.
- Both support offline operation on already-cloned repositories.

**Constraints:**
- GitPython shells out to the `git` binary internally for many operations; performance is bounded by the system `git` and may fail if `git` is not installed.
- dulwich is slower than GitPython but serves as a critical fallback for air-gapped or minimal environments.
- Neither library supports Git LFS transparently; LFS files must be handled separately.

---

### ZIP: zipfile, pathlib, shutil

**What:** Standard-library modules handle ZIP archive extraction and filesystem operations.

**Why:**
- Zero external dependencies — available in every Python 3.12+ installation.
- `zipfile` extracts archives in memory-safe streaming fashion.
- `pathlib` provides cross-platform path manipulation.
- `shutil` handles recursive copy, move, and cleanup of workspace directories.

**Constraints:**
- `zipfile` does not handle password-protected archives (not a project requirement).
- Symlink preservation across ZIP extraction depends on platform and archive creation tooling.
- Large archives (>1 GB uncompressed) require streaming extraction to avoid memory pressure.

---

### Reports: rich, jinja2

**What:** `rich` renders terminal output; `jinja2` generates Markdown, HTML, JSON, and CSV reports.

**Why:**
- `rich` provides color-coded console output for CLI progress, score tables, and audit summaries with zero configuration.
- `jinja2` separates report presentation from data logic; templates are version-controlled alongside configuration.
- Markdown and HTML templates produce human-readable competition reports.
- JSON and CSV templates produce machine-readable output for downstream ingestion.
- PDF generation (future) can use `weasyprint` or `pdfkit` with the same jinja2 templates.

**Constraints:**
- `rich` rendering does not capture to file natively; structured data is always preserved separately for non-interactive output.
- `jinja2` templates must be bundled with the installed package; included in `package_data` or as package resources.
- Complex HTML reports may require embedded CSS/images; kept self-contained via inline styles and base64-encoded assets.

---

---

## Engineering Principles

Heimdall follows five engineering principles that guide all technology and architecture decisions:

1. **Offline-first** — All core functionality must work without network access. Network-dependent features are opt-in enhancements.
2. **Deterministic by default** — Identical inputs must produce identical outputs. No randomness, no temporal variance in scoring.
3. **Isolation over integration** — Plugins, scoring, and reporting are separate concerns with typed contracts between them.
4. **Configuration over code** — Weights, rules, thresholds, and bonuses are YAML configuration, not platform code.
5. **Evidence-driven** — Every score references collected evidence. Nothing is scored without explanation.

These principles are detailed in `docs/raw/philosophy/02-philosophy.md`.

---

## Build Standards

Heimdall uses `ruff` for formatting and linting, `mypy` / `pyright` for strict type checking, and `setuptools` with `pyproject.toml` for builds. Dependencies are managed via `uv` with deterministic lockfiles. Version is derived from Git tags via `setuptools-scm`.

Full build standards are documented in `docs/raw/engineering/05-02-build-standards.md`.

---

## Testing Standards

Heimdall uses `pytest` as the sole test framework. Tests are categorized as unit, integration, or smoke. Target line coverage is 85%. All tests must run offline without network access or Docker. Fixture repositories are committed to the repository.

Full testing standards are documented in `docs/raw/engineering/05-03-testing-standards.md`.

---

## Integration Contract

| Interface | Provider | Consumer | Contract |
|-----------|----------|----------|----------|
| Plugin execution | Audit plugins | Audit pipeline | `execute(Workspace) -> AuditResult` |
| Scoring | Scoring engine | Statistical engine | `AuditResult[] -> PillarScore[]` |
| Statistics | Statistical engine | Report generator | `PillarScore[][] -> PillarStatistics[]` |
| Reporting | Report generator | CLI / filesystem | `ReportContext -> Report` |
| Repository source | Adapters | Workspace | `prepare() -> Workspace` |

All contracts use Pydantic-validated models for cross-component communication.

---

## Constraints

| Constraint | Implication |
|---|---|
| Offline-first | All tools must operate without network access after initial installation. Network-dependent checks (e.g., live dependency vulnerability feeds) are opt-in enhancements, never core requirements. |
| Cross-platform | Every dependency must have wheels available for Windows, macOS, and Linux (x86_64). Python-only purelib packages preferred when binary dependencies are avoidable. |
| No shell-out for core logic | Git and subprocess calls must have a pure-Python or library fallback. The platform should not depend on `git` being installed for basic operation. |
| Audit isolation | Runtime audits execute inside isolated environments (Docker or subprocess with resource limits); tools must support headless and sandboxed execution. |
| Small sample statistics | Statistical methods (robust Z-score, MAD) are chosen because standard deviation is unreliable with 5–20 repositories. NumPy/SciPy must support these robust estimators. |
| Deterministic builds | `uv.lock` pins exact dependency versions. Every audit run starts from a known environment state. |
