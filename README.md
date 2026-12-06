<p align="center">
  <img src="assets/banner.svg" alt="agy-mem v2.0 — Antigravity-Native Local Forensic Memory & 5-Tab Workbench" width="100%" />
</p>

<h3 align="center">Zero-Loss, Zero-Daemon Persistent Cross-Session Memory for Google Antigravity</h3>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-38bdf8?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/MCP-v2%20%2B%20Apps-6366f1?style=flat-square" alt="MCP v2" />
  <img src="https://img.shields.io/badge/SQLite-WAL%20%2B%20FTS5-a855f7?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite WAL + FTS5" />
  <img src="https://img.shields.io/badge/Local--First-Zero%20API%20%26%20Daemon-22c55e?style=flat-square" alt="Local-First" />
  <img src="https://img.shields.io/badge/License-MIT-cbd5e1?style=flat-square" alt="MIT License" />
</p>

**`agy-mem`** gives Google Antigravity durable, delete-proof forensic memory across every conversation and workspace. Every observation, code diff, full conversation turn, command exit code, uploaded file, and generated design is stored locally in a unified SQLite WAL + FTS5 database and SHA-256 content-addressed vault—with bilingual Arabic/English search, automatic secret redaction, and an embedded 5-tab **Obsidian Nebula** workbench.

---

## Workbench Preview

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshot-observations-dark.png" alt="Dark Obsidian Nebula — Observations, Bilingual FTS5 Search &amp; Timeline" /><br />
      <sub><strong>Dark Obsidian Nebula</strong> · Observations, Bilingual FTS5 Search &amp; Timeline</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshot-dossier-light.png" alt="Light Mode — Sessions Deep Forensic Dossier Inspector (Code Diffs)" /><br />
      <sub><strong>Light Mode</strong> · Sessions Deep Forensic Dossier Inspector (Code Diffs)</sub>
    </td>
  </tr>
</table>

---

## Why `agy-mem`?

| Capability | `agy-mem v2.0` | External Memory Daemons | Plain `MEMORY.md` Notes |
| :--- | :---: | :---: | :---: |
| **Background Daemon Required** | **None** (direct stdio + SQLite WAL) | Yes (HTTP server + port management) | None |
| **External LLM / API Calls** | **Zero** (100% offline & local) | Often required for summaries | Manual |
| **Search & Bilingual Recall** | **FTS5 (`unicode61`) Arabic + English** | SQLite / vector worker | Linear text scan |
| **Forensic Diffs & Uploaded Blobs** | **Exact code diffs + SHA-256 `blobs/` vault** | Partial / summary-only | Text only |
| **Token-Saving Retrieval** | **4-layer progressive recall (`search` -> `dossier`)** | Multi-layer via HTTP API | Full file read |
| **Cross-Machine Merge** | **Idempotent `.zip` snapshots (`agy-mem-v2`)** | Manual DB copy | Git merge conflicts |

---

## Architecture at a Glance

```mermaid
flowchart LR
    H["Antigravity Lifecycle Hooks\nSessionStart · PreInvocation · PostToolUse · Stop"] --> S["Unified Local Vault (~/.gemini/agy-mem)\nSQLite WAL + FTS5 (9 Portable Tables) + SHA-256 blobs/"]
    S --> M["MCP v2 Stdio Server\n4-Layer Progressive Recall + Dossier Tools"]
    M --> U["5-Tab Obsidian Nebula MCP App\nSelf-Contained CSP-Clean Bundle (app.html)"]
```

