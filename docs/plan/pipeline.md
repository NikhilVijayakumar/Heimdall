# Heimdall Hackathon Pipeline Plan

Full deterministic-only pipeline (skipping semantic audit + analysis).

## Prerequisites

- Python 3.10+
- `pip install pyyaml matplotlib` (for charts)
- Team repos cloned

## DB: knowledge.db

All data lives in `.samgraha/knowledge.db` (samgraha's unified knowledge store).

| Table | Purpose |
|---|---|
| `documents` | Teams (path=team_name, metadata=JSON with repo_path, members, etc.) |
| `standard_audit_runs` | Domain scores (pipeline=domain, score, report embeds doc_id) |
| `audit_results` | Individual findings per team |
| `semantic_reports` | Narrative sections (for later semantic phase) |

**No separate `hackathon.db`** — everything queries `knowledge.db` directly.

## Pipeline Steps

### Step 0: Clone Repos

```bash
cd /home/dell/PycharmProjects/Heimdall
python clone_from_data.py --output-root .
```

Clones all 5 team repos into `.hackathon/<team>/` (matching DB `repo_path`).

### Step 1: Initialize Teams + Run Deterministic Audit

Registers teams from `config/data.json` into `knowledge.db`, then runs 9 domain audits.

```bash
`python .samgraha/scripts/usecase-1-init/run_hackathon.py \
  --standard python_hackathon \
  --deterministic-only`
```

Domains: infrastructure, engineering, testing, documentation, security, mlops, runtime, team_workflow, data_quality, ai_explanations

Scores stored in `knowledge.db.standard_audit_runs`.

### Step 2: Calculate Scores

Z-score adjustment + leaderboard. Use `--mode det` to ignore semantic scores.

```bash
python .samgraha/scripts/run_calculate.py \
  --standard python_hackathon \
  --mode det \
  --output-dir docs/report
```

Reads from `knowledge.db`, outputs: `leaderboard.json`, `leaderboard.md`, `domain_stats.json`

### Step 3: Render Markdown + Charts

Per-team markdown reports + PNG charts.

```bash
python .samgraha/scripts/run_render.py \
  --standard python_hackathon \
  --mode det \
  --output-dir docs/report
```

Outputs: `docs/report/<team>/` markdown files, `docs/report/charts/` PNGs

### Step 4: HTML Reports

Standalone HTML with embedded charts.

```bash
python .samgraha/scripts/run_html.py \
  --standard python_hackathon \
  --mode det \
  --output-dir docs/report
```

Outputs: `docs/report/html/<team>.html`

### Step 5: PDF Reports

Merge HTML pages into PDFs.

```bash
python .samgraha/scripts/run_pdf.py \
  --standard python_hackathon \
  --output-dir docs/report/pdfs
```

Outputs: `docs/report/pdfs/<team>.pdf`

---

## One-Command Alternative

Run the full pipeline at once (deterministic only):

```bash
python .samgraha/scripts/run_pipeline.py \
  --standard python_hackathon \
  --mode det \
  --no-stop
```

## Output Structure

```
docs/report/
  leaderboard.json
  leaderboard.md
  domain_stats.json
  charts/
    *.png
  html/
    <team>.html
  pdfs/
    <team>.pdf
  <team>/
    <domain>.md
```
