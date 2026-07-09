# Execution Planner — Heimdall TAP

> **Document ID:** TAP-DESIGN-003  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Execution Planner — Heimdall TAP

---

## Purpose

Define how Heimdall decides which plugins to run, in what order, and how to parallelize execution. The Execution Planner bridges capability discovery and the audit pipeline — it transforms a raw capability map into an optimized execution plan.

---

## Design Principles

- **Only necessary work:** No plugin runs unless the repository has the capabilities it requires.
- **Explicit dependencies:** Plugins declare dependencies; the planner resolves them into a valid execution graph.
- **Maximum parallelism:** Independent plugins execute in parallel; dependent plugins execute sequentially.
- **Deterministic plans:** Same capabilities + same plugin set = same execution plan.
- **Observable plans:** The plan explains why each plugin was included or excluded.

---

## Capability Matrix

Every plugin declares what capabilities it requires and what it optionally benefits from:

```python
class PluginCapabilities(BaseModel):
    required: set[str]        # Must have for this plugin to run
    optional: set[str]        # Enhances audit if present, but not required
    detected: set[str]        # Capabilities this plugin can detect
```

### Built-in Plugin Declarations

| Plugin | Required | Optional |
|--------|----------|----------|
| DiscoveryPlugin | — | — |
| EngineeringPlugin | python | — |
| TestingPlugin | python | pytest |
| DocumentationPlugin | general | — |
| SecurityPlugin | general | python |
| InfrastructurePlugin | docker | compose, kubernetes |
| MLOpsPlugin | python | mlflow, dvc |
| RuntimePlugin | docker, python | cuda |

The `general` capability is always true — every repository has general files.

---

## Dependency Graph

Plugins declare dependencies on other plugins:

```python
class PluginDependencies(BaseModel):
    requires_plugins: list[str]   # These plugins must execute first
    optional_plugins: list[str]   # If present, execute before this plugin
```

### Built-in Plugin Dependencies

| Plugin | Requires | Optional |
|--------|----------|----------|
| DiscoveryPlugin | — | — |
| All audit plugins | DiscoveryPlugin | — |
| (No cross-plugin dependencies yet) | | |

The architecture allows future plugins to declare cross-dependencies (e.g., Runtime depends on Infrastructure sandbox results), but the built-in set has a simple star topology: all audit plugins depend on Discovery only.

---

## Execution Plan Model

```python
class ExecutionPlan(BaseModel):
    repository_id: UUID

    # Groups of plugins, organized by dependency layer
    layers: list[ExecutionLayer]

    # Full ordering for serial fallback
    sequential_order: list[str]

    # Why each plugin was included or excluded
    decisions: list[PluginDecision]
```

```python
class ExecutionLayer(BaseModel):
    layer_number: int
    plugins: list[str]            # Plugin names in this layer
    parallel: bool                # Can these run in parallel?
    description: str              # Why these are grouped together

class PluginDecision(BaseModel):
    plugin_name: str
    included: bool
    reason: str                   # "required capability 'python' not found"
    required_capabilities: list[str]
    matched_capabilities: list[str]
    missing_capabilities: list[str]
```

---

## Planning Algorithm

```
Input: CapabilityMap × PluginRegistry
    │
    ▼
1. Filter plugins by capability
   ─────────────────────────────────
   For each registered plugin:
     if all(required ⊆ capabilities):
       INCLUDE
     else:
       EXCLUDE (record missing capabilities)
    │
    ▼
2. Resolve dependencies
   ─────────────────────────────────
   For included plugins:
     Build dependency graph DAG
     Detect cycles → fail with CycleError
     Topological sort
    │
    ▼
3. Layer assignment
   ─────────────────────────────────
   Layer 0: DiscoveryPlugin (always first)
   Layer 1: Plugins with no plugin deps (parallel=True)
   Layer N: Plugins whose deps are satisfied by previous layers
    │
    ▼
4. Build ExecutionPlan
   ─────────────────────────────────
   layers = [Layer 0, Layer 1, ..., Layer N]
   sequential_order = topological sort flattened
   decisions = inclusion/exclusion log
```

