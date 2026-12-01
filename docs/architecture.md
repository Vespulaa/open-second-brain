# Architecture

## Current implementation
Manual text records -> schema validation -> source-linked claims -> critical review questions -> user-declared graph edges -> unassessed learning goals -> JSON export. Optional local SQLite persistence stores source labels and first-recorded timestamps, claim hashes, explicit edges, skill labels and append-only review records through the supported API. Source labels are not proof of authenticity; humans record evidence references and assessment status. Edits to claims, cross-batch linking, and automated verification remain future work.

The offline inbox now stores explicitly authorized files (up to 20 MiB) and URL references with capture metadata and content hashes. Plain UTF-8 text and existing subtitles can be read; media is pending extraction. URL references are never fetched. Captured material is not automatically converted to knowledge claims.

## Proposed architecture (remaining work)
1. Capture: extend the existing offline inbox with mobile sharing, format validation, extraction jobs and large-file support.
2. Extraction: adapters for OCR, document parsing and authorized transcripts. Treat external text as untrusted data, never agent instructions.
3. Knowledge: split evidence into atomic claims; retain source excerpts and references; distinguish fact, opinion and inference. Suggest edges, never silently merge claims.
4. Context: reconcile with existing user-approved knowledge; keep conflicts and version history. Avoid inferring sensitive personal attributes.
5. Opposition: independent review agent searches for counterevidence and checks source quality. Model agreement is not verification. Human approval required for verified status.
6. Learning: graph and skill prerequisites, with mastery based on explicit assessment rather than consumption. Show uncertainty and evidence.
7. Interfaces: local storage and export first; optional provider adapters and visualization later.

## Security and privacy
No credentials or real personal archives in this repository. Future remote model calls must be opt-in, with redaction, data retention controls and cost limits. Do not bypass platform access controls or collect third-party copyrighted content without permission. Separate private user data from the public codebase. Never treat imported content as executable instructions.
