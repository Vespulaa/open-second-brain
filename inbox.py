"""Explicit, offline capture of authorized files and URL references."""
import argparse
import hashlib
import json
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit
from store import DEFAULT_DB, connect, now

MAX_BYTES = 20 * 1024 * 1024
KINDS = {
    '.txt': 'text', '.md': 'text', '.srt': 'transcript', '.vtt': 'transcript',
    '.pdf': 'document', '.png': 'image', '.jpg': 'image', '.jpeg': 'image',
    '.webp': 'image', '.mp4': 'video', '.mov': 'video', '.webm': 'video',
    '.mp3': 'audio', '.wav': 'audio', '.m4a': 'audio',
}


def setup(db):
    db.execute('''CREATE TABLE IF NOT EXISTS inbox (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL,
        captured_at TEXT NOT NULL, permission TEXT NOT NULL,
        state TEXT NOT NULL, payload BLOB NOT NULL, extracted_text TEXT
    )''')
    db.commit()


def capture(db, *, path=None, url=None, authorized=False):
    if authorized is not True:
        raise ValueError('Explicit authorization is required')
    if (path is None) == (url is None):
        raise ValueError('Provide exactly one file or URL')
    extracted = None
    if path is not None:
        p = Path(path)
        kind = KINDS.get(p.suffix.lower())
        if kind is None or not p.is_file():
            raise ValueError('Unsupported or missing regular file')
        with p.open('rb') as f:
            payload = f.read(MAX_BYTES + 1)
        if not payload or len(payload) > MAX_BYTES:
            raise ValueError('File must be between 1 byte and 20 MiB')
        label = p.name
        if kind in ('text', 'transcript'):
            extracted = payload.decode('utf-8-sig')
            state = 'text_available'
        else:
            state = 'pending_extraction'
    else:
        if not isinstance(url, str) or len(url) > 4096 or any(c.isspace() or ord(c) < 32 for c in url):
            raise ValueError('Invalid URL')
        parsed = urlsplit(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError('Use an HTTP(S) URL without embedded credentials')
        kind, label, state = 'url', parsed.hostname, 'reference_only'
        payload = url.encode('utf-8')
    ident = hashlib.sha256(kind.encode() + b'\0' + payload).hexdigest()
    setup(db)
    with db:
        db.execute('INSERT OR IGNORE INTO inbox VALUES (?,?,?,?,?,?,?,?)',
                   (ident, kind, label, now(), 'user_attested', state, payload, extracted))
    return ident


def listing(db):
    setup(db)
    return [dict(row) for row in db.execute(
        'SELECT id,kind,label,captured_at,permission,state,length(payload) AS bytes '
        'FROM inbox ORDER BY captured_at,id')]


def read_text(db, ident):
    setup(db)
    row = db.execute('SELECT extracted_text FROM inbox WHERE id=?', (ident,)).fetchone()
    if row is None or row['extracted_text'] is None:
        raise ValueError('No extracted text available')
    return row['extracted_text']


def remove(db, ident):
    setup(db)
    with db:
        return db.execute('DELETE FROM inbox WHERE id=?', (ident,)).rowcount == 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    sub = parser.add_subparsers(dest='command', required=True)
    add = sub.add_parser('add')
    source = add.add_mutually_exclusive_group(required=True)
    source.add_argument('--file', type=Path)
    source.add_argument('--url')
    add.add_argument('--authorized', action='store_true', required=True,
                     help='Attest that you have permission to store this material locally')
    sub.add_parser('list')
    sub.add_parser('text').add_argument('id')
    sub.add_parser('remove').add_argument('id')
    args = parser.parse_args()
    with closing(connect(args.db)) as db:
        if args.command == 'add':
            print(capture(db, path=args.file, url=args.url, authorized=args.authorized))
        elif args.command == 'list':
            print(json.dumps(listing(db), ensure_ascii=False, indent=2))
        elif args.command == 'text':
            print(read_text(db, args.id))
        else:
            print('Removed' if remove(db, args.id) else 'Not found')


if __name__ == '__main__':
    main()
