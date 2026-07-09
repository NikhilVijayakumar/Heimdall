# Audit Profiles — Heimdall TAP

> **Document ID:** TAP-DESIGN-006  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Audit Profiles — Heimdall TAP

---

## Purpose

Define the Audit Profile system that selects which plugins run, with which weights and thresholds, based on the audit context. Profiles transform Heimdall from a single-purpose competition tool into a multi-purpose engineering audit platform where the FIFA competition is just one predefined profile.

---

## Design Principles

- **Profiles select plugins, not the other way around:** Plugins are unaware of which profile they're running under.
- **Configuration, not code:** New profiles are YAML files, not Python classes.
- **Inheritable:** Profiles can extend base profiles, overriding specific values.
- **Validatable:** Every profile is validated against the plugin registry at startup.
- **Self-documenting:** A profile explains what it audits by listing its enabled plugins.

---

## Profile Model

```python
class AuditProfile(BaseModel):
    # Identity
    name: str                           # Unique profile identifier
    display_name: str
    version: str
    description: str
    extends: str | None                 # Base profile to inherit from

    # Plugin selection
    enabled_plugins: list[str]          # Plugin names to include
    disabled_plugins: list[str]         # Plugin names to exclude (overrides inheritance)
    plugin_config: dict[str, PluginConfig]  # Per-plugin configuration

    # Scoring
    weights: dict[str, float]           # pillar -> weight (sum to 100)
    thresholds: dict[str, float]        # pillar -> minimum score (optional)
    bonus_cap: float                    # Max relative bonus (default 0.10)
    ranking_normalization: float        # Technical score scale (default 20)

    # Execution
    timeout_multiplier: float           # Scale all plugin timeouts (default 1.0)
    parallel_execution: bool            # Allow parallel plugin execution
    fail_on_first_error: bool           # Stop on first unrecoverable error

    # Reporting
    output_formats: list[str]           # md, html, json, csv
    include_evidence: bool              # Include evidence detail in reports
    include_recommendations: bool       # Include improvement suggestions
```

```python
class PluginConfig(BaseModel):
    enabled: bool | None                # Override per-plugin enable
    timeout: int | None                 # Override per-plugin timeout
    config: dict | None                 # Arbitrary plugin-specific config
```

---

## Built-in Profiles

### Competition (Default)

```yaml
name: competition
display_name: Technical Competition
description: Seven-pillar audit with relative scoring and ranking
enabled_plugins:
  - discovery
  - infrastructure
  - engineering
  - testing
  - documentation
  - security
  - mlops
  - runtime
weights:
  infrastructure: 15
  engineering: 15
  testing: 15
  documentation: 15
  security: 15
  mlops: 15
  runtime: 10
bonus_cap: 0.10
ranking_normalization: 20
parallel_execution: true
output_formats: [md, html, json, csv]
```

### Hackathon

```yaml
name: hackathon
display_name: Hackathon
description: Fast, lightweight audit focused on code quality and testing
extends: competition
enabled_plugins:
  - discovery
  - engineering
  - testing
  - documentation
disabled_plugins:
  - infrastructure     # Docker unlikely in hackathon
  - security           # Reduced scope
  - mlops              # Not relevant
  - runtime            # Not relevant
timeout_multiplier: 0.5   # Faster execution
weights:
  engineering: 35
  testing: 35
  documentation: 30
parallel_execution: true
output_formats: [md]
```

### Research

```yaml
name: research
display_name: Academic Research Evaluation
description: Comprehensive audit suitable for grading student projects
extends: competition
enabled_plugins:
  - discovery
  - engineering
  - testing
  - documentation
  - infrastructure
weights:
  engineering: 30
  testing: 20
  documentation: 25
  infrastructure: 25
bonus_cap: 0.05  # Smaller bonus in academic context
include_recommendations: true
output_formats: [md, json]
```

### Enterprise

