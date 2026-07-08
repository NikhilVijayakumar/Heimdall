# Competitor and Tool Landscape

> **Document ID:** TAP-EXTERNAL-001  
> **Status:** Draft  
> **Version:** 0.1

---

## Purpose

Survey the existing tools and platforms that overlap with the Heimdall TAP vision. This informs design decisions by identifying what exists, what gaps remain, and how Heimdall differentiates.

---

## Comparison Matrix

| Tool | Audits | Scores | Relative Grading | Evidence Model | Plugin System | Offline-First | Repo Source Abstraction |
|---|---|---|---|---|---|---|---|
| **Heimdall TAP** | ✓ | ✓ | ✓ (statistical) | ✓ (structured) | ✓ (isolated) | ✓ | ✓ (Git/ZIP/Folder) |
| SonarQube | ✓ | ✓ | ✗ | ~ (issues only) | ✓ (extensions) | ~ | ✗ (Git only) |
| CodeClimate | ✓ | ✓ (GPA) | ✗ | ✗ | ~ | ✗ | ✗ (Git only) |
| GitHub CodeQL | ✓ | ~ (alerts) | ✗ | ~ (SARIF) | ✗ | ✗ | ✗ (GitHub only) |
| ESLint / Ruff | ✓ (lint) | ✗ | ✗ | ✗ | ✓ (rules) | ✓ | ✓ (file-based) |
| pytest / coverage | ✓ (test) | ✗ | ✗ | ✗ | ✓ (plugins) | ✓ | ✓ (file-based) |
| DVC / MLflow | ~ (tracking) | ✗ | ✗ | ✗ | ✓ (plugins) | ~ | ✓ (file-based) |
| traditional rubrics | ~ | ✓ | ~ (manual) | ✗ | ✗ | ✓ | ✗ |
| GitHub Classroom | ~ (auto-grading) | ✓ | ✗ | ✗ | ✗ | ✗ | ✗ (GitHub only) |

---

## Gap Analysis

### What Existing Tools Do Well

- **SonarQube**: Deep static analysis, tech debt quantification, historical trends
- **CodeClimate**: Maintainability GPA, PR review integration
- **GitHub CodeQL**: Semantic code analysis, CVE detection
- **ESLint / Ruff**: Fast, focused linting
- **pytest / coverage**: Industry-standard testing with rich plugin ecosystem

### Where Heimdall Differentiates

| Gap | Existing Tools | Heimdall Approach |
|---|---|---|
| **Cross-pillar evaluation** | Each tool covers one domain | One platform audits infrastructure, docs, testing, security, engineering, MLOps, runtime — unified scoring |
| **Relative statistical grading** | Absolute scores only | Robust Z-score with bounded tanh bonus per pillar |
| **Evidence transparency** | Scores without explanation at tool boundary | Every deduction references a specific evidence artifact |
| **Repository source abstraction** | Git-only or platform-locked | Git, ZIP, and local folder produce identical audit results |
| **Offline-first design** | Network-dependent features baked in | Core audits always work offline; network features are opt-in enhancements |
| **Competition scoring as configuration** | Separate scoring logic per competition | Competition = YAML config, not custom code |
| **Plugin isolation** | Plugins share context and scoring concerns | Plugins never communicate, never touch scoring |

---

## Design Inspiration

| Pattern | Source | Adaptation |
|---|---|---|
| Plugin discovery via entry points | pytest, ruff | Same pattern for audit plugin registration |
| Structured evidence model | SARIF (OASIS standard) | Simplified for audit context, extended with metric/benchmark types |
| MAD + Robust Z-score | Robust statistics literature | Applied per-pillar with tanh-smooth bonus |
| Offline-first testing | pytest (offline by default) | Same philosophy: tests mock network, fixtures committed to repo |
| YAML configuration | GitHub Actions, Docker Compose | Same human-editable, version-controllable approach |
| Pydantic models | FastAPI, LangChain | Same validation + serialization pattern |

---

## Key Insights

1. **No single existing tool spans all audit pillars.** Heimdall's differentiation is breadth + evidence transparency.
2. **Relative scoring with statistical rigor is absent from engineering tools.** Most tools compare against an absolute standard or provide raw metrics — none compute robust relative bonuses per pillar.
3. **Competition-specific scoring tools are ad hoc.** Each competition writes its own evaluator. Heimdall makes this configuration-driven.
4. **Offline-first is rare.** Most tools degrade or fail without network. Heimdall treats offline as a first-class constraint.
5. **Repository source abstraction is unique.** No tool treats ZIP/folder as equal to Git. This matters for hackathons and air-gapped environments.
