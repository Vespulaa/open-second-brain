"""Minimal deterministic knowledge pipeline; no AI or network access."""
import argparse
import json
from pathlib import Path


def build(records):
    if not isinstance(records, list):
        raise ValueError('Expected a list of records')
    notes, links, skills = {}, [], {}
    for r in records:
        if not isinstance(r, dict):
            raise ValueError('Each record must be an object')
        for field in ('id', 'source', 'claim'):
            if not isinstance(r.get(field), str) or not r[field].strip():
                raise ValueError(f'Missing or invalid {field}')
        key = r['id']
        if key in notes:
            raise ValueError(f'Duplicate ID: {key}')
        for field in ('tags', 'related'):
            if not isinstance(r.get(field, []), list) or not all(isinstance(x, str) and x.strip() for x in r.get(field, [])):
                raise ValueError(f'Invalid {field}')
        skill = r.get('skill')
        if skill is not None and (not isinstance(skill, str) or not skill.strip()):
            raise ValueError('Invalid skill')
        notes[key] = {'id': key, 'source': r['source'], 'claim': r['claim'], 'tags': sorted(set(r.get('tags', []))), 'status': 'unverified', 'review_questions': ['What evidence supports this claim?', 'What evidence could contradict it?', 'What context or uncertainty is missing?']}
        if skill:
            skills.setdefault(skill, []).append(key)
    for r in records:
        for target in sorted(set(r.get('related', []))):
            if target not in notes or target == r['id']:
                raise ValueError(f"Invalid relation: {r['id']} -> {target}")
            links.append({'from': r['id'], 'to': target, 'type': 'user_declared'})
    return {'notes': list(notes.values()), 'links': links, 'learning_goals': [{'skill': name, 'notes': ids, 'mastery': 'not_assessed'} for name, ids in sorted(skills.items())]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('input', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.input.resolve() == a.output.resolve():
        p.error('Input and output must be different files')
    result = build(json.loads(a.input.read_text(encoding='utf-8')))
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