```yaml
name: enterprise
display_name: Enterprise Engineering Health
description: Full audit with security focus and trend tracking
extends: competition
enabled_plugins:
  - discovery
  - infrastructure
  - engineering
  - testing
  - documentation
  - security
  - runtime
disabled_plugins:
  - mlops  # Optional for enterprise
weights:
  infrastructure: 10
  engineering: 20
  testing: 15
  documentation: 15
  security: 30
  runtime: 10
bonus_cap: 0.0  # No relative bonus in enterprise (single-repo usually)
parallel_execution: true
output_formats: [html, json]
```

### Security Audit

```yaml
name: security
display_name: Security-Focused Audit
description: Focused security audit with dependency scanning
enabled_plugins:
  - discovery
  - security
  - documentation
disabled_plugins:
  - infrastructure
  - engineering
  - testing
  - mlops
  - runtime
weights:
  security: 80
  documentation: 20
bonus_cap: 0.0
output_formats: [html, json, csv]
include_evidence: true
include_recommendations: true
```

---

## Profile Resolution

```
CLI specifies profile name (--profile hackathon)
    │
    ▼
ProfileLoader loads YAML
    │
    ▼
Resolve inheritance:
  If profile.extends:
    Load base profile
    Merge: base + override (override wins)
    Recursive for chain inheritance
    │
    ▼
Validate against PluginRegistry:
  1. All enabled_plugins exist in registry
  2. All weights sum to 100
  3. Thresholds reference valid pillars
  4. output_formats are valid
    │
    ▼
Resolve into AuditProfile model
    │
    ▼
Store in AuditSession
```

---

## Profile Inheritance Rules

| Field | Inheritance Behavior |
|-------|---------------------|
| `enabled_plugins` | Child appends to base; `disabled_plugins` removes |
| `disabled_plugins` | Child appends to base |
| `weights` | Child values override base; unspecified keep base |
| `thresholds` | Child values override base |
| All scalar fields | Child overrides base |
| `plugin_config` | Deep merge: child dict merges into base dict |

---

## Component Relationships

| Component | Profile Role |
|-----------|-------------|
| CLI | Accepts `--profile` argument; defaults to `competition` |
| ProfileLoader | Loads and resolves YAML profile files |
| PluginRegistry | Validates profile's plugin references |
| ExecutionPlanner | Receives profile's enabled_plugins + weights |
| ScoringEngine | Receives profile's weights + thresholds |
| ReportGenerator | Receives profile's output_formats + evidence/recommendation flags |
| AuditSession | Carries the resolved profile for the run |

---

## Communication

The profile is resolved at startup and stored in the session. Every phase that needs profile-specific behavior reads it from the session. Phases never load or resolve profiles independently.

---

## Data Flow

```
CLI (--profile competition)
    │
    ▼
ProfileLoader.load(name)
    │
    ├── Resolve YAML file
    ├── Resolve inheritance chain
    ├── Merge base + overrides
    │
    ▼
Validated AuditProfile
    │
    ▼
AuditSession.profile = profile
    │
    ├── ExecutionPlanner → reads enabled_plugins
    ├── ScoringEngine    → reads weights, thresholds
    ├── ReportGenerator  → reads output_formats
    └── Pipeline         → reads parallel_execution, timeout_multiplier
```

---

## UX Principles

- **Profile over plugin selection:** Users choose a profile ("hackathon", "enterprise") rather than individually selecting plugins.
- **Sensible defaults:** The `competition` profile is the default — it works out of the box for the primary use case.
- **Transparent configuration:** Profiles explain what they audit via `enabled_plugins` and `description`. Users understand what they opted into.

---

## Accessibility

- Profile names use common, recognizable terms (competition, hackathon, enterprise)
- Profile YAML includes comments and descriptions
- Profile validation errors reference the specific field and expected values

---

## Security

| Concern | Mitigation |
|---------|------------|
| Arbitrary plugin enablement | Profile validated against registry; unknown plugins rejected |
| Weight manipulation | Weights must sum to 100 (enforced by validation) |
| Profile injection | Profile YAML loaded from trusted paths only (config dir, not repo workspace) |
| Inheritance depth DoS | Max inheritance chain depth (default 5) |
