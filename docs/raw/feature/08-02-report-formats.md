# 08-02: Report Formats

## Overview

Heimdall generates reports in multiple formats. Each format targets a different audience and use case. Every format answers the same five questions.

## The Five Questions

Every report must answer:

1. **What was evaluated?** — Repository name, source, language, metadata.
2. **How was it evaluated?** — Which audits ran, which rules were checked, which plugins.
3. **What evidence was collected?** — Raw findings, logs, metrics, coverage data.
4. **Why was this score assigned?** — Per-pillar breakdown, deductions with evidence references.
5. **How can the repository improve?** — Actionable recommendations with rule references.

If a report cannot answer all five, the report is incomplete.

## Format Comparison

| Feature | Markdown | HTML | JSON | CSV | PDF (planned) |
|---------|----------|------|------|-----|---------------|
| Human-readable | ✓ | ✓ | ~ | ~ | ✓ |
| Machine-parseable | ~ | ~ | ✓ | ✓ | ✗ |
| Embedded evidence | ✓ | ✓ | ✓ | ✗ | ✓ |
| Rich formatting | ~ | ✓ | ✗ | ✗ | ✓ |
| Linkable sections | ✓ | ✓ | ✗ | ✗ | ✓ |
| Visual charts | ✗ | ✓ | ✗ | ✗ | ✓ |
| Multi-file output | ~ | ✓ | ✓ | ✓ | ~ |
| CI-friendly | ✓ | ✓ | ✓ | ✓ | ✗ |
| Historical diff | ~ | ~ | ✓ | ✓ | ✗ |

## Markdown Reports

Target: Humans reading in a terminal, repository README, or PR comment.

Content:

```markdown
# Heimdall Engineering Audit Report

## Repository
- Name: my-ml-project
- Source: git@github.com/org/repo.git
- Language: Python 3.12
- Audit Date: 2026-07-08

## Summary
| Pillar | Score | Weighted | Bonus | Adjusted |
|--------|-------|----------|-------|----------|
| Infrastructure | 85/100 | 17.0 | +7.6% | 91.5 |
| Testing | 72/100 | 18.0 | -1.0% | 71.3 |
| ... | ... | ... | ... | ... |

**Technical Score: 15.24 / 20**

## Pillar Details

### Infrastructure (85/100)
- ✓ Dockerfile found
- ✓ Offline build passed (12.3s)
- ✗ GPU memory exceeded (10240 MB / 8192 MB max)
  → Reduce batch size or enable memory growth

## Recommendations
1. Add project overview doc (documentation)
2. Fix 3 broken links in README (documentation)
3. Reduce batch size to fit GPU memory (infrastructure)
```

File: `reports/{team}/report.md`

## HTML Reports

Target: Stakeholders, competition judges, management.

Features:

- Embedded CSS for standalone viewing
- Collapsible evidence sections
- Per-pillar color-coded score bars
- Sortable tables
- Responsive layout
- Print-friendly

```html
<!DOCTYPE html>
<html>
<head>
  <title>Heimdall Audit — my-ml-project</title>
  <style>
    /* Standalone, no external dependencies */
  </style>
</head>
<body>
  <!-- Same structure as markdown, richer presentation -->
</body>
</html>
```

File: `reports/{team}/report.html`

Evidence is expandable via details/summary elements. Recommendations are highlighted. Scores use visual progress bars.

## JSON Reports

Target: CI systems, automated tooling, historical storage.

Schema:

```json
{
  "report_version": "1.0",
  "generated_at": "2026-07-08T10:00:00Z",
  "repository": {
    "name": "my-ml-project",
    "source": "git@github.com/org/repo.git",
    "language": "python",
    "language_version": "3.12"
  },
  "scores": {
    "absolute": {
      "infrastructure": 85,
      "testing": 72,
      "documentation": 60,
      "security": 88,
      "engineering": 78,
      "mlops": 45,
      "runtime": 74
    },
    "bonuses": {
      "infrastructure": 0.076,
      "testing": -0.01,
      "documentation": 0.0,
      "security": 0.096,
      "engineering": 0.02,
      "mlops": 0.0,
      "runtime": -0.03
    },
    "technical_score": 15.24
  },
  "evidence": { ... },
  "recommendations": [ ... ]
}
```

File: `reports/{team}/report.json`

## CSV Reports

Target: Aggregation, spreadsheets, multi-team comparison.

Format: One row per team per pillar.

```csv
team,pillar,absolute,bonus,adjusted,technical_score
my-ml-project,infrastructure,85,0.076,91.5,15.24
my-ml-project,testing,72,-0.01,71.3,15.24
...
other-team,infrastructure,78,-0.05,74.1,13.80
```

File: `reports/{team}/pillar_scores.csv` (per-team) or `reports/competition_scores.csv` (aggregate).

Aggregate CSV includes final technical scores:

```csv
rank,team,infrastructure,testing,documentation,security,engineering,mlops,runtime,technical_score
1,my-ml-project,91.5,71.3,60.0,96.4,79.6,45.0,69.8,15.24
2,other-team,74.1,88.2,82.0,70.0,81.0,50.0,76.0,14.60
```

## PDF Reports (Planned)

Target: Printed handouts, formal competition results.

Planned features:

- Cover page with team name and score
- Per-pillar charts (bar, radar)
- Evidence appendix
- QR code linking to JSON data
- Font-backed, no LaTeX dependency (WeasyPrint or Playwright)

## Report Generator Architecture

```python
class ReportGenerator(ABC):
    @abstractmethod
    def generate(self, context: ReportContext) -> Report: ...

class MarkdownReportGenerator(ReportGenerator): ...
class HtmlReportGenerator(ReportGenerator): ...
class JsonReportGenerator(ReportGenerator): ...
class CsvReportGenerator(ReportGenerator): ...
```

Each generator receives the full `ReportContext` which includes:

- All `PillarResult` objects
- All `PillarStatistics`
- All computed bonuses
- Configuration and weights
- Repository metadata

No generator touches the audit, scoring, or statistical engines.

---

## Functional Requirements

| ID | Requirement |
|----|-------------|
| FR-RF-01 | Every report format must answer all five audit questions |
| FR-RF-02 | Markdown reports must be readable in a terminal and as PR comments |
| FR-RF-03 | HTML reports must be standalone (embedded CSS, no external dependencies) |
| FR-RF-04 | JSON reports must be machine-parseable and follow a documented schema |
| FR-RF-05 | CSV reports must support multi-team aggregation via competition_scores.csv |
| FR-RF-06 | All formats must include per-pillar scores, evidence, and recommendations |
| FR-RF-07 | Reports must include a timestamp and platform version for audit trail |

---

## Acceptance Criteria

| Criterion | Verification |
|-----------|-------------|
| AC-RF-01 | Given an audit result, a Markdown report is produced without errors |
| AC-RF-02 | Given an audit result, a JSON report round-trips through deserialization correctly |
| AC-RF-03 | Given a competition with 3 teams, the CSV aggregate correctly lists all teams and scores |
| AC-RF-04 | Given an HTML report, it renders correctly in a browser without network access |
| AC-RF-05 | Given any report, all five audit questions are answered in its content |
| AC-RF-06 | Given a report with recommendations, each recommendation references a specific evidence item |

---

## Design Summary

Format diversity ensures Heimdall fits any workflow. Humans read HTML and Markdown. Machines consume JSON and CSV. The five-question contract guarantees every format is complete.
