"""SQLite WAL + FTS5 persistent memory store for agy-mem."""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Sequence

from agy_mem.arabic_nlp import normalize_arabic, normalize_text
from agy_mem.sanitize import normalize_project_name, redact_secrets

VALID_OBS_TYPES: frozenset[str] = frozenset(
    {"decision", "bugfix", "feature", "discovery", "change", "architecture", "constraint", "note"}
)
MAX_SEARCH_LIMIT = 100
DEFAULT_SEARCH_LIMIT = 20
_TOKEN_RE = re.compile(r"[\w\u0600-\u06FF]+", re.UNICODE)


def normalize_epoch_seconds(epoch: int | float | None = None) -> int:
    """Normalize seconds/milliseconds/microseconds epoch into valid UTC integer seconds."""
    if epoch is None:
        return int(time.time())
    ts = int(epoch)
    while abs(ts) >= 100_000_000_000:
        ts //= 1000
    if ts < 0 or ts > 32_503_680_000:
        return int(time.time())
    return ts


def utc_iso(epoch: int | float | None = None) -> str:
    ts = normalize_epoch_seconds(epoch)
    return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_hash(*parts: str) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.strip().encode("utf-8"))
        digest.update(b"\x1f")
    return digest.hexdigest()


def _build_fts_query(raw_query: str, use_or: bool = False) -> str | None:
    tokens = _TOKEN_RE.findall(raw_query or "")
    if not tokens:
        return None
    joiner = " OR " if use_or else " AND "
    escaped = [f'"{tok.replace(chr(34), "")}"*' for tok in tokens[:12] if tok]
    return joiner.join(escaped) if escaped else None


