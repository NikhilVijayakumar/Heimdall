#!/usr/bin/env python3
"""
usecase 4 post-script — persist the agent's narrative sections.

Input JSON (via --in):
  {
    "team_name": "Goal GPT",        # null for leaderboard narrative
    "domain": "infrastructure",      # null for team summary narrative
    "model": "claude-sonnet-4",      # which model wrote this
    "sections": [
      {"heading": "Score Overview", "text": "..."},
      {"heading": "Strengths", "text": "..."}
    ]
  }
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
from hackathon_schema import get_conn, upsert_narrative


def main():
    parser = argparse.ArgumentParser(description="Persist narrative sections to DB")
    parser.add_argument("--in", dest="input_file", required=True, help="Input JSON file path")
    parser.add_argument("--out", dest="output_file", required=True, help="Output JSON file path")
    args = parser.parse_args()

    with open(args.input_file) as f:
        params = json.load(f)

    team_name = params.get("team_name")  # None for leaderboard
    domain = params.get("domain")        # None for team summary
    model = params.get("model", "unknown")
    sections = params.get("sections", [])

    if not sections:
        print(json.dumps({"status": "error", "message": "no sections provided"}))
        sys.exit(1)

    conn = get_conn()
    upsert_narrative(conn, team_name, domain, sections, model=model)
    conn.commit()
    conn.close()

    result = {
        "status": "ok",
        "team_name": team_name,
        "domain": domain,
        "model": model,
        "sections_count": len(sections),
    }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
