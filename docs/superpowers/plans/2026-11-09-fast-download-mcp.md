# Faster download MCP implementation plan

> Execute inline using test-driven development.

**Goal:** Reduce agent round trips and allow bounded parallel video downloads.

**Architecture:** Compose existing HTTP APIs inside two additive MCP tools.
**Tech stack:** Existing Python, MCP SDK, Pydantic, asyncio, httpx, unittest.
**Spec:** `docs/superpowers/specs/2026-11-09-fast-download-mcp-design.md`

## Constraints and review focus

Keep all existing tools compatible. Preserve signed URLs and avoid automatic
write retries. Cover partial failures, missing episodes, malformed scan results,
filename collisions, cancellation, and bounded concurrency. General batches wait;
ReelShort URL submission returns the existing background task.

## Task 1: Add batch downloads

- [x] Add failing HTTP boundary tests in `mcp-server/tests/test_server.py` for
  `download_videos(videos, output_dir, concurrency=3, proxy=None)` including
  mixed results in input order and no more than the requested concurrent writes.
- [x] Run the MCP unittest suite and confirm the new tool is missing.
- [x] Add the validated input model and tool to `mcp-server/server.py`; reuse
  `download_video`, isolate ToolError per item, and generate unique filenames.
- [x] Verify limits, collisions, URL preservation, and error handling.

## Task 2: One-call ReelShort submission and documentation

- [x] Add failing tests for `download_reelshort_url(url, episode_numbers=None,
  output_path='./downloads/reelshort')`, missing selections, and invalid scans.
- [x] Compose scan and submission with validation before writes in `server.py`.
- [x] Update instructions, discovery assertions, and `mcp-server/README.md` for
  agent tool selection, client compatibility, timeouts, and polling.
- [x] Run the full MCP unittest suite including the real stdio handshake and
  review the final diff.

Verification: all 20 MCP tests passed, including subprocess stdio discovery.
Final diff review and `git diff --check` passed. No live media download or
provider speed benchmark was performed.
