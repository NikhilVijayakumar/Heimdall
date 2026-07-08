# 06-04 Runtime Audit

**Phase:** Engineering Audit → Runtime

---

## Purpose

Measure cold-start time, inference latency, peak memory, CPU utilization, and GPU utilization of the repository's prediction entry point. Runtime measurements target a language-neutral user-defined invocation boundary, not process startup time.

---

## Audit Scope

| Measurement | Unit | Description |
|---|---|---|
| Cold start | seconds | Time from invocation to first output (no warm cache). Single trial. |
| Inference latency | ms / sample | Mean, median, P95, P99 over N ≥ 100 predictions |
| Peak memory (RSS) | MB | Maximum resident set size during inference |
| CPU utilization | % (0–100) | Average CPU usage during inference window |
| GPU utilization | % (0–100) | Average GPU utilization (when `nvidia-smi` available) |
| GPU memory peak | MB | Peak GPU memory allocated |
| Timeout compliance | bool | Did execution complete within `max_runtime_seconds`? |

**Language-neutral principle:** The audit does not measure `python -c "..."` or `node -e "..."` startup. It measures the time between calling a well-defined entry point (e.g., `predict()`, `run()`, `infer()`) and receiving its return value. Entry point discovery is configured per-repository via `entry_point` in runtime config.

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Cold start duration | `float` (seconds) | Single timed invocation |
| Inference latency samples | `float[]` (ms) | N ≥ 100 iterations |
| Latency statistics | `{"mean": float, "median": float, "p95": float, "p99": float}` | Computed from samples |
| Peak memory (RSS) | `int` (MB) | `resource.getrusage()` or OS-level sampling |
| CPU utilization | `float` (%) | `psutil` over sampling window |
| GPU utilization | `float` (%) | `nvidia-ml-py` or `nvidia-smi` polling |
| GPU memory peak | `int` (MB) | `nvidia-smi` peak query |
| Timeout compliance | `bool` | Execution time vs configured threshold |
| Entry point called | `str` | The resolved entry point signature |
| Sample count actually run | `int` | May be fewer than requested if timeout reached |

Evidence is written to `evidence/runtime.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Cold start ≤ threshold | 20% | Configurable default: 30s |
| P95 inference latency ≤ threshold | 30% | Configurable default: 500ms |
| Peak memory ≤ limit | 15% | Configurable default: 2048 MB |
| CPU utilization pattern | 10% | Not pegged at 100% for entire duration (indicates spin-loop) |
| GPU utilization ≥ threshold | 10% | Configurable default: >50% average (only if GPU available) |
| Timeout compliance | 15% | Did not exceed `max_runtime_seconds` |

**Thresholds are competition-configurable.** Defaults are provided as sensible starting points.

**Penalties:**

| Finding | Deduction |
|---|---|
| Execution timed out | −100% of runtime pillar (score = 0) |
| Entry point not found | −100% (not auditable) |
| Sample count < 10 due to timeout | Score capped at 50% of raw |
| GPU required but not available | Audit marked N/A, pillar removed from denominator |

**Score range:** 0–100 per runtime pillar.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | `has_entry_point` |
| Isolated execution environment | Docker sandbox with resource limits |
| `psutil` | CPU and memory sampling |
| `nvidia-ml-py` (or `nvidia-smi` CLI) | GPU metrics |
| `time` / `timeit` | Duration measurement |
| `numpy` | Percentile calculations |

**Safety:** The runtime audit executes inside a sandbox (Docker) with `--network=none`, `--memory=limit`, `--cpus=N`, and a hard kill timeout of `max_runtime_seconds × 1.5`.

**Offline mode:** No effect — runtime does not require network.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Runtime plugin** | Executes timed measurements against entry point |
| **Discovery** | Provides `has_entry_point` capability flag |
| **Docker sandbox** | Provides isolated execution environment with resource limits |
| **Workspace** | Provides repository for execution inside sandbox |
| **Scoring Engine** | Applies configured thresholds to runtime measurements |

---

## Component Interactions

The Runtime plugin first resolves the entry point from configuration or Discovery metadata. It then invokes the entry point inside a Docker sandbox (or subprocess with resource limits), collects timing and resource measurements, and returns structured evidence. The sandbox is created per-audit-run and destroyed after measurements complete.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Cold start duration | Runtime plugin (memory) | Scoring Engine |
| Inference latency samples | Runtime plugin (memory) | Scoring Engine (percentiles) |
| Peak memory / CPU / GPU | Runtime plugin (memory) | Scoring Engine |
| Timeout compliance | Runtime plugin (memory) | Scoring Engine (pass/fail) |
| Sandbox logs | Runtime plugin (ephemeral) | Evidence archive |
