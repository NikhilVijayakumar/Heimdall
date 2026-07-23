#!/usr/bin/env python3
"""
Persist real semantic evaluation scores (evaluated by Claude Sonnet from actual repo evidence)
"""
import sys, json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'schema'))
sys.path.insert(0, str(Path(__file__).parent / 'common'))
import hackathon_schema

def main():
    repo_root = Path(__file__).parent.parent.parent
    db_path = repo_root / '.samgraha' / 'knowledge.db'
    scores_path = repo_root / '.samgraha' / 'analysis' / 'gemini_pro_real_semantic_scores.json'

    conn = hackathon_schema.get_conn(str(db_path))
    data = json.loads(scores_path.read_text())
    model_tag = data['model']  # "claude-sonnet-4-real"

    participants = hackathon_schema.list_participants(conn, 'python_hackathon')
    team_map = {p['team_name']: p['id'] for p in participants}

    domain_rows = hackathon_schema.get_domain_rows(conn)
    domain_map = {d['key']: d['id'] for d in domain_rows}

    # Domain key normalization
    domain_key_map = {
        'infrastructure': 'infrastructure',
        'engineering': 'engineering',
        'testing': 'testing',
        'documentation': 'documentation',
        'security': 'security',
        'mlops': 'mlops',
        'runtime': 'runtime',
        'team_workflow': 'team_workflow',
        'data_quality': 'data_quality',
        'ai_explanations': 'ai_explanations',
    }

    total = 0
    for team_name, team_data in data['teams'].items():
        team_id = team_map.get(team_name)
        if not team_id:
            print(f"  WARN: team '{team_name}' not found in DB")
            continue
        for domain_key, eval_result in team_data.items():
            mapped_key = domain_key_map.get(domain_key, domain_key)
            if mapped_key not in domain_map:
                print(f"  WARN: domain '{mapped_key}' not found in DB")
                continue
            score = eval_result['overall_score']
            hackathon_schema.upsert_domain_score(
                conn, team_id, mapped_key, 'semantic', model_tag, score, eval_result
            )
            print(f"  ✓ {team_name:20s} | {mapped_key:20s} | {score:5.1f} ({model_tag})")
            total += 1

    conn.commit()
    print(f"\nPersisted {total} real semantic scores to knowledge.db")

if __name__ == '__main__':
    main()
