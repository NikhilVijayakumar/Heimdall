# 09-01: Plugin Architecture

## System Overview

Heimdall TAP is a deterministic engineering audit platform built as a linear pipeline: CLI → Repository Adapter → Workspace → Audit Pipeline → Scoring Engine → Statistical Engine → Report Generator. The plugin architecture described in this document powers the Audit Pipeline stage — plugins execute independently, never communicate directly, and produce typed AuditResult contracts consumed by the Scoring Engine.

---

## Overview

Every engineering audit in Heimdall is a plugin. The platform defines an interface, discovers plugins at runtime, executes them in isolation, and collects results. Plugins never touch scoring, reporting, or statistics.

## Core Interface

```python
class AuditPlugin(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def version(self) -> str: ...

    @abstractmethod
    def execute(self, workspace: Workspace) -> AuditResult: ...

    def validate(self) -> bool:
        return True
```

| Method | Purpose |
|--------|---------|
| `name` | Unique plugin identifier |
| `version` | Plugin version for audit trail |
| `execute(workspace)` | Run all audit rules, return result |
| `validate()` | Optional pre-flight check |

## The `AuditResult` Contract

```python
class AuditResult(BaseModel):
    plugin: str
    version: str
    pillar: str
    absolute_score: float      # 0–100
    evidence: list[Evidence]
    rules_passed: int
    rules_failed: int
    execution_time_s: float
```

A plugin returns its pillar score and evidence. Nothing else. No weights, no bonuses, no comparisons.

## What Plugins Cannot Do

- **Cannot read or write scores** — plugins produce `AuditResult`, not scoreboard entries.
- **Cannot access other plugins' results** — plugins execute independently, no shared state.
- **Cannot access competition config** — weights, thresholds, bonus caps are scoring engine concerns.
- **Cannot modify the workspace** — audits are read-only.
- **Cannot communicate with other plugins** — zero coupling between audit modules.

## Plugin Registration

Plugins register via entry points or explicit registration.

### Entry Point Discovery (Python packaging)

```python
# pyproject.toml
[project.entry-points."heimdall.plugins"]
infrastructure = "heimdall_plugins.infrastructure:InfrastructurePlugin"
testing = "heimdall_plugins.testing:TestingPlugin"
```

### Explicit Registration

```python
from heimdall.plugins import registry

registry.register(InfrastructurePlugin())
registry.register(TestingPlugin())
```

The platform discovers all registered plugins at startup. No plugin registration means the plugin does not run.

## Plugin Discovery Flow

```
Startup
   ↓
Scan entry points / explicit registry
   ↓
Validate each plugin (name uniqueness, interface conformance)
   ↓
Build plugin execution order (if dependencies declared)
   ↓
Ready for audit
```

## Execution Isolation

All plugins execute in sequence. Each plugin receives the same prepared workspace. Results are collected independently.

```
Workspace
   ↓
InfrastructurePlugin.execute()
   ↓  AuditResult
TestingPlugin.execute()
   ↓  AuditResult
DocumentationPlugin.execute()
   ↓  AuditResult
SecurityPlugin.execute()
   ↓  AuditResult
...
   ↓
[AuditResult, AuditResult, ...] → Scoring Engine
```

No plugin sees another plugin's result. No plugin waits for another plugin. No plugin writes to a shared database.

## Adding a New Audit

Adding a new engineering audit without modifying the platform:

1. Create a new class implementing `AuditPlugin`.
2. Implement `execute()` to inspect the workspace and produce `AuditResult`.
3. Register the plugin.
4. Done.

No changes to:
- Scoring engine
- Statistical engine
- Report generators
- CLI
- Configuration loader
- Existing plugins

## Built-in Plugins

