# Plugin SDK — Heimdall TAP

> **Document ID:** TAP-DESIGN-005  
> **Status:** Draft  
> **Version:** 0.1

---

## Title

Plugin SDK — Heimdall TAP

---

## Purpose

Define the formal Plugin SDK that all audit plugins use. The SDK provides a rich base class with lifecycle hooks, capability/dependency declaration, evidence helpers, logging, and validation — enabling both built-in and third-party plugins to be written with minimal boilerplate.

---

## Design Principles

- **Convention over configuration:** Sensible defaults for every hook; plugins override only what they need.
- **Defensive by default:** Validation, timeout, and error handling are built into the base class.
- **Self-describing:** Every plugin declares its identity, capabilities, dependencies, and resource requirements.
- **Testable:** Plugins are testable in isolation without platform initialization.
- **Versioned:** Plugin API version ensures compatibility across Heimdall releases.

---

## Plugin Metadata

Every plugin carries a metadata block declared as a class attribute:

```python
class PluginMetadata(BaseModel):
    # Identity
    name: str                           # Unique plugin identifier (snake_case)
    display_name: str                   # Human-readable name
    version: str                        # Semantic version
    description: str
    author: str | None
    homepage: str | None

    # API compatibility
    sdk_version: str                    # e.g. "1.0"

    # Capabilities
    required_capabilities: list[str]    # Must have → plugin runs
    optional_capabilities: list[str]    # Nice to have → enhances audit

    # Dependencies
    requires_plugins: list[str]         # These plugins run first
    optional_plugins: list[str]         # If present, run before this

    # Resource requirements
    timeout_seconds: int                # Max execution time (default 60)
    memory_mb: int                      # Estimated memory (default 256)
    needs_docker: bool                  # Requires Docker sandbox
    needs_network: bool                 # Requires network access (opt-in)
    needs_subprocess: bool              # Requires shell commands

    # Pillar
    pillar: str                         # Engineering pillar identifier
```

---

## Base Plugin Class

```python
class BasePlugin(ABC):
    metadata: ClassVar[PluginMetadata]

    @abstractmethod
    def execute(self, session: AuditSession) -> AuditResult:
        """Run all audit rules. Must return AuditResult."""
        ...

    # Lifecycle hooks (optional overrides)

    def on_init(self, session: AuditSession) -> None:
        """Called once when plugin is loaded. Setup resources here."""
        pass

    def on_validate(self, session: AuditSession) -> bool:
        """Pre-flight check. Return False to skip this plugin."""
        return True

    def on_before_execute(self, session: AuditSession) -> None:
        """Called just before execute(). Metrics/logging setup."""
        pass

    def on_after_execute(self, session: AuditSession,
                         result: AuditResult) -> None:
        """Called after execute() returns. Cleanup non-critical resources."""
        pass

    def on_error(self, session: AuditSession,
                 error: Exception) -> AuditResult:
        """Called when execute() raises. Return fallback AuditResult."""
        return AuditResult(
            plugin=self.metadata.name,
            version=self.metadata.version,
            pillar=self.metadata.pillar,
            absolute_score=0.0,
            evidence=[],
            rules_passed=0,
            rules_failed=0,
            execution_time_s=0.0
        )

    def on_cleanup(self, session: AuditSession) -> None:
        """Called after execute() regardless of success/failure.
        Release resources, close files, remove temp dirs."""
        pass
```

---

## SDK Provided Helpers

### EvidenceBuilder

```python
class EvidenceBuilder:
    """Build structured evidence with minimal boilerplate."""

    def finding(...) -> "EvidenceBuilder"
    def metric(...) -> "EvidenceBuilder"
    def file_check(...) -> "EvidenceBuilder"
    def log(...) -> "EvidenceBuilder"
    def error(...) -> "EvidenceBuilder"
    def benchmark(...) -> "EvidenceBuilder"
    def build() -> list[Evidence]
```

### FileScanner

```python
class FileScanner:
    """Scan workspace files with glob, regex, or extension filters."""

    def find(pattern: str) -> list[Path]
    def find_one(pattern: str) -> Path | None
    def read_text(path: Path) -> str | None
    def read_lines(path: Path) -> list[str] | None
    def exists(path: Path) -> bool
    def size(path: Path) -> int
    def extension(ext: str) -> list[Path]
    def manifest(*names: str) -> Path | None   # Find project files
```

### SubprocessRunner

```python
class SubprocessRunner:
    """Run shell commands with timeout, output capture, and error handling."""

    def run(cmd: list[str], timeout: int = 30,
            cwd: Path | None = None) -> SubprocessResult
    def run_shell(cmd: str, timeout: int = 30,
                  cwd: Path | None = None) -> SubprocessResult
    def check_output(cmd: list[str]) -> str
    def which(name: str) -> Path | None
```

### MetricsCollector

```python
class MetricsCollector:
    """Collect timing and resource metrics for the plugin."""

    def start() -> None
    def stop() -> MetricsResult
    def record(name: str, value: float) -> None
    def snapshot() -> dict
```

---

## Complete Plugin Example

