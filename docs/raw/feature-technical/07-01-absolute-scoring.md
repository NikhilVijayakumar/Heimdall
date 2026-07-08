# 07-01: Absolute Engineering Quality Scoring

## Overview

Absolute scoring measures how good a repository is in isolation. The score is identical regardless of which other repositories participate. No comparison, no normalization — raw engineering quality against a fixed rubric.

## Pillar-Based Evaluation

Engineering quality is decomposed into independent pillars. Each pillar represents one engineering domain.

Each pillar owns:

- Audit rules (what gets checked)
- Evidence collection (what proves compliance)
- Scoring function (how points map to evidence)
- Statistical comparison (how it feeds relative grading)

A pillar masks nothing. Weak documentation cannot hide behind strong infrastructure.

## Score Range Per Pillar

Every pillar scores 0–100 independently.

| Pillar | Range | Purpose |
|--------|-------|---------|
| Infrastructure | 0–100 | Docker, compose, GPU, offline, resource config |
| Engineering | 0–100 | Complexity, maintainability, duplication, type hints |
| Testing | 0–100 | Coverage, pass rate, smoke, integration, unit |
| Documentation | 0–100 | README, arch, install, API, license, link validity |
| Security | 0–100 | Secrets scan, vulnerabilities, license audit |
| MLOps | 0–100 | Experiment tracking, model registry, lineage |
| Runtime | 0–100 | Cold start, inference, memory, CPU, GPU |

Each pillar score is computed by its plugin. No other component writes pillar scores.

## Scoring Rules

Each pillar defines its own scoring rules in YAML.

```yaml
# Example: infrastructure rules
rules:
  dockerfile_present:
    weight: 20
    condition: exists("Dockerfile")
    evidence: file_path
  offline_execution:
    weight: 25
    condition: build_succeeds("--offline")
    evidence: command_output
  gpu_memory:
    weight: 15
    condition: memory_usage <= threshold
    evidence: metric
  compose_file:
    weight: 10
    condition: exists("docker-compose.yml") OR exists("compose.yml")
    evidence: file_path
  cuda_support:
    weight: 10
    condition: detects_gpu()
    evidence: runtime_stat
  resource_limits:
    weight: 10
    condition: has_resource_limits()
    evidence: file_content
  reproducible_build:
    weight: 10
    condition: build_reproducible()
    evidence: benchmark
```

All weights in a pillar sum to 100. The plugin computes:

```
pillar_score = sum(rule.weight for passed rules)
```

Unmatched conditions contribute 0. No negative scoring within a pillar.

## Configurable Weights

Pillar weights are defined in a separate competition config, not in the plugin.

```yaml
# weights.yaml
pillars:
  infrastructure: 20
  engineering: 15
  testing: 25
  documentation: 10
  security: 15
  mlops: 5
  runtime: 10
```

Absolute pillar scores are multiplied by these weights at competition time. The plugin never sees weights. This separation means the same audit can feed different competitions with different priorities.

## Evidence-Backed Deductions

Every point not awarded must explain why. The scoring function produces:

- Rule name
- Expected condition
- Actual observation
- Evidence reference

Example:

```yaml
- rule: gpu_memory
  status: failed
  expected: memory_usage <= 8192 MB
  actual: 10240 MB
  evidence: runtime/memory_peak_10240mb.log
  points_lost: 15
```

## Scoring Contract

1. A plugin receives a prepared repository workspace.
2. It runs its audit rules independently.
3. It returns a structured `PillarResult` with scores and evidence.
4. The scoring engine never re-runs audits.
5. The scoring engine never asks plugins for anything beyond their result.

```python
class PillarResult(BaseModel):
    pillar: str
    absolute_score: float  # 0–100
    evidence: list[Evidence]
    rules_passed: int
    rules_failed: int
    plugin_version: str
```

---

## Participating Components

| Component | Role in Absolute Scoring |
|-----------|--------------------------|
| **Audit Pipeline** | Executes plugins, produces `AuditResult[]` with evidence |
| **Scoring Engine** | Computes absolute pillar scores from audit results |
| **Rules configuration** | YAML-defined weights and conditions per pillar |
| **Report Generator** | Consumes pillar scores for output formatting |

---

## Component Interactions

The Scoring Engine receives `AuditResult[]` from the Audit Pipeline after all plugins complete. It applies configured rules and weights to compute absolute pillar scores. The engine is a pure function — it never re-runs audits, never queries plugins, and never accesses the workspace. The Report Generator receives the computed scores as structured data.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| `AuditResult[]` | Audit Pipeline | Scoring Engine |
| Pillar weights config | Configuration loader | Scoring Engine |
| `PillarScore[]` | Scoring Engine | Statistical Engine, Report Generator |
| Score contributions | Scoring Engine (memory) | Report Generator (per-rule breakdown) |

---

## Design Summary

Absolute scoring answers: *"How good is this repository against a fixed engineering standard?"*

The answer does not change based on who else is competing. This is the foundation. Relative scoring builds on top of it, never replaces it.
