# Configuration Design — Heimdall TAP

> **Document ID:** TAP-FEATURE-DESIGN-001  
> **Status:** Draft  
> **Version:** 0.1

---

## Purpose

Define the configuration system architecture: file layout, schema, loading pipeline, validation, and how configuration flows to each subsystem.

---

## Configuration File Layout

```
competition/
├── competition.yaml          # Competition definition (teams, weights, thresholds)
├── rules.yaml                # Per-pillar rule weights and scoring criteria
├── thresholds.yaml           # Passing thresholds per criterion
├── plugins/
│   ├── infrastructure.yaml   # Infrastructure plugin config
│   ├── documentation.yaml    # Documentation plugin config
│   ├── testing.yaml          # Testing plugin config
│   ├── security.yaml         # Security plugin config
│   ├── runtime.yaml          # Runtime plugin config
│   ├── engineering.yaml      # Engineering plugin config
│   └── mlops.yaml            # MLOps plugin config
├── relative_bonus.yaml       # Statistical engine parameters
└── reports.yaml              # Report format and output configuration
```

Each file is optional. Missing files use platform defaults.

---

## Configuration Schema

### competition.yaml

```yaml
competition:
  name: "ML Engineering Challenge 2026"
  version: "1.0"
  description: "Evaluate ML repository engineering quality"

teams:
  - name: "team-alpha"
    source:
      type: git
      uri: "https://github.com/org/team-alpha.git"
      branch: "main"
  - name: "team-beta"
    source:
      type: zip
      uri: "https://example.com/submissions/team-beta.zip"
  - name: "team-gamma"
    source:
      type: folder
      uri: "/local/path/team-gamma"

pillar_weights:
  infrastructure: 20
  engineering: 15
  testing: 25
  documentation: 10
  security: 15
  mlops: 5
  runtime: 10
```

### rules.yaml

```yaml
rules:
  infrastructure:
    dockerfile_present: 20
    offline_execution: 25
    gpu_memory: 15
    compose_file: 10
    cuda_support: 10
    resource_limits: 10
    reproducible_build: 10

  documentation:
    required_docs: 40
    recommended_docs: 20
    internal_links: 20
    external_links: 10
    readme_depth: 10
```

### thresholds.yaml

```yaml
thresholds:
  runtime:
    cold_start_s: 30
    p95_inference_ms: 500
    peak_memory_mb: 2048
    min_gpu_utilization: 50

  engineering:
    max_complexity: 10
    critical_complexity: 20
    min_maintainability: 65
    max_duplication_pct: 5
    min_type_hint_ratio: 50
    min_lint_score: 8.0

  testing:
    min_line_coverage: 80
    min_branch_coverage: 60
    max_skipped_ratio: 10
```

### relative_bonus.yaml

```yaml
bonus:
  max_magnitude: 0.10
  scaling_factor: 0.10
  constant: 1.4826
  min_teams: 3
  zero_tolerance: 0.001
```

### reports.yaml

```yaml
reports:
  formats:
    - markdown
    - json
  output_dir: "./reports"
  evidence_dir: "evidence"
  include_evidence: true
  include_recommendations: true
  include_timestamps: true
```

---

## Configuration Loading Pipeline

```
1. Discover config directory
   (CLI arg --config / default ./competition/)
        │
2. Load each YAML file (if exists)
   (optional: all files, per file)
        │
3. Validate against Pydantic models
   (strict mode, fail on unknown keys)
        │
4. Merge with platform defaults
   (user config overrides defaults)
        │
5. Distribute to subsystems
   (scoring gets pillar_weights, plugins get their config)
```

```python
class CompetitionConfig(BaseModel, frozen=True):
    name: str
    version: str
    description: str | None = None
    teams: list[TeamConfig]
    pillar_weights: dict[str, float]
```

```python
class Loader:
    @staticmethod
    def load(path: Path) -> CompetitionConfig: ...

    @staticmethod
    def load_rules(path: Path) -> RuleSet: ...

    @staticmethod
    def load_thresholds(path: Path) -> ThresholdSet: ...
```

---

## Defaults

Every configuration value has a sensible default. A competition can run with zero configuration files:

```bash
heimdall run ./repository
```

This uses:
- All seven pillars with equal weight (100/7 each)
- Tanh bonus with ±10% cap
- Default thresholds (30s cold start, 500ms inference, 80% coverage target, etc.)
- Markdown + JSON output to `./reports/{team_name}/`

---

## Validation Rules

| Rule | Error |
|---|---|
| Pillar weight sum must equal 100 | `PillarWeightsMustSumTo100` |
| Bonus max_magnitude must be > 0 and ≤ 0.25 | `BonusMagnitudeOutOfRange` |
| Teams list must not be empty | `NoTeamsConfigured` |
| Team names must be unique | `DuplicateTeamName` |
| Source URI must be reachable (syntax check) | `InvalidSourceUri` |
| Threshold values must be positive | `NegativeThreshold` |
| Report formats must be recognized | `UnknownReportFormat` |

---

---

## Functional Requirements

| ID | Requirement |
|----|-------------|
| FR-CFG-01 | Configuration must be loadable from a directory of YAML files |
| FR-CFG-02 | Every YAML file must be optional; missing files use platform defaults |
| FR-CFG-03 | All configuration must be validated through Pydantic strict mode |
| FR-CFG-04 | Pillar weights in competition config must sum to 100 |
| FR-CFG-05 | Plugin-specific configuration must be isolated per-plugin |
| FR-CFG-06 | Thresholds must be configurable per competition |
| FR-CFG-07 | Report format selection must support multiple simultaneous formats |
| FR-CFG-08 | A competition must be runnable with zero configuration files |

---

## Acceptance Criteria

| Criterion | Verification |
|-----------|-------------|
| AC-CFG-01 | Given a config directory with all files, `heimdall run` loads and validates all config |
| AC-CFG-02 | Given an empty config directory, `heimdall run` uses all defaults successfully |
| AC-CFG-03 | Given pillar weights summing to 80, loading fails with `PillarWeightsMustSumTo100` |
| AC-CFG-04 | Given an unknown format in reports.yaml, loading fails with `UnknownReportFormat` |
| AC-CFG-05 | Given a valid competition config, all teams are loaded with their source configurations |
| AC-CFG-06 | Given a plugin config file, the corresponding plugin receives those options during execution |

---

## Design Summary

The configuration system separates three concerns:
1. **What to evaluate** (competition YAML — teams, sources, weights)
2. **How to evaluate** (rules YAML — per-pillar scoring criteria)
3. **How to report** (reports YAML — formats, output paths)

This split ensures that changing competition parameters never requires touching audit logic, and adjusting audit rules never interferes with report formatting.
