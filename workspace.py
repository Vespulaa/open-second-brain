"""Web workspace persistence, separate from the existing claim-oriented CLI store."""

import json
import re
import sqlite3
import uuid
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def string(value, label, maximum, required=False):
    if not isinstance(value, str) or len(value) > maximum:
        raise Problem(f"{label}: Text mit höchstens {maximum} Zeichen erwartet.")
    value = value.strip()
    if required and not value:
        raise Problem(f"{label} darf nicht leer sein.")
    return value


def strings(value, label, count=20, length=80):
    if not isinstance(value, list) or len(value) > count:
        raise Problem(f"{label}: höchstens {count} Einträge erlaubt.")
    return list(dict.fromkeys(string(item, label, length, True) for item in value))


def note_fields(data):
    if not isinstance(data, dict):
        raise Problem("Eine Notiz muss ein JSON-Objekt sein.")
    title = string(data.get("title"), "Titel", 200, True)
    content = string(data.get("content"), "Inhalt", 100000, True)
    source = string(data.get("source", ""), "Quelle", 2000)
    if source:
        try:
            parsed = urlparse(source)
            valid = parsed.scheme in ("http", "https") and bool(parsed.hostname)
        except ValueError:
            valid = False
        if not valid:
            raise Problem("Eine Quelle muss eine vollständige HTTP- oder HTTPS-Adresse sein.")
    tags = strings(data.get("tags", []), "Themen", 12, 40)
    tags = list(dict.fromkeys(tag.lower() for tag in tags))
    return dict(title=title, content=content, source=source, tags=tags)


def path_fields(data):
    if not isinstance(data, dict):
        raise Problem("Ein Lernpfad muss ein JSON-Objekt sein.")
    title = string(data.get("title"), "Titel", 200, True)
    steps = data.get("steps")
    if not isinstance(steps, list) or not 1 <= len(steps) <= 50:
        raise Problem("Ein Lernpfad braucht 1 bis 50 Schritte.")
    result = []
    for step in steps:
        if not isinstance(step, dict) or type(step.get("done", False)) is not bool:
            raise Problem("Ungültiger Lernschritt.")
        result.append({"title": string(step.get("title"), "Lernschritt", 500, True),
                       "done": step.get("done", False)})
    return dict(title=title, steps=result)


def checked_analysis(value):
    if value is None:
        return None
    if not isinstance(value, dict) or value.get("mode") not in ("local", "openai"):
        raise Problem("Ungültige Analyse.")
    return {
        "mode": value["mode"],
        "summary": string(value.get("summary"), "Zusammenfassung", 6000, True),
        "concepts": strings(value.get("concepts"), "Begriffe", 20, 100),
        "questions": strings(value.get("questions"), "Fragen", 20, 1500),
        "caveats": strings(value.get("caveats"), "Einwände", 20, 1500),
        "next_steps": strings(value.get("next_steps"), "Nächste Schritte", 20, 1500),
        "model": string(value.get("model", ""), "Modell", 200),
        "created_at": string(value.get("created_at", now()), "Analysedatum", 80),
    }


STOP_WORDS = set("""aber alle alles also auch auf aus bei bis das dass dem den der des die
dies diese dieser dieses doch durch ein eine einem einen einer eines er es für hat haben
hier ich im in ist ja kann können man mehr mit nach nicht noch nur oder ohne sein seine
sich sind so über um und uns unter vom von vor war was welche wenn werden wie wir wird
wo zu zum zur sowie dabei dann the a an and are as at be by can for from has have in is it
its of on or that this to was were will with you your into not more their they we""".split())


def local_analysis(note):
    words = re.findall(r"[^\W\d_]{4,}", (note["title"] + " " + note["content"]).lower())
    concepts = [word for word, _ in Counter(w for w in words if w not in STOP_WORDS).most_common(8)]
    text = re.sub(r"\s+", " ", note["content"])
    return checked_analysis({
        "mode": "local", "summary": text[:500] + (" …" if len(text) > 500 else ""),
        "concepts": concepts, "questions": ["Welche Aussage kannst du mit einer Quelle belegen?"],
        "caveats": ["Automatischer Textauszug und Worthäufigkeiten; keine KI-Bewertung oder Faktenprüfung."],
        "next_steps": ["Formuliere die wichtigste Erkenntnis in eigenen Worten."],
        "model": "", "created_at": now(),
    })


def graph(notes):
    active = [n for n in notes if not n["archived"]]
    topics = {}
    for note in active:
        for tag in note["tags"]:
            topics.setdefault(tag, []).append(note["id"])
    # A bipartite graph avoids quadratic note-to-note edge growth.
    return {"notes": [{"id": n["id"], "title": n["title"], "tags": n["tags"]} for n in active],
            "topics": [{"id": tag, "count": len(ids)} for tag, ids in sorted(topics.items())],
            "edges": [{"note": identifier, "topic": tag} for tag, ids in topics.items() for identifier in ids]}


