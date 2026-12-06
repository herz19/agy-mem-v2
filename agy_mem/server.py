"""Antigravity-native MCP v2 server for agy-mem (stdio + SEP-1865 MCP App UI)."""
from __future__ import annotations

import argparse
import datetime
import json
import os
from pathlib import Path
from typing import Any

from mcp import types as t
from mcp.server.mcpserver import MCPServer

from agy_mem import switchboard_bridge
from agy_mem.db import DEFAULT_SEARCH_LIMIT, MAX_SEARCH_LIMIT, MemoryStore
from agy_mem.paths import resolve_data_dir

APP_RESOURCE_URI = "ui://agy-mem/app.html"
_DEFAULT_HTML_PATH = Path(__file__).resolve().parent / "assets" / "app.html"

_PANEL_META: dict[str, Any] = {
    "ui": {"resourceUri": APP_RESOURCE_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "agy-mem"},
            {"type": "global", "title": "agy-mem"},
        ]
    },
}
_APP_ONLY_META: dict[str, Any] = {"ui": {"visibility": ["app"]}}


def _parse_iso_epoch(date_text: str | None) -> int | None:
    if not date_text or not date_text.strip():
        return None
    raw = date_text.strip()
    try:
        if len(raw) == 10:
            dt = datetime.datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
        else:
            dt = datetime.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.timezone.utc)
        return int(dt.timestamp())
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date '{raw}'. Expected YYYY-MM-DD or ISO-8601 timestamp.") from exc


def _ok(text: str, structured: dict[str, Any]) -> t.CallToolResult:
    return t.CallToolResult(
        content=[t.TextContent(type="text", text=text)],
        structured_content=structured,
        is_error=False,
    )


def _err(message: str) -> t.CallToolResult:
    return t.CallToolResult(
        content=[t.TextContent(type="text", text=f"Error: {message}")],
        structured_content={"error": message},
        is_error=True,
    )


def _load_app_html() -> str:
    override = os.environ.get("AGY_MEM_APP_HTML", "").strip()
    path = Path(override) if override else _DEFAULT_HTML_PATH
    if not path.is_file():
        return (
            "<!doctype html><html><head><meta charset='utf-8'><title>agy-mem</title></head>"
            "<body><p>agy-mem UI bundle not built yet. Run `npm run build` in ui/.</p></body></html>"
        )
    return path.read_text(encoding="utf-8")


_VALID_SEARCH_SCOPES: frozenset[str] = frozenset({"observations", "sessions", "turns", "code", "assets", "all"})


def _panel_stats(stats: dict[str, Any]) -> dict[str, int]:
    return {
        "observations": int(stats["observations"]),
        "sessions": int(stats["sessions"]),
        "session_summaries": int(stats["session_summaries"]),
        "work_state": int(stats["work_state"]),
        "tool_events": int(stats["tool_events"]),
    }


def _format_index_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching observations found. Broaden your query or omit the project filter."
    lines = ["| ID | Date | Type | Project | Title |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| #{r['id']} | {r['created_at'][:10]} | {r['obs_type']} | {r['project']} | {r['title']} |"
        )
    lines.append("\nCall `timeline(anchor_id=...)` or `get_observations(ids=[...])` for full details.")
    return "\n".join(lines)


def _format_summary_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching session summaries found. Broaden your query or omit the project filter."
    lines = ["| ID | Date | Project | Request | Completed |", "|---|---|---|---|---|"]
    for s in rows:
        req = (s.get("request") or "").replace("\n", " ")[:90]
        comp = (s.get("completed") or "").replace("\n", " ")[:120]
        lines.append(
            f"| S{s['id']} | {s['created_at'][:10]} | {s['project']} | {req} | {comp} |"
        )
    return "\n".join(lines)


def _format_tool_use_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching tool uses found."
    lines = ["| ID | Time | Project | Tool | Target | Status |", "|---|---|---|---|---|---|"]
    for e in rows:
        target = (e.get("target_path") or "").replace("\n", " ")[:80]
        if e.get("error_text"):
            status = f"ERR: {(e['error_text'] or '')[:60]}"
        elif e.get("exit_code") is not None:
            status = f"exit={e['exit_code']}"
        else:
            status = "ok"
        lines.append(
            f"| #{e['id']} | {e['created_at'][:19]} | {e['project']} | {e['tool_name']} | {target} | {status} |"
        )
    return "\n".join(lines)


