"""Read-only, idempotent importer from legacy ~/.claude-mem/claude-mem.db into agy-mem."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from agy_mem.db import MemoryStore


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _safe_parse_json_list(raw: Any) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, list):
        return [str(x) for x in raw if str(x).strip()]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            return [raw] if raw.strip() else []
    return []


def _safe_parse_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
            return {"value": parsed}
        except json.JSONDecodeError:
            return {"raw": raw}
    return {}


def _open_readonly_sqlite(src_path: Path) -> sqlite3.Connection:
    if not src_path.is_file():
        raise FileNotFoundError(f"Source claude-mem database not found: {src_path}")
    uri = f"file:{src_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    return conn


def import_claude_mem_db(
    src_db_path: str | Path,
    dst_db_path: str | Path,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Import core tables from claude-mem.db strictly read-only and idempotently."""
    src_path = Path(src_db_path)
    dst_path = Path(dst_db_path)

    source_counts = {
        "sessions": 0,
        "observations": 0,
        "session_summaries": 0,
        "work_state": 0,
    }
    imported = {k: 0 for k in source_counts}
    skipped = {k: 0 for k in source_counts}

    src = _open_readonly_sqlite(src_path)
    try:
        has_sessions = _table_exists(src, "sdk_sessions")
        has_obs = _table_exists(src, "observations")
        has_obs_files = _table_exists(src, "observation_files")
        has_summaries = _table_exists(src, "session_summaries")
        has_work_state = _table_exists(src, "work_state_entries")

        if has_sessions:
            source_counts["sessions"] = int(src.execute("SELECT COUNT(*) FROM sdk_sessions").fetchone()[0])
        if has_obs:
            source_counts["observations"] = int(src.execute("SELECT COUNT(*) FROM observations").fetchone()[0])
        if has_summaries:
            source_counts["session_summaries"] = int(
                src.execute("SELECT COUNT(*) FROM session_summaries").fetchone()[0]
            )
        if has_work_state:
            source_counts["work_state"] = int(
                src.execute("SELECT COUNT(*) FROM work_state_entries").fetchone()[0]
            )

        if dry_run:
            return {
                "dry_run": True,
                "source_db": str(src_path),
                "destination_db": str(dst_path),
                "source_counts": source_counts,
                "imported": imported,
                "skipped": skipped,
            }

        obs_files_map: dict[int, list[str]] = {}
        if has_obs_files:
            for frow in src.execute("SELECT observation_id, path FROM observation_files"):
                obs_files_map.setdefault(int(frow["observation_id"]), []).append(str(frow["path"]))

        with MemoryStore(dst_path) as store:
            if has_sessions:
                for row in src.execute("SELECT * FROM sdk_sessions ORDER BY id ASC"):
                    conv_id = str(row["memory_session_id"] or row["content_session_id"] or f"legacy-{row['id']}")
                    existed = store.has_session(conv_id)
                    store.upsert_session(
                        conversation_id=conv_id,
                        project=str(row["project"] or "global"),
                        workspace_path=row["cwd"] if "cwd" in row.keys() else None,
                        model_name=row["observed_model"] if "observed_model" in row.keys() else None,
                        user_prompt=row["user_prompt"] if "user_prompt" in row.keys() else None,
                        status=str(row["status"] or "completed"),
                        origin_source="claude-mem",
                        origin_id=str(row["id"]),
                        started_at_epoch=int(row["started_at_epoch"]),
                        completed_at_epoch=(
                            int(row["completed_at_epoch"])
                            if row["completed_at_epoch"] is not None
                            else None
                        ),
                    )
                    if existed:
                        skipped["sessions"] += 1
                    else:
                        imported["sessions"] += 1

            if has_obs:
                for row in src.execute("SELECT * FROM observations ORDER BY id ASC"):
                    oid = int(row["id"])
                    title = str(row["title"] or row["subtitle"] or (row["text"] or "")[:120] or f"Observation #{oid}")
                    narrative = str(row["narrative"] or row["text"] or "")
                    summary = str(row["subtitle"] or narrative[:220])
                    files_set: list[str] = []
                    for candidate in (
                        _safe_parse_json_list(row["files_modified"])
                        + _safe_parse_json_list(row["files_read"])
                        + obs_files_map.get(oid, [])
                    ):
                        if candidate not in files_set:
                            files_set.append(candidate)

                    res = store.save_observation(
                        project=str(row["project"] or "global"),
                        title=title,
                        summary=summary,
                        narrative=narrative,
                        obs_type=str(row["type"] or "discovery"),
                        facts=_safe_parse_json_list(row["facts"]),
                        files=files_set,
                        concepts=_safe_parse_json_list(row["concepts"]),
                        session_id=str(row["memory_session_id"] or ""),
                        origin_source="claude-mem",
                        origin_id=str(oid),
                        created_at_epoch=int(row["created_at_epoch"]),
                    )
                    if res["duplicate"]:
                        skipped["observations"] += 1
                    else:
                        imported["observations"] += 1

            if has_summaries:
                for row in src.execute("SELECT * FROM session_summaries ORDER BY id ASC"):
                    res = store.save_session_summary(
                        conversation_id=str(row["memory_session_id"] or f"legacy-sum-{row['id']}"),
                        project=str(row["project"] or "global"),
                        request=str(row["request"] or ""),
                        completed=str(row["completed"] or ""),
                        learned=str(row["learned"] or row["investigated"] or ""),
                        next_steps=str(row["next_steps"] or ""),
                        files_edited=_safe_parse_json_list(row["files_edited"]),
                        origin_source="claude-mem",
                        origin_id=str(row["id"]),
                        created_at_epoch=int(row["created_at_epoch"]),
                    )
                    if res["duplicate"]:
                        skipped["session_summaries"] += 1
                    else:
                        imported["session_summaries"] += 1

            if has_work_state:
                for row in src.execute("SELECT * FROM work_state_entries ORDER BY id ASC"):
                    res = store.write_work_state(
                        project=str(row["project"] or "global"),
                        list_name=str(row["list_name"] or "default"),
                        fields=_safe_parse_json_dict(row["fields"]),
                        origin_source="claude-mem",
                        origin_id=str(row["id"]),
                        updated_at_epoch=int(row["created_at_epoch"]),
                    )
                    if res["duplicate"]:
                        skipped["work_state"] += 1
                    else:
                        imported["work_state"] += 1
    finally:
        src.close()

    return {
        "dry_run": False,
        "source_db": str(src_path),
        "destination_db": str(dst_path),
        "source_counts": source_counts,
        "imported": imported,
        "skipped": skipped,
    }