def _safe_json_list(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return [raw] if raw.strip() else []
        raw = parsed
    if isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        return [redact_secrets(str(item)).strip() for item in raw if str(item).strip()]
    return []


def _safe_json_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": raw}
        return parsed if isinstance(parsed, dict) else {"raw": parsed}
    return {"raw": raw} if raw is not None else {}


class MemoryStore:
    """Thread-safe, WAL-backed SQLite + FTS5 store with 3-layer progressive retrieval."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        self._initialize()

    def _initialize(self) -> None:
        schema_sql = (Path(__file__).resolve().parent / "schema.sql").read_text(encoding="utf-8")
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA synchronous=NORMAL;")
            self._conn.execute("PRAGMA busy_timeout=5000;")
            self._conn.execute("PRAGMA foreign_keys=ON;")
            self._conn.executescript(schema_sql)
            self._migrate_existing_columns()
            self._conn.commit()

    def _migrate_existing_columns(self) -> None:
        cols = {
            str(r["name"])
            for r in self._conn.execute("PRAGMA table_info(tool_events);").fetchall()
        }
        if "exit_code" not in cols:
            self._conn.execute("ALTER TABLE tool_events ADD COLUMN exit_code INTEGER;")
        if "output_summary" not in cols:
            self._conn.execute(
                "ALTER TABLE tool_events ADD COLUMN output_summary TEXT NOT NULL DEFAULT '';"
            )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            mode = self._conn.execute("PRAGMA journal_mode;").fetchone()[0]
            counts = {
                tbl: int(self._conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
                for tbl in (
                    "sessions",
                    "observations",
                    "session_summaries",
                    "work_state",
                    "tool_events",
                    "conversation_turns",
                    "code_changes",
                    "conversation_assets",
                )
            }
            projects = [
                {"project": row["project"], "count": int(row["cnt"])}
                for row in self._conn.execute(
                    "SELECT project, COUNT(*) AS cnt FROM observations GROUP BY project ORDER BY cnt DESC"
                ).fetchall()
            ]
        return {
            "db_path": str(self.db_path),
            "journal_mode": str(mode),
            "projects": projects,
            **counts,
        }

    def list_projects(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT project, COUNT(*) AS observation_count, MAX(created_at_epoch) AS last_epoch
                FROM observations
                GROUP BY project
                ORDER BY last_epoch DESC, observation_count DESC
                """
            ).fetchall()
        return [
            {
                "project": row["project"],
                "observation_count": int(row["observation_count"]),
                "last_updated": utc_iso(row["last_epoch"]) if row["last_epoch"] else "",
            }
            for row in rows
        ]

    def has_session(self, conversation_id: str) -> bool:
        """Return True if a session row exists for conversation_id."""
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            return False
        with self._lock:
            return (
                self._conn.execute(
                    "SELECT 1 FROM sessions WHERE conversation_id = ?",
                    (conv_id,),
                ).fetchone()
                is not None
            )

    def upsert_session(
        self,
        *,
        conversation_id: str,
        project: str,
        workspace_path: str | None = None,
        model_name: str | None = None,
        user_prompt: str | None = None,
        status: str = "active",
        origin_source: str = "agy-mem",
        origin_id: str | None = None,
        started_at_epoch: int | None = None,
        completed_at_epoch: int | None = None,
    ) -> int:
        if not conversation_id or not conversation_id.strip():
            raise ValueError("conversation_id must be a non-empty string")
        proj = normalize_project_name(project)
        now_epoch = normalize_epoch_seconds(started_at_epoch)
        started_iso = utc_iso(now_epoch)
        norm_completed = normalize_epoch_seconds(completed_at_epoch) if completed_at_epoch is not None else None
        completed_iso = utc_iso(norm_completed) if norm_completed is not None else None
        safe_prompt = redact_secrets(user_prompt)[:2000] if user_prompt else None

        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO sessions (
                    conversation_id, project, workspace_path, model_name, user_prompt,
                    status, origin_source, origin_id, started_at, started_at_epoch,
                    completed_at, completed_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    project = excluded.project,
                    workspace_path = COALESCE(excluded.workspace_path, sessions.workspace_path),
                    model_name = COALESCE(excluded.model_name, sessions.model_name),
                    user_prompt = COALESCE(excluded.user_prompt, sessions.user_prompt),
                    status = excluded.status,
                    completed_at = COALESCE(excluded.completed_at, sessions.completed_at),
                    completed_at_epoch = COALESCE(excluded.completed_at_epoch, sessions.completed_at_epoch)
                """,
                (
                    conversation_id.strip(),
                    proj,
                    workspace_path,
                    model_name,
                    safe_prompt,
                    status,
                    origin_source,
                    origin_id,
                    started_iso,
                    now_epoch,
                    completed_iso,
                    norm_completed,
                ),
            )
            row = self._conn.execute(
                "SELECT id FROM sessions WHERE conversation_id = ?",
                (conversation_id.strip(),),
            ).fetchone()
            return int(row["id"])

    def save_observation(
        self,
        *,
        project: str,
        title: str,
        narrative: str = "",
        summary: str = "",
        obs_type: str = "discovery",
        facts: Sequence[str] | None = None,
        files: Sequence[str] | None = None,
        concepts: Sequence[str] | None = None,
        session_id: str | None = None,
        origin_source: str = "agy-mem",
        origin_id: str | None = None,
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        clean_title = redact_secrets(title).strip()
        if not clean_title:
            raise ValueError("title must be non-empty")

        proj = normalize_project_name(project)
        normalized_type = obs_type.strip().lower() if obs_type else "discovery"
        if normalized_type not in VALID_OBS_TYPES:
            normalized_type = "note"

        clean_narrative = redact_secrets(narrative).strip()
        clean_summary = redact_secrets(summary).strip() or clean_narrative[:220]
        clean_facts = _safe_json_list(facts)
        clean_files = _safe_json_list(files)
        clean_concepts = _safe_json_list(concepts)

        content_hash = _compute_hash(proj, normalized_type, clean_title, clean_narrative)
        epoch = normalize_epoch_seconds(created_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            if origin_id is not None:
                existing_origin = self._conn.execute(
                    "SELECT id FROM observations WHERE origin_source = ? AND origin_id = ?",
                    (origin_source, origin_id),
                ).fetchone()
                if existing_origin is not None:
                    return {"id": int(existing_origin["id"]), "duplicate": True, "project": proj}

            existing_hash = self._conn.execute(
                "SELECT id FROM observations WHERE project = ? AND content_hash = ?",
                (proj, content_hash),
            ).fetchone()
            if existing_hash is not None:
                return {"id": int(existing_hash["id"]), "duplicate": True, "project": proj}

            cur = self._conn.execute(
                """
                INSERT INTO observations (
                    session_id, project, obs_type, title, summary, narrative,
                    facts_json, files_json, concepts_json, content_hash,
                    origin_source, origin_id, created_at, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    proj,
                    normalized_type,
                    clean_title,
                    clean_summary,
                    clean_narrative,
                    json.dumps(clean_facts, ensure_ascii=False),
                    json.dumps(clean_files, ensure_ascii=False),
                    json.dumps(clean_concepts, ensure_ascii=False),
                    content_hash,
                    origin_source,
                    origin_id,
                    iso,
                    epoch,
                ),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def save_session_summary(
        self,
        *,
        conversation_id: str,
        project: str,
        request: str = "",
        completed: str = "",
        learned: str = "",
        next_steps: str = "",
        files_edited: Sequence[str] | None = None,
        origin_source: str = "agy-mem",
        origin_id: str | None = None,
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        proj = normalize_project_name(project)
        clean_req = redact_secrets(request).strip()[:2000]
        clean_comp = redact_secrets(completed).strip()[:3000]
        clean_learn = redact_secrets(learned).strip()[:2000]
        clean_next = redact_secrets(next_steps).strip()[:1000]
        clean_files = _safe_json_list(files_edited)

        content_hash = _compute_hash(proj, conversation_id, clean_req, clean_comp, clean_learn)
        epoch = normalize_epoch_seconds(created_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            if origin_id is not None:
                existing = self._conn.execute(
                    "SELECT id FROM session_summaries WHERE origin_source = ? AND origin_id = ?",
                    (origin_source, origin_id),
                ).fetchone()
                if existing is not None:
                    return {"id": int(existing["id"]), "duplicate": True, "project": proj}

            existing_hash = self._conn.execute(
                "SELECT id FROM session_summaries WHERE project = ? AND content_hash = ?",
                (proj, content_hash),
            ).fetchone()
            if existing_hash is not None:
                return {"id": int(existing_hash["id"]), "duplicate": True, "project": proj}

            cur = self._conn.execute(
                """
                INSERT INTO session_summaries (
                    conversation_id, project, request, completed, learned,
                    next_steps, files_edited_json, content_hash,
                    origin_source, origin_id, created_at, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    proj,
                    clean_req,
                    clean_comp,
                    clean_learn,
                    clean_next,
                    json.dumps(clean_files, ensure_ascii=False),
                    content_hash,
                    origin_source,
                    origin_id,
                    iso,
                    epoch,
                ),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def search_index(
        self,
        query: str = "",
        *,
        project: str | None = None,
        obs_type: str | None = None,
        date_start_epoch: int | None = None,
        date_end_epoch: int | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Layer 1 search: return compact metadata rows (~50 tokens/row) without full narrative."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        if offset < 0:
            raise ValueError("offset must be >= 0")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("o.project = ?")
            params.append(normalize_project_name(project))
        if obs_type and obs_type.strip():
            types = [t.strip().lower() for t in obs_type.split(",") if t.strip()]
            if types:
                placeholders = ",".join("?" for _ in types)
                filters.append(f"o.obs_type IN ({placeholders})")
                params.extend(types)
        if date_start_epoch is not None:
            filters.append("o.created_at_epoch >= ?")
            params.append(int(date_start_epoch))
        if date_end_epoch is not None:
            filters.append("o.created_at_epoch <= ?")
            params.append(int(date_end_epoch))

        where_clause = (" AND " + " AND ".join(filters)) if filters else ""
        fts_and = _build_fts_query(query, use_or=False)

        with self._lock:
            if fts_and:
                rows = self._run_fts_query(fts_and, where_clause, params, limit, offset)
                if not rows and len(_TOKEN_RE.findall(query)) > 1:
                    fts_or = _build_fts_query(query, use_or=True)
                    if fts_or:
                        rows = self._run_fts_query(fts_or, where_clause, params, limit, offset)
            else:
                sql = f"""
                    SELECT o.id, o.project, o.obs_type, o.title, o.summary,
                           o.created_at, o.created_at_epoch
                    FROM observations o
                    WHERE 1=1 {where_clause}
                    ORDER BY o.created_at_epoch DESC, o.id DESC
                    LIMIT ? OFFSET ?
                """
                rows = self._conn.execute(sql, [*params, limit, offset]).fetchall()

        return [
            {
                "id": int(r["id"]),
                "project": r["project"],
                "obs_type": r["obs_type"],
                "title": r["title"],
                "snippet": (r["summary"] or "")[:160],
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    def _run_fts_query(
        self,
        fts_expr: str,
        where_clause: str,
        filter_params: list[Any],
        limit: int,
        offset: int,
    ) -> list[sqlite3.Row]:
        sql = f"""
            SELECT o.id, o.project, o.obs_type, o.title,
                   COALESCE(NULLIF(o.summary, ''), snippet(observations_fts, 2, '[', ']', '...', 18)) AS summary,
                   o.created_at, o.created_at_epoch
            FROM observations_fts
            JOIN observations o ON observations_fts.rowid = o.id
            WHERE observations_fts MATCH ? {where_clause}
            ORDER BY bm25(observations_fts), o.created_at_epoch DESC
            LIMIT ? OFFSET ?
        """
        return self._conn.execute(sql, [fts_expr, *filter_params, limit, offset]).fetchall()

    def search_summaries(
        self,
        query: str = "",
        *,
        project: str | None = None,
        date_start_epoch: int | None = None,
        date_end_epoch: int | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search session summaries via FTS5 (AND -> OR fallback) or list most recent."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        if offset < 0:
            raise ValueError("offset must be >= 0")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("s.project = ?")
            params.append(normalize_project_name(project))
        if date_start_epoch is not None:
            filters.append("s.created_at_epoch >= ?")
            params.append(int(date_start_epoch))
        if date_end_epoch is not None:
            filters.append("s.created_at_epoch <= ?")
            params.append(int(date_end_epoch))

        where_clause = (" AND " + " AND ".join(filters)) if filters else ""
        fts_and = _build_fts_query(query, use_or=False)

        with self._lock:
            if fts_and:
                rows = self._run_summaries_fts_query(fts_and, where_clause, params, limit, offset)
                if not rows and len(_TOKEN_RE.findall(query)) > 1:
                    fts_or = _build_fts_query(query, use_or=True)
                    if fts_or:
                        rows = self._run_summaries_fts_query(fts_or, where_clause, params, limit, offset)
            else:
                sql = f"""
                    SELECT s.id, s.conversation_id, s.project, s.request, s.completed,
                           s.learned, s.next_steps, s.files_edited_json, s.origin_source,
                           s.created_at, s.created_at_epoch
                    FROM session_summaries s
                    WHERE 1=1 {where_clause}
                    ORDER BY s.created_at_epoch DESC, s.id DESC
                    LIMIT ? OFFSET ?
                """
                rows = self._conn.execute(sql, [*params, limit, offset]).fetchall()

        return [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "request": r["request"],
                "completed": r["completed"],
                "learned": r["learned"],
                "next_steps": r["next_steps"],
                "files_edited": _safe_json_list(r["files_edited_json"]),
                "origin_source": r["origin_source"],
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    def _run_summaries_fts_query(
        self,
        fts_expr: str,
        where_clause: str,
        filter_params: list[Any],
        limit: int,
        offset: int,
    ) -> list[sqlite3.Row]:
        sql = f"""
            SELECT s.id, s.conversation_id, s.project, s.request, s.completed,
                   s.learned, s.next_steps, s.files_edited_json, s.origin_source,
                   s.created_at, s.created_at_epoch
            FROM session_summaries_fts
            JOIN session_summaries s ON session_summaries_fts.rowid = s.id
            WHERE session_summaries_fts MATCH ? {where_clause}
            ORDER BY bm25(session_summaries_fts), s.created_at_epoch DESC
            LIMIT ? OFFSET ?
        """
        return self._conn.execute(sql, [fts_expr, *filter_params, limit, offset]).fetchall()

    def get_timeline(
        self,
        *,
        anchor_id: int,
        depth_before: int = 3,
        depth_after: int = 3,
        project: str | None = None,
    ) -> list[dict[str, Any]]:
        """Layer 2: return chronological neighborhood around an anchor observation."""
        if depth_before < 0 or depth_after < 0 or depth_before > 25 or depth_after > 25:
            raise ValueError("depth_before and depth_after must be between 0 and 25")

        with self._lock:
            anchor = self._conn.execute(
                "SELECT id, project, obs_type, title, summary, created_at, created_at_epoch FROM observations WHERE id = ?",
                (int(anchor_id),),
            ).fetchone()
            if anchor is None:
                return []

            scope_project = normalize_project_name(project) if project else anchor["project"]
            a_epoch = int(anchor["created_at_epoch"])
            a_id = int(anchor["id"])

            before_rows = self._conn.execute(
                """
                SELECT id, project, obs_type, title, summary, created_at, created_at_epoch
                FROM observations
                WHERE project = ?
                  AND (created_at_epoch < ? OR (created_at_epoch = ? AND id < ?))
                ORDER BY created_at_epoch DESC, id DESC
                LIMIT ?
                """,
                (scope_project, a_epoch, a_epoch, a_id, depth_before),
            ).fetchall()

            after_rows = self._conn.execute(
                """
                SELECT id, project, obs_type, title, summary, created_at, created_at_epoch
                FROM observations
                WHERE project = ?
                  AND (created_at_epoch > ? OR (created_at_epoch = ? AND id > ?))
                ORDER BY created_at_epoch ASC, id ASC
                LIMIT ?
                """,
                (scope_project, a_epoch, a_epoch, a_id, depth_after),
            ).fetchall()

        ordered = list(reversed(before_rows)) + [anchor] + list(after_rows)
        return [
            {
                "id": int(r["id"]),
                "is_anchor": int(r["id"]) == a_id,
                "project": r["project"],
                "obs_type": r["obs_type"],
                "title": r["title"],
                "snippet": (r["summary"] or "")[:160],
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in ordered
        ]

    def get_observations(self, ids: Sequence[int]) -> list[dict[str, Any]]:
        """Layer 3: fetch full observation payloads for selected IDs only."""
        clean_ids = [int(i) for i in ids if int(i) > 0]
        if not clean_ids:
            return []
        if len(clean_ids) > MAX_SEARCH_LIMIT:
            raise ValueError(f"Cannot fetch more than {MAX_SEARCH_LIMIT} observations at once")

        placeholders = ",".join("?" for _ in clean_ids)
        with self._lock:
            rows = self._conn.execute(
                f"""
                SELECT id, session_id, project, obs_type, title, summary, narrative,
                       facts_json, files_json, concepts_json, origin_source,
                       created_at, created_at_epoch
                FROM observations
                WHERE id IN ({placeholders})
                """,
                clean_ids,
            ).fetchall()

        by_id = {int(r["id"]): r for r in rows}
        ordered: list[dict[str, Any]] = []
        for oid in clean_ids:
            r = by_id.get(oid)
            if r is None:
                continue
            ordered.append(
                {
                    "id": int(r["id"]),
                    "session_id": r["session_id"],
                    "project": r["project"],
                    "obs_type": r["obs_type"],
                    "title": r["title"],
                    "summary": r["summary"],
                    "narrative": r["narrative"],
                    "facts": _safe_json_list(r["facts_json"]),
                    "files": _safe_json_list(r["files_json"]),
                    "concepts": _safe_json_list(r["concepts_json"]),
                    "origin_source": r["origin_source"],
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
            )
        return ordered

    def delete_observation(self, obs_id: int) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM observations WHERE id = ?", (int(obs_id),))
            return cur.rowcount > 0

    def write_work_state(
        self,
        *,
        project: str,
        list_name: str,
        fields: dict[str, Any],
        origin_source: str = "agy-mem",
        origin_id: str | None = None,
        updated_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        proj = normalize_project_name(project)
        lname = list_name.strip()
        if not lname:
            raise ValueError("list_name must be non-empty")
        if not isinstance(fields, dict):
            raise ValueError("fields must be a dict")
        safe_fields_str = redact_secrets(json.dumps(fields, ensure_ascii=False, sort_keys=True))
        content_hash = _compute_hash(proj, lname, safe_fields_str)
        epoch = normalize_epoch_seconds(updated_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT id FROM work_state WHERE project = ? AND list_name = ? AND content_hash = ?",
                (proj, lname, content_hash),
            ).fetchone()
            if existing is not None:
                return {"id": int(existing["id"]), "duplicate": True, "project": proj}
            cur = self._conn.execute(
                """
                INSERT INTO work_state (
                    project, list_name, fields_json, content_hash,
                    origin_source, origin_id, updated_at, updated_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (proj, lname, safe_fields_str, content_hash, origin_source, origin_id, iso, epoch),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def read_work_state(
        self,
        *,
        project: str,
        list_name: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        proj = normalize_project_name(project)
        with self._lock:
            if list_name and list_name.strip():
                rows = self._conn.execute(
                    """
                    SELECT id, project, list_name, fields_json, updated_at, updated_at_epoch
                    FROM work_state
                    WHERE project = ? AND list_name = ?
                    ORDER BY updated_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (proj, list_name.strip(), limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT id, project, list_name, fields_json, updated_at, updated_at_epoch
                    FROM work_state
                    WHERE project = ?
                    ORDER BY updated_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (proj, limit),
                ).fetchall()

        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                parsed = json.loads(r["fields_json"])
            except json.JSONDecodeError:
                parsed = {"raw": r["fields_json"]}
            out.append(
                {
                    "id": int(r["id"]),
                    "project": r["project"],
                    "list_name": r["list_name"],
                    "fields": parsed,
                    "updated_at": r["updated_at"],
                }
            )
        return out

    def list_work_state(
        self,
        *,
        project: str | None = None,
        list_name: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """List work-state entries for one project or across all projects."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("project = ?")
            params.append(normalize_project_name(project))
        if list_name and list_name.strip():
            filters.append("list_name = ?")
            params.append(list_name.strip())

        where_clause = (" WHERE " + " AND ".join(filters)) if filters else ""
        sql = f"""
            SELECT id, project, list_name, fields_json, updated_at, updated_at_epoch
            FROM work_state
            {where_clause}
            ORDER BY updated_at_epoch DESC, id DESC
            LIMIT ?
        """
        with self._lock:
            rows = self._conn.execute(sql, [*params, int(limit)]).fetchall()

        return [
            {
                "id": int(r["id"]),
                "project": r["project"],
                "list_name": r["list_name"],
                "fields": _safe_json_dict(r["fields_json"]),
                "updated_at": r["updated_at"],
                "updated_at_epoch": int(r["updated_at_epoch"]),
            }
            for r in rows
        ]

    def delete_work_state(self, entry_id: int) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute("DELETE FROM work_state WHERE id = ?", (int(entry_id),))
            return cur.rowcount > 0

    def record_tool_event(
        self,
        *,
        conversation_id: str,
        project: str,
        tool_name: str,
        step_idx: int | None = None,
        target_path: str | None = None,
        summary: str = "",
        error_text: str | None = None,
        exit_code: int | None = None,
        output_summary: str = "",
        created_at_epoch: int | None = None,
    ) -> int:
        proj = normalize_project_name(project)
        epoch = normalize_epoch_seconds(created_at_epoch)
        norm_exit = int(exit_code) if exit_code is not None else None
        with self._lock, self._conn:
            cur = self._conn.execute(
                """
                INSERT INTO tool_events (
                    conversation_id, project, step_idx, tool_name,
                    target_path, summary, error_text, exit_code, output_summary, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conversation_id,
                    proj,
                    step_idx,
                    tool_name,
                    target_path,
                    redact_secrets(summary)[:500],
                    redact_secrets(error_text)[:500] if error_text else None,
                    norm_exit,
                    redact_secrets(output_summary)[:500],
                    epoch,
                ),
            )
            return int(cur.lastrowid)

    def import_tool_event(
        self,
        *,
        conversation_id: str,
        project: str,
        tool_name: str,
        step_idx: int | None = None,
        target_path: str | None = None,
        summary: str = "",
        error_text: str | None = None,
        exit_code: int | None = None,
        output_summary: str = "",
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        """Idempotently import a tool event using NULL-safe deduplication and secret redaction."""
        conv_id = (conversation_id or "").strip()
        clean_tool = (tool_name or "").strip()
        if not conv_id or not clean_tool:
            raise ValueError("conversation_id and tool_name must be non-empty")
        if isinstance(step_idx, bool) or isinstance(exit_code, bool):
            raise ValueError("step_idx and exit_code must be integers or None")

        proj = normalize_project_name(project)
        norm_step = int(step_idx) if step_idx is not None else None
        clean_target = (
            redact_secrets(target_path).strip()[:500]
            if isinstance(target_path, str) and target_path.strip()
            else None
        )
        safe_summary = redact_secrets(summary or "")[:500]
        safe_error = redact_secrets(error_text)[:500] if error_text else None
        norm_exit = int(exit_code) if exit_code is not None else None
        safe_out = redact_secrets(output_summary or "")[:500]
        epoch = normalize_epoch_seconds(created_at_epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                """
                SELECT id FROM tool_events
                WHERE conversation_id = ?
                  AND project = ?
                  AND step_idx IS ?
                  AND tool_name = ?
                  AND target_path IS ?
                  AND summary = ?
                  AND error_text IS ?
                  AND exit_code IS ?
                  AND output_summary = ?
                  AND created_at_epoch = ?
                LIMIT 1
                """,
                (
                    conv_id,
                    proj,
                    norm_step,
                    clean_tool,
                    clean_target,
                    safe_summary,
                    safe_error,
                    norm_exit,
                    safe_out,
                    epoch,
                ),
            ).fetchone()
            if existing is not None:
                return {"id": int(existing["id"]), "duplicate": True}

            cur = self._conn.execute(
                """
                INSERT INTO tool_events (
                    conversation_id, project, step_idx, tool_name,
                    target_path, summary, error_text, exit_code, output_summary, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv_id,
                    proj,
                    norm_step,
                    clean_tool,
                    clean_target,
                    safe_summary,
                    safe_error,
                    norm_exit,
                    safe_out,
                    epoch,
                ),
            )
            return {"id": int(cur.lastrowid), "duplicate": False}

    def get_tool_uses(
        self,
        *,
        conversation_id: str | None = None,
        project: str | None = None,
        ids: Sequence[int] | None = None,
        tool_name: str | None = None,
        errors_only: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Query recorded tool execution events with optional filters."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")

        filters: list[str] = []
        params: list[Any] = []
        if ids is not None:
            clean_ids = [int(i) for i in ids if int(i) > 0]
            if not clean_ids:
                return []
            if len(clean_ids) > MAX_SEARCH_LIMIT:
                raise ValueError(f"Cannot fetch more than {MAX_SEARCH_LIMIT} tool events at once")
            placeholders = ",".join("?" for _ in clean_ids)
            filters.append(f"id IN ({placeholders})")
            params.extend(clean_ids)
        if conversation_id and conversation_id.strip():
            filters.append("conversation_id = ?")
            params.append(conversation_id.strip())
        if project and project.strip():
            filters.append("project = ?")
            params.append(normalize_project_name(project))
        if tool_name and tool_name.strip():
            filters.append("tool_name = ?")
            params.append(tool_name.strip())
        if errors_only:
            filters.append(
                "((error_text IS NOT NULL AND error_text != '') OR (exit_code IS NOT NULL AND exit_code != 0))"
            )

        where_clause = (" WHERE " + " AND ".join(filters)) if filters else ""
        sql = f"""
            SELECT id, conversation_id, project, step_idx, tool_name,
                   target_path, summary, error_text, exit_code, output_summary, created_at_epoch
            FROM tool_events
            {where_clause}
            ORDER BY created_at_epoch DESC, id DESC
            LIMIT ?
        """
        with self._lock:
            rows = self._conn.execute(sql, [*params, int(limit)]).fetchall()

        return [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "step_idx": int(r["step_idx"]) if r["step_idx"] is not None else None,
                "tool_name": r["tool_name"],
                "target_path": r["target_path"],
                "summary": r["summary"],
                "error_text": r["error_text"],
                "exit_code": int(r["exit_code"]) if r["exit_code"] is not None else None,
                "output_summary": r["output_summary"] or "",
                "created_at": utc_iso(r["created_at_epoch"]),
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    # --- Deep Forensic Observer Persistence & Retrieval ---

    def _query_fts_with_fallback(
        self,
        *,
        fts_table: str,
        base_table: str,
        alias: str,
        select_cols: str,
        query: str,
        where_clause: str,
        filter_params: list[Any],
        order_by_no_query: str,
        order_by_fts: str,
        limit: int,
        offset: int,
    ) -> list[sqlite3.Row]:
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            sql = (
                f"SELECT {select_cols} FROM {base_table} {alias} "
                f"WHERE 1=1 {where_clause} ORDER BY {order_by_no_query} LIMIT ? OFFSET ?"
            )
            return self._conn.execute(sql, [*filter_params, limit, offset]).fetchall()

        fts_sql = (
            f"SELECT {select_cols} FROM {fts_table} "
            f"JOIN {base_table} {alias} ON {fts_table}.rowid = {alias}.id "
            f"WHERE {fts_table} MATCH ? {where_clause} ORDER BY {order_by_fts} LIMIT ? OFFSET ?"
        )
        candidates = [cleaned_query]
        norm_q = normalize_arabic(cleaned_query)
        if norm_q and norm_q != cleaned_query.lower():
            candidates.append(norm_q)

        for q_variant in candidates:
            fts_and = _build_fts_query(q_variant, use_or=False)
            if fts_and:
                rows = self._conn.execute(fts_sql, [fts_and, *filter_params, limit, offset]).fetchall()
                if rows:
                    return rows
                if len(_TOKEN_RE.findall(q_variant)) > 1:
                    fts_or = _build_fts_query(q_variant, use_or=True)
                    if fts_or:
                        rows = self._conn.execute(fts_sql, [fts_or, *filter_params, limit, offset]).fetchall()
                        if rows:
                            return rows
        return []

    def save_turn(
        self,
        *,
        conversation_id: str,
        project: str,
        step_index: int,
        role: str,
        content: str,
        norm_content: str = "",
        media: Sequence[Any] | None = None,
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        """Store or upgrade an untruncated conversation turn with secret redaction."""
        conv_id = (conversation_id or "").strip()
        clean_role = (role or "").strip().upper()
        if not conv_id or not clean_role:
            raise ValueError("conversation_id and role must be non-empty")
        proj = normalize_project_name(project)
        safe_content = redact_secrets(content or "").strip()
        if not safe_content and not media:
            raise ValueError("turn content or media must be non-empty")
        safe_norm = redact_secrets(norm_content).strip() or normalize_text(safe_content)
        media_items = _safe_json_list(media)
        media_json = json.dumps(media_items, ensure_ascii=False)
        content_hash = _compute_hash(conv_id, str(int(step_index)), clean_role, safe_content, media_json)
        epoch = normalize_epoch_seconds(created_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                """
                SELECT id, content, content_hash
                FROM conversation_turns
                WHERE conversation_id = ? AND step_index = ? AND role = ?
                """,
                (conv_id, int(step_index), clean_role),
            ).fetchone()
            if existing is not None:
                if existing["content_hash"] == content_hash or len(existing["content"] or "") > len(safe_content):
                    return {"id": int(existing["id"]), "duplicate": True, "project": proj}
                self._conn.execute(
                    """
                    UPDATE conversation_turns
                    SET project = ?, content = ?, norm_content = ?, media_json = ?,
                        content_hash = ?, created_at = ?, created_at_epoch = ?
                    WHERE id = ?
                    """,
                    (proj, safe_content, safe_norm, media_json, content_hash, iso, epoch, int(existing["id"])),
                )
                return {"id": int(existing["id"]), "duplicate": False, "updated": True, "project": proj}

            cur = self._conn.execute(
                """
                INSERT INTO conversation_turns (
                    conversation_id, project, step_index, role, content, norm_content,
                    media_json, content_hash, created_at, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (conv_id, proj, int(step_index), clean_role, safe_content, safe_norm, media_json, content_hash, iso, epoch),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def save_code_change(
        self,
        *,
        conversation_id: str,
        project: str,
        step_index: int = -1,
        tool_name: str = "edit_file",
        file_path: str = "",
        language: str = "",
        change_kind: str = "edit",
        before_snippet: str = "",
        after_snippet: str = "",
        diff_summary: str = "",
        symbols: Sequence[str] | None = None,
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        """Store a compact, redacted code diff record with touched symbol metadata."""
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            raise ValueError("conversation_id must be non-empty")
        proj = normalize_project_name(project)
        clean_path = redact_secrets(file_path or "").strip()[:500]
        clean_tool = (tool_name or "edit_file").strip()[:64]
        clean_lang = (language or "").strip()[:40]
        clean_kind = (change_kind or "edit").strip()[:32]
        safe_before = redact_secrets(before_snippet or "")[:2400]
        safe_after = redact_secrets(after_snippet or "")[:2400]
        safe_summary = redact_secrets(diff_summary or "").strip()[:400]
        clean_symbols = _safe_json_list(symbols)[:16]
        content_hash = _compute_hash(conv_id, str(int(step_index)), clean_tool, clean_path, clean_kind, safe_before, safe_after)
        epoch = normalize_epoch_seconds(created_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                """
                SELECT id FROM code_changes
                WHERE conversation_id = ? AND step_index = ? AND file_path = ? AND content_hash = ?
                """,
                (conv_id, int(step_index), clean_path, content_hash),
            ).fetchone()
            if existing is not None:
                return {"id": int(existing["id"]), "duplicate": True, "project": proj}

            cur = self._conn.execute(
                """
                INSERT INTO code_changes (
                    conversation_id, project, step_index, tool_name, file_path,
                    language, change_kind, before_snippet, after_snippet,
                    diff_summary, symbols_json, content_hash, created_at, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv_id,
                    proj,
                    int(step_index),
                    clean_tool,
                    clean_path,
                    clean_lang,
                    clean_kind,
                    safe_before,
                    safe_after,
                    safe_summary,
                    json.dumps(clean_symbols, ensure_ascii=False),
                    content_hash,
                    iso,
                    epoch,
                ),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def save_asset(
        self,
        *,
        conversation_id: str,
        project: str,
        asset_kind: str,
        orig_name: str,
        orig_path: str = "",
        rel_blob_path: str = "",
        sha256: str = "",
        mime_type: str = "application/octet-stream",
        size_bytes: int = 0,
        preview_text: str = "",
        step_index: int = -1,
        created_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        """Register an archived upload, screenshot, or generated artifact blob."""
        conv_id = (conversation_id or "").strip()
        clean_name = redact_secrets(orig_name or "").strip()[:240]
        if not conv_id or not clean_name:
            raise ValueError("conversation_id and orig_name must be non-empty")
        proj = normalize_project_name(project)
        clean_kind = (asset_kind or "artifact_doc").strip()[:48]
        clean_orig_path = redact_secrets(orig_path or "").strip()[:500]
        clean_blob = (rel_blob_path or "").strip().replace("\\", "/")[:260]
        clean_sha = (sha256 or "").strip().lower()[:64]
        clean_mime = (mime_type or "application/octet-stream").strip()[:120]
        clean_size = max(0, int(size_bytes))
        safe_preview = redact_secrets(preview_text or "").strip()[:2400]
        epoch = normalize_epoch_seconds(created_at_epoch)
        iso = utc_iso(epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                """
                SELECT id, rel_blob_path, preview_text
                FROM conversation_assets
                WHERE conversation_id = ? AND sha256 = ? AND orig_name = ?
                """,
                (conv_id, clean_sha, clean_name),
            ).fetchone()
            if existing is not None:
                needs_update = (
                    (clean_blob and not existing["rel_blob_path"])
                    or (len(safe_preview) > len(existing["preview_text"] or ""))
                )
                if not needs_update:
                    return {"id": int(existing["id"]), "duplicate": True, "project": proj}
                self._conn.execute(
                    """
                    UPDATE conversation_assets
                    SET rel_blob_path = COALESCE(NULLIF(?, ''), rel_blob_path),
                        preview_text = CASE WHEN length(?) > length(preview_text) THEN ? ELSE preview_text END,
                        size_bytes = CASE WHEN ? > 0 THEN ? ELSE size_bytes END
                    WHERE id = ?
                    """,
                    (clean_blob, safe_preview, safe_preview, clean_size, clean_size, int(existing["id"])),
                )
                return {"id": int(existing["id"]), "duplicate": False, "updated": True, "project": proj}

            cur = self._conn.execute(
                """
                INSERT INTO conversation_assets (
                    conversation_id, project, asset_kind, orig_name, orig_path,
                    rel_blob_path, sha256, mime_type, size_bytes, preview_text,
                    step_index, created_at, created_at_epoch
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    conv_id,
                    proj,
                    clean_kind,
                    clean_name,
                    clean_orig_path,
                    clean_blob,
                    clean_sha,
                    clean_mime,
                    clean_size,
                    safe_preview,
                    int(step_index),
                    iso,
                    epoch,
                ),
            )
            return {"id": int(cur.lastrowid), "duplicate": False, "project": proj}

    def search_turns(
        self,
        query: str = "",
        *,
        project: str | None = None,
        conversation_id: str | None = None,
        role: str | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search captured full conversation turns via FTS5."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        if offset < 0:
            raise ValueError("offset must be >= 0")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("t.project = ?")
            params.append(normalize_project_name(project))
        if conversation_id and conversation_id.strip():
            filters.append("t.conversation_id = ?")
            params.append(conversation_id.strip())
        if role and role.strip():
            filters.append("t.role = ?")
            params.append(role.strip().upper())
        where_clause = (" AND " + " AND ".join(filters)) if filters else ""

        select_cols = (
            "t.id, t.conversation_id, t.project, t.step_index, t.role, t.content, "
            "t.media_json, t.created_at, t.created_at_epoch"
        )
        with self._lock:
            rows = self._query_fts_with_fallback(
                fts_table="conversation_turns_fts",
                base_table="conversation_turns",
                alias="t",
                select_cols=select_cols,
                query=query,
                where_clause=where_clause,
                filter_params=params,
                order_by_no_query="t.created_at_epoch DESC, t.step_index ASC, t.id ASC",
                order_by_fts="bm25(conversation_turns_fts), t.created_at_epoch DESC",
                limit=limit,
                offset=offset,
            )

        return [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "step_index": int(r["step_index"]),
                "role": r["role"],
                "content": r["content"],
                "snippet": (r["content"] or "")[:200],
                "media": _safe_json_list(r["media_json"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    def search_code_changes(
        self,
        query: str = "",
        *,
        project: str | None = None,
        conversation_id: str | None = None,
        file_path: str | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search exact code diffs and file modifications via FTS5 and path filter."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        if offset < 0:
            raise ValueError("offset must be >= 0")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("c.project = ?")
            params.append(normalize_project_name(project))
        if conversation_id and conversation_id.strip():
            filters.append("c.conversation_id = ?")
            params.append(conversation_id.strip())
        if file_path and file_path.strip():
            filters.append("LOWER(c.file_path) LIKE ?")
            params.append(f"%{file_path.strip().lower()}%")
        where_clause = (" AND " + " AND ".join(filters)) if filters else ""

        select_cols = (
            "c.id, c.conversation_id, c.project, c.step_index, c.tool_name, c.file_path, "
            "c.language, c.change_kind, c.before_snippet, c.after_snippet, "
            "c.diff_summary, c.symbols_json, c.created_at, c.created_at_epoch"
        )
        with self._lock:
            rows = self._query_fts_with_fallback(
                fts_table="code_changes_fts",
                base_table="code_changes",
                alias="c",
                select_cols=select_cols,
                query=query,
                where_clause=where_clause,
                filter_params=params,
                order_by_no_query="c.created_at_epoch DESC, c.step_index ASC, c.id DESC",
                order_by_fts="bm25(code_changes_fts), c.created_at_epoch DESC",
                limit=limit,
                offset=offset,
            )

        return [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "step_index": int(r["step_index"]),
                "tool_name": r["tool_name"],
                "file_path": r["file_path"],
                "language": r["language"],
                "change_kind": r["change_kind"],
                "before_snippet": r["before_snippet"],
                "after_snippet": r["after_snippet"],
                "diff_summary": r["diff_summary"],
                "symbols": _safe_json_list(r["symbols_json"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    def search_assets(
        self,
        query: str = "",
        *,
        project: str | None = None,
        conversation_id: str | None = None,
        asset_kind: str | None = None,
        limit: int = DEFAULT_SEARCH_LIMIT,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Search archived uploads, designs, screenshots, and documents."""
        if limit < 1 or limit > MAX_SEARCH_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_SEARCH_LIMIT}")
        if offset < 0:
            raise ValueError("offset must be >= 0")

        filters: list[str] = []
        params: list[Any] = []
        if project and project.strip():
            filters.append("a.project = ?")
            params.append(normalize_project_name(project))
        if conversation_id and conversation_id.strip():
            filters.append("a.conversation_id = ?")
            params.append(conversation_id.strip())
        if asset_kind and asset_kind.strip():
            filters.append("a.asset_kind = ?")
            params.append(asset_kind.strip())
        where_clause = (" AND " + " AND ".join(filters)) if filters else ""

        select_cols = (
            "a.id, a.conversation_id, a.project, a.asset_kind, a.orig_name, a.orig_path, "
            "a.rel_blob_path, a.sha256, a.mime_type, a.size_bytes, a.preview_text, "
            "a.step_index, a.created_at, a.created_at_epoch"
        )
        with self._lock:
            rows = self._query_fts_with_fallback(
                fts_table="conversation_assets_fts",
                base_table="conversation_assets",
                alias="a",
                select_cols=select_cols,
                query=query,
                where_clause=where_clause,
                filter_params=params,
                order_by_no_query="a.created_at_epoch DESC, a.id DESC",
                order_by_fts="bm25(conversation_assets_fts), a.created_at_epoch DESC",
                limit=limit,
                offset=offset,
            )

        return [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "asset_kind": r["asset_kind"],
                "orig_name": r["orig_name"],
                "orig_path": r["orig_path"],
                "rel_blob_path": r["rel_blob_path"],
                "sha256": r["sha256"],
                "mime_type": r["mime_type"],
                "size_bytes": int(r["size_bytes"]),
                "preview_text": r["preview_text"],
                "step_index": int(r["step_index"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in rows
        ]

    def get_observer_state(self, conversation_id: str) -> dict[str, Any]:
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            return {"conversation_id": "", "muted": False, "linked_conv_ids": [], "last_checkpoint_md": ""}
        with self._lock:
            row = self._conn.execute(
                """
                SELECT conversation_id, muted, linked_conv_ids_json, last_checkpoint_md, updated_at_epoch
                FROM session_observer_state
                WHERE conversation_id = ?
                """,
                (conv_id,),
            ).fetchone()
        if row is None:
            return {"conversation_id": conv_id, "muted": False, "linked_conv_ids": [], "last_checkpoint_md": ""}
        return {
            "conversation_id": row["conversation_id"],
            "muted": bool(row["muted"]),
            "linked_conv_ids": _safe_json_list(row["linked_conv_ids_json"]),
            "last_checkpoint_md": row["last_checkpoint_md"] or "",
            "updated_at_epoch": int(row["updated_at_epoch"]),
        }

    def set_observer_muted(self, conversation_id: str, muted: bool) -> None:
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            return
        epoch = int(time.time())
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO session_observer_state (
                    conversation_id, muted, linked_conv_ids_json, last_checkpoint_md, updated_at_epoch
                ) VALUES (?, ?, '[]', '', ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    muted = excluded.muted,
                    updated_at_epoch = excluded.updated_at_epoch
                """,
                (conv_id, 1 if muted else 0, epoch),
            )

    def update_observer_checkpoint(
        self,
        conversation_id: str,
        checkpoint_md: str,
        linked_conv_ids: Sequence[str] | None = None,
    ) -> None:
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            return
        safe_md = redact_secrets(checkpoint_md or "").strip()[:3000]
        links_json = json.dumps(_safe_json_list(linked_conv_ids), ensure_ascii=False)
        epoch = int(time.time())
        with self._lock, self._conn:
            existing = self._conn.execute(
                "SELECT linked_conv_ids_json FROM session_observer_state WHERE conversation_id = ?",
                (conv_id,),
            ).fetchone()
            final_links = links_json if linked_conv_ids is not None else (
                existing["linked_conv_ids_json"] if existing is not None else "[]"
            )
            self._conn.execute(
                """
                INSERT INTO session_observer_state (
                    conversation_id, muted, linked_conv_ids_json, last_checkpoint_md, updated_at_epoch
                ) VALUES (?, 0, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    linked_conv_ids_json = excluded.linked_conv_ids_json,
                    last_checkpoint_md = excluded.last_checkpoint_md,
                    updated_at_epoch = excluded.updated_at_epoch
                """,
                (conv_id, final_links, safe_md, epoch),
            )

    def upsert_observer_state(
        self,
        *,
        conversation_id: str,
        muted: bool = False,
        linked_conv_ids: Sequence[str] | None = None,
        last_checkpoint_md: str = "",
        updated_at_epoch: int | None = None,
    ) -> dict[str, Any]:
        """Insert or update observer state idempotently without stale timestamp regressions."""
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            raise ValueError("conversation_id must be non-empty")
        safe_md = redact_secrets(last_checkpoint_md or "").strip()[:3000]
        links_json = json.dumps(_safe_json_list(linked_conv_ids), ensure_ascii=False)
        muted_int = 1 if bool(muted) else 0
        epoch = normalize_epoch_seconds(updated_at_epoch)

        with self._lock, self._conn:
            existing = self._conn.execute(
                """
                SELECT muted, linked_conv_ids_json, last_checkpoint_md, updated_at_epoch
                FROM session_observer_state
                WHERE conversation_id = ?
                """,
                (conv_id,),
            ).fetchone()
            if existing is not None:
                same_payload = (
                    int(existing["muted"]) == muted_int
                    and (existing["linked_conv_ids_json"] or "[]") == links_json
                    and (existing["last_checkpoint_md"] or "") == safe_md
                )
                if same_payload or int(existing["updated_at_epoch"]) > epoch:
                    return {"conversation_id": conv_id, "duplicate": True}

            self._conn.execute(
                """
                INSERT INTO session_observer_state (
                    conversation_id, muted, linked_conv_ids_json, last_checkpoint_md, updated_at_epoch
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    muted = excluded.muted,
                    linked_conv_ids_json = excluded.linked_conv_ids_json,
                    last_checkpoint_md = excluded.last_checkpoint_md,
                    updated_at_epoch = excluded.updated_at_epoch
                """,
                (conv_id, muted_int, links_json, safe_md, epoch),
            )
            return {"conversation_id": conv_id, "duplicate": False}

    def list_recent_sessions_for_observer(
        self,
        *,
        limit: int = 30,
        exclude_conversation_id: str = "",
    ) -> list[dict[str, Any]]:
        """Return compact recent session profiles for PreInvocation trigram matching."""
        lim = max(1, min(60, int(limit)))
        excl = (exclude_conversation_id or "").strip()
        with self._lock:
            sess_rows = self._conn.execute(
                """
                SELECT s.conversation_id, s.project, s.user_prompt, s.started_at, s.started_at_epoch,
                       s.completed_at, s.completed_at_epoch,
                       o.last_checkpoint_md
                FROM sessions s
                LEFT JOIN session_observer_state o ON o.conversation_id = s.conversation_id
                WHERE s.conversation_id != ?
                ORDER BY COALESCE(s.completed_at_epoch, s.started_at_epoch) DESC, s.id DESC
                LIMIT ?
                """,
                (excl, lim),
            ).fetchall()

            profiles: list[dict[str, Any]] = []
            for r in sess_rows:
                cid = r["conversation_id"]
                sum_row = self._conn.execute(
                    """
                    SELECT request, completed, learned, next_steps, files_edited_json
                    FROM session_summaries
                    WHERE conversation_id = ?
                    ORDER BY created_at_epoch DESC, id DESC
                    LIMIT 1
                    """,
                    (cid,),
                ).fetchone()
                asset_rows = self._conn.execute(
                    "SELECT orig_name, preview_text FROM conversation_assets WHERE conversation_id = ? LIMIT 8",
                    (cid,),
                ).fetchall()
                profiles.append(
                    {
                        "conversation_id": cid,
                        "project": r["project"],
                        "user_prompt": r["user_prompt"] or "",
                        "started_at": r["started_at"],
                        "completed_at": r["completed_at"] or "",
                        "epoch": int(r["completed_at_epoch"] or r["started_at_epoch"]),
                        "checkpoint_md": r["last_checkpoint_md"] or "",
                        "request": sum_row["request"] if sum_row else "",
                        "completed": sum_row["completed"] if sum_row else "",
                        "learned": sum_row["learned"] if sum_row else "",
                        "files_edited": _safe_json_list(sum_row["files_edited_json"]) if sum_row else [],
                        "asset_names": [ar["orig_name"] for ar in asset_rows],
                        "asset_previews": [ar["preview_text"][:160] for ar in asset_rows if ar["preview_text"]],
                    }
                )
        return profiles

    def get_conversation_dossier(self, conversation_id: str, *, depth: str = "standard") -> dict[str, Any]:
        """Return progressive multi-section forensic dossier for a single conversation."""
        conv_id = (conversation_id or "").strip()
        if not conv_id:
            raise ValueError("conversation_id must be non-empty")
        depth_norm = (depth or "standard").strip().lower()
        limits_by_depth = {
            "compact": {"turns": 6, "code": 8, "assets": 8, "tools": 8, "obs": 6},
            "standard": {"turns": 30, "code": 40, "assets": 40, "tools": 40, "obs": 20},
            "full": {"turns": 200, "code": 200, "assets": 200, "tools": 200, "obs": 100},
        }
        if depth_norm not in limits_by_depth:
            raise ValueError("depth must be 'compact', 'standard', or 'full'")
        lims = limits_by_depth[depth_norm]

        with self._lock:
            sess_row = self._conn.execute(
                """
                SELECT conversation_id, project, workspace_path, model_name, user_prompt,
                       status, origin_source, started_at, started_at_epoch,
                       completed_at, completed_at_epoch
                FROM sessions
                WHERE conversation_id = ?
                """,
                (conv_id,),
            ).fetchone()
            sum_rows = self._conn.execute(
                """
                SELECT id, conversation_id, project, request, completed, learned,
                       next_steps, files_edited_json, origin_source, created_at, created_at_epoch
                FROM session_summaries
                WHERE conversation_id = ?
                ORDER BY created_at_epoch DESC, id DESC
                LIMIT 10
                """,
                (conv_id,),
            ).fetchall()
            obs_state_row = self._conn.execute(
                "SELECT muted, linked_conv_ids_json, last_checkpoint_md FROM session_observer_state WHERE conversation_id = ?",
                (conv_id,),
            ).fetchone()

            total_turns = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM conversation_turns WHERE conversation_id = ?",
                    (conv_id,),
                ).fetchone()[0]
            )
            total_code = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM code_changes WHERE conversation_id = ?",
                    (conv_id,),
                ).fetchone()[0]
            )
            total_assets = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM conversation_assets WHERE conversation_id = ?",
                    (conv_id,),
                ).fetchone()[0]
            )
            total_tools = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM tool_events WHERE conversation_id = ?",
                    (conv_id,),
                ).fetchone()[0]
            )
            total_obs = int(
                self._conn.execute(
                    "SELECT COUNT(*) FROM observations WHERE session_id = ?",
                    (conv_id,),
                ).fetchone()[0]
            )

            turn_rows = self._conn.execute(
                """
                SELECT id, step_index, role, content, media_json, created_at, created_at_epoch
                FROM conversation_turns
                WHERE conversation_id = ?
                ORDER BY step_index ASC, id ASC
                LIMIT ?
                """,
                (conv_id, lims["turns"]),
            ).fetchall()
            code_rows = self._conn.execute(
                """
                SELECT id, step_index, tool_name, file_path, language, change_kind,
                       before_snippet, after_snippet, diff_summary, symbols_json,
                       created_at, created_at_epoch
                FROM code_changes
                WHERE conversation_id = ?
                ORDER BY step_index ASC, id ASC
                LIMIT ?
                """,
                (conv_id, lims["code"]),
            ).fetchall()
            asset_rows = self._conn.execute(
                """
                SELECT id, asset_kind, orig_name, orig_path, rel_blob_path, sha256,
                       mime_type, size_bytes, preview_text, step_index, created_at, created_at_epoch
                FROM conversation_assets
                WHERE conversation_id = ?
                ORDER BY created_at_epoch DESC, id DESC
                LIMIT ?
                """,
                (conv_id, lims["assets"]),
            ).fetchall()
            tool_rows = self._conn.execute(
                """
                SELECT id, step_idx, tool_name, target_path, summary, error_text,
                       exit_code, output_summary, created_at_epoch
                FROM tool_events
                WHERE conversation_id = ?
                ORDER BY COALESCE(step_idx, id) ASC, id ASC
                LIMIT ?
                """,
                (conv_id, lims["tools"]),
            ).fetchall()
            obs_rows = self._conn.execute(
                """
                SELECT id, obs_type, title, summary, narrative, facts_json, files_json,
                       concepts_json, created_at, created_at_epoch
                FROM observations
                WHERE session_id = ?
                ORDER BY created_at_epoch DESC, id DESC
                LIMIT ?
                """,
                (conv_id, lims["obs"]),
            ).fetchall()

        session_dict = (
            {
                "conversation_id": sess_row["conversation_id"],
                "project": sess_row["project"],
                "workspace_path": sess_row["workspace_path"],
                "model_name": sess_row["model_name"],
                "user_prompt": sess_row["user_prompt"],
                "status": sess_row["status"],
                "origin_source": sess_row["origin_source"],
                "started_at": sess_row["started_at"],
                "started_at_epoch": int(sess_row["started_at_epoch"]),
                "completed_at": sess_row["completed_at"],
                "completed_at_epoch": int(sess_row["completed_at_epoch"])
                if sess_row["completed_at_epoch"] is not None
                else None,
            }
            if sess_row is not None
            else None
        )
        summaries = [
            {
                "id": int(r["id"]),
                "conversation_id": r["conversation_id"],
                "project": r["project"],
                "request": r["request"],
                "completed": r["completed"],
                "learned": r["learned"],
                "next_steps": r["next_steps"],
                "files_edited": _safe_json_list(r["files_edited_json"]),
                "origin_source": r["origin_source"],
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in sum_rows
        ]
        turns = [
            {
                "id": int(r["id"]),
                "step_index": int(r["step_index"]),
                "role": r["role"],
                "content": (r["content"][:400] if depth_norm == "compact" else r["content"]),
                "media": _safe_json_list(r["media_json"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in turn_rows
        ]
        code_changes = [
            {
                "id": int(r["id"]),
                "step_index": int(r["step_index"]),
                "tool_name": r["tool_name"],
                "file_path": r["file_path"],
                "language": r["language"],
                "change_kind": r["change_kind"],
                "before_snippet": (r["before_snippet"][:260] if depth_norm == "compact" else r["before_snippet"]),
                "after_snippet": (r["after_snippet"][:260] if depth_norm == "compact" else r["after_snippet"]),
                "diff_summary": r["diff_summary"],
                "symbols": _safe_json_list(r["symbols_json"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in code_rows
        ]
        assets = [
            {
                "id": int(r["id"]),
                "asset_kind": r["asset_kind"],
                "orig_name": r["orig_name"],
                "orig_path": r["orig_path"],
                "rel_blob_path": r["rel_blob_path"],
                "sha256": r["sha256"],
                "mime_type": r["mime_type"],
                "size_bytes": int(r["size_bytes"]),
                "preview_text": (r["preview_text"][:200] if depth_norm == "compact" else r["preview_text"]),
                "step_index": int(r["step_index"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in asset_rows
        ]
        tool_events = [
            {
                "id": int(r["id"]),
                "step_idx": int(r["step_idx"]) if r["step_idx"] is not None else None,
                "tool_name": r["tool_name"],
                "target_path": r["target_path"],
                "summary": r["summary"],
                "error_text": r["error_text"],
                "exit_code": int(r["exit_code"]) if r["exit_code"] is not None else None,
                "output_summary": r["output_summary"] or "",
                "created_at": utc_iso(r["created_at_epoch"]),
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in tool_rows
        ]
        observations = [
            {
                "id": int(r["id"]),
                "obs_type": r["obs_type"],
                "title": r["title"],
                "summary": r["summary"],
                "narrative": (r["narrative"][:300] if depth_norm == "compact" else r["narrative"]),
                "facts": _safe_json_list(r["facts_json"]),
                "files": _safe_json_list(r["files_json"]),
                "concepts": _safe_json_list(r["concepts_json"]),
                "created_at": r["created_at"],
                "created_at_epoch": int(r["created_at_epoch"]),
            }
            for r in obs_rows
        ]

        return {
            "conversation_id": conv_id,
            "depth": depth_norm,
            "session": session_dict,
            "summaries": summaries,
            "checkpoint_md": obs_state_row["last_checkpoint_md"] if obs_state_row else "",
            "muted": bool(obs_state_row["muted"]) if obs_state_row else False,
            "linked_conv_ids": _safe_json_list(obs_state_row["linked_conv_ids_json"]) if obs_state_row else [],
            "counts": {
                "turns": total_turns,
                "code_changes": total_code,
                "assets": total_assets,
                "tool_events": total_tools,
                "observations": total_obs,
            },
            "turns": turns,
            "code_changes": code_changes,
            "assets": assets,
            "tool_events": tool_events,
            "observations": observations,
        }

    def get_transcript_cursor(self, conversation_id: str, transcript_path: str) -> tuple[int, int]:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT byte_offset, last_step_index
                FROM transcript_cursors
                WHERE conversation_id = ? AND transcript_path = ?
                """,
                (conversation_id, transcript_path),
            ).fetchone()
        if row is None:
            return 0, -1
        return int(row["byte_offset"]), int(row["last_step_index"])

    def set_transcript_cursor(
        self,
        conversation_id: str,
        transcript_path: str,
        byte_offset: int,
        last_step_index: int,
    ) -> None:
        epoch = int(time.time())
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO transcript_cursors (
                    conversation_id, transcript_path, byte_offset, last_step_index, updated_at_epoch
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id, transcript_path) DO UPDATE SET
                    byte_offset = excluded.byte_offset,
                    last_step_index = excluded.last_step_index,
                    updated_at_epoch = excluded.updated_at_epoch
                """,
                (conversation_id, transcript_path, int(byte_offset), int(last_step_index), epoch),
            )

    def build_session_context(
        self,
        *,
        project: str | None = None,
        observation_limit: int = 12,
        summary_limit: int = 4,
    ) -> dict[str, Any]:
        """Build concise SessionStart context block for a project or globally."""
        proj = normalize_project_name(project) if project else None
        with self._lock:
            if proj:
                obs_rows = self._conn.execute(
                    """
                    SELECT id, project, obs_type, title, summary, created_at
                    FROM observations
                    WHERE project = ?
                    ORDER BY created_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (proj, observation_limit),
                ).fetchall()
                sum_rows = self._conn.execute(
                    """
                    SELECT id, project, request, completed, next_steps, created_at
                    FROM session_summaries
                    WHERE project = ?
                    ORDER BY created_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (proj, summary_limit),
                ).fetchall()
            else:
                obs_rows = self._conn.execute(
                    """
                    SELECT id, project, obs_type, title, summary, created_at
                    FROM observations
                    ORDER BY created_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (observation_limit,),
                ).fetchall()
                sum_rows = self._conn.execute(
                    """
                    SELECT id, project, request, completed, next_steps, created_at
                    FROM session_summaries
                    ORDER BY created_at_epoch DESC, id DESC
                    LIMIT ?
                    """,
                    (summary_limit,),
                ).fetchall()

        observations = [
            {
                "id": int(r["id"]),
                "project": r["project"],
                "obs_type": r["obs_type"],
                "title": r["title"],
                "snippet": (r["summary"] or "")[:140],
                "created_at": r["created_at"],
            }
            for r in obs_rows
        ]
        summaries = [
            {
                "id": int(r["id"]),
                "project": r["project"],
                "request": (r["request"] or "")[:180],
                "completed": (r["completed"] or "")[:240],
                "next_steps": (r["next_steps"] or "")[:180],
                "created_at": r["created_at"],
            }
            for r in sum_rows
        ]

        lines: list[str] = []
        scope_label = proj or "all-projects"
        if observations or summaries:
            lines.append(f"[agy-mem] Context for `{scope_label}`:")
        if observations:
            lines.append("### Recent Observations (use `get_observations([ids])` for full details)")
            for o in observations:
                lines.append(f"- #{o['id']} [{o['obs_type']}] ({o['created_at'][:10]}) {o['title']}")
        if summaries:
            lines.append("### Recent Session Summaries")
            for s in summaries:
                detail = s["completed"] or s["request"]
                lines.append(f"- S{s['id']} ({s['created_at'][:10]}): {detail}")
                if s["next_steps"]:
                    lines.append(f"  Next: {s['next_steps']}")

        return {
            "project": scope_label,
            "observations": observations,
            "summaries": summaries,
            "markdown": "\n".join(lines),
        }

    def export_snapshot(self) -> dict[str, Any]:
        """Export a portable JSON-serializable snapshot of all durable and forensic memory tables."""
        with self._lock:
            session_rows = self._conn.execute(
                """
                SELECT conversation_id, project, workspace_path, model_name, user_prompt,
                       status, origin_source, origin_id, started_at, started_at_epoch,
                       completed_at, completed_at_epoch
                FROM sessions
                ORDER BY started_at_epoch ASC, id ASC
                """
            ).fetchall()
            obs_rows = self._conn.execute(
                """
                SELECT session_id, project, obs_type, title, summary, narrative,
                       facts_json, files_json, concepts_json, origin_source, origin_id,
                       created_at, created_at_epoch
                FROM observations
                ORDER BY created_at_epoch ASC, id ASC
                """
            ).fetchall()
            sum_rows = self._conn.execute(
                """
                SELECT conversation_id, project, request, completed, learned, next_steps,
                       files_edited_json, origin_source, origin_id, created_at, created_at_epoch
                FROM session_summaries
                ORDER BY created_at_epoch ASC, id ASC
                """
            ).fetchall()
            ws_rows = self._conn.execute(
                """
                SELECT project, list_name, fields_json, origin_source, origin_id,
                       updated_at, updated_at_epoch
                FROM work_state
                ORDER BY updated_at_epoch ASC, id ASC
                """
            ).fetchall()
            turn_rows = self._conn.execute(
                """
                SELECT conversation_id, project, step_index, role, content, norm_content,
                       media_json, created_at, created_at_epoch
                FROM conversation_turns
                ORDER BY created_at_epoch ASC, step_index ASC, id ASC
                """
            ).fetchall()
            code_rows = self._conn.execute(
                """
                SELECT conversation_id, project, step_index, tool_name, file_path,
                       language, change_kind, before_snippet, after_snippet,
                       diff_summary, symbols_json, created_at, created_at_epoch
                FROM code_changes
                ORDER BY created_at_epoch ASC, step_index ASC, id ASC
                """
            ).fetchall()
            asset_rows = self._conn.execute(
                """
                SELECT conversation_id, project, asset_kind, orig_name, orig_path,
                       rel_blob_path, sha256, mime_type, size_bytes, preview_text,
                       step_index, created_at, created_at_epoch
                FROM conversation_assets
                ORDER BY created_at_epoch ASC, id ASC
                """
            ).fetchall()
            observer_rows = self._conn.execute(
                """
                SELECT conversation_id, muted, linked_conv_ids_json, last_checkpoint_md,
                       updated_at_epoch
                FROM session_observer_state
                ORDER BY updated_at_epoch ASC, conversation_id ASC
                """
            ).fetchall()
            tool_rows = self._conn.execute(
                """
                SELECT conversation_id, project, step_idx, tool_name, target_path,
                       summary, error_text, exit_code, output_summary, created_at_epoch
                FROM tool_events
                ORDER BY created_at_epoch ASC, id ASC
                """
            ).fetchall()

        return {
            "schema_version": "agy-mem-v2",
            "exported_at": utc_iso(int(time.time())),
            "sessions": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "workspace_path": r["workspace_path"],
                    "model_name": r["model_name"],
                    "user_prompt": r["user_prompt"],
                    "status": r["status"],
                    "origin_source": r["origin_source"],
                    "origin_id": r["origin_id"],
                    "started_at": r["started_at"],
                    "started_at_epoch": int(r["started_at_epoch"]),
                    "completed_at": r["completed_at"],
                    "completed_at_epoch": int(r["completed_at_epoch"])
                    if r["completed_at_epoch"] is not None
                    else None,
                }
                for r in session_rows
            ],
            "observations": [
                {
                    "session_id": r["session_id"],
                    "project": r["project"],
                    "obs_type": r["obs_type"],
                    "title": r["title"],
                    "summary": r["summary"],
                    "narrative": r["narrative"],
                    "facts": _safe_json_list(r["facts_json"]),
                    "files": _safe_json_list(r["files_json"]),
                    "concepts": _safe_json_list(r["concepts_json"]),
                    "origin_source": r["origin_source"],
                    "origin_id": r["origin_id"],
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in obs_rows
            ],
            "session_summaries": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "request": r["request"],
                    "completed": r["completed"],
                    "learned": r["learned"],
                    "next_steps": r["next_steps"],
                    "files_edited": _safe_json_list(r["files_edited_json"]),
                    "origin_source": r["origin_source"],
                    "origin_id": r["origin_id"],
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in sum_rows
            ],
            "work_state": [
                {
                    "project": r["project"],
                    "list_name": r["list_name"],
                    "fields": _safe_json_dict(r["fields_json"]),
                    "origin_source": r["origin_source"],
                    "origin_id": r["origin_id"],
                    "updated_at": r["updated_at"],
                    "updated_at_epoch": int(r["updated_at_epoch"]),
                }
                for r in ws_rows
            ],
            "conversation_turns": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "step_index": int(r["step_index"]),
                    "role": r["role"],
                    "content": r["content"],
                    "norm_content": r["norm_content"],
                    "media": _safe_json_list(r["media_json"]),
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in turn_rows
            ],
            "code_changes": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "step_index": int(r["step_index"]),
                    "tool_name": r["tool_name"],
                    "file_path": r["file_path"],
                    "language": r["language"],
                    "change_kind": r["change_kind"],
                    "before_snippet": r["before_snippet"],
                    "after_snippet": r["after_snippet"],
                    "diff_summary": r["diff_summary"],
                    "symbols": _safe_json_list(r["symbols_json"]),
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in code_rows
            ],
            "conversation_assets": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "asset_kind": r["asset_kind"],
                    "orig_name": r["orig_name"],
                    "orig_path": r["orig_path"],
                    "rel_blob_path": r["rel_blob_path"],
                    "sha256": r["sha256"],
                    "mime_type": r["mime_type"],
                    "size_bytes": int(r["size_bytes"]),
                    "preview_text": r["preview_text"],
                    "step_index": int(r["step_index"]),
                    "created_at": r["created_at"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in asset_rows
            ],
            "session_observer_state": [
                {
                    "conversation_id": r["conversation_id"],
                    "muted": bool(r["muted"]),
                    "linked_conv_ids": _safe_json_list(r["linked_conv_ids_json"]),
                    "last_checkpoint_md": r["last_checkpoint_md"],
                    "updated_at_epoch": int(r["updated_at_epoch"]),
                }
                for r in observer_rows
            ],
            "tool_events": [
                {
                    "conversation_id": r["conversation_id"],
                    "project": r["project"],
                    "step_idx": int(r["step_idx"]) if r["step_idx"] is not None else None,
                    "tool_name": r["tool_name"],
                    "target_path": r["target_path"],
                    "summary": r["summary"],
                    "error_text": r["error_text"],
                    "exit_code": int(r["exit_code"]) if r["exit_code"] is not None else None,
                    "output_summary": r["output_summary"],
                    "created_at_epoch": int(r["created_at_epoch"]),
                }
                for r in tool_rows
            ],
        }

    def import_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Idempotently import a v1/v2 snapshot via MemoryStore write methods (dedupe + secret redaction)."""
        if not isinstance(snapshot, dict):
            raise ValueError("snapshot must be a dict")
        section_keys = (
            "sessions",
            "observations",
            "session_summaries",
            "work_state",
            "conversation_turns",
            "code_changes",
            "conversation_assets",
            "session_observer_state",
            "tool_events",
        )
        if not any(k in snapshot for k in section_keys):
            raise ValueError(
                "snapshot must include at least one section: " + ", ".join(section_keys)
            )
        for key in section_keys:
            if key in snapshot and not isinstance(snapshot[key], list):
                raise ValueError(f"snapshot['{key}'] must be a list")

        imported: dict[str, int] = {k: 0 for k in section_keys}
        skipped: dict[str, int] = {k: 0 for k in section_keys}

        for item in snapshot.get("sessions", []):
            if not isinstance(item, dict):
                skipped["sessions"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            if not conv_id:
                skipped["sessions"] += 1
                continue
            try:
                with self._lock:
                    existed = (
                        self._conn.execute(
                            "SELECT 1 FROM sessions WHERE conversation_id = ?",
                            (conv_id,),
                        ).fetchone()
                        is not None
                    )
                self.upsert_session(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    workspace_path=item.get("workspace_path"),
                    model_name=item.get("model_name"),
                    user_prompt=item.get("user_prompt"),
                    status=str(item.get("status") or "active"),
                    origin_source=str(item.get("origin_source") or "agy-mem"),
                    origin_id=item.get("origin_id"),
                    started_at_epoch=item.get("started_at_epoch"),
                    completed_at_epoch=item.get("completed_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["sessions"] += 1
                continue
            if existed:
                skipped["sessions"] += 1
            else:
                imported["sessions"] += 1

        for item in snapshot.get("observations", []):
            if not isinstance(item, dict):
                skipped["observations"] += 1
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                skipped["observations"] += 1
                continue
            try:
                res = self.save_observation(
                    project=str(item.get("project") or "global"),
                    title=title,
                    narrative=str(item.get("narrative") or ""),
                    summary=str(item.get("summary") or ""),
                    obs_type=str(item.get("obs_type") or "discovery"),
                    facts=item.get("facts") if "facts" in item else item.get("facts_json"),
                    files=item.get("files") if "files" in item else item.get("files_json"),
                    concepts=item.get("concepts") if "concepts" in item else item.get("concepts_json"),
                    session_id=item.get("session_id"),
                    origin_source=str(item.get("origin_source") or "agy-mem"),
                    origin_id=item.get("origin_id"),
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["observations"] += 1
                continue
            if res["duplicate"]:
                skipped["observations"] += 1
            else:
                imported["observations"] += 1

        for item in snapshot.get("session_summaries", []):
            if not isinstance(item, dict):
                skipped["session_summaries"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            if not conv_id:
                skipped["session_summaries"] += 1
                continue
            try:
                res = self.save_session_summary(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    request=str(item.get("request") or ""),
                    completed=str(item.get("completed") or ""),
                    learned=str(item.get("learned") or ""),
                    next_steps=str(item.get("next_steps") or ""),
                    files_edited=(
                        item.get("files_edited")
                        if "files_edited" in item
                        else item.get("files_edited_json")
                    ),
                    origin_source=str(item.get("origin_source") or "agy-mem"),
                    origin_id=item.get("origin_id"),
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["session_summaries"] += 1
                continue
            if res["duplicate"]:
                skipped["session_summaries"] += 1
            else:
                imported["session_summaries"] += 1

        for item in snapshot.get("work_state", []):
            if not isinstance(item, dict):
                skipped["work_state"] += 1
                continue
            lname = str(item.get("list_name") or "").strip()
            if not lname:
                skipped["work_state"] += 1
                continue
            raw_fields = item.get("fields") if "fields" in item else item.get("fields_json")
            if isinstance(raw_fields, str):
                raw_fields = _safe_json_dict(raw_fields)
            if not isinstance(raw_fields, dict):
                skipped["work_state"] += 1
                continue
            try:
                res = self.write_work_state(
                    project=str(item.get("project") or "global"),
                    list_name=lname,
                    fields=raw_fields,
                    origin_source=str(item.get("origin_source") or "agy-mem"),
                    origin_id=item.get("origin_id"),
                    updated_at_epoch=item.get("updated_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["work_state"] += 1
                continue
            if res["duplicate"]:
                skipped["work_state"] += 1
            else:
                imported["work_state"] += 1

        for item in snapshot.get("conversation_turns", []):
            if not isinstance(item, dict):
                skipped["conversation_turns"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            raw_step = item.get("step_index")
            if not conv_id or raw_step is None or isinstance(raw_step, bool):
                skipped["conversation_turns"] += 1
                continue
            try:
                step_idx = int(raw_step)
                res = self.save_turn(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    step_index=step_idx,
                    role=str(item.get("role") or ""),
                    content=str(item.get("content") or ""),
                    norm_content=str(item.get("norm_content") or ""),
                    media=item.get("media") if "media" in item else item.get("media_json"),
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["conversation_turns"] += 1
                continue
            if res["duplicate"]:
                skipped["conversation_turns"] += 1
            else:
                imported["conversation_turns"] += 1

        for item in snapshot.get("code_changes", []):
            if not isinstance(item, dict):
                skipped["code_changes"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            raw_step = item.get("step_index", -1)
            if not conv_id or isinstance(raw_step, bool):
                skipped["code_changes"] += 1
                continue
            try:
                step_idx = -1 if raw_step is None else int(raw_step)
                res = self.save_code_change(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    step_index=step_idx,
                    tool_name=str(item.get("tool_name") or "edit_file"),
                    file_path=str(item.get("file_path") or ""),
                    language=str(item.get("language") or ""),
                    change_kind=str(item.get("change_kind") or "edit"),
                    before_snippet=str(item.get("before_snippet") or ""),
                    after_snippet=str(item.get("after_snippet") or ""),
                    diff_summary=str(item.get("diff_summary") or ""),
                    symbols=item.get("symbols") if "symbols" in item else item.get("symbols_json"),
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["code_changes"] += 1
                continue
            if res["duplicate"]:
                skipped["code_changes"] += 1
            else:
                imported["code_changes"] += 1

        for item in snapshot.get("conversation_assets", []):
            if not isinstance(item, dict):
                skipped["conversation_assets"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            orig_name = str(item.get("orig_name") or "").strip()
            raw_step = item.get("step_index", -1)
            raw_size = item.get("size_bytes", 0)
            if not conv_id or not orig_name or isinstance(raw_step, bool) or isinstance(raw_size, bool):
                skipped["conversation_assets"] += 1
                continue
            try:
                step_idx = -1 if raw_step is None else int(raw_step)
                size_bytes = 0 if raw_size is None else int(raw_size)
                res = self.save_asset(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    asset_kind=str(item.get("asset_kind") or "artifact_doc"),
                    orig_name=orig_name,
                    orig_path=str(item.get("orig_path") or ""),
                    rel_blob_path=str(item.get("rel_blob_path") or ""),
                    sha256=str(item.get("sha256") or ""),
                    mime_type=str(item.get("mime_type") or "application/octet-stream"),
                    size_bytes=size_bytes,
                    preview_text=str(item.get("preview_text") or ""),
                    step_index=step_idx,
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["conversation_assets"] += 1
                continue
            if res["duplicate"]:
                skipped["conversation_assets"] += 1
            else:
                imported["conversation_assets"] += 1

        for item in snapshot.get("session_observer_state", []):
            if not isinstance(item, dict):
                skipped["session_observer_state"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            if not conv_id:
                skipped["session_observer_state"] += 1
                continue
            try:
                res = self.upsert_observer_state(
                    conversation_id=conv_id,
                    muted=bool(item.get("muted", False)),
                    linked_conv_ids=(
                        item.get("linked_conv_ids")
                        if "linked_conv_ids" in item
                        else item.get("linked_conv_ids_json")
                    ),
                    last_checkpoint_md=str(item.get("last_checkpoint_md") or ""),
                    updated_at_epoch=item.get("updated_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["session_observer_state"] += 1
                continue
            if res["duplicate"]:
                skipped["session_observer_state"] += 1
            else:
                imported["session_observer_state"] += 1

        for item in snapshot.get("tool_events", []):
            if not isinstance(item, dict):
                skipped["tool_events"] += 1
                continue
            conv_id = str(item.get("conversation_id") or "").strip()
            tool_name = str(item.get("tool_name") or "").strip()
            if not conv_id or not tool_name:
                skipped["tool_events"] += 1
                continue
            try:
                res = self.import_tool_event(
                    conversation_id=conv_id,
                    project=str(item.get("project") or "global"),
                    tool_name=tool_name,
                    step_idx=item.get("step_idx"),
                    target_path=item.get("target_path"),
                    summary=str(item.get("summary") or ""),
                    error_text=item.get("error_text"),
                    exit_code=item.get("exit_code"),
                    output_summary=str(item.get("output_summary") or ""),
                    created_at_epoch=item.get("created_at_epoch"),
                )
            except (ValueError, TypeError):
                skipped["tool_events"] += 1
                continue
            if res["duplicate"]:
                skipped["tool_events"] += 1
            else:
                imported["tool_events"] += 1

        return {"imported": imported, "skipped": skipped}

    def backup_to(self, dest_path: str | Path) -> dict[str, Any]:
        """Run a safe hot SQLite backup to dest_path and verify PRAGMA quick_check."""
        raw_dest = str(dest_path).strip()
        if not raw_dest:
            raise ValueError("dest_path must be non-empty")
        dest = Path(raw_dest)
        if dest.resolve() == self.db_path.resolve():
            raise ValueError("dest_path must differ from the active database path")
        dest.parent.mkdir(parents=True, exist_ok=True)

        with self._lock:
            dst_conn = sqlite3.connect(str(dest), timeout=30.0)
            try:
                self._conn.backup(dst_conn)
                check_rows = [str(r[0]) for r in dst_conn.execute("PRAGMA quick_check;").fetchall()]
                check_val = "; ".join(check_rows) if check_rows else "unknown"
            finally:
                dst_conn.close()

        return {
            "backup_path": str(dest),
            "bytes": int(dest.stat().st_size),
            "integrity": check_val,
        }

    def check_health(self) -> dict[str, Any]:
        """Verify SQLite integrity, WAL mode, FTS5 virtual tables, and row counts."""
        with self._lock:
            check_rows = [str(r[0]) for r in self._conn.execute("PRAGMA quick_check;").fetchall()]
            integrity = "; ".join(check_rows) if check_rows else "unknown"
            journal_mode = str(self._conn.execute("PRAGMA journal_mode;").fetchone()[0])
            fts5_ok = True
            try:
                for fts_tbl in (
                    "observations_fts",
                    "session_summaries_fts",
                    "conversation_turns_fts",
                    "code_changes_fts",
                    "conversation_assets_fts",
                ):
                    self._conn.execute(
                        f"SELECT rowid FROM {fts_tbl} WHERE {fts_tbl} MATCH ? LIMIT 1",
                        ('"healthcheck"*',),
                    ).fetchall()
            except sqlite3.DatabaseError:
                fts5_ok = False
        stats = self.get_stats()
        counts = {
            "sessions": int(stats["sessions"]),
            "observations": int(stats["observations"]),
            "session_summaries": int(stats["session_summaries"]),
            "work_state": int(stats["work_state"]),
            "tool_events": int(stats["tool_events"]),
        }
        deep_counts = {
            "conversation_turns": int(stats["conversation_turns"]),
            "code_changes": int(stats["code_changes"]),
            "conversation_assets": int(stats["conversation_assets"]),
        }
        return {
            "ok": bool(integrity.lower() == "ok" and fts5_ok),
            "journal_mode": journal_mode,
            "integrity": integrity,
            "fts5_ok": fts5_ok,
            "counts": counts,
            "deep_counts": deep_counts,
        }