class Store:
    def __init__(self, filename):
        self.filename = str(filename)
        Path(filename).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS paths (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.filename, timeout=15)
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def all(db, table):
        return [json.loads(row[0]) for row in db.execute(f"SELECT payload FROM {table}")]

    @staticmethod
    def put(db, table, item):
        db.execute(f"INSERT OR REPLACE INTO {table} (id, payload) VALUES (?, ?)",
                   (item["id"], json.dumps(item, ensure_ascii=False)))

    def state(self):
        with self.connect() as db:
            db.execute("BEGIN")
            notes, paths = self.all(db, "notes"), self.all(db, "paths")
        notes.sort(key=lambda n: n["updated_at"], reverse=True)
        paths.sort(key=lambda p: p["created_at"])
        return {"notes": notes, "paths": paths, "graph": graph(notes)}

    def get(self, identifier, table="notes", db=None):
        if db is None:
            with self.connect() as connection:
                return self.get(identifier, table, connection)
        row = db.execute(f"SELECT payload FROM {table} WHERE id = ?", (identifier,)).fetchone()
        if row is None:
            raise Problem("Eintrag nicht gefunden.", 404)
        return json.loads(row[0])

    def save(self, data, identifier=None, table="notes"):
        fields = note_fields(data) if table == "notes" else path_fields(data)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if identifier:
                previous = self.get(identifier, table, db)
                if type(data.get("version")) is not int or data["version"] != previous["version"]:
                    raise Problem("Dieser Eintrag wurde inzwischen geändert. Bitte neu laden.", 409)
                item = dict(previous, **fields)
                if table == "notes" and any(previous[k] != fields[k] for k in ("title", "content", "source")):
                    item["analysis"] = None
                item["version"] += 1
            else:
                item = dict(fields, id=str(uuid.uuid4()), created_at=now(), version=1)
                if table == "notes":
                    item.update(archived=False, analysis=None)
            item["updated_at"] = now()
            self.put(db, table, item)
            return item

    def archive(self, identifier, archived, version):
        if type(archived) is not bool or type(version) is not int:
            raise Problem("Status und Versionsnummer fehlen.")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            item = self.get(identifier, db=db)
            if item["version"] != version:
                raise Problem("Die Notiz wurde inzwischen geändert. Bitte neu laden.", 409)
            item.update(archived=archived, version=version + 1, updated_at=now())
            self.put(db, "notes", item)
            return item

    def save_analysis(self, identifier, version, analysis):
        analysis = checked_analysis(analysis)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            item = self.get(identifier, db=db)
            if item["version"] != version or item["archived"]:
                raise Problem("Die Notiz wurde während der Analyse geändert. Bitte erneut analysieren.", 409)
            item.update(analysis=analysis, version=version + 1, updated_at=now())
            self.put(db, "notes", item)
            return item

    def export(self):
        state = self.state()
        return {"format": "open-second-brain", "version": 1, "exported_at": now(),
                "notes": state["notes"], "paths": state["paths"]}

    def import_data(self, data):
        if not isinstance(data, dict) or data.get("format") != "open-second-brain" or data.get("version") != 1:
            raise Problem("Kein unterstütztes Open Second Brain Backup (Version 1).")
        prepared = {}
        for table, validator in (("notes", note_fields), ("paths", path_fields)):
            rows = data.get(table, [])
            if not isinstance(rows, list) or len(rows) > 5000:
                raise Problem("Ein Backup darf höchstens 5.000 Einträge pro Typ enthalten.")
            prepared[table] = []
            for row in rows:
                item = validator(row)
                identifier = string(row.get("id", str(uuid.uuid4())), "ID", 100, True)
                if table == "notes":
                    if type(row.get("archived", False)) is not bool:
                        raise Problem("Ungültiger Archivstatus.")
                    item.update(archived=row.get("archived", False), analysis=checked_analysis(row.get("analysis")))
                item.update(id=identifier, version=1,
                            created_at=string(row.get("created_at", now()), "Erstelldatum", 80, True),
                            updated_at=now())
                prepared[table].append(item)
        imported = skipped = 0
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for table, rows in prepared.items():
                existing = {n["id"]: n for n in self.all(db, table)}
                for item in rows:
                    if item["id"] in existing:
                        old = existing[item["id"]]
                        keys = ("title", "content", "source", "tags", "archived", "analysis") if table == "notes" else ("title", "steps")
                        if all(old[k] == item[k] for k in keys):
                            skipped += 1
                            continue
                        item["id"] = str(uuid.uuid4())
                    self.put(db, table, item)
                    existing[item["id"]] = item
                    imported += 1
        return {"imported": imported, "skipped": skipped}
