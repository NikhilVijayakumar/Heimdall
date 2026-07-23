#!/usr/bin/env python3
"""Remove fake placeholder semantic runs from knowledge.db"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / 'schema'))
sys.path.insert(0, str(Path(__file__).parent / 'common'))
import hackathon_schema

conn = hackathon_schema.get_conn(str(Path(__file__).parent.parent / 'knowledge.db'))

to_delete = ['claude-sonnet-4', 'gemini-3.1-pro', 'gemini-3.5-flash']
for model in to_delete:
    conn.execute('''DELETE FROM hackathon_semantic_dimension_scores WHERE run_id IN
        (SELECT id FROM hackathon_semantic_runs WHERE model = ?)''', (model,))
    conn.execute('''DELETE FROM hackathon_semantic_findings WHERE run_id IN
        (SELECT id FROM hackathon_semantic_runs WHERE model = ?)''', (model,))
    result = conn.execute('DELETE FROM hackathon_semantic_runs WHERE model = ?', (model,))
    print(f'  Deleted {result.rowcount} rows for model: {model}')

conn.commit()
print()
rows = conn.execute('SELECT model, COUNT(*) as cnt FROM hackathon_semantic_runs GROUP BY model ORDER BY model').fetchall()
print('Remaining models:')
for r in rows:
    print(f'  {r[0]:40s} -> {r[1]} rows')
