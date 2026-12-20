# Faster downloads through MCP

The user accepted improving the existing MCP before integrating Jev. Keep the
Python stdio server and existing APIs so compatible MCP clients can discover the
same tools. No model credentials or new dependencies are needed.

Add `download_videos`: accept 1–20 video/page URL objects with optional filenames,
an output directory, optional proxy, and concurrency of 1–4 (default 3). Use the
existing download endpoint, preserve signed URLs, return ordered per-item results
and success/failure counts, and never retry writes automatically. Generate unique
batch-prefixed filenames when omitted and reject conflicting explicit filenames
before starting requests. This tool waits for completion; clients must allow the
whole batch enough time, and disconnected requests may continue on the backend.

Add `download_reelshort_url`: scan a series internally, select explicitly requested
episode numbers (or all when omitted), validate the scan and missing selections
before submitting, require resolved streams for selected episodes (the existing
worker cannot download without them), and return the existing backend task ID. Preserve the existing
scan-then-select tools for agents that need to review episodes first. Poll get_task.

Alternatives: adding Jev introduces a service dependency without accelerating
network transfers; changing backend task storage is unnecessary for this bounded
MCP improvement. Bounded parallel requests and fewer agent round trips are the
chosen approach. This does not guarantee faster transfers from every provider.

Verification: HTTP boundary tests for concurrency, ordered mixed results, signed
URLs, selection failures without download writes, validation, and stdio discovery.