def _format_turn_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching conversation turns found."
    lines = ["| ID | Conv | Step | Role | Project | Snippet |", "|---|---|---|---|---|---|"]
    for r in rows:
        snip = (r.get("snippet") or r.get("content") or "").replace("\n", " ")[:100]
        lines.append(
            f"| T{r['id']} | {r['conversation_id'][:10]} | {r['step_index']} | {r['role']} | {r['project']} | {snip} |"
        )
    return "\n".join(lines)


def _format_code_change_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching code changes found."
    lines = ["| ID | Conv | File | Kind | Language | Summary |", "|---|---|---|---|---|---|"]
    for r in rows:
        cid = str(r.get("conversation_id") or "-")[:10]
        fname = Path(r.get("file_path") or "").name or (r.get("file_path") or "")
        summary = (r.get("diff_summary") or "").replace("\n", " ")[:90]
        lines.append(
            f"| C{r['id']} | {cid} | {fname} | {r['change_kind']} | {r['language']} | {summary} |"
        )
    return "\n".join(lines)


def _format_asset_lines(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "No matching conversation assets found."
    lines = ["| ID | Conv | Kind | Name | Bytes | SHA256 |", "|---|---|---|---|---|---|"]
    for r in rows:
        cid = str(r.get("conversation_id") or "-")[:10]
        lines.append(
            f"| A{r['id']} | {cid} | {r['asset_kind']} | {r['orig_name']} | {r['size_bytes']} | {(r.get('sha256') or '')[:12]} |"
        )
    return "\n".join(lines)


def _format_dossier_markdown(dossier: dict[str, Any]) -> str:
    counts = dossier.get("counts") or {}
    sess = dossier.get("session") or {}
    lines = [
        f"## Conversation Dossier `{dossier['conversation_id']}` (depth={dossier['depth']})",
        f"- **Project:** `{sess.get('project', 'unknown')}` | **Counts:** turns={counts.get('turns', 0)}, diffs={counts.get('code_changes', 0)}, assets={counts.get('assets', 0)}, tools={counts.get('tool_events', 0)}, obs={counts.get('observations', 0)}",
    ]
    if dossier.get("checkpoint_md"):
        lines.append("\n" + dossier["checkpoint_md"])
    if dossier.get("code_changes"):
        lines.append("\n### Recent Code Diffs\n" + _format_code_change_lines(dossier["code_changes"][:10]))
    if dossier.get("assets"):
        lines.append("\n### Archived Uploads & Designs\n" + _format_asset_lines(dossier["assets"][:10]))
    return "\n".join(lines)


def create_mcp_server(
    data_dir: str | Path,
    *,
    gemini_root: str | Path | None = None,
) -> MCPServer:
    """Create and configure the agy-mem MCPServer bound to data_dir/agy-mem.db."""
    resolved_dir = Path(data_dir)
    resolved_dir.mkdir(parents=True, exist_ok=True)
    db_path = resolved_dir / "agy-mem.db"
    resolved_gemini_root = switchboard_bridge.resolve_gemini_root(gemini_root)

    # Ensure database schema exists immediately on startup.
    with MemoryStore(db_path):
        pass

    server = MCPServer(
        name="agy_mem",
        title="agy-mem (Antigravity Persistent Memory)",
        version="1.0.0",
        instructions=(
            "Antigravity-native persistent cross-session forensic memory. "
            "Use 4-layer progressive retrieval: search (scope='observations'|'sessions'|'turns'|'code'|'assets'|'all') -> "
            "timeline / get_conversation_dossier -> get_observations / get_code_changes / get_conversation_assets, "
            "and get_tool_uses for recorded tool events. Save durable decisions and bug root causes with save_memory."
        ),
    )

    @server.resource(
        APP_RESOURCE_URI,
        name="agy-mem Memory Panel",
        description="Interactive Antigravity Sidebar and Side Pane UI for agy-mem.",
        mime_type="text/html;profile=mcp-app",
        meta={"ui": {"prefersBorder": False}},
    )
    def app_html() -> str:
        return _load_app_html()

    @server.tool(
        name="session_start_context",
        title="Session Start Context",
        description="Return recent observations and session summaries for a project (or all projects).",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def session_start_context(
        project: str = "",
        observation_limit: int = 12,
        summary_limit: int = 4,
    ) -> t.CallToolResult:
        try:
            obs_lim = max(1, min(50, int(observation_limit)))
            sum_lim = max(0, min(20, int(summary_limit)))
            with MemoryStore(db_path) as store:
                ctx = store.build_session_context(
                    project=project or None,
                    observation_limit=obs_lim,
                    summary_limit=sum_lim,
                )
            text = ctx["markdown"] or f"No recorded memory yet for `{ctx['project']}`."
            return _ok(text, ctx)
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="search",
        title="Search Memory Index (Layer 1)",
        description=(
            "Step 1 of 4-layer retrieval: FTS5 search returning compact index rows with IDs. "
            "Supports scope='observations' (default), 'sessions', 'turns', 'code', 'assets', or 'all'. "
            "Filter by project, obs_type (comma-separated), date_start/date_end (YYYY-MM-DD), limit, offset."
        ),
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def search(
        query: str = "",
        project: str = "",
        obs_type: str = "",
        date_start: str = "",
        date_end: str = "",
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
        scope: str = "observations",
    ) -> t.CallToolResult:
        try:
            norm_scope = (scope or "observations").strip().lower()
            if norm_scope not in _VALID_SEARCH_SCOPES:
                return _err(
                    f"Invalid scope '{scope}'. Expected one of: observations, sessions, turns, code, assets, all."
                )
            start_ep = _parse_iso_epoch(date_start)
            end_ep = _parse_iso_epoch(date_end)
            lim = int(limit)
            off = int(offset)
            with MemoryStore(db_path) as store:
                if norm_scope == "observations":
                    rows = store.search_index(
                        query,
                        project=project or None,
                        obs_type=obs_type or None,
                        date_start_epoch=start_ep,
                        date_end_epoch=end_ep,
                        limit=lim,
                        offset=off,
                    )
                    return _ok(
                        _format_index_lines(rows),
                        {
                            "query": query,
                            "scope": "observations",
                            "count": len(rows),
                            "offset": off,
                            "results": rows,
                        },
                    )
                if norm_scope == "sessions":
                    sessions = store.search_summaries(
                        query,
                        project=project or None,
                        date_start_epoch=start_ep,
                        date_end_epoch=end_ep,
                        limit=lim,
                        offset=off,
                    )
                    return _ok(
                        _format_summary_lines(sessions),
                        {
                            "query": query,
                            "scope": "sessions",
                            "count": len(sessions),
                            "offset": off,
                            "sessions": sessions,
                        },
                    )
                if norm_scope == "turns":
                    turns = store.search_turns(query, project=project or None, limit=lim, offset=off)
                    return _ok(
                        _format_turn_lines(turns),
                        {
                            "query": query,
                            "scope": "turns",
                            "count": len(turns),
                            "offset": off,
                            "turns": turns,
                        },
                    )
                if norm_scope == "code":
                    diffs = store.search_code_changes(query, project=project or None, limit=lim, offset=off)
                    return _ok(
                        _format_code_change_lines(diffs),
                        {
                            "query": query,
                            "scope": "code",
                            "count": len(diffs),
                            "offset": off,
                            "code_changes": diffs,
                        },
                    )
                if norm_scope == "assets":
                    assets = store.search_assets(query, project=project or None, limit=lim, offset=off)
                    return _ok(
                        _format_asset_lines(assets),
                        {
                            "query": query,
                            "scope": "assets",
                            "count": len(assets),
                            "offset": off,
                            "assets": assets,
                        },
                    )

                rows = store.search_index(
                    query,
                    project=project or None,
                    obs_type=obs_type or None,
                    date_start_epoch=start_ep,
                    date_end_epoch=end_ep,
                    limit=lim,
                    offset=off,
                )
                sessions = store.search_summaries(
                    query,
                    project=project or None,
                    date_start_epoch=start_ep,
                    date_end_epoch=end_ep,
                    limit=lim,
                    offset=off,
                )
                turns = store.search_turns(query, project=project or None, limit=lim, offset=off)
                diffs = store.search_code_changes(query, project=project or None, limit=lim, offset=off)
                assets = store.search_assets(query, project=project or None, limit=lim, offset=off)

            sections = [
                "### Observations\n" + _format_index_lines(rows),
                "### Session Summaries\n" + _format_summary_lines(sessions),
            ]
            if turns:
                sections.append("### Conversation Turns\n" + _format_turn_lines(turns))
            if diffs:
                sections.append("### Code Changes\n" + _format_code_change_lines(diffs))
            if assets:
                sections.append("### Conversation Assets\n" + _format_asset_lines(assets))
            total_count = len(rows) + len(sessions) + len(turns) + len(diffs) + len(assets)
            return _ok(
                "\n\n".join(sections),
                {
                    "query": query,
                    "scope": "all",
                    "count": total_count,
                    "offset": off,
                    "results": rows,
                    "sessions": sessions,
                    "turns": turns,
                    "code_changes": diffs,
                    "assets": assets,
                },
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="get_conversation_dossier",
        title="Get Conversation Forensic Dossier",
        description=(
            "Fetch complete multi-section forensic dossier for a conversation_id "
            "(summary, checkpoint, full turns, exact code diffs, archived uploads/designs, tool events). "
            "Supports depth='compact'|'standard'|'full'."
        ),
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_conversation_dossier(
        conversation_id: str,
        depth: str = "standard",
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                dossier = store.get_conversation_dossier(conversation_id, depth=depth)
            return _ok(_format_dossier_markdown(dossier), dossier)
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="get_code_changes",
        title="Get Recorded Code Diffs",
        description="Search or filter exact before/after code diffs and touched symbols across conversations.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_code_changes(
        conversation_id: str = "",
        file_path: str = "",
        project: str = "",
        query: str = "",
        limit: int = 30,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                items = store.search_code_changes(
                    query,
                    project=project or None,
                    conversation_id=conversation_id or None,
                    file_path=file_path or None,
                    limit=max(1, min(MAX_SEARCH_LIMIT, int(limit))),
                )
            return _ok(_format_code_change_lines(items), {"count": len(items), "code_changes": items})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="get_conversation_assets",
        title="Get Archived Uploads and Designs",
        description="Query archived conversation uploads, screenshots, HTML/MD/JSON designs, and SHA-256 vault refs.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_conversation_assets(
        conversation_id: str = "",
        asset_kind: str = "",
        project: str = "",
        query: str = "",
        limit: int = 30,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                items = store.search_assets(
                    query,
                    project=project or None,
                    conversation_id=conversation_id or None,
                    asset_kind=asset_kind or None,
                    limit=max(1, min(MAX_SEARCH_LIMIT, int(limit))),
                )
            return _ok(_format_asset_lines(items), {"count": len(items), "assets": items})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="get_tool_uses",
        title="Get Recorded Tool Uses",
        description=(
            "Query recorded tool execution events (file edits, commands, errors) filtered by "
            "conversation_id, project, ids, tool_name, or errors_only."
        ),
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_tool_uses(
        conversation_id: str = "",
        project: str = "",
        ids: list[int] | None = None,
        tool_name: str = "",
        errors_only: bool = False,
        limit: int = 30,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                events = store.get_tool_uses(
                    conversation_id=conversation_id or None,
                    project=project or None,
                    ids=ids,
                    tool_name=tool_name or None,
                    errors_only=bool(errors_only),
                    limit=int(limit),
                )
            return _ok(_format_tool_use_lines(events), {"count": len(events), "tool_uses": events})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="timeline",
        title="Observation Timeline (Layer 2)",
        description="Step 2 of 3-layer retrieval: fetch chronological observations around anchor_id.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def timeline(
        anchor_id: int,
        depth_before: int = 3,
        depth_after: int = 3,
        project: str = "",
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                items = store.get_timeline(
                    anchor_id=int(anchor_id),
                    depth_before=int(depth_before),
                    depth_after=int(depth_after),
                    project=project or None,
                )
            if not items:
                return _err(f"Observation #{anchor_id} not found. Run `search` first to get valid IDs.")
            lines = [
                f"{'>> ' if row['is_anchor'] else '   '}#{row['id']} ({row['created_at'][:10]}) [{row['obs_type']}] {row['title']}"
                for row in items
            ]
            return _ok("\n".join(lines), {"anchor_id": int(anchor_id), "timeline": items})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="get_observations",
        title="Get Full Observations (Layer 3)",
        description="Step 3 of 3-layer retrieval: fetch full narrative, facts, and files for selected IDs only.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def get_observations(ids: list[int]) -> t.CallToolResult:
        try:
            if not ids:
                return _err("Provide at least one observation ID from `search` or `timeline`.")
            with MemoryStore(db_path) as store:
                items = store.get_observations(ids)
            if not items:
                return _err(f"No observations matched IDs {ids}.")
            blocks: list[str] = []
            for o in items:
                block = [
                    f"## #{o['id']} [{o['obs_type']}] {o['title']} ({o['project']} | {o['created_at']})",
                    o["narrative"] or o["summary"],
                ]
                if o["facts"]:
                    block.append("Facts: " + "; ".join(o["facts"]))
                if o["files"]:
                    block.append("Files: " + ", ".join(o["files"]))
                blocks.append("\n".join(block))
            return _ok("\n\n---\n\n".join(blocks), {"observations": items})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="save_memory",
        title="Save Durable Memory",
        description=(
            "Persist a decision, bug root cause, architecture constraint, or discovery. "
            "Automatically deduplicates by content hash and redacts secrets."
        ),
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
        ),
    )
    def save_memory(
        title: str,
        text: str,
        project: str = "global",
        obs_type: str = "decision",
        facts: list[str] | None = None,
        files: list[str] | None = None,
        concepts: list[str] | None = None,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                res = store.save_observation(
                    project=project,
                    title=title,
                    narrative=text,
                    obs_type=obs_type,
                    facts=facts,
                    files=files,
                    concepts=concepts,
                )
            verb = "Already saved (deduplicated)" if res["duplicate"] else "Saved"
            return _ok(f"{verb} memory #{res['id']} in project `{res['project']}`.", res)
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="work_state_read",
        title="Read Work State",
        description="Read saved work-state lists (pending tasks, open decisions, checklists) for a project.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
    )
    def work_state_read(project: str, list_name: str = "", limit: int = 20) -> t.CallToolResult:
        try:
            lim = max(1, min(MAX_SEARCH_LIMIT, int(limit)))
            with MemoryStore(db_path) as store:
                entries = store.read_work_state(project=project, list_name=list_name or None, limit=lim)
            if not entries:
                return _ok(f"No work_state entries for `{project}`.", {"project": project, "entries": []})
            text = "\n".join(
                f"- [{e['list_name']}] ({e['updated_at'][:10]}): {json.dumps(e['fields'], ensure_ascii=False)}"
                for e in entries
            )
            return _ok(text, {"project": project, "entries": entries})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="work_state_write",
        title="Write Work State",
        description="Append/upsert a structured work-state entry under a project and list_name.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
        ),
    )
    def work_state_write(project: str, list_name: str, fields: dict[str, Any]) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                res = store.write_work_state(project=project, list_name=list_name, fields=fields)
            return _ok(
                f"Work state saved (#{res['id']}) for `{res['project']}` / `{list_name}`.",
                res,
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="open_memory_panel",
        title="agy-mem",
        description="Open the interactive agy-mem browser panel in Antigravity Side Pane or Sidebar.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_PANEL_META,
    )
    def open_memory_panel(project: str = "", query: str = "", limit: int = 30) -> t.CallToolResult:
        try:
            lim = max(1, min(MAX_SEARCH_LIMIT, int(limit)))
            with MemoryStore(db_path) as store:
                rows = store.search_index(query, project=project or None, limit=lim)
                summaries = store.search_summaries(query, project=project or None, limit=25)
                work_state = store.list_work_state(project=project or None, limit=30)
                projects = store.list_projects()
                stats = store.get_stats()
            summary_text = (
                f"Opened agy-mem panel: {len(rows)} shown / {stats['observations']} total observations, "
                f"{stats['session_summaries']} summaries, {stats['work_state']} work state entries."
            )
            return _ok(
                summary_text,
                {
                    "query": query,
                    "project": project,
                    "results": rows,
                    "summaries": summaries,
                    "work_state": work_state,
                    "projects": projects,
                    "stats": _panel_stats(stats),
                },
            )
        except ValueError as exc:
            return _err(str(exc))

    # --- App-Only Tools (hidden from LLM; callable only by ui://agy-mem/app.html) ---

    @server.tool(
        name="app_query_memory",
        title="App Query Memory",
        description="App-only search endpoint for the agy-mem UI panel.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_query_memory(
        query: str = "",
        project: str = "",
        obs_type: str = "",
        limit: int = 40,
        offset: int = 0,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                rows = store.search_index(
                    query,
                    project=project or None,
                    obs_type=obs_type or None,
                    limit=max(1, min(MAX_SEARCH_LIMIT, int(limit))),
                    offset=max(0, int(offset)),
                )
                projects = store.list_projects()
                stats = store.get_stats()
            return _ok(
                f"{len(rows)} rows",
                {
                    "results": rows,
                    "projects": projects,
                    "stats": _panel_stats(stats),
                },
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_get_observation",
        title="App Get Observation",
        description="App-only detail loader for one observation.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_get_observation(id: int) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                items = store.get_observations([int(id)])
            obs = items[0] if items else None
            return _ok(f"Observation #{id}", {"observation": obs})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_save_observation",
        title="App Save Observation",
        description="App-only memory creation endpoint.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
        ),
        meta=_APP_ONLY_META,
    )
    def app_save_observation(
        title: str,
        text: str = "",
        project: str = "global",
        obs_type: str = "decision",
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                res = store.save_observation(
                    project=project, title=title, narrative=text, obs_type=obs_type
                )
            return _ok(f"Saved #{res['id']}", res)
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_delete_observation",
        title="App Delete Observation",
        description="App-only deletion endpoint for removing an observation from the UI.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
        ),
        meta=_APP_ONLY_META,
    )
    def app_delete_observation(id: int) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                deleted = store.delete_observation(int(id))
            return _ok(f"Deleted #{id}: {deleted}", {"id": int(id), "deleted": deleted})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_query_summaries",
        title="App Query Session Summaries",
        description="App-only search endpoint for session summaries in the agy-mem UI panel.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_query_summaries(
        query: str = "",
        project: str = "",
        limit: int = 40,
        offset: int = 0,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                summaries = store.search_summaries(
                    query,
                    project=project or None,
                    limit=max(1, min(MAX_SEARCH_LIMIT, int(limit))),
                    offset=max(0, int(offset)),
                )
                projects = store.list_projects()
                stats = store.get_stats()
            return _ok(
                f"{len(summaries)} summaries",
                {
                    "summaries": summaries,
                    "projects": projects,
                    "stats": _panel_stats(stats),
                },
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_query_work_state",
        title="App Query Work State",
        description="App-only query endpoint for project work-state entries in the agy-mem UI panel.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_query_work_state(
        project: str = "",
        list_name: str = "",
        limit: int = 50,
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                entries = store.list_work_state(
                    project=project or None,
                    list_name=list_name or None,
                    limit=max(1, min(MAX_SEARCH_LIMIT, int(limit))),
                )
                projects = store.list_projects()
                stats = store.get_stats()
            return _ok(
                f"{len(entries)} work state entries",
                {
                    "entries": entries,
                    "projects": projects,
                    "stats": _panel_stats(stats),
                },
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_write_work_state",
        title="App Write Work State",
        description="App-only creation/upsert endpoint for a work-state entry from the UI.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
        ),
        meta=_APP_ONLY_META,
    )
    def app_write_work_state(
        project: str,
        list_name: str,
        fields: dict[str, Any],
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                res = store.write_work_state(project=project, list_name=list_name, fields=fields)
            return _ok(f"Work state saved (#{res['id']})", res)
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_delete_work_state",
        title="App Delete Work State",
        description="App-only deletion endpoint for removing a work-state entry from the UI.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
        ),
        meta=_APP_ONLY_META,
    )
    def app_delete_work_state(id: int) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                deleted = store.delete_work_state(int(id))
            return _ok(f"Deleted work state #{id}: {deleted}", {"id": int(id), "deleted": deleted})
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_get_timeline",
        title="App Get Timeline",
        description="App-only chronological neighborhood loader around an observation anchor.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_get_timeline(
        anchor_id: int,
        depth_before: int = 4,
        depth_after: int = 4,
        project: str = "",
    ) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                items = store.get_timeline(
                    anchor_id=int(anchor_id),
                    depth_before=int(depth_before),
                    depth_after=int(depth_after),
                    project=project or None,
                )
            return _ok(
                f"{len(items)} timeline items",
                {"anchor_id": int(anchor_id), "timeline": items},
            )
        except ValueError as exc:
            return _err(str(exc))

    @server.tool(
        name="app_get_session_dossier",
        title="App Get Session Forensic Dossier",
        description="App-only deep dossier loader (turns, code diffs, assets, tool events, checkpoint) for Tab 2 UI.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_get_session_dossier(conversation_id: str) -> t.CallToolResult:
        try:
            with MemoryStore(db_path) as store:
                dossier = store.get_conversation_dossier(conversation_id, depth="full")
            return _ok(f"Session dossier {conversation_id}", dossier)
        except ValueError as exc:
            return _err(str(exc))

    # --- App-Only Switchboard Tools (integrated Skills/Rules/Plugins/MCP Control) ---

    @server.tool(
        name="app_sb_status",
        title="App Switchboard Status",
        description="App-only full Switchboard inventory (skills, rules, plugins, MCPs), orchestrator KPIs, policy, and decision log.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_sb_status(limit: int = 80) -> t.CallToolResult:
        try:
            payload = switchboard_bridge.get_status(resolved_gemini_root, limit=int(limit))
            summary = payload.get("summary") or {}
            return _ok(
                f"Switchboard status: {summary.get('managed_active', 0)} active managed, {summary.get('total_decisions', 0)} decisions",
                payload,
            )
        except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError) as exc:
            return _err(str(exc))

    @server.tool(
        name="app_sb_details",
        title="App Switchboard Item Details",
        description="App-only details, Arabic usage guide, sub-items, and full rule file content preview.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False),
        meta=_APP_ONLY_META,
    )
    def app_sb_details(kind: str, id: str) -> t.CallToolResult:
        try:
            payload = switchboard_bridge.get_details(resolved_gemini_root, kind, id)
            return _ok(f"Details for {kind}:{id}", payload)
        except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError) as exc:
            return _err(str(exc))

    @server.tool(
        name="app_sb_toggle",
        title="App Switchboard Manual Toggle",
        description="App-only safe manual toggle for a skill, plugin, MCP server, or standalone rule.",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
        ),
        meta=_APP_ONLY_META,
    )
    def app_sb_toggle(kind: str, key: str, enable: bool, reason: str = "") -> t.CallToolResult:
        try:
            payload = switchboard_bridge.toggle_item(
                resolved_gemini_root, kind, key, enable, reason=reason
            )
            return _ok(f"Toggled {kind}:{key} -> {enable}", payload)
        except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError) as exc:
            return _err(str(exc))

    @server.tool(
        name="app_sb_find",
        title="App Switchboard Find Skills",
        description="App-only Find-Skills search across local skills/plugins/MCPs/rules and skills.sh catalog index.",
        annotations=t.ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=True),
        meta=_APP_ONLY_META,
    )
    def app_sb_find(query: str = "", remote: bool = False, local_only: bool = False) -> t.CallToolResult:
        try:
            payload = switchboard_bridge.find_skills(
                resolved_gemini_root, query, remote=remote, local_only=local_only
            )
            return _ok(
                f"Found {len(payload.get('local', []))} local, {len(payload.get('remote', []))} catalog results",
                payload,
            )
        except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError) as exc:
            return _err(str(exc))

    @server.tool(
        name="app_sb_action",
        title="App Switchboard Orchestrator Action",
        description="App-only Switchboard action (activate, deactivate, install, pin, policy, cleanup, sync_catalog).",
        annotations=t.ToolAnnotations(
            read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True
        ),
        meta=_APP_ONLY_META,
    )
    def app_sb_action(
        action: str,
        skill: str = "",
        package: str = "",
        reason: str = "",
        query: str = "",
        pinned: bool = False,
        auto_cleanup_enabled: bool = False,
        dry_run: bool = False,
        respect_policy: bool = False,
    ) -> t.CallToolResult:
        try:
            payload = switchboard_bridge.run_action(
                resolved_gemini_root,
                action,
                skill=skill,
                package=package,
                reason=reason,
                query=query,
                pinned=pinned,
                auto_cleanup_enabled=auto_cleanup_enabled,
                dry_run=dry_run,
                respect_policy=respect_policy,
            )
            return _ok(f"Executed Switchboard action '{action}'", payload)
        except (ValueError, PermissionError, FileNotFoundError, RuntimeError, OSError) as exc:
            return _err(str(exc))

    return server


def _default_data_dir() -> Path:
    return resolve_data_dir()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the agy-mem MCP stdio server")
    parser.add_argument("--data-dir", default="", help="Directory holding agy-mem.db")
    parser.add_argument("--gemini-root", default="", help="Optional Antigravity ~/.gemini directory override")
    args = parser.parse_args(argv)
    data_dir = resolve_data_dir(args.data_dir)
    gemini_override = Path(args.gemini_root) if args.gemini_root else None
    server = create_mcp_server(data_dir, gemini_root=gemini_override)
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