| Plugin | Pillar | Checks |
|--------|--------|--------|
| `InfrastructurePlugin` | Infrastructure | Docker, compose, GPU, offline execution, resource limits |
| `EngineeringPlugin` | Engineering | Complexity, maintainability, duplication, type hints |
| `TestingPlugin` | Testing | Pass rate, coverage, smoke tests, integration tests |
| `DocumentationPlugin` | Documentation | README, arch docs, API docs, license, link validity |
| `SecurityPlugin` | Security | Secrets, dependency vulns, license audit, Bandit |
| `RuntimePlugin` | Runtime | Cold start, inference time, memory peak, CPU/GPU |
| `MlopsPlugin` | MLOps | MLflow, DVC, model registry, experiment tracking |

## Plugin Lifecycle

```
validate()
   ↓  (pre-flight, optional)
execute(workspace)
   ↓
  [for each rule]
    check condition
    collect evidence
    compute partial score
   ↓
return AuditResult
   ↓
cleanup()  (if implemented)
```

## Error Handling

A plugin must not crash the pipeline.

```python
try:
    result = plugin.execute(workspace)
except Exception as e:
    result = AuditResult(
        plugin=plugin.name,
        version=plugin.version,
        pillar=plugin.pillar,
        absolute_score=0.0,
        evidence=[Evidence(
            type="log",
            description=f"Plugin crashed: {e}",
            value=str(e),
            source=plugin.name,
            severity="fail"
        )],
        rules_passed=0,
        rules_failed=inf,
        execution_time_s=0.0
    )
```

A crash does not block other plugins from running.

## Testing a Plugin

Plugins are independently testable:

```python
def test_infrastructure_plugin():
    workspace = Workspace(tmp_path)
    workspace.root.joinpath("Dockerfile").write_text("...")

    plugin = InfrastructurePlugin()
    result = plugin.execute(workspace)

    assert result.pillar == "infrastructure"
    assert result.absolute_score > 0
    assert len(result.evidence) > 0
```

No platform initialization required. No scoring engine. No other plugins.

---

## Component Model

| Component | Role |
|-----------|------|
| **Plugin interface** (`AuditPlugin`) | Contract that every audit module implements |
| **Plugin registry** | Discovers, validates, and stores plugin references |
| **Plugin loader** | Instantiates plugins from entry points or explicit registration |
| **Audit pipeline** | Orchestrates plugin execution order and collects results |
| **Workspace** | Prepared repository directory passed to each plugin |

The registry and pipeline are platform components. Plugins are external modules that implement the interface.

---

## Communication

Plugins communicate with the platform through typed contracts only:

```
Platform -> plugin.execute(workspace: Workspace) -> AuditResult
```

No other communication channel exists:
- Plugins cannot call back into the platform
- Plugins cannot read each other's results
- Plugins cannot access scoring, reporting, or configuration
- The platform cannot inject data into a plugin during execution

The `Workspace` object is read-only from the plugin's perspective.

---

## Data Flow

```
Plugin Registry -> [InfrastructurePlugin, TestingPlugin, ...]
                         │
Workspace ───────────────┼──────────────────────> prepare()
                         │
           ┌─────────────┼─────────────┐
           ▼             ▼             ▼
    Infrastructure   Testing     Documentation
    Plugin           Plugin      Plugin
           │             │             │
           ▼             ▼             ▼
    Infrastructure   Testing     Documentation
    AuditResult      AuditResult  AuditResult
           │             │             │
           └─────────────┼─────────────┘
                         ▼
                Scoring Engine
```

Each plugin receives the same workspace. Each produces an independent `AuditResult`. Results are collected and forwarded to the scoring engine.

---

## Security

| Concern | Mitigation |
|---------|------------|
| Plugin crashes | Caught by pipeline; plugin gets score=0, other plugins unaffected |
| Malicious plugins | Validation hook runs before `execute()`; future versions may sandbox plugin processes |
| Workspace mutation | Workspace is read-only path; plugin should not write — enforced by convention, enforced by sandbox in future |
| Resource exhaustion | Per-plugin timeout enforced by pipeline executor |
| Dependency poisoning | Plugin dependencies resolved at build time via lockfile; runtime discovery uses only registered packages |

---

## Design Summary

The plugin architecture makes Heimdall extensible by design. New audits ship as plugins. The platform does not need to know what a plugin checks internally. Separation of concerns is enforced at the interface level — plugins audit, the platform scores.
