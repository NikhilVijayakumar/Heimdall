"""
model_analytics.py — Compute model performance analytics for hackathon scoring.

Analyzes semantic audit results across models to determine:
- Model strictness (average scores)
- Model consistency (score variance)
- Per-domain model performance
- Per-team per-model breakdown

Used by templates to show teams how different models scored them.
"""
import sqlite3
from collections import defaultdict
from typing import Any

# Minimum number of evaluations required for a model to be included in
# rankings and insight text. Models below this threshold are excluded from
# strictness/consistency rankings to avoid misleading conclusions from
# sparse data.
MIN_COUNT_THRESHOLD = 5


def compute_model_analytics(conn: sqlite3.Connection, standard: str = "python_hackathon") -> dict[str, Any]:
    """
    Compute comprehensive model analytics from hackathon_semantic_runs.
    
    Returns dict with:
        - models: per-model aggregate stats
        - domains: per-domain per-model stats
        - teams: per-team per-model breakdown
        - rankings: strictness/consistency rankings
    """
    # Fetch all semantic runs
    runs = conn.execute("""
        SELECT 
            t.team_name,
            d.key as domain_key,
            d.display_name as domain_name,
            s.model,
            s.overall_score
        FROM hackathon_semantic_runs s
        JOIN hackathon_teams t ON t.id = s.team_id
        JOIN hackathon_domains d ON d.id = s.domain_id
        WHERE t.standard = ?
        ORDER BY s.model, d.sort_order, t.team_name
    """, (standard,)).fetchall()

    if not runs:
        return {"models": {}, "domains": {}, "teams": {}, "rankings": {}}

    # Aggregate by model
    model_scores: dict[str, list[float]] = defaultdict(list)
    model_domain_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    team_model_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    for row in runs:
        team_name, domain_key, domain_name, model, score = row
        model_scores[model].append(score)
        model_domain_scores[model][domain_key].append(score)
        team_model_scores[team_name][model].append(score)

    # Compute per-model stats
    models = {}
    for model, scores in model_scores.items():
        models[model] = {
            "mean": round(_mean(scores), 2),
            "std": round(_std(scores), 2),
            "min": round(min(scores), 2),
            "max": round(max(scores), 2),
            "count": len(scores),
            "median": round(_median(scores), 2),
        }

    # Compute per-domain per-model stats
    domains = {}
    for model, domain_scores in model_domain_scores.items():
        domains[model] = {}
        for domain_key, scores in domain_scores.items():
            domains[model][domain_key] = {
                "mean": round(_mean(scores), 2),
                "std": round(_std(scores), 2),
                "count": len(scores),
            }

    # Compute per-team per-model breakdown
    teams = {}
    for team_name, model_scores_dict in team_model_scores.items():
        teams[team_name] = {}
        for model, scores in model_scores_dict.items():
            teams[team_name][model] = {
                "mean": round(_mean(scores), 2),
                "min": round(min(scores), 2),
                "max": round(max(scores), 2),
                "count": len(scores),
            }

    # Rankings — only include models with enough data to be meaningful
    eligible_models = [m for m, s in models.items() if s["count"] >= MIN_COUNT_THRESHOLD]
    rankings = {
        "strictest": sorted(eligible_models, key=lambda m: models[m]["mean"]),
        "most_generous": sorted(eligible_models, key=lambda m: -models[m]["mean"]),
        "most_consistent": sorted(eligible_models, key=lambda m: models[m]["std"]),
        "least_consistent": sorted(eligible_models, key=lambda m: -models[m]["std"]),
    }

    return {
        "models": models,
        "domains": domains,
        "teams": teams,
        "rankings": rankings,
    }


def compute_team_model_analytics(
    conn: sqlite3.Connection, 
    team_name: str, 
    standard: str = "python_hackathon"
) -> dict[str, Any]:
    """
    Compute model analytics for a specific team.
    
    Returns dict with:
        - team_name: the team
        - models: per-model stats for this team
        - domains: per-domain per-model for this team
        - comparison: how this team's scores compare to global model averages
    """
    # Fetch runs for this team
    runs = conn.execute("""
        SELECT 
            d.key as domain_key,
            d.display_name as domain_name,
            s.model,
            s.overall_score
        FROM hackathon_semantic_runs s
        JOIN hackathon_teams t ON t.id = s.team_id
        JOIN hackathon_domains d ON d.id = s.domain_id
        WHERE t.standard = ? AND t.team_name = ?
        ORDER BY d.sort_order, s.model
    """, (standard, team_name)).fetchall()

    if not runs:
        return {"team_name": team_name, "models": {}, "domains": {}, "comparison": {}}

    # Get global model means for comparison — EXCLUDE this team's own scores
    # to avoid the team polluting its own baseline (especially problematic
    # with few teams where one team's score significantly shifts the average).
    global_means = conn.execute("""
        SELECT model, AVG(overall_score) as mean
        FROM hackathon_semantic_runs s
        JOIN hackathon_teams t ON t.id = s.team_id
        WHERE t.standard = ? AND t.team_name != ?
        GROUP BY model
    """, (standard, team_name)).fetchall()
    global_mean_map = {row["model"]: round(row["mean"], 2) for row in global_means}

    # Aggregate by model for this team
    model_scores: dict[str, list[float]] = defaultdict(list)
    domain_model_scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))

    for row in runs:
        domain_key, domain_name, model, score = row
        model_scores[model].append(score)
        domain_model_scores[domain_key][model].append(score)

    # Per-model stats for this team
    models = {}
    for model, scores in model_scores.items():
        team_mean = round(_mean(scores), 2)
        global_mean = global_mean_map.get(model, 0)
        models[model] = {
            "mean": team_mean,
            "min": round(min(scores), 2),
            "max": round(max(scores), 2),
            "count": len(scores),
            "global_mean": global_mean,
            "vs_global": round(team_mean - global_mean, 2),
        }

    # Per-domain per-model for this team
    domains = {}
    for domain_key, model_scores_dict in domain_model_scores.items():
        domains[domain_key] = {}
        for model, scores in model_scores_dict.items():
            domains[domain_key][model] = {
                "mean": round(_mean(scores), 2),
                "count": len(scores),
            }

    return {
        "team_name": team_name,
        "models": models,
        "domains": domains,
        "comparison": {
            "global_means": global_mean_map,
        },
    }


def _mean(scores: list[float]) -> float:
    return sum(scores) / len(scores) if scores else 0.0


def _std(scores: list[float]) -> float:
    if len(scores) < 2:
        return 0.0
    mean = _mean(scores)
    variance = sum((x - mean) ** 2 for x in scores) / (len(scores) - 1)
    return variance ** 0.5


def _median(scores: list[float]) -> float:
    if not scores:
        return 0.0
    sorted_scores = sorted(scores)
    n = len(sorted_scores)
    if n % 2 == 0:
        return (sorted_scores[n // 2 - 1] + sorted_scores[n // 2]) / 2
    return sorted_scores[n // 2]