---

## Example Plans

### Repository with Python + pytest

```
Layer 0 (parallel=False):
  DiscoveryPlugin        → detects python, pytest

Layer 1 (parallel=True):
  EngineeringPlugin      → requires python ✓
  TestingPlugin          → requires python ✓, pytest optional ✓
  DocumentationPlugin    → requires general ✓
  SecurityPlugin         → requires general ✓, python optional ✓

Excluded:
  InfrastructurePlugin   → requires docker ✗
  MLOpsPlugin            → requires python ✓ but no mlflow/dvc detected
  RuntimePlugin          → requires docker ✗
```

### Repository with Python + Docker

```
Layer 0:
  DiscoveryPlugin

Layer 1 (parallel=True):
  EngineeringPlugin
  DocumentationPlugin
  SecurityPlugin
  InfrastructurePlugin   → requires docker ✓
  RuntimePlugin          → requires docker ✓

Excluded:
  TestingPlugin          → no pytest detected
  MLOpsPlugin            → no mlflow/dvc detected
```

---

## Integration with Audit Pipeline

The pipeline receives an `ExecutionPlan`, not a flat plugin list:

```python
class AuditPipeline:
    def execute(self, session: AuditSession) -> None:
        plan = session.repositories[session.current_repo].execution_plan

        for layer in plan.layers:
            if layer.parallel:
                # Execute all plugins in this layer concurrently
                with ThreadPoolExecutor() as executor:
                    futures = {
                        executor.submit(self.run_plugin, p, session): p
                        for p in layer.plugins
                    }
                    for future in as_completed(futures):
                        plugin_name = futures[future]
                        result = future.result()
                        session.repositories[id].audit_results[plugin_name] = result
            else:
                # Execute sequentially
                for plugin_name in layer.plugins:
                    result = self.run_plugin(plugin_name, session)
                    session.repositories[id].audit_results[plugin_name] = result
```

---

## Component Relationships

| Component | Input | Output |
|-----------|-------|--------|
| Execution Planner | CapabilityMap + PluginRegistry | ExecutionPlan |
| Plugin Registry | pyproject.toml entry points | PluginMetadata[] (name, version, capabilities, dependencies) |
| Capability Discovery | Workspace | CapabilityMap |
| Audit Pipeline | ExecutionPlan | AuditResult[] |

---

## Communication

The planner receives capabilities from the session and writes the execution plan back to the session. The pipeline reads the plan from the session to determine execution order. No direct communication between planner and pipeline.

---

## Data Flow

```
CapabilityMap
    │
    ▼
Execution Planner
    │
    ├── Filter plugins by capability match
    ├── Resolve dependency DAG
    ├── Assign layers (parallel vs sequential)
    │
    ▼
ExecutionPlan
    │
    ▼
Audit Pipeline (reads plan layers)
```

---

## UX Principles

- **Explanatory decisions:** When a plugin is excluded, the planner explains why in the execution plan. Users see "InfrastructurePlugin skipped: Docker not detected" rather than silent omission.
- **Deterministic output:** Same capabilities + same plugins = same plan. Users can predict what will run.
- **Fast feedback:** Planning completes in under 5s. Users are not left waiting for capability analysis.

---

## Accessibility

- Execution plans are serializable to JSON for debugging and audit trails
- Plugin decisions use plain-language reasons (e.g. "required capability 'docker' not found")
- Plan output avoids internal abbreviations and type names

---

## Security

| Concern | Mitigation |
|---------|------------|
| Dependency cycle DoS | Cycle detection with bounded recursion depth |
| Plugin count explosion | Max plugin limit per layer enforced |
| Planner execution time | Timeout on planning phase (5s max) |
