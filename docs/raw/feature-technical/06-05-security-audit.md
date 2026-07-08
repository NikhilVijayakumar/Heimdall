# 06-05 Security Audit

**Phase:** Engineering Audit → Security

---

## Purpose

Identify secrets leakage, insecure coding patterns, vulnerable dependencies, problematic software licenses, and unsafe deserialization surfaces in the repository.

---

## Audit Scope

| Category | Checks |
|---|---|
| Secrets scanning | Hardcoded API keys, tokens, passwords, private keys in source files. Patterns: `-----BEGIN.*PRIVATE KEY-----`, `sk-[a-zA-Z0-9]{20,}`, `AKIA[0-9A-Z]{16}`, `ghp_[a-zA-Z0-9]{36}`, `xox[bpsa]-[a-zA-Z0-9]{10,}` |
| Bandit (Python) | All `*.py` files scanned with Bandit default rules. `HIGH` and `MEDIUM` confidence findings collected. |
| Dependency vulnerabilities | Parse lock files (`requirements.txt`, `Pipfile.lock`, `poetry.lock`, `package-lock.json`, `Cargo.lock`), compare against advisory databases. |
| License issues | Extract declared licenses from manifests. Flag non-OSI-approved / proprietary / unknown licenses. |
| Unsafe serialization | Code scan for `pickle.loads`, `yaml.load` (without `Loader=`), `eval()`, `exec()`, `marshal.load`, `shelve.open`, `joblib.load` (untrusted source). |

**Exclusions:** Network service scanning, SAST beyond Bandit, SBOM generation (future).

---

## Evidence Collected

| Evidence | Format | Source |
|---|---|---|
| Secret findings | `{"file": str, "line": int, "type": str}[]` | Regex scan (file content) |
| Bandit findings | `{"file": str, "line": int, "issue": str, "severity": str, "confidence": str}[]` | Bandit JSON output |
| Dependency vulnerabilities | `{"package": str, "version": str, "advisory": str, "severity": str}[]` | `pip-audit` or equivalent |
| License issues | `{"package": str, "license": str, "osi_approved": bool}[]` | Manifest parse |
| Unsafe deserialization sites | `{"file": str, "line": int, "function": str}[]` | Code content scan |
| Total findings (by severity) | `{"critical": int, "high": int, "medium": int, "low": int}` | Aggregated |
| Mode flag | `"online"` or `"offline"` | Execution context |

Evidence is written to `evidence/security.json`.

---

## Scoring Criteria

| Criterion | Weight | Condition |
|---|---|---|
| Secrets found | 25% | 0 secrets = full; ≥1 secret = zero cap |
| Bandit HIGH findings | 20% | 0 = full; each HIGH = −10% |
| Bandit MEDIUM findings | 10% | 0 = full; each MEDIUM = −5% |
| Dependency vulnerabilities (critical/high) | 25% | 0 = full; each CVE = −5% capped at −25% |
| License issues | 10% | All OSI-approved = full; each non-OSI = −5% |
| Unsafe deserialization | 10% | 0 sites = full; each site = −5% |

**Penalties:**

| Finding | Deduction |
|---|---|
| Any secret committed to tracked file | −25% (immediate zero for that criterion) |
| Bandit HIGH + dependency CRITICAL combined > 5 | Score capped at 20/100 |
| Repository has no lock file (unpinned deps) | −10% |

**Offline mode:** Dependency vulnerability scanning is skipped. Scoring denominator is reduced (vulnerability criterion removed). Evidence notes `"dependency_scan": "skipped_offline"`.

**Online mode:** Full scan including advisory database queries.

---

## Dependencies

| Dependency | Purpose |
|---|---|
| Discovery capabilities | Language detection filters scanner selection |
| Workspace file tree | File scan targets |
| `bandit` (Python package) | Python static security analysis |
| `pip-audit` or `osv-detector` | Vulnerability database lookup (online) |
| `re` | Secrets and unsafe-call pattern matching |
| `json` | Bandit output parsing |

**Online mode requires network.** Offline mode runs all checks except dependency vulnerability scanning.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Security plugin** | Executes all security audit rules |
| **Discovery** | Provides language capabilities to filter scanner selection |
| **Workspace** | Provides file tree for secret scanning, Bandit, and code analysis |
| **Scoring Engine** | Applies configured weights and penalty rules |

---

## Component Interactions

The Security plugin scans workspace files for secrets patterns, invokes Bandit on Python files, parses lock files for dependency vulnerabilities (online mode), and checks for unsafe deserialization calls. Each check is independent — a Bandit failure does not block secrets scanning. Results are aggregated into a single AuditResult with categorized evidence.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Secret findings | Security plugin (memory) | Scoring Engine, Report Generator |
| Bandit findings | Security plugin (memory) | Scoring Engine |
| Dependency vulnerabilities | Security plugin (memory) | Scoring Engine (online only) |
| License issues | Security plugin (memory) | Scoring Engine |
| Unsafe deserialization sites | Security plugin (memory) | Scoring Engine, Report Generator |
| Mode flag (online/offline) | Execution context | Security plugin, Report Generator |
