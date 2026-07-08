# 06-03 Infrastructure Audit

**Phase:** Engineering Audit → Infrastructure

---

## Purpose

Verify that the repository's infrastructure definitions are portable, reproducible, and correctly configured. Evaluates containerization, resource management, hardware declarations, and execution environment requirements.

---

## Audit Scope

| Category | Checks |
|---|---|
| Docker | `Dockerfile` exists, syntax valid, base image is pullable, no `latest` tags (penalty), multi-stage build preferred, `WORKDIR` set, `ENTRYPOINT` or `CMD` present |
| Docker Compose | `docker-compose.yml` / `compose.yaml` exists, service definitions valid, port mappings present, volume mounts scoped |
| CUDA / GPU | `FROM nvidia/cuda` or `--gpus` in compose or `CUDA_VISIBLE_DEVICES` reference; `nvidia-smi` presence declared |
| Memory | Resource declarations in Docker Compose (`mem_limit`, `deploy.resources.limits.memory`); OOM risk heuristics |
| Runtime environment | `RUNTIME.md`, `environment.yml`, `requirements.txt`, `pyproject.toml` declaring pinned versions |
| Local execution | Script for local run (`run.sh`, `run.bat`, `local.sh`, `Makefile` with `run` target) |
| Offline execution | All dependencies cacheable; no mandatory network calls in build or run; `--offline` flag or air-gap script |
| `.dockerignore` | Present and excludes unnecessary files |

**Exclusions:** Cloud-specific infrastructure (Terraform, Kubernetes) is detected by Discovery but not deeply validated in this audit — those are surfaced in the Engineering audit context.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Dockerfile existence & validity | `{"exists": bool, "valid": bool, "issues": string[]}` | File parse |
| Docker Compose validity | `{"exists": bool, "services": int, "issues": string[]}` | YAML parse |
| CUDA / GPU declaration | `bool` | Content scan in Dockerfile and compose |
| Memory limits declared | `bool` | Compose resource section |
| Offline execution capability | `{"supported": bool, "evidence": str}` | Script detection + dependency analysis |
| Local run script presence | `bool` | Glob `run.*`, `local.*`, `Makefile` |
| `.dockerignore` present | `bool` | File existence |
| Base image tag audit | `{"all_pinned": bool, "unpinned_tags": string[]}` | Dockerfile parse |
| Resource configurations | `dict` | Compose deploy section |

Evidence is written to `evidence/infrastructure.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Dockerfile present & valid | 25% | Exists + valid = full; exists + invalid = half; missing = zero |
| Docker Compose present & valid | 15% | Same grading |
| CUDA / GPU declared when needed | 10% | Detected GPU capability + declared = full; detected + not declared = zero |
| Memory limits declared | 10% | Present = full |
| Offline execution supported | 20% | Script + no mandatory network = full; script only = half; none = zero |
| Local execution script | 10% | Present = full |
| `.dockerignore` | 5% | Present = full |
| Pinned base image tags | 5% | All pinned = full; any `latest` = −2% per tag |

**Penalties:**

| Finding | Deduction |
|---|---|
| Dockerfile uses `latest` tag | −5% |
| No `ENTRYPOINT` or `CMD` | −10% |
| No `WORKDIR` set | −5% |
| Compose service missing port | −5% per service, capped at −15% |

**Score range:** 0–100 per infrastructure pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | `docker`, `docker_compose`, `cuda` capability flags |
| Workspace file tree | File existence checks |
| `yaml` | Parse Docker Compose |
| `re` | Dockerfile directive extraction |

**Online mode:** Base image pullability is checked via registry API. Offline mode skips this check and assumes pullable.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Infrastructure plugin** | Executes audit rules for Docker, Compose, GPU, resource config |
| **Discovery** | Provides docker, docker_compose, cuda capability flags |
| **Workspace** | Provides file tree for existence checks and YAML parsing |
| **Scoring Engine** | Applies configured weights to plugin results |

---

## Component Interactions

The Infrastructure plugin reads workspace files (Dockerfile, compose files, scripts) and parses their content. It consults Discovery for capability flags to determine which checks are applicable. The plugin runs independently — a parser error in Dockerfile does not prevent Compose validation. Results are returned as a single AuditResult.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Dockerfile parse result | Infrastructure plugin (memory) | Scoring Engine |
| Compose file validity | Infrastructure plugin (memory) | Scoring Engine |
| GPU / CUDA declarations | Infrastructure plugin (memory) | Scoring Engine |
| Offline execution capability | Infrastructure plugin (memory) | Scoring Engine, Report Generator |
| Base image tag audit | Infrastructure plugin (memory) | Report Generator (recommendations) |
