# Heimdall Hackathon Pipeline Plan

Full pipeline: deterministic audit + semantic audit (multi-model) → combined scoring.

## Prerequisites

- Python 3.10+
- `pip install pyyaml matplotlib` (for charts)
- Team repos cloned
- LLM API keys configured for semantic audit (Gemini, DeepSeek, OpenAI, Claude)

## DB: knowledge.db

All data lives in `.samgraha/knowledge.db` (samgraha's unified knowledge store).

| Table | Purpose |
|---|---|
| `hackathon_teams` | Team definitions (path=team_name, metadata=JSON with repo_path, members, etc.) |
| `hackathon_domains` | Domain lookup with det_weight/sem_weight splits |
| `hackathon_deterministic_scores` | Per-team domain det scores |
| `hackathon_semantic_runs` | Per-team domain model scores (multi-model) |
| `hackathon_semantic_dimension_scores` | Dimension breakdown per model run |
| `hackathon_semantic_findings` | Strengths/weaknesses/recommendations |

**No separate `hackathon.db`** — everything queries `knowledge.db` directly.

## Pipeline Steps

### Step 0: Clone Repos

```bash
cd /home/dell/PycharmProjects/Heimdall
python clone_from_data.py --output-root .
```

Clones all 5 team repos into `.heimdall/.hackathon/<team>/` (matching DB `repo_path`).

### Step 1: Initialize Schema + Teams

Registers teams from `config/data.json` into `knowledge.db`, creates tables, seeds domains.

```bash
python .samgraha/scripts/schema/init_schema.py
python .samgraha/scripts/usecase-1-init/run_hackathon.py \
  --standard python_hackathon \
  --deterministic-only
```

Domains: infrastructure, engineering, testing, documentation, security, mlops, runtime, team_workflow, data_quality, ai_explanations

Det scores stored in `hackathon_deterministic_scores`.

### Step 2: Run Semantic Audit (Multi-Model)

Run semantic audit for each team×domain×model combination. Each model independently gathers evidence and scores.

```bash
# For each model (gemini-3.1-pro, gemini-3.5-flash, opencode/big-pickle, deepseek):
python .samgraha/scripts/usecase-2-semantic/run_semantic_audit.py \
  --standard python_hackathon \
  --model <model-name> \
  --team <team-name> \
  --domain <domain-key>
```

Semantic scores stored in `hackathon_semantic_runs`. Dimension scores in `hackathon_semantic_dimension_scores`.

The semantic mean across all models is computed via `hackathon_semantic_domain_means` view.

### Step 3: Calculate Scores

Z-score adjustment + leaderboard. Use `--mode both` to combine deterministic + semantic.

```bash
python .samgraha/scripts/run_calculate.py \
  --standard python_hackathon \
  --mode both \
  --output-dir docs/report
```

**Scoring formula:**
```
raw_score = det_weight × det_score + sem_weight × semantic_mean
```

Where:
- `det_weight`/`sem_weight` per domain from `hackathon_domains` table
- `semantic_mean` = AVG(overall_score) across all models

Reads from `knowledge.db`, outputs: `leaderboard.json`, `leaderboard.md`, `domain_stats.json`

### Step 4: Render Markdown + Charts

Per-team markdown reports + PNG charts.

```bash
python .samgraha/scripts/run_render.py \
  --standard python_hackathon \
  --mode both \
  --output-dir docs/report
```

Outputs: `docs/report/<team>/` markdown files, `docs/report/charts/` PNGs

### Step 5: HTML Reports

Standalone HTML with embedded charts.

```bash
python .samgraha/scripts/run_html.py \
  --standard python_hackathon \
  --mode both \
  --output-dir docs/report
```

Outputs: `docs/report/html/<team>.html`

### Step 6: PDF Reports

Merge HTML pages into PDFs.

```bash
python .samgraha/scripts/run_pdf.py \
  --standard python_hackathon \
  --output-dir docs/report/pdfs
```

Outputs: `docs/report/pdfs/<team>.pdf`

---

## Model Analytics

The pipeline automatically generates model analytics reports showing:
- **Strictness ranking**: Which models score lowest (strictest) to highest (most generous)
- **Consistency ranking**: Which models have the most stable scores
- **Per-domain breakdown**: How each model performs across different domains
- **Team-specific view**: How each team was scored by each model vs global averages

### Generated Files

```
docs/report/
  model-analytics.md          # Global model analytics
  model-analytics.html        # Global model analytics (HTML)
  <team>-model-analytics.md   # Team-specific model analytics
  <team>-model-analytics.html # Team-specific model analytics (HTML)
  charts/
    model-strictness.png      # Model strictness comparison chart
    model-domain-heatmap.png  # Model × domain heatmap
    <team>-model-scores.png   # Team's model scores chart
```

### Sharing with Teams

Each team can view their `<team>-model-analytics.html` to see:
- Their scores from each model
- How they compare to global model averages
- Which models scored them higher/lower than average

---

## One-Command Alternative

Run the full pipeline at once (both det + sem):

```bash
python .samgraha/scripts/run_pipeline.py \
  --standard python_hackathon \
  --mode both \
  --no-stop
```

## Domain Weights & Det/Sem Split

| Domain | Weight | det_weight | sem_weight |
|--------|--------|------------|------------|
| infrastructure | 8 | 0.70 | 0.30 |
| engineering | 12 | 0.30 | 0.70 |
| testing | 12 | 0.70 | 0.30 |
| documentation | 5 | 0.60 | 0.40 |
| security | 10 | 0.40 | 0.60 |
| mlops | 10 | 0.60 | 0.40 |
| runtime | 15 | 0.60 | 0.40 |
| team_workflow | 8 | 1.00 | 0.00 |
| data_quality | 10 | 0.00 | 1.00 |
| ai_explanations | 10 | 0.00 | 1.00 |

**To update:** Edit `.samgraha/calculation/aggregation/domain/*.yaml` then re-run `init_schema.py`.

## Output Structure

```
docs/report/
  leaderboard.json
  leaderboard.md
  domain_stats.json
  model-analytics.md           # Global model analytics
  model-analytics.html         # Global model analytics (HTML)
  charts/
    *.png
    model-strictness.png       # Model strictness chart
    model-domain-heatmap.png   # Model × domain heatmap
    <team>-model-scores.png    # Team's model scores
  html/
    <team>.html
    model-analytics.html       # Global model analytics
    <team>-model-analytics.html  # Team-specific model analytics
  pdfs/
    <team>.pdf
  <team>/
    <domain>.md
    model-analytics.md         # Team-specific model analytics
```
