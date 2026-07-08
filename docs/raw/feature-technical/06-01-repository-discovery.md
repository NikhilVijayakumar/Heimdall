# 06-01 Repository Discovery

**Phase:** Repository Acquisition → Metadata Extraction

---

## Purpose

Identify repository language, framework, tooling, and metadata before downstream audits execute. Discovery runs once per repository and produces a typed capability map that gates which subsequent audits are applicable.

---

## Audit Scope

| Category | Targets |
|---|---|
| Languages | Python (`*.py`, `pyproject.toml`, `setup.py`, `setup.cfg`, `Pipfile`, `requirements.txt`), Node (`package.json`, `*.js`, `*.ts`, `*.mjs`), Java (`pom.xml`, `build.gradle`, `*.java`), Rust (`Cargo.toml`, `*.rs`) |
| Container & Orchestration | Docker (`Dockerfile`, `*.dockerfile`), Docker Compose (`docker-compose.yml`, `compose.yaml`), Kubernetes (`*.yaml` with `apiVersion:.*kind:` patterns) |
| IaC | Terraform (`*.tf`, `*.tfvars`) |
| CI/CD | GitHub Actions (`.github/workflows/*.yml`) |
| MLOps | MLflow (`mlflow` in dependencies, `MLproject`, `MLmodel`), DVC (`DVC`, `.dvc/config`, `dvc.yaml`) |
| Testing | pytest (`pytest` in dependencies, `conftest.py`, `pytest.ini`, `pyproject.toml` `[tool.pytest]`), Coverage (`.coveragerc`, `coverage` in dependencies, `pyproject.toml` `[tool.coverage]`) |

**Exclusions:** Binary-only repositories without source files are detected but flagged as minimally auditable.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Language manifest files | File paths | Workspace scan |
| Dependency declarations | Parsed packages | `pyproject.toml`, `package.json`, `Cargo.toml`, `pom.xml` |
| Framework indicator files | File paths | `Dockerfile`, `.github/workflows/`, `dvc.yaml`, `MLproject` |
| Detected capability set | String enum list | Aggregated from all indicators |
| Unknown / unrecognized files | File paths (ratio) | Workspace scan minus known patterns |
| Repository language distribution | Lines of code per language | File extension count (fallback) |

Evidence is written to `evidence/discovery.json`.

---

## Scoring Criteria

Discovery does not produce an engineering score. It produces metadata consumed by later audits.

| Output | Type | Used By |
|---|---|---|
| `capabilities.python` | `bool` | Testing, Engineering, Security audits |
| `capabilities.node` | `bool` | Security audit |
| `capabilities.java` | `bool` | Security audit |
| `capabilities.rust` | `bool` | Security audit |
| `capabilities.docker` | `bool` | Infrastructure audit |
| `capabilities.docker_compose` | `bool` | Infrastructure audit |
| `capabilities.kubernetes` | `bool` | Infrastructure audit |
| `capabilities.terraform` | `bool` | Infrastructure audit |
| `capabilities.github_actions` | `bool` | Infrastructure audit |
| `capabilities.mlflow` | `bool` | MLOps audit |
| `capabilities.dvc` | `bool` | MLOps audit |
| `capabilities.pytest` | `bool` | Testing audit |
| `capabilities.coverage` | `bool` | Testing audit |
| `capabilities.has_entry_point` | `bool` | Runtime audit |

A missing capability does not penalize scoring — it simply marks the corresponding audit as not applicable (N/A) and reduces the pillar denominator accordingly.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Workspace prepared | File system must be available for recursive scan |
| `pathlib` | Cross-platform path matching |
| `yaml` / `toml` (stdlib or `ruamel.yaml`) | Parse manifest and config files |
| `re` | Pattern matching for framework detection |

**None.** Discovery runs first and has no upstream plugin dependencies.

---

## Participating Components

| Component | Role in Discovery |
|-----------|-------------------|
| **Workspace** | Provides prepared repository file tree for scanning |
| **Discovery plugin** | Scans files, parses manifests, detects capabilities |
| **Repository Adapter** | Provides source metadata (Git remote, ZIP origin, folder path) |

---

## Component Interactions

The Discovery plugin operates independently. It reads the workspace file tree, parses manifest files, and produces a capability map. No other component is consulted during execution. Downstream audit plugins read the capability map but do not interact with Discovery directly.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Workspace file tree | Workspace (ephemeral) | Discovery plugin |
| Raw manifest contents | Workspace (ephemeral) | Discovery plugin (parse) |
| Capability map | Discovery result (memory) | All downstream audit plugins |
| Source metadata | Repository Adapter (memory) | Discovery plugin, Report Generator |

Discovery owns the capability map until the audit pipeline completes. After completion, ownership transfers to the Report Generator for evidence packaging.

---

## Notes

- Discovery must complete in under 5 seconds for repositories up to 10,000 files.
- A file is matched by extension, then by content signature if the extension is ambiguous.
- Capabilities are cached in memory for the repository's lifetime.
