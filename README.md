# Open Second Brain

A local-first, open-source prototype for turning fragmented information into traceable knowledge and learning goals. The long-term vision is a provider-neutral pipeline for extracting knowledge from screenshots, documents, links and videos, with an independent critical review stage.

**Status:** early prototype, not a production application. No adoption, download or community-impact metrics are claimed. This version processes manually supplied text and captures authorized local media and URL references. It does not call AI services, fetch URLs, perform OCR or transcribe media.

## Universal inbox (phase 3, initial capture layer)

```sh
python inbox.py add --file /path/to/authorized.txt --authorized
python inbox.py add --url https://example.org/item --authorized
python inbox.py list
python inbox.py text ITEM_ID
python inbox.py remove ITEM_ID
```

Files are copied into the private local SQLite database, with a 20 MiB per-file limit, timestamps, content-based deduplication and a user permission attestation. UTF-8 text, Markdown and existing subtitle files are readable directly; images, PDF, audio and video are queued for future extraction. File classification uses extensions, not content validation. HTTP(S) links are stored as references only; no requests are made. Capture does not generate verified claims. URLs and extracted text can themselves contain sensitive data. Do not share real outputs. Removing an inbox item is a logical deletion, not guaranteed secure erasure of SQLite pages or backups. The existing `store.py export` exports knowledge records, not inbox payloads.

## Local knowledge database (phase 2)

The SQLite store keeps source labels, timestamps, SHA-256 claim hashes, explicit links and human review history on your device. It does not retrieve or verify the source itself. The default database is outside the repository at `~/.local/share/open-second-brain/knowledge.sqlite3`.

```sh
python store.py import examples/inbox.json
python store.py review a inconclusive --evidence "Synthetic example; no source verified"
python store.py export
```

Review status reflects a human assessment, not an automated fact check. Duplicate IDs fail atomically; related IDs must be in the same import batch for now. Export prints private contents to standard output: do not share or commit real exports. SQLite is not encrypted by this application; use OS disk encryption and private backups. The repository contains synthetic examples only.

## Quick start
Requires Python 3.10+; no third-party dependencies.

```sh
python brain.py examples/inbox.json --output knowledge.json
python -m unittest discover -s tests -v
```

The input is a JSON list of records with `id`, `source`, `claim`, `tags`, optional `related` IDs and optional `skill`. The output contains claims, review prompts, explicitly declared knowledge links and learning goals. All claims remain unverified until a human checks the original evidence. No personal data is included in the example.

See [architecture](docs/architecture.md), [roadmap](docs/roadmap.md) and [contributing](CONTRIBUTING.md). Licensed under MIT.
