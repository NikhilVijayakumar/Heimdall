# 07-02: Statistical Grading

## Overview

After every repository receives absolute pillar scores, the statistical engine computes per-pillar distributions. This determines how exceptional each submission is relative to the field.

Relative scoring exists because two scenarios break traditional ranking:

1. **All teams are excellent** — forcing a 1st/2nd/3rd order when differences are noise.
2. **One team dominates** — hiding that achievement behind averaged scores.

Statistical grading solves both by computing a bounded bonus per pillar.

## Pipeline

```
Absolute Scores (per pillar)
         ↓
Compute Median  (per pillar)
         ↓
Compute Mean    (per pillar)
         ↓
Compute MAD     (per pillar)
         ↓
Compute Robust Z-score  (per pillar)
         ↓
Compute Relative Bonus  (per pillar)
         ↓
Adjusted Pillar Score
```

## Per-Pillar Statistics

Each pillar is treated independently. A team strong in testing but weak in infrastructure only gets relative credit for testing.

### Median

```
median = middle value of sorted pillar scores
```

For 5 teams: sort scores, take the 3rd value.

### Mean (Arithmetic Average)

```
mean = sum(scores) / n
```

Provided for reference and diagnostics. Median is the primary centrality estimator.

### MAD — Median Absolute Deviation

```
MAD = median(|x_i - median(X)|)
```

Where:

- `x_i` = each team's absolute pillar score
- `median(X)` = median of all pillar scores
- `|x_i - median(X)|` = absolute deviation from median
- `MAD` = median of those absolute deviations

### Why MAD Over Standard Deviation

Standard deviation measures spread around the mean. But standard deviation is sensitive to outliers because it squares deviations. With only 5 teams, a single extreme score inflates std dev significantly.

MAD uses the median as the center and takes absolute (not squared) deviations. It remains robust even when:

- Sample size is small (n=5)
- Distribution is non-normal
- Outliers exist
- Skew is present

For normally distributed data, `MAD ≈ 0.6745 × σ`. But we do not assume normality.

### Visualization

```
Scores:        [92, 85, 78, 45, 88]
Sorted:        [45, 78, 85, 88, 92]
Median:        85
Deviations:    [40, 7, 0, 3, 7]
Abs Deviations:[40, 7, 0, 3, 7]
Sorted Deviations:[0, 3, 7, 7, 40]
MAD:           7
```

Standard deviation for the same data: ~17.6. MAD is half that — because MAD does not let the 45 distort spread as much.

## Robust Z-Score

```
RobustZ = (x_i - median(X)) / (MAD × 1.4826)
```

The constant `1.4826` scales MAD to approximate standard deviation for normal distributions. This makes Robust Z interpretable the same way as standard Z-score while maintaining robustness.

Interpretation:

| RobustZ | Meaning |
|---------|---------|
| 0 | Score equals median |
| +1.0 | One MAD scale above median |
| -1.0 | One MAD scale below median |
| +2.0 | Two MAD scales above median |
| > 3.0 | Potential outlier (excellent) |
| < -3.0 | Potential outlier (poor) |

### Small-Sample Caveat

With only 5 teams, MAD can be zero if 3+ teams share the same median-adjacent score. When MAD = 0, RobustZ is undefined for that pillar. The engine detects this and assigns bonus = 0 — no relative adjustment for a pillar with insufficient spread.

## Implementation Contract

```python
class PillarStatistics(BaseModel):
    pillar: str
    scores: list[float]
    median: float
    mean: float
    mad: float
    robust_z_scores: dict[str, float]  # team → z
    n: int
    spread_detected: bool  # False when MAD ≈ 0
```

---

## Participating Components

| Component | Role |
|-----------|------|
| **Statistical Engine** | Computes per-pillar distributions, Z-scores, and bonuses |
| **Scoring Engine** | Provides absolute pillar scores for all repositories |
| **Competition configuration** | Provides bonus parameters (max magnitude, scaling factor, min teams) |
| **Report Generator** | Consumes statistics for report enrichment |

---

## Component Interactions

The Statistical Engine collects all `PillarScore` objects from the Scoring Engine across every repository. It processes each pillar independently: computes median, MAD, robust Z-score, then bonus. The engine runs only after all repositories have been scored. It produces per-pillar statistics that the Report Generator includes in team and aggregate reports.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| `PillarScore[]` (all repos) | Scoring Engine | Statistical Engine |
| Per-pillar median, MAD, Z-scores | Statistical Engine (memory) | Report Generator |
| Relative bonuses | Statistical Engine (memory) | Report Generator, Ranking |
| Too-few-teams flag | Statistical Engine | Report Generator (disclaimer) |

---

## Design Summary

Per-pillar statistics give each team a Robust Z-score per pillar. These become the input to the relative bonus calculation.

The engine is robust by design. Small samples do not produce false signals.
