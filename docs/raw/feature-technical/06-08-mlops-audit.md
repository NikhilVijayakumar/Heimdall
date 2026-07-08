# 06-08 MLOps Audit

**Phase:** Engineering Audit → MLOps

---

## Purpose

Evaluate machine learning operational practices: experiment tracking, model versioning, pipeline reproducibility, data versioning, and lineage documentation. The audit targets MLflow and DVC as reference tools but scores general MLOps maturity.

---

## Audit Scope

| Category | Checks |
|---|---|
| MLflow tracking | `mlflow` in dependencies, `mlruns/` directory, `MLproject` file, `MLmodel` file, `mlflow.set_tracking_uri()` usage in code |
| Experiment tracking | `mlflow.start_run()`, `mlflow.log_param()`, `mlflow.log_metric()`, `mlflow.log_artifact()` usage in source |
| Model registry | `mlflow.register_model()`, `mlflow.<flavor>.log_model()`, `MLmodel` with `flavors` section |
| DVC | `DVC` or `dvc` in dependencies, `.dvc/` directory, `dvc.yaml`, `dvc.lock`, `.dvcignore` |
| Pipeline reproducibility | `dvc repro` capability: `dvc.yaml` defines stages with dependencies and outputs; `dvc.lock` present and committed |
| Dataset lineage | `.dvc` files tracking data directories; remote storage configured in `.dvc/config`; `dvc import` / `dvc import-url` usage |
| Metrics tracking | `dvclive` or `dvc metrics` usage; metrics JSON files |

**Exclusions:** Non-MLflow/Non-DVC tooling (Weights & Biases, Neptune, Comet, Kubeflow) are not detected but may be added via future MLOps plugin extensions.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| MLflow installed | `bool` | Dependency scan |
| MLflow usage in code | `{"start_run": bool, "log_param": bool, "log_metric": bool, "log_model": bool, "log_artifact": bool}` | Source AST scan |
| MLflow artifact directory | `bool` | `mlruns/` existence |
| MLproject presence | `bool` | File existence |
| MLmodel presence | `bool` | File existence |
| DVC installed | `bool` | Dependency scan |
| DVC initialized | `bool` | `.dvc/` directory existence |
| dvc.yaml stages count | `int` | YAML parse |
| dvc.lock present | `bool` | File existence |
| Pipeline fully reproducible | `{"reproducible": bool, "stale_stages": string[]}` | `dvc status` (if DVC available) |
| Dataset tracking files | `string[]` (`.dvc` file paths) | Glob scan |
| Remote storage configured | `bool` | `.dvc/config` parse |
| Metrics tracked | `bool` | `dvc metrics` or `dvclive` detected |

Evidence is written to `evidence/mlops.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| MLflow installed and used | 15% | Installed + ≥1 tracking API call = full; installed alone = half |
| Experiment parameters logged | 10% | `log_param` called = full |
| Experiment metrics logged | 10% | `log_metric` called = full |
| Model artifacts logged | 10% | `log_model` or `log_artifact` called = full |
| DVC initialized | 10% | `.dvc/` exists = full |
| Pipeline stages defined | 15% | ≥1 stage in `dvc.yaml` = full |
| Pipeline locked and reproducible | 15% | `dvc.lock` exists + `dvc status` shows no changes = full; lock exists alone = half |
| Dataset lineage tracked | 10% | ≥1 `.dvc` data file = full |
| Remote storage configured | 5% | Remote in `.dvc/config` = full |

**Penalties:**

| Finding | Deduction |
|---|---|
| DVC pipeline defined but `dvc.lock` not committed | −15% |
| MLflow runs logged but no `MLproject` for reproducibility | −10% |
| Large binary files committed directly (not DVC-tracked) | −5% per file, capped at −15% |
| `dvc status` reports stale stages | −5% per stale stage |

**Score range:** 0–100 per MLOps pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | `mlflow`, `dvc` capability flags |
| `yaml` | Parse `dvc.yaml`, `MLproject`, `.dvc/config` |
| `ast` | Scan source for MLflow API calls |
| DVC CLI (optional) | `dvc status` for pipeline reproducibility check |

**Offline mode:** DVC remote storage check is skipped. All other checks run offline. `dvc status` is run if DVC CLI is available in the environment.

**Online mode:** Remote storage reachability may be optionally verified for bonus context (not scored).

---

## Participating Components

| Component | Role |
|-----------|------|
| **MLOps plugin** | Detects MLflow/DVC usage and evaluates MLOps maturity |
| **Discovery** | Provides mlflow, dvc capability flags |
| **Workspace** | Provides repository for scanning ML artifacts |
| **DVC CLI** (optional) | Provides pipeline reproducibility status via `dvc status` |
| **Scoring Engine** | Applies weights for tracking, versioning, lineage criteria |

---

## Component Interactions

The MLOps plugin scans the workspace for MLflow artifacts (mlruns/, MLproject, MLmodel), DVC artifacts (.dvc/, dvc.yaml, dvc.lock), and Python source files for MLflow API calls. It optionally invokes `dvc status` if DVC CLI is available. All checks are independent — MLflow analysis does not depend on DVC detection. Results are consolidated into a single AuditResult with categorized evidence per tool.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| MLflow detection results | MLOps plugin (memory) | Scoring Engine |
| DVC initialization results | MLOps plugin (memory) | Scoring Engine |
| Pipeline reproducibility | DVC CLI / MLOps plugin | Scoring Engine |
| Dataset tracking files | MLOps plugin (memory) | Scoring Engine, Report Generator |
| Experiment tracking API usage | MLOps plugin (memory) | Scoring Engine |
