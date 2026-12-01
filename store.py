"""Local SQLite knowledge store. No network access or AI calls."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path
from contextlib import closing
from datetime import datetime, timezone
from brain import build

DEFAULT_DB = Path.home() / '.local' / 'share' / 'open-second-brain' / 'knowledge.sqlite3'


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def connect(path):
    path = Path(path).expanduser()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    db.executescript('''
    CREATE TABLE IF NOT EXISTS sources (
        id TEXT PRIMARY KEY, label TEXT NOT NULL, recorded_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS notes (
        id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
        claim TEXT NOT NULL, content_hash TEXT NOT NULL, tags TEXT NOT NULL,
        skill TEXT, recorded_at TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'unverified'
            CHECK(status IN ('unverified','supported','disputed','inconclusive'))
    );
    CREATE TABLE IF NOT EXISTS links (
        origin TEXT REFERENCES notes(id), target TEXT REFERENCES notes(id),
        PRIMARY KEY(origin, target)
    );
    CREATE TABLE IF NOT EXISTS reviews (
        id INTEGER PRIMARY KEY, note_id TEXT NOT NULL REFERENCES notes(id),
        status TEXT NOT NULL, evidence TEXT NOT NULL, recorded_at TEXT NOT NULL
    );
    ''')
    return db


def ingest(db, records):
    # The original validator checks the complete batch before any database writes.
    result = build(records)
    timestamp = now()
    skills = {note: goal['skill'] for goal in result['learning_goals'] for note in goal['notes']}
    with db:
        for note in result['notes']:
            source_id = digest(note['source'])
            db.execute('INSERT OR IGNORE INTO sources VALUES (?,?,?)', (source_id, note['source'], timestamp))
            db.execute('INSERT INTO notes (id,source_id,claim,content_hash,tags,skill,recorded_at) VALUES (?,?,?,?,?,?,?)',
                       (note['id'], source_id, note['claim'], digest(note['claim']), json.dumps(note['tags']), skills.get(note['id']), timestamp))
        for link in result['links']:
            db.execute('INSERT INTO links VALUES (?,?)', (link['from'], link['to']))
    return len(result['notes'])


def review(db, note_id, status, evidence):
    if status not in ('supported', 'disputed', 'inconclusive') or not isinstance(evidence, str) or not evidence.strip():
        raise ValueError('A valid human review status and evidence reference are required')
    with db:
        changed = db.execute('UPDATE notes SET status=? WHERE id=?', (status, note_id)).rowcount
        if changed != 1:
            raise ValueError('Unknown note ID')
        db.execute('INSERT INTO reviews (note_id,status,evidence,recorded_at) VALUES (?,?,?,?)', (note_id, status, evidence, now()))


def export(db):
    result = {}
    for table in ('sources', 'notes', 'links', 'reviews'):
        result[table] = [dict(row) for row in db.execute('SELECT * FROM ' + table + ' ORDER BY rowid')]
    for note in result['notes']:
        note['tags'] = json.loads(note['tags'])
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', type=Path, default=DEFAULT_DB)
    commands = p.add_subparsers(dest='command', required=True)
    i = commands.add_parser('import')
    i.add_argument('input', type=Path)
    r = commands.add_parser('review')
    r.add_argument('note_id')
    r.add_argument('status', choices=['supported','disputed','inconclusive'])
    r.add_argument('--evidence', required=True)
    commands.add_parser('export')
    a = p.parse_args()
    try:
        with closing(connect(a.db)) as db:
            if a.command == 'import':
                print(f'Imported {ingest(db, json.loads(a.input.read_text(encoding="utf-8")))} notes')
            elif a.command == 'review':
                review(db, a.note_id, a.status, a.evidence)
                print('Human review recorded')
            else:
                print(json.dumps(export(db), ensure_ascii=False, indent=2))
    except (ValueError, sqlite3.Error, OSError) as exc:
        p.exit(1, f'Error: {exc}\n')


if __name__ == '__main__':
    main()