- **Unified Persistent Storage (`agy_mem/paths.py`, `agy_mem/db.py`, `agy_mem/schema.sql`)**: Shared `~/.gemini/agy-mem` data directory across MCP, hooks, and CLI (`AGY_MEM_DATA_DIR` / `--data-dir` for isolated overrides). Stores 9 portable tables (`sessions`, `observations`, `session_summaries`, `work_state`, `conversation_turns`, `code_changes`, `conversation_assets`, `session_observer_state`, `tool_events`) plus local incremental `transcript_cursors`.
- **Fail-Open Lifecycle Hooks (`agy_mem/hooks.py`, `agy_mem/pre_invocation.py`, `agy_mem/deep_capture.py`)**: `SessionStart` context hydration, bilingual Arabic/English `PreInvocation` observer (`ابدأ نظيف` / `start fresh` clean-slate mute), real-time `PostToolUse` diff/command capture, and incremental `Stop` capture recovering untruncated turns from `transcript_full.jsonl`.
- **4-Layer Progressive MCP Recall (`agy_mem/server.py`)**: `search(scope="observations|sessions|turns|code|assets|all")` -> `timeline` / `get_conversation_dossier(depth="compact")` -> `get_observations` / `get_code_changes` / `get_conversation_assets` / `get_tool_uses` -> `get_conversation_dossier(depth="full")`.

---

## The 5-Tab Obsidian Nebula Workbench

| Tab | Purpose |
| :--- | :--- |
| **1. Observations** | Fast FTS5 search, project & type filters, timeline neighborhood, and one-click observation editor/save. |
| **2. Sessions** | Chronological session browser with the **Deep Forensic Dossier Inspector** (Summary & Checkpoint, Code Diffs, Uploads & Designs, Commands & Tools, and Full Turns). |
| **3. Work State** | Persistent project checklists and structured key-value operational state across conversations. |
| **4. Auto Orchestrator** | Embedded Find-Skills engine with local catalog search, Arabic usage guides, decision audit log, and cleanup policy controls. |
| **5. Manual Switchboard** | Token-budget overview and safe non-destructive toggles across Skills, Rules, Plugins, and MCP servers. |

---

## 30-Second Quick Start (Windows / macOS / Linux)

Requires **Python 3.10+** (Node.js 18+ is only needed if you edit `ui/src/`).

```bash
git clone <repo-url>
cd agy-mem-v2
pip install -r requirements.txt
python install.py --enable
python -m agy_mem.cli doctor
```

- Without `--enable`, `install.py` installs safely with `"disabled": true` in `plugin.json` so you can enable it manually in Antigravity Customizations.
- **Or install from a Release Archive:** Download `agy-mem-v2.0.0-plugin.zip` from GitHub Releases, extract the `agy-mem/` folder directly into `~/.gemini/config/plugins/agy-mem`, and run `pip install mcp>=2.0.0`.

---

## CLI Maintenance & Cross-Machine Transfer (`PC-A` <-> `PC-B`)

```bash
# Diagnostics, stats & progressive FTS5 search
python -m agy_mem.cli doctor
python -m agy_mem.cli stats
python -m agy_mem.cli search "<query>" --scope all

# Read-only legacy migration & historical Antigravity backfill
python -m agy_mem.cli import-claude-mem --dry-run
python -m agy_mem.cli deep-backfill --dry-run

# Portable backup & cross-machine merge (all 9 tables + SHA-256 blobs/)
python -m agy_mem.cli backup --include-blobs
python -m agy_mem.cli export --out agy-mem-transfer.zip --include-blobs
python -m agy_mem.cli import-json --source agy-mem-transfer.zip
```

---

## Development & Packaging

```bash
# Run full unit & integration suite
python -m unittest discover -s tests -v

# Rebuild single-file CSP-clean MCP App UI bundle (when modifying ui/src/)
cd ui && npm ci && npm run build && cd ..

# Assemble isolated Antigravity plugin bundle
python -m agy_mem.cli package-plugin --out plugin_bundle
```

---

## Security & Privacy Guarantees

- **100% Local-First:** Zero external APIs, zero background HTTP listeners, and zero telemetry.
- **Automatic Secret Redaction:** `agy_mem/sanitize.py` masks API keys, JWTs, bearer tokens, and authorization strings before database storage or optional `MEMORY.md` sync.
- **Zip-Slip & Atomic Write Protection:** Portable `.zip` archive extraction strictly validates every member path inside `<data_dir>/blobs/` before performing atomic `os.replace` writes.
- **Safe Defaults:** Ships disabled by default unless `--enable` is passed; disable legacy overlapping memory plugins to avoid duplicate context injection.

---

## License

Released under the [MIT License](LICENSE).
