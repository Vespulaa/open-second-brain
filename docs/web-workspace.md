# Open Second Brain

A local knowledge workspace: capture notes, connect ideas through topics, and turn
questions into practical learning paths. Includes an optional two-pass AI analysis
(analyst, then critic) through the OpenAI Responses API.

The web application uses **Python + SQLite + vanilla JavaScript**, with no Python
packages, frontend build, account, or cloud database required. The UI is in German.
It starts with an empty library; example content is opt-in.

The existing claim-processing CLI (`brain.py`, `store.py`) remains available. The web
workspace is an additional interface with its own database and backup format; it does
not migrate or modify the CLI database. See [Existing CLI](#existing-cli).

## Run locally

Requires Python 3.9 or later and a current browser. Prefer a maintained Python release
for ongoing use. Node.js is only needed for the development syntax check.

```sh
git clone https://github.com/Vespulaa/open-second-brain.git
cd open-second-brain
python3 app.py --open
```

Open **http://127.0.0.1:8765**. Stop the server with `Ctrl+C`.
On macOS, you can also run `bash start.command` from the repository directory.
If the port is occupied, use `python3 app.py --port 8766 --open`.

The server always binds to `127.0.0.1`. It is a single-user local application, not a
public web service. Keep the terminal running while using the app.

## What works

- Create and edit notes with a title, plain text, source URL, and up to 12 topics.
- Search titles, contents, topics, and source URLs; filter by topic.
- Explore a keyboard-accessible graph connecting notes to their topics. Shared topics
  establish the links; these are not verified semantic relationships.
- Create and edit learning paths, check off steps, and retain progress across restarts.
- Archive and restore notes. There is deliberately no permanent-delete endpoint.
- Create local text extracts and keyword suggestions without a model or network call.
- Optionally run AI extraction followed by a separate critical review; turn suggested
  next steps into a learning path.
- Import `.md` / `.txt` files into an editable note, or restore a JSON backup.
- Export notes, archive, analyses, and learning progress together as JSON.
- Use a responsive interface with keyboard navigation and `Cmd/Ctrl+K` search.

## Data and backups

All data is stored in `data/brain.sqlite3`, relative to the repository. This directory
is excluded from Git. Choose another location with:

```sh
python3 app.py --data-dir /absolute/path/to/brain-data
```

`BRAIN_DATA_DIR` is also supported. Use **Backup exportieren** regularly and keep the
downloaded file in a separate backup location. Local storage alone is not a backup.
To move the database directly, stop the server first and copy the entire data directory,
including any SQLite `-wal` / `-shm` sidecar files.

JSON imports are validated before any records are written, then committed in one
transaction. Existing records are never overwritten by import:

- Matching ID and content: skipped.
- Matching ID but different content: imported with a new ID, preserving both versions.
- New ID: imported as a new record.

Notes are limited to 100,000 characters, AI inputs to 30,000 characters, and imports to
10 MB / 5,000 records of each type. Backups larger than 10 MB can still be exported;
for restoring larger collections, copy the stopped database directory instead.
Graphs display up to 40 recent notes and 20 topics; the complete library stays searchable.

## Optional OpenAI analysis

The app works without an API key. To enable AI, set **both** variables in the server's
environment. Choose a model available to your API project that supports the Responses
API and structured outputs. No model is silently selected for you.

```sh
export OPENAI_API_KEY='your-api-key'
export OPENAI_MODEL='your-supported-model-id'
python3 app.py --open
```

`.env.example` documents the variables; `.env` files are **not loaded automatically**.
Never commit a real key. The key stays in the server environment and is never sent to
the frontend or stored in SQLite.

For each note, **KI-Analyse** shows an editable preview of exactly what will leave the
device. Remove private details from the title, content, and source URL before sending.
The stored note is not changed by redaction. The first call extracts a summary, concepts,
and questions; the second receives that note and the first result and critiques them.
There is no web browsing, URL fetching, tool execution, or access to other notes.
The source URL is metadata, not content that has been retrieved or verified.

Requests use `store: false`; this does not assert zero provider retention. Provider
data policies and API charges still apply. Model output is a draft, not a fact check.
Work is limited to 30,000 input characters, two calls, 2,400 output tokens per call,
one concurrent analysis, and a 60-second timeout per request. These are workload limits,
not a guaranteed monetary budget; set a project budget with your provider if needed.
If either call fails, the previous saved analysis remains unchanged. If a note changes
during analysis, the result is rejected rather than attached to the wrong version.
Editing a note's title, body, or source clears its now-outdated analysis.

API references: [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create),
[Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

## Develop and test

```sh
python3 -m unittest discover -s tests -v
node --check static/app.js
```

The tests use isolated temporary databases and localhost ports. AI calls are mocked;
no API credentials or paid requests are needed. Coverage includes persistence,
archive/restore, graph construction, optimistic concurrency, atomic imports, backup
round trips, HTTP origin/host checks, static-file isolation, explicit AI consent,
provider failures, refusals, malformed output, and two-stage request construction.

Manual smoke test:

1. Load examples from the empty dashboard.
2. Save a note, edit it, search for it, and follow its topic in the graph.
3. Generate a local text extract and turn its next step into a learning path.
4. Check a learning step, reload the page, and confirm the progress is retained.
5. Archive a note, find it in **Archiv**, and restore it.
6. Export a backup and import it into a fresh `--data-dir`; compare notes and progress.
7. Check the narrow-screen layout and keyboard access.

## Layout

```text
app.py                  Local HTTP server, API routes, and response headers
workspace.py            Web SQLite storage, validation, imports, graph, local extraction
brain.py / store.py      Existing claim-oriented CLI and its independent database
ai.py                   Optional structured analyst/critic calls
static/                 HTML, CSS, JavaScript, and icon; no remote assets
examples/starter.json    Clearly labeled opt-in sample notes and learning path
tests/                  Domain, HTTP, and mocked AI integration tests
```

## Existing CLI

The original deterministic pipeline and claim store still work without network access:

```sh
python3 brain.py examples/inbox.json --output knowledge.json
python3 store.py import examples/inbox.json
python3 store.py review a inconclusive --evidence "Synthetic example; no source verified"
python3 store.py export
```

The input is a JSON list with `id`, `source`, `claim`, `tags`, optional `related` IDs,
and optional `skill`. The CLI preserves source labels, timestamps, SHA-256 claim hashes,
explicit links, and human review history in
`~/.local/share/open-second-brain/knowledge.sqlite3`. Review status is a human assessment,
not an automated fact check. Duplicate IDs fail atomically, and related IDs must be in
the same import batch. CLI exports print private contents to standard output.

The CLI and web app intentionally use different database files and JSON schemas.
Do not point either application at the other's database. There is no automatic sync
or import adapter between them yet. A unified provenance-aware interface is future work.

## Scope and limitations

This is the first runnable MVP, not the entire ecosystem described in the original
repository vision. It does not yet include PDF extraction, website ingestion,
embeddings/vector search, collaborative editing, sync, authentication, autonomous
agents, or prerequisite-based skill trees. Learning paths are ordered checklists.
Markdown imports preserve source text rather than rendering arbitrary HTML.

The server checks `Host` and browser `Origin`, accepts JSON mutations only, serves
static files from an explicit allowlist, and sends a restrictive Content Security
Policy. These measures are intended for local use, not as multi-user authentication.
Any local process running as you can still access the app. Database content and JSON
backups are not encrypted by the app; protect them with your device's normal controls.

See [architecture](architecture.md), [roadmap](roadmap.md), and
[contributing](../CONTRIBUTING.md). MIT licensed; see [LICENSE](../LICENSE).
