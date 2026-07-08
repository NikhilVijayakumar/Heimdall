# 07-03: Relative Bonus

## Overview

Relative bonus translates statistical significance into score adjustments. A team that genuinely outperforms the field gets credit. A team that merely equals the field gets no adjustment. No team loses more than 10% or gains more than 10% on any pillar.

## The Bonus Formula

```
Bonus = clamp(0.10 × tanh(RobustZ), -0.10, +0.10)
```

Where:

| Term | Meaning |
|------|---------|
| `RobustZ` | Robust Z-score for this team in this pillar |
| `tanh` | Hyperbolic tangent — smooth S-curve, output range (-1, +1) |
| `0.10` | Maximum bonus magnitude (10%) |
| `clamp(..., -0.10, +0.10)` | Safety bounds, never exceed ±10% |

### Why tanh?

`tanh` maps any real number to (-1, +1) smoothly.

```
tanh(0)   = 0.0
tanh(1)   ≈ 0.76
tanh(2)   ≈ 0.96
tanh(3)   ≈ 0.995
tanh(-2)  ≈ -0.96
```

This means:

- A team at the median gets bonus ≈ 0 (no adjustment).
- A team with RobustZ = 1.0 gets ~7.6% bonus.
- A team with RobustZ = 2.0 gets ~9.6% bonus (near cap).
- Extreme outliers (RobustZ > 3) hit the ±10% cap.

No threshold discontinuities. No arbitrary tier bins. Smooth transitions.

## Adjusted Pillar Score

```
Adjusted Pillar = Absolute Pillar × (1 + Bonus)
```

### Examples

| Absolute | Bonus | Adjusted |
|----------|-------|----------|
| 85 | +0.076 | 91.5 |
| 85 | 0.000 | 85.0 |
| 85 | -0.050 | 80.8 |
| 72 | +0.096 | 78.9 |
| 92 | -0.030 | 89.2 |

The bonus is multiplicative, not additive. A team with a higher absolute score gets more absolute benefit from the same bonus percentage — proportionally fair.

## Final Technical Score

```
Raw Total = Σ Adjusted Pillar (across all pillars)
```

Then:

```
Technical Score = (Raw Total / 100) × 20
```

### Example

| Pillar | Absolute | Bonus | Adjusted |
|--------|----------|-------|----------|
| Infrastructure | 85 | +0.076 | 91.5 |
| Engineering | 78 | +0.020 | 79.6 |
| Testing | 92 | -0.010 | 91.1 |
| Documentation | 60 | +0.000 | 60.0 |
| Security | 88 | +0.096 | 96.4 |
| MLOps | 45 | +0.000 | 45.0 |
| Runtime | 72 | -0.030 | 69.8 |

```
Raw Total = 91.5 + 79.6 + 91.1 + 60.0 + 96.4 + 45.0 + 69.8 = 533.4
Technical Score = (533.4 / 700) × 20 = 15.24
```

## Cap Behavior

The clamp ensures:

- No pillar exceeds a 10% bonus even if the team is infinitely better.
- No pillar takes more than a 10% penalty even if the team is infinitely worse.
- A team cannot lose more than 10% of any pillar due to strong competition.
- A team cannot gain more than 10% of any pillar due to weak competition.

This protects against runaway scores in small samples.

## Edge Cases

### MAD = 0 (no spread)
Bonus = 0. No relative adjustment. The pillar had insufficient variance to meaningfully compare.

### n < 3 (too few teams)
Bonus = 0 for all teams. Relative scoring requires at least 3 submissions.

### Single outlier pulling MAD
MAD is robust. One extreme value has limited influence. The tanh clamp further limits impact.

## Configuration

```yaml
# relative_bonus.yaml
bonus:
  max_magnitude: 0.10        # ±10% cap
  scaling_factor: 0.10       # multiplier on tanh(RobustZ)
  constant: 1.4826           # MAD-to-sigma scaling
  min_teams: 3               # minimum teams for relative scoring
  zero_tolerance: 0.001      # MAD below this → treated as zero
```

All values configurable per competition.

---

## Participating Components

| Component | Role |
|-----------|------|
| **Statistical Engine** | Computes relative bonuses from robust Z-scores |
| **Scoring Engine** | Provides absolute scores that bonuses modify |
| **Bonus configuration** | YAML-defined max_magnitude, scaling_factor, min_teams |
| **Ranking** (optional) | Combines adjusted scores into competition ranking |
| **Report Generator** | Includes adjusted scores and bonus breakdown in output |

---

## Component Interactions

The Statistical Engine computes bonuses per pillar per team using the tanh formula. The Scoring Engine multiplies absolute scores by `(1 + bonus)` to produce adjusted scores. The Ranking module (competition mode only) sums adjusted scores and normalizes to a 20-point technical score. The Report Generator formats adjusted scores alongside original absolute scores for transparency.

---

## Data Ownership

| Data | Owner | Consumer |
|------|-------|----------|
| Robust Z-scores | Statistical Engine | Bonus computation |
| Per-pillar bonuses | Statistical Engine (memory) | Report Generator, Ranking |
| Adjusted pillar scores | Scoring Engine (computed) | Report Generator, Ranking |
| Final technical score | Ranking (computed) | Report Generator |
| Bonus configuration | Configuration loader | Statistical Engine |

---

## Design Summary

Relative bonus is the final step before report generation. It produces the competition score while keeping the audit trail clean:

- Absolute scores are untouched (visible in reports).
- Relative bonuses are itemized per pillar (visible in reports).
- The final technical score is derived, never the source.