```python
class EngineeringPlugin(BasePlugin):
    metadata = PluginMetadata(
        name="engineering",
        display_name="Engineering Quality Audit",
        version="1.0.0",
        description="Evaluates code quality: complexity, MI, duplication, lint",
        author="Heimdall Team",
        sdk_version="1.0",
        required_capabilities=["python"],
        optional_capabilities=[],
        requires_plugins=["discovery"],
        optional_plugins=[],
        timeout_seconds=120,
        memory_mb=512,
        needs_docker=False,
        needs_network=False,
        needs_subprocess=True,
        pillar="engineering"
    )

    def on_init(self, session: AuditSession) -> None:
        self.scanner = FileScanner(session)
        self.runner = SubprocessRunner(session)
        self.evidence = EvidenceBuilder("engineering", "engineering")
        self.metrics = MetricsCollector()

    def execute(self, session: AuditSession) -> AuditResult:
        self.metrics.start()

        # Scan Python files
        py_files = self.scanner.extension(".py")

        # Run complexity analysis
        result = self.runner.run(["radon", "cc", "-s", "."])
        if result.returncode == 0:
            complexity = parse_complexity(result.stdout)
            self.evidence.metric("mean_complexity", complexity.mean,
                                 expected=5.0, category="complexity")
        else:
            self.evidence.error("radon execution failed",
                                file_path=Path("radon"))

        # Build result
        audit_evidence = self.evidence.build()
        self.metrics.stop()

        return AuditResult(
            plugin=self.metadata.name,
            version=self.metadata.version,
            pillar=self.metadata.pillar,
            absolute_score=self.compute_score(audit_evidence),
            evidence=audit_evidence,
            rules_passed=self.count_passed(audit_evidence),
            rules_failed=self.count_failed(audit_evidence),
            execution_time_s=self.metrics.stop().duration_s
        )

    def on_cleanup(self, session: AuditSession) -> None:
        self.evidence = None  # Clear builder state
```

---

## Plugin Registration

Plugins register via Python entry points (preferred) or explicit registration:

### Entry Point (pyproject.toml)

```python
# In plugin's pyproject.toml:
[project.entry-points."heimdall.plugins"]
engineering = "heimdall_plugins.engineering:EngineeringPlugin"
```

### Explicit Registration

```python
from heimdall.sdk import registry

registry.register(EngineeringPlugin())
```

---

## Plugin Discovery Flow

```
Heimdall startup
    │
    ▼
1. Scan entry points (heimdall.plugins)
    │
    ▼
2. Instantiate each plugin class
    │
    ▼
3. Validate metadata:
   ├── name uniqueness
   ├── sdk_version compatibility
   ├── required_capabilities exist in capability registry
   └── timeout within platform limits
    │
    ▼
4. Call on_init() for each plugin
    │
    ▼
5. Store in PluginRegistry (ready for execution)
```

---

## Component Relationships

| Component | SDK Role |
|-----------|----------|
| `BasePlugin` | Inherited by all plugins — provides lifecycle + helpers |
| `EvidenceBuilder` | Used by plugin to record findings |
| `FileScanner` | Used by plugin to inspect workspace |
| `SubprocessRunner` | Used by plugin to run external tools |
| `MetricsCollector` | Used by plugin to track performance |
| `PluginRegistry` | Discovers, validates, and stores plugins |
| `AuditPipeline` | Invokes plugin lifecycle through session |

---

## Communication

Plugins communicate with the platform through the SDK base class only. The `AuditSession` is passed to each lifecycle method. Plugins write evidence via `EvidenceBuilder` and return `AuditResult`. Plugins never call platform internals directly.

---

## Data Flow

```
PluginRegistry
    │  discover → validate → store
    ▼
AuditPipeline
    │  for each plugin in ExecutionPlan:
    │    on_init(session)
    │    on_validate(session)
    │    on_before_execute(session)
    │    execute(session) → AuditResult
    │    on_after_execute(session, result)
    │    on_cleanup(session)
    ▼
Session (audit_results updated)
```

---

## UX Principles

- **Minimal boilerplate:** Plugin authors implement one method (`execute`). Lifecycle hooks are optional overrides.
- **Self-documenting:** Plugin metadata captures everything a user needs to know — name, version, capabilities, dependencies, resource requirements.
- **Fail gracefully:** The base class handles errors, timeouts, and cleanup. Plugin authors focus on audit logic.

---

## Accessibility

- Plugin metadata uses descriptive names and descriptions
- Error messages from the SDK use plain language
- Plugin registration output is structured (JSON) for consumption by automation tools

---

## Security

| Concern | Mitigation |
|---------|------------|
| Malicious plugins | `on_validate()` runs before `execute()`; platform can reject plugins |
| Resource exhaustion | Per-plugin timeout enforced by pipeline; `metadata.timeout_seconds` |
| Workspace mutation | Workspace is read-only; `FileScanner` never writes |
| Subprocess injection | `SubprocessRunner` validates commands; no shell injection |
| SDK version mismatch | `sdk_version` validated at registration; incompatible plugins rejected |
