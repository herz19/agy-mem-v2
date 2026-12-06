"""TDD tests for read-only idempotent claude-mem.db importer."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from agy_mem.db import MemoryStore
from agy_mem.importer import import_claude_mem_db


def _build_fixture_claude_mem_db(path: Path) -> None:
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE sdk_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_session_id TEXT NOT NULL,
            memory_session_id TEXT UNIQUE,
            project TEXT NOT NULL,
            platform_source TEXT NOT NULL DEFAULT 'antigravity-brain',
            user_prompt TEXT,
            started_at TEXT NOT NULL,
            started_at_epoch INTEGER NOT NULL,
            completed_at TEXT,
            completed_at_epoch INTEGER,
            status TEXT NOT NULL DEFAULT 'completed',
            observed_model TEXT,
            cwd TEXT
        );
        CREATE TABLE observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memory_session_id TEXT NOT NULL,
            project TEXT NOT NULL,
            text TEXT,
            type TEXT NOT NULL,
            title TEXT,
            subtitle TEXT,
            facts TEXT,
            narrative TEXT,
            concepts TEXT,
            files_read TEXT,
            files_modified TEXT,
            created_at TEXT NOT NULL,
            created_at_epoch INTEGER NOT NULL
        );
        CREATE TABLE observation_files (
            path TEXT NOT NULL,
            observation_id INTEGER NOT NULL,
            PRIMARY KEY (path, observation_id)
        );
        CREATE TABLE session_summaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            memory_session_id TEXT NOT NULL,
            project TEXT NOT NULL,
            request TEXT,
            investigated TEXT,
            learned TEXT,
            completed TEXT,
            next_steps TEXT,
            files_read TEXT,
            files_edited TEXT,
            notes TEXT,
            created_at TEXT NOT NULL,
            created_at_epoch INTEGER NOT NULL
        );
        CREATE TABLE work_state_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project TEXT NOT NULL,
            list_name TEXT NOT NULL,
            fields TEXT NOT NULL,
            created_at TEXT NOT NULL,
            created_at_epoch INTEGER NOT NULL
        );
        """
    )
    con.execute(
        """
        INSERT INTO sdk_sessions
        (content_session_id, memory_session_id, project, platform_source, user_prompt,
         started_at, started_at_epoch, completed_at, completed_at_epoch, status, observed_model, cwd)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "conv-1",
            "mem-1",
            "power_calc",
            "antigravity-brain",
            "Build 3-phase calculator",
            "2026-11-21T14:40:00Z",
            1795272000,
            "2026-11-21T14:45:00Z",
            1795272300,
            "completed",
            "gemini",
            r"C:\Users\alice\projects\power_calc",
        ),
    )
    con.execute(
        """
        INSERT INTO observations
        (memory_session_id, project, text, type, title, subtitle, facts, narrative,
         concepts, files_read, files_modified, created_at, created_at_epoch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "mem-1",
            "power_calc",
            "Atomic writes",
            "decision",
            "Atomic JSON history writes",
            "Corrupt-file backup",
            json.dumps(["temp file + replace"]),
            "Preserves history across crashes.",
            json.dumps(["storage", "atomic"]),
            json.dumps(["power_calc/cli.py"]),
            json.dumps(["power_calc/storage.py"]),
            "2026-11-21T14:42:00Z",
            1795272120,
        ),
    )
    con.execute(
        "INSERT INTO observation_files (path, observation_id) VALUES (?, ?)",
        ("power_calc/storage.py", 1),
    )
    con.execute(
        """
        INSERT INTO session_summaries
        (memory_session_id, project, request, investigated, learned, completed, next_steps,
         files_read, files_edited, notes, created_at, created_at_epoch)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "mem-1",
            "power_calc",
            "Build power_calc CLI",
            "3-phase equations",
            "Atomic JSON write pattern",
            "23 unit tests passing",
            "Add export CSV",
            json.dumps([]),
            json.dumps(["power_calc/calculator.py"]),
            "Clean run",
            "2026-11-21T14:45:00Z",
            1795272300,
        ),
    )
    con.execute(
        """
        INSERT INTO work_state_entries (project, list_name, fields, created_at, created_at_epoch)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            "power_calc",
            "backlog",
            json.dumps({"item": "CSV export", "priority": "low"}),
            "2026-11-21T14:45:00Z",
            1795272300,
        ),
    )
    con.commit()
    con.close()


class TestClaudeMemImporter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.src_db = Path(self._tmp.name) / "claude-mem.db"
        self.dst_db = Path(self._tmp.name) / "agy-mem.db"
        _build_fixture_claude_mem_db(self.src_db)
        self.src_sha_before = hashlib.sha256(self.src_db.read_bytes()).hexdigest()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_reports_counts_and_does_not_write_destination(self) -> None:
        report = import_claude_mem_db(self.src_db, self.dst_db, dry_run=True)
        self.assertTrue(report["dry_run"])
        self.assertEqual(report["source_counts"]["observations"], 1)
        self.assertEqual(report["source_counts"]["sessions"], 1)
        self.assertEqual(report["source_counts"]["session_summaries"], 1)
        self.assertEqual(report["source_counts"]["work_state"], 1)
        self.assertFalse(self.dst_db.exists())
        self.assertEqual(hashlib.sha256(self.src_db.read_bytes()).hexdigest(), self.src_sha_before)

    def test_import_is_idempotent_and_source_stays_unmodified(self) -> None:
        first = import_claude_mem_db(self.src_db, self.dst_db, dry_run=False)
        self.assertEqual(first["imported"]["sessions"], 1)
        self.assertEqual(first["imported"]["observations"], 1)
        self.assertEqual(first["imported"]["session_summaries"], 1)
        self.assertEqual(first["imported"]["work_state"], 1)

        second = import_claude_mem_db(self.src_db, self.dst_db, dry_run=False)
        self.assertEqual(second["imported"]["sessions"], 0)
        self.assertEqual(second["skipped"]["sessions"], 1)
        self.assertEqual(second["imported"]["observations"], 0)
        self.assertEqual(second["skipped"]["observations"], 1)
        self.assertEqual(second["imported"]["session_summaries"], 0)
        self.assertEqual(second["imported"]["work_state"], 0)

        self.assertEqual(hashlib.sha256(self.src_db.read_bytes()).hexdigest(), self.src_sha_before)

        store = MemoryStore(self.dst_db)
        try:
            hits = store.search_index("Atomic JSON", project="power_calc")
            self.assertEqual(len(hits), 1)
            obs = store.get_observations([hits[0]["id"]])[0]
            self.assertIn("power_calc/storage.py", obs["files"])
        finally:
            store.close()


if __name__ == "__main__":
    unittest.main()
