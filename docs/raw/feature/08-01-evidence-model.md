# 08-01: Evidence Model

## Overview

Every deduction in Heimdall carries evidence. No point is subtracted without a supporting artifact. The evidence model ensures every claim made by the audit is verifiable by a human or another system.

## Core Principle

> Every awarded or deducted point references supporting evidence. Nothing is scored without explanation.

## Evidence Types

| Type | Description | Example |
|------|-------------|---------|
| `file` | Path to a file in the workspace | `"evidence/dockerfile_missing.md"` |
| `command` | CLI command and its output | `{"command": "docker build .", "exit_code": 1, "stdout": "...", "stderr": "..."}` |
| `metric` | Named numeric measurement | `{"name": "cpu_usage_percent", "value": 87.3, "unit": "%"}` |
| `log` | Execution log snippet | `"2026-07-08 10:00:01 ERROR: GPU OOM"` |
| `benchmark` | Timed measurement with reps | `{"operation": "inference", "mean_ms": 342, "std_ms": 12, "n": 10}` |
| `coverage` | Coverage report summary | `{"framework": "pytest-cov", "line_pct": 78.3, "branch_pct": 65.0}` |
| `security` | Security finding | `{"tool": "bandit", "severity": "HIGH", "cwe": "CWE-78", "location": "src/exec.py:42"}` |
| `runtime_stat` | Runtime resource measurement | `{"memory_mb": 10240, "cpu_percent": 320, "duration_s": 1.7}` |

## Evidence Schema

```python
class Evidence(BaseModel):
    type: EvidenceType
    description: str
    value: Any
    source: str           # plugin name
    timestamp: datetime
    severity: str         # "pass" | "fail" | "warn" | "info"
```

## Example: Infrastructure Audit

```yaml
pillar: infrastructure
absolute_score: 85
evidence:
  - type: file
    description: "Dockerfile exists"
    value: "Dockerfile"
    source: "infrastructure_plugin"
    severity: pass

  - type: command
    description: "Offline build"
    value:
      command: "docker build --offline ."
      exit_code: 0
      stdout: "Successfully built abc123"
      stderr: ""
    source: "infrastructure_plugin"
    severity: pass

  - type: metric
    description: "GPU memory peak"
    value: 10240
    unit: "MB"
    threshold: 8192
    source: "runtime_plugin"
    severity: fail
```

## Example: Documentation Audit

```yaml
pillar: documentation
absolute_score: 60
evidence:
  - type: file
    description: "README.md exists"
    value: "README.md"
    severity: pass

  - type: file
    description: "design-overview.md exists"
    value: null
    severity: fail

  - type: command
    description: "Link check results"
    value:
      command: "npx linkinator ."
      broken_links: 3
      total_links: 42
    severity: warn
```

## Example: Testing Audit

```yaml
pillar: testing
absolute_score: 72
evidence:
  - type: coverage
    description: "Line coverage"
    value:
      framework: "pytest"
      line_pct: 64.2
      branch_pct: 55.0
    severity: fail

  - type: metric
    description: "Tests passed"
    value:
      passed: 142
      failed: 3
      skipped: 12
      total: 157
    severity: warn

  - type: log
    description: "Test failure detail"
    value: |
      FAILED tests/test_model.py::test_inference_edge_case
      AssertionError: Expected 0.95, got 0.42
    severity: fail
```

## Example: Security Audit

```yaml
pillar: security
absolute_score: 88
evidence:
  - type: security
    description: "Hardcoded secret"
    value:
      tool: "trufflehog"
      severity: "HIGH"
      location: "src/config.py:12"
      secret_type: "AWS_ACCESS_KEY"
    severity: fail

  - type: security
    description: "Vulnerable dependency"
    value:
      tool: "pip-audit"
      package: "requests"
      installed: "2.28.0"
      fix: "2.31.0"
      cve: "CVE-2024-12345"
    severity: fail
```

## Evidence Collection Rules

1. **Every rule that deducts points must produce at least one evidence item.**
2. **Passing rules should also produce evidence** — confirms the check ran.
3. **Evidence is immutable** — once generated, never modified by scoring or reporting.
4. **Evidence can reference files in the workspace** — paths must be relative to workspace root.
5. **Command evidence captures stdout, stderr, and exit code** — partial output is acceptable if the full output is available as a workspace file.

## Evidence Storage

During an audit run, evidence is stored in memory as structured objects. After all audits complete, the report engine packages evidence into each output format.

For long-term storage, evidence is serialized to the report output directory:

```
reports/{team_name}/
  evidence/
    infrastructure.json
    testing.json
    documentation.json
    security.json
    runtime.json
    engineering.json
    mlops.json
```

---

## Functional Requirements

| ID | Requirement |
|----|-------------|
| FR-EV-01 | Every audit rule that deducts points must produce at least one evidence item |
| FR-EV-02 | Passing rules must produce evidence confirming the check ran |
| FR-EV-03 | Evidence must be immutable once generated |
| FR-EV-04 | File evidence paths must be relative to workspace root |
| FR-EV-05 | Command evidence must capture stdout, stderr, exit code |
| FR-EV-06 | Metric evidence must include value, optional unit, and optional threshold |
| FR-EV-07 | Evidence must be serializable to JSON for long-term storage |
| FR-EV-08 | Evidence must include timestamp, source plugin, and severity |

---

## Acceptance Criteria

| Criterion | Verification |
|-----------|-------------|
| AC-EV-01 | Given a passing audit rule, evidence with severity "pass" is created |
| AC-EV-02 | Given a failing audit rule, evidence with severity "fail" is created |
| AC-EV-03 | Given an audit result, all evidence items are immutable after generation |
| AC-EV-04 | Given a JSON-serialized evidence set, re-deserialization produces identical data |
| AC-EV-05 | Given a command evidence item, stdout, stderr, and exit code are captured correctly |
| AC-EV-06 | Given a missing file, evidence contains a relative path to the expected location |

---

## Design Summary

The evidence model makes Heimdall transparent. Every score is traceable to specific, inspectable artifacts. A repository owner can see exactly what was checked, what passed, what failed, and where to look for fixes.
