#!/usr/bin/env python3
"""
usecase 4 pre-script — gather one team's (or all teams', if team_name is null)
scores + evidence + semantic findings for the agent to write a narrative over.

Input JSON (via --in):
  {"team_name": "Goal GPT", "domain": "infrastructure"}  — per-team domain narrative
  {"domain": "infrastructure"}                             — all teams for one domain (leaderboard)
  {"team_name": "Goal GPT"}                                — all domains for one team (team summary)

Output JSON: full context block the agent needs to reason over.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from hackathon_schema import get_conn


def gather_team_domain_context(conn, team_name: str, domain: str) -> dict:
    """Per-team, per-domain context for narrative generation."""
    team = conn.execute(
        "SELECT id, repo_path FROM hackathon_teams WHERE name=?", (team_name,)
    ).fetchone()
    if not team:
        return {"error": f"team '{team_name}' not found"}
    team_id = team["id"]

    dom = conn.execute(
        "SELECT id, weight, det_weight, sem_weight FROM hackathon_domains WHERE name=?",
        (domain,),
    ).fetchone()
    if not dom:
        return {"error": f"domain '{domain}' not found"}
    domain_id = dom["id"]

    # Deterministic score + breakdown
    det = conn.execute(
        "SELECT score, max_score, details FROM hackathon_deterministic_scores WHERE team_id=? AND domain_id=?",
        (team_id, domain_id),
    ).fetchone()

    # Semantic scores (all models)
    sem_rows = conn.execute(
        """SELECT model, mean_score, raw_scores
           FROM hackathon_semantic_runs
           WHERE team_id=? AND domain_id=?""",
        (team_id, domain_id),
    ).fetchall()

    # Semantic dimensions
    dim_rows = conn.execute(
        """SELECT ds.dimension, ds.score, ds.evidence, sr.model
           FROM hackathon_semantic_dimension_scores ds
           JOIN hackathon_semantic_runs sr ON ds.run_id = sr.id
           WHERE sr.team_id=? AND sr.domain_id=?""",
        (team_id, domain_id),
    ).fetchall()

    # Semantic findings
    finding_rows = conn.execute(
        """SELECT sf.kind, sf.text, sr.model
           FROM hackathon_semantic_findings sf
           JOIN hackathon_semantic_runs sr ON sf.run_id = sr.id
           WHERE sr.team_id=? AND sr.domain_id=?""",
        (team_id, domain_id),
    ).fetchall()

    # Aggregate scores (final z-scored + combined)
    agg = conn.execute(
        """SELECT det_z, sem_z, combined, combined_z, sigmoid_bonus, final_score
           FROM hackathon_aggregate_scores
           WHERE team_id=? AND domain_id=?""",
        (team_id, domain_id),
    ).fetchone()

    # All teams' scores for this domain (for comparison)
    all_teams = conn.execute(
        """SELECT t.name, a.final_score, a.det_z, a.sem_z
           FROM hackathon_aggregate_scores a
           JOIN hackathon_teams t ON a.team_id = t.id
           WHERE a.domain_id=?
           ORDER BY a.final_score DESC""",
        (domain_id,),
    ).fetchall()

    # Stats
    stats = conn.execute(
        """SELECT AVG(final_score) as mean, MIN(final_score) as min, MAX(final_score) as max,
                  COUNT(*) as count
           FROM hackathon_aggregate_scores WHERE domain_id=?""",
        (domain_id,),
    ).fetchone()

    return {
        "team_name": team_name,
        "domain": domain,
        "domain_weight": dom["weight"],
        "det_weight": dom["det_weight"],
        "sem_weight": dom["sem_weight"],
        "deterministic": {
            "score": det["score"] if det else None,
            "max_score": det["max_score"] if det else None,
            "details": json.loads(det["details"]) if det and det["details"] else None,
        },
        "semantic_models": [
            {
                "model": r["model"],
                "mean_score": r["mean_score"],
                "raw_scores": json.loads(r["raw_scores"]) if r["raw_scores"] else None,
            }
            for r in sem_rows
        ],
        "semantic_dimensions": [
            {"dimension": r["dimension"], "score": r["score"], "evidence": r["evidence"], "model": r["model"]}
            for r in dim_rows
        ],
        "semantic_findings": [
            {"kind": r["kind"], "text": r["text"], "model": r["model"]}
            for r in finding_rows
        ],
        "aggregate": {
            "det_z": agg["det_z"] if agg else None,
            "sem_z": agg["sem_z"] if agg else None,
            "combined": agg["combined"] if agg else None,
            "combined_z": agg["combined_z"] if agg else None,
            "sigmoid_bonus": agg["sigmoid_bonus"] if agg else None,
            "final_score": agg["final_score"] if agg else None,
        },
        "all_teams": [
            {"name": r["name"], "final_score": r["final_score"], "det_z": r["det_z"], "sem_z": r["sem_z"]}
            for r in all_teams
        ],
        "stats": {
            "mean": stats["mean"] if stats else None,
            "min": stats["min"] if stats else None,
            "max": stats["max"] if stats else None,
            "count": stats["count"] if stats else None,
        },
    }


def gather_leaderboard_context(conn) -> dict:
    """Competition-wide context for leaderboard narrative."""
    teams = conn.execute(
        """SELECT t.name, t.id,
                  COALESCE(AVG(a.final_score), 0) as avg_score,
                  COUNT(a.domain_id) as domains_scored
           FROM hackathon_teams t
           LEFT JOIN hackathon_aggregate_scores a ON t.id = a.team_id
           GROUP BY t.id
           ORDER BY avg_score DESC"""
    ).fetchall()

    domains = conn.execute(
        """SELECT d.name, d.weight,
                  AVG(a.final_score) as avg_score,
                  MIN(a.final_score) as min_score,
                  MAX(a.final_score) as max_score
           FROM hackathon_domains d
           LEFT JOIN hackathon_aggregate_scores a ON d.id = a.domain_id
           GROUP BY d.id
           ORDER BY d.weight DESC"""
    ).fetchall()

    return {
        "type": "leaderboard",
        "teams": [
            {"name": r["name"], "avg_score": r["avg_score"], "domains_scored": r["domains_scored"]}
            for r in teams
        ],
        "domains": [
            {"name": r["name"], "weight": r["weight"], "avg_score": r["avg_score"],
             "min_score": r["min_score"], "max_score": r["max_score"]}
            for r in domains
        ],
    }


def gather_team_all_domains_context(conn, team_name: str) -> dict:
    """All domains for one team (for team summary narrative)."""
    team = conn.execute(
        "SELECT id, repo_path FROM hackathon_teams WHERE name=?", (team_name,)
    ).fetchone()
    if not team:
        return {"error": f"team '{team_name}' not found"}
    team_id = team["id"]

    domains = conn.execute("SELECT id, name, weight FROM hackathon_domains ORDER BY weight DESC").fetchall()

    domain_scores = []
    for d in domains:
        agg = conn.execute(
            "SELECT final_score, det_z, sem_z, combined FROM hackathon_aggregate_scores WHERE team_id=? AND domain_id=?",
            (team_id, d["id"]),
        ).fetchone()
        det = conn.execute(
            "SELECT score, max_score FROM hackathon_deterministic_scores WHERE team_id=? AND domain_id=?",
            (team_id, d["id"]),
        ).fetchone()
        sem = conn.execute(
            "SELECT AVG(mean_score) as avg_sem FROM hackathon_semantic_runs WHERE team_id=? AND domain_id=?",
            (team_id, d["id"]),
        ).fetchone()

        domain_scores.append({
            "domain": d["name"],
            "weight": d["weight"],
            "final_score": agg["final_score"] if agg else None,
            "det_z": agg["det_z"] if agg else None,
            "sem_z": agg["sem_z"] if agg else None,
            "det_score": det["score"] if det else None,
            "det_max": det["max_score"] if det else None,
            "avg_semantic": sem["avg_sem"] if sem else None,
        })

    overall = conn.execute(
        """SELECT AVG(final_score) as overall_avg
           FROM hackathon_aggregate_scores WHERE team_id=?""",
        (team_id,),
    ).fetchone()

    return {
        "type": "team_summary",
        "team_name": team_name,
        "domain_scores": domain_scores,
        "overall_avg": overall["overall_avg"] if overall else None,
    }


def main():
    parser = argparse.ArgumentParser(description="Gather score context for narrative analysis")
    parser.add_argument("--in", dest="input_file", required=True, help="Input JSON file path")
    parser.add_argument("--out", dest="output_file", required=True, help="Output JSON file path")
    args = parser.parse_args()

    with open(args.input_file) as f:
        params = json.load(f)

    conn = get_conn()

    team_name = params.get("team_name")
    domain = params.get("domain")

    if not team_name and domain:
        ctx = gather_leaderboard_context(conn)
    elif team_name and domain:
        ctx = gather_team_domain_context(conn, team_name, domain)
    elif team_name and not domain:
        ctx = gather_team_all_domains_context(conn, team_name)
    else:
        ctx = gather_leaderboard_context(conn)

    conn.close()

    with open(args.output_file, "w") as f:
        json.dump(ctx, f, indent=2)

    print(json.dumps({"status": "ok", "keys": list(ctx.keys())}))


if __name__ == "__main__":
    main()
