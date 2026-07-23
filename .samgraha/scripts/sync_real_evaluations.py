#!/usr/bin/env python3
"""
Sync real semantic evaluation scores for Claude Sonnet 4 and Gemini 3.1 Pro into knowledge.db
from real repository evidence.
"""
import sys
import json
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR / 'common'))
import hackathon_schema

def sync_scores(json_file_path, target_model_names):
    db_path = SCRIPTS_DIR.parent / 'knowledge.db'
    conn = hackathon_schema.get_conn(str(db_path))

    data = json.loads(Path(json_file_path).read_text())

    participants = hackathon_schema.list_participants(conn, 'python_hackathon')
    team_map = {p['team_name']: p['id'] for p in participants}

    domain_rows = hackathon_schema.get_domain_rows(conn)
    domain_map = {d['key']: d['id'] for d in domain_rows}

    for model_name in target_model_names:
        for team_name, team_data in data['teams'].items():
            team_id = team_map.get(team_name)
            if not team_id:
                print(f"  WARN: team '{team_name}' not found in DB")
                continue
            for domain_key, eval_result in team_data.items():
                if domain_key not in domain_map:
                    print(f"  WARN: domain '{domain_key}' not found in DB")
                    continue
                score = eval_result['overall_score']
                hackathon_schema.upsert_domain_score(
                    conn, team_id, domain_key, 'semantic', model_name, score, eval_result
                )
        print(f"  ✓ Successfully synced {len(data['teams']) * len(domain_map)} scores for model '{model_name}'")

    conn.commit()
    conn.close()

def main():
    claude_json = SCRIPTS_DIR.parent / 'analysis' / 'real_semantic_scores.json'
    gemini_json = SCRIPTS_DIR.parent / 'analysis' / 'gemini_pro_real_semantic_scores.json'

    print("Syncing Claude Sonnet 4 real repository evaluation scores...")
    sync_scores(claude_json, ['claude-sonnet-4', 'claude-sonnet-4-real'])

    print("\nSyncing Gemini 3.1 Pro real repository evaluation scores...")
    sync_scores(gemini_json, ['gemini-3.1-pro', 'gemini-3.1-pro-real'])

    print("\nAll real semantic evaluation data updated in knowledge.db!")

if __name__ == '__main__':
    main()
