# Heimdall — Original Design Notes

> **Status:** Historical reference  
> **Purpose:** Raw design notes that preceded the formal documentation.  
> For canonical docs, see `docs/raw/`.

---

## Origin

Heimdall started as a competition scoring tool. During design, it became clear the scope was larger: an **Engineering Audit Platform** that happens to produce competition scores. The name Heimdall (Norse sentinel) was chosen because the platform is a guardian of the engineering pipeline, not just a scorer.

## Core Design Split

The key insight that shaped the architecture:

| Separation | Why |
|---|---|
| **Auditing from Scoring** | Plugins audit; scoring is a separate engine. Same audit data can feed different scoring configurations. |
| **Absolute from Relative** | Absolute score = engineering quality in isolation. Relative bonus = statistical comparison. Never mixed. |
| **Plugin Isolation** | No plugin talks to another. No plugin sees scoring. A security plugin crash never affects documentation audit. |
| **Repository Source Abstraction** | Git, ZIP, and folder → same workspace. The audit engine never knows the source type. |

## Repository Source Abstraction (Original Sketch)

```
Git Repository
        │
        ├────────────┐
        │            │
ZIP File        Local Folder
        │            │
        └──────┬─────┘
               ▼
      Repository Adapter
               ▼
       Common Repository Model
```

Each adapter implements: `prepare()`, `discover()`, `metadata()`, `cleanup()`.

## Proposed Package Structure

```
technical_audit/
├── cli/
├── adapters/ (git, zip, folder)
├── workspace/
├── audit/ (infrastructure, testing, documentation, security, mlops, runtime, engineering, repository)
├── scoring/ (absolute, statistics, normalization, ranking)
├── reports/ (markdown, html, json, csv)
├── plugins/
├── models/
├── config/
├── assets/
└── tests/
```

## Technology Decisions (Original Rationale)

| Decision | Rationale |
|---|---|
| **Python 3.12+** | Ecosystem exists (GitPython, pytest, bandit, numpy, scipy, rich, typer). Not CPU-bound. |
| **uv** over pip | Faster, reliable locking, simple. |
| **Typer** | Zero-boilerplate CLI from type annotations. |
| **YAML config** | Human-editable. Validated through Pydantic. |
| **Pydantic v2** | Validation + serialization for all models. |
| **NumPy / SciPy** | Statistics already implemented. |
| **GitPython / dulwich** | Works without shelling out to git. |
| **zipfile / pathlib / shutil** | Zero deps for archive handling. |
| **rich / jinja2** | Terminal output + template-based reports. |

## Statistical Engine (Original Formula)

```
For each pillar:
  Absolute Score → Median → MAD → Robust Z-score → Relative Bonus
```

**Bonus formula:** `clamp(0.10 × tanh(RobustZ), -10%, +10%)`

**Why Robust Z-score (MAD) over standard deviation:** With ~5 teams, std dev is unstable. MAD uses median and absolute deviations, remaining robust with small samples, outliers, and non-normal distributions.

**Why tanh:** Smooth S-curve, continuous, no threshold discontinuities. A team at median gets ~0 bonus. A team at Z=1.0 gets ~7.6%. Extreme outliers hit ±10% cap.

## Final Score Formula

```
Adjusted Pillar = Absolute × (1 + Bonus)
Raw Total = Σ Adjusted Pillars
Technical Score = (Raw Total / 700) × 20
```

## Key Limitations Identified (Original)

1. **Robust Z-score with very small samples** — If MAD ≈ 0, bonus = 0 for that pillar.
2. **Repository language diversity** — Language-specific checks are optional; only score what is applicable.
3. **Repository completeness** — Some teams submit only models, others full source. Rules must be clear.
4. **Git metadata availability** — ZIP/folder submissions lack commit history. Git metrics are informational only.
5. **Offline dependency installation** — Distinguish offline-only from enhanced-online audits.
6. **Dynamic runtime risks** — Every runtime audit executes in isolated sandbox (Docker) with resource limits.
7. **Language-neutral runtime measurement** — Measure user-defined entry point, not process startup.

## Design Constraints Carried Forward

- The platform should **never require Git**. Git provides richer metadata when available.
- **Scoring is just another output.** Competition mode is a configuration, not a separate system.
- **Every deduction contains evidence.** No point is subtracted without explanation.
- **Reports answer five questions:** What was evaluated? How? What evidence? Why this score? How to improve?

## Forward References

| Concept | Formalized In |
|---|---|
| Vision and problem statement | `docs/raw/vision/01-vision.md` |
| Philosophy and design principles | `docs/raw/philosophy/02-philosophy.md` |
| Domain model and entities | `docs/raw/architecture/03-domain-model.md` |
| System architecture and component interaction | `docs/raw/architecture/04-system-overview.md` |
| Plugin architecture | `docs/raw/architecture/09-01-plugin-architecture.md` |
| Technology selection rationale | `docs/raw/engineering/05-01-technology-selection.md` |
| Build and code standards | `docs/raw/engineering/05-02-build-standards.md` |
| Testing standards | `docs/raw/engineering/05-03-testing-standards.md` |
| Audit specifications | `docs/raw/feature-technical/06-01-*.md` through `06-08-*.md` |
| Scoring and statistics | `docs/raw/feature-technical/07-01-*.md` through `07-03-*.md` |
| Evidence and report model | `docs/raw/feature/08-01-evidence-model.md`, `08-02-report-formats.md` |
| Roadmap | `docs/raw/vision/10-roadmap.md` |
