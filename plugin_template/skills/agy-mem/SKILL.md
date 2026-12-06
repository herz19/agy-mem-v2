---
name: agy-mem
description: >-
  Antigravity-native persistent cross-session forensic memory via local SQLite
  WAL/FTS5 and content-addressed SHA-256 asset vault, 4-layer progressive MCP
  recall (search -> timeline/dossier -> get_observations/get_code_changes/get_conversation_assets),
  PreInvocation Arabic/English observer, save_memory, work_state, CLI
  maintenance (doctor, backup, deep-backfill), and the 5-tab Gemini Obsidian
  Nebula Workbench UI. Use when restoring prior decisions, exact code diffs,
  uploaded files/designs, or bug root causes across conversations without
  external daemons or APIs.
---

# agy-mem (Antigravity Deep Forensic Memory)

Use `agy-mem` for low-token, local-only recall and zero-loss cross-session forensic persistence.

## 1. Four-Layer Progressive Recall (Token-Saving Protocol)

Never load full dossiers before filtering by compact index rows:

1. **Layer 1 — Compact Index (`search`):**
   ```text
   search(query="<topic>", project="<project>", obs_type="decision,bugfix", scope="observations|sessions|turns|code|assets|all", limit=20)
   ```
   Supports `observations`, `sessions`, `turns`, `code` (exact diffs), `assets` (uploads/designs), and `all`.
2. **Layer 2 — Chronological Neighborhood & Dossier Overview:**
   ```text
   timeline(anchor_id=<id>, depth_before=3, depth_after=3, project="<project>")
   get_conversation_dossier(conversation_id="<cid>", depth="compact")
   ```
3. **Layer 3 — Targeted Diffs, Assets & Tool Uses:**
   ```text
   get_observations(ids=[<id1>, <id2>])
   get_code_changes(conversation_id="<cid>", file_path="app.ts", limit=30)
   get_conversation_assets(conversation_id="<cid>", asset_kind="upload_image", limit=30)
   get_tool_uses(conversation_id="<cid>", project="<project>", errors_only=False, limit=30)
   ```
4. **Layer 4 — Deep Untruncated Dossier:**
   ```text
   get_conversation_dossier(conversation_id="<cid>", depth="full")
   ```

## 2. Automatic Lifecycle Capture & PreInvocation Observer

- **SessionStart**: Injects project observations, summaries, and optional `MEMORY.md`.
- **PreInvocation**: Matches Arabic/English prompts (including typo tolerance) against prior conversation dossiers and injects high/medium-confidence context. Say `ابدأ نظيف` or `start fresh` to mute prior-context injection in the current chat.
- **PostToolUse**: Captures file edits/writes, diffs, commands, and exit codes in real time (even for workspace-less chats under `antigravity-global`).
- **Stop**: Incrementally recovers untruncated turns from sibling `transcript_full.jsonl`, archives uploaded `.user_uploaded/` and generated design/doc files in `<data_dir>/blobs/` (SHA-256 deduplicated, default `15 MB` cap), saves code diffs & Stop Checkpoints, and optionally syncs `MEMORY.md` when `AGY_MEM_SYNC_MEMORY_MD=1`.

## 3. 5-Tab Obsidian Nebula Panel & Standalone CLI

- Call `open_memory_panel(project="<project>", query="<query>")` to open the 5-tab workbench:
  - **Observations**, **Sessions** (with Deep Forensic Dossier Inspector: Summary & Checkpoint, Code Diffs, Uploads & Designs, Commands & Tools, Full Turns), **Work State**, **Auto Orchestrator (Find-Skills)**, and **Full Manual Switchboard**.
- Standalone CLI (`python -m agy_mem.cli`, defaults to `~/.gemini/agy-mem` across MCP, hooks, and CLI; override via `AGY_MEM_DATA_DIR` or `--data-dir`):
  ```powershell
  python -m agy_mem.cli doctor
  python -m agy_mem.cli search "<query>" --scope all --project "<project>"
  python -m agy_mem.cli deep-backfill --dry-run
  python -m agy_mem.cli backup --include-blobs
  python -m agy_mem.cli export --out agy-mem-bundle.zip --include-blobs
  python -m agy_mem.cli import-json --source agy-mem-bundle.zip
  python -m agy_mem.cli stats
  ```
