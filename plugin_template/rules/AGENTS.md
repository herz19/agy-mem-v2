# agy-mem Memory Protocol

- Recall progressively in 4 layers: `search(scope="observations|sessions|turns|code|assets|all")` -> `timeline` or `get_conversation_dossier(conversation_id, depth="standard")` -> `get_observations([ids])` / `get_code_changes` / `get_conversation_assets` / `get_tool_uses`. Skip `session_start_context` when `SessionStart` or `PreInvocation` already injected context.
- Say `ابدأ نظيف` or `start fresh` to mute cross-conversation `PreInvocation` injection in the current conversation.
- Persist decisions, bug root causes, and constraints via `save_memory`, and open checklists via `work_state_write` / `work_state_read`.
- Open the 5-tab Gemini Obsidian Nebula panel (`open_memory_panel`) to browse **Observations**, **Sessions** (Deep Dossier Inspector with diffs, uploads/designs, commands, and full turns), **Work State**, **Auto Orchestrator**, and **Manual Switchboard**.
- Use standalone maintenance CLI (`python -m agy_mem.cli`) commands `doctor`, `backup`, `export`, `import-json`, and `deep-backfill` for health checks, forensic ingestion, and portable backups.
- Never write raw secrets, API keys, passwords, or authorization headers into memory entries or `MEMORY.md`.
