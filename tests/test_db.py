"""TDD unit tests for SQLite WAL/FTS5 memory store and sanitization."""
from __future__ import annotations

import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from agy_mem.db import MemoryStore
from agy_mem.sanitize import normalize_project_name, redact_secrets


class TestSanitize(unittest.TestCase):
    def test_redact_secrets_masks_tokens_and_keys(self) -> None:
        sk_tok = "sk-" + "proj-" + "1234567890abcdefghijklmnop"
        jwt_tok = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" + ".abc.def"
        google_tok = "AIza" + "SyDummyKeyValue" + "12345678901234567890"
        gh_tok = "ghp_" + ("1234567890abcdef" * 2) + "1234"
        raw = (
            f"OPENAI_API_KEY={sk_tok} "
            f"Authorization: Bearer {jwt_tok} "
            f"{google_tok} "
            f"{gh_tok}"
        )
        cleaned = redact_secrets(raw)
        self.assertNotIn(sk_tok[:18], cleaned)
        self.assertNotIn("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", cleaned)
        self.assertNotIn(google_tok[:18], cleaned)
        self.assertNotIn(gh_tok[:20], cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_normalize_project_name_handles_paths_and_generic_dirs(self) -> None:
        self.assertEqual(normalize_project_name(r"C:\Users\alice\projects\my-app"), "my-app")
        self.assertEqual(normalize_project_name("/home/dev/workspace/power_calc/"), "power_calc")
        self.assertEqual(normalize_project_name("site-electrical-lab"), "site-electrical-lab")
        self.assertEqual(normalize_project_name("   "), "global")


class TestMemoryStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "agy-mem.db"
        self.store = MemoryStore(self.db_path)

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_schema_enables_wal_and_fts5(self) -> None:
        stats = self.store.get_stats()
        self.assertEqual(stats["journal_mode"].lower(), "wal")
        self.assertEqual(stats["observations"], 0)
        self.assertEqual(stats["sessions"], 0)

    def test_save_and_search_arabic_and_english_fts5(self) -> None:
        first = self.store.save_observation(
            project="site-electrical-lab",
            title="إصلاح حساب هبوط الجهد ثلاثي الطور",
            narrative="تم تصحيح معامل الجذر التربيعي في حساب voltage drop للكابلات النحاسية.",
            obs_type="bugfix",
            facts=["استخدام sqrt(3) للحمل ثلاثي الطور", "توثيق الاختبارات"],
            files=["src/voltage_drop.py"],
            concepts=["voltage-drop", "three-phase"],
        )
        second = self.store.save_observation(
            project="agy-mem",
            title="Switch SQLite to WAL mode",
            narrative="Configured WAL and busy_timeout=5000 for concurrent hooks.",
            obs_type="decision",
            facts=["WAL allows concurrent readers and writers"],
            files=["agy_mem/db.py"],
            concepts=["sqlite", "concurrency"],
        )
        self.assertFalse(first["duplicate"])
        self.assertFalse(second["duplicate"])

        ar_hits = self.store.search_index("هبوط الجهد", project="site-electrical-lab")
        self.assertEqual(len(ar_hits), 1)
        self.assertEqual(ar_hits[0]["id"], first["id"])
        self.assertNotIn("narrative", ar_hits[0])  # Layer 1 stays compact

        en_hits = self.store.search_index("WAL concurrent", obs_type="decision")
        self.assertEqual(len(en_hits), 1)
        self.assertEqual(en_hits[0]["id"], second["id"])

    def test_idempotent_save_deduplicates_by_content_hash(self) -> None:
        res1 = self.store.save_observation(
            project="agy-mem",
            title="Atomic history write",
            narrative="Write temp file then os.replace.",
            obs_type="decision",
        )
        res2 = self.store.save_observation(
            project="agy-mem",
            title="Atomic history write",
            narrative="Write temp file then os.replace.",
            obs_type="decision",
        )
        self.assertEqual(res1["id"], res2["id"])
        self.assertTrue(res2["duplicate"])
        self.assertEqual(self.store.get_stats()["observations"], 1)

    def test_three_layer_timeline_and_batch_get(self) -> None:
        ids = []
        for idx in range(5):
            r = self.store.save_observation(
                project="proj-a",
                title=f"Step {idx}",
                narrative=f"Detailed narrative for step {idx}.",
                obs_type="change",
                created_at_epoch=1_700_000_000 + idx * 60,
            )
            ids.append(r["id"])

        tl = self.store.get_timeline(anchor_id=ids[2], depth_before=1, depth_after=1, project="proj-a")
        self.assertEqual([row["id"] for row in tl], [ids[1], ids[2], ids[3]])

        full = self.store.get_observations([ids[0], ids[4]])
        self.assertEqual(len(full), 2)
        self.assertEqual(full[0]["narrative"], "Detailed narrative for step 0.")
        self.assertEqual(full[1]["narrative"], "Detailed narrative for step 4.")

    def test_work_state_upsert_and_read(self) -> None:
        self.store.write_work_state(
            project="agy-mem",
            list_name="active_tasks",
            fields={"status": "in_progress", "next": "implement hooks"},
        )
        rows = self.store.read_work_state(project="agy-mem", list_name="active_tasks")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["fields"]["next"], "implement hooks")

    def test_boundary_validation_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(ValueError):
            self.store.save_observation(project="p", title="", narrative="body")
        with self.assertRaises(ValueError):
            self.store.search_index("test", limit=0)
        with self.assertRaises(ValueError):
            self.store.search_index("test", limit=500)
        self.assertEqual(self.store.get_observations([]), [])

    def test_millisecond_epoch_timestamps_are_normalized_to_seconds(self) -> None:
        res = self.store.save_observation(
            project="ms-test",
            title="JS millisecond timestamp",
            narrative="Imported from JS Date.now() millisecond epoch.",
            obs_type="discovery",
            created_at_epoch=1_795_272_120_456,
        )
        obs = self.store.get_observations([res["id"]])[0]
        self.assertEqual(obs["created_at_epoch"], 1_795_272_120)
        self.assertTrue(obs["created_at"].startswith("2026-11-"))

    def test_save_observation_redacts_embedded_secrets(self) -> None:
        tok = "sk-" + "proj-" + "9" * 26
        res = self.store.save_observation(
            project="sec",
            title="API auth note",
            narrative=f"Token was {tok} in logs.",
            obs_type="discovery",
        )
        loaded = self.store.get_observations([res["id"]])[0]
        self.assertNotIn(tok, loaded["narrative"])
        self.assertIn("[REDACTED]", loaded["narrative"])

    def test_concurrent_wal_writers_and_readers(self) -> None:
        def writer(worker_id: int) -> int:
            s = MemoryStore(self.db_path)
            try:
                count = 0
                for i in range(10):
                    s.save_observation(
                        project="concurrent-proj",
                        title=f"Worker {worker_id} event {i}",
                        narrative=f"Payload from worker {worker_id} iteration {i}",
                        obs_type="change",
                    )
                    count += 1
                return count
            finally:
                s.close()

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(writer, range(4)))
        self.assertEqual(sum(results), 40)
        self.assertEqual(self.store.get_stats()["observations"], 40)

    def test_search_summaries_fts_and_or_fallback_filters_and_listing(self) -> None:
        s1 = self.store.save_session_summary(
            conversation_id="conv-1",
            project="site-electrical-lab",
            request="مراجعة حسابات هبوط الجهد للكابلات",
            completed="تم التحقق من جدول الكابلات النحاسية.",
            learned="معامل الحرارة يؤثر على سعة التحمل.",
            next_steps="توليد التقرير النهائي",
            files_edited=["src/voltage_drop.py", "tests/test_vd.py"],
            created_at_epoch=1_700_000_100,
        )
        s2 = self.store.save_session_summary(
            conversation_id="conv-2",
            project="agy-mem",
            request="Implement standalone WAL backup and doctor",
            completed="Added hot backup and FTS5 health checks.",
            learned="WAL mode requires closing backup handles cleanly on Windows.",
            next_steps="Run full verification suite",
            files_edited=["agy_mem/db.py"],
            created_at_epoch=1_700_000_200,
        )
        self.assertFalse(s1["duplicate"])
        self.assertFalse(s2["duplicate"])

        # Listing with empty query orders newest first
        all_rows = self.store.search_summaries("")
        self.assertEqual([r["id"] for r in all_rows], [s2["id"], s1["id"]])
        self.assertEqual(all_rows[1]["files_edited"], ["src/voltage_drop.py", "tests/test_vd.py"])
        for key in (
            "id",
            "conversation_id",
            "project",
            "request",
            "completed",
            "learned",
            "next_steps",
            "files_edited",
            "origin_source",
            "created_at",
            "created_at_epoch",
        ):
            self.assertIn(key, all_rows[0])

        # Arabic FTS5 query
        ar_hits = self.store.search_summaries("هبوط الجهد", project="site-electrical-lab")
        self.assertEqual([r["id"] for r in ar_hits], [s1["id"]])

        # Multi-token AND query
        and_hits = self.store.search_summaries("WAL backup")
        self.assertEqual([r["id"] for r in and_hits], [s2["id"]])

        # Multi-token OR fallback when AND finds 0 rows
        or_hits = self.store.search_summaries("WAL nonexistenttokenxyz")
        self.assertEqual([r["id"] for r in or_hits], [s2["id"]])

        # Date range filter & pagination
        ranged = self.store.search_summaries(
            "",
            date_start_epoch=1_700_000_150,
            date_end_epoch=1_700_000_250,
        )
        self.assertEqual([r["id"] for r in ranged], [s2["id"]])
        paged = self.store.search_summaries("", limit=1, offset=1)
        self.assertEqual([r["id"] for r in paged], [s1["id"]])

        # Boundary validation
        with self.assertRaises(ValueError):
            self.store.search_summaries("WAL", limit=0)
        with self.assertRaises(ValueError):
            self.store.search_summaries("WAL", limit=500)
        with self.assertRaises(ValueError):
            self.store.search_summaries("WAL", offset=-1)

    def test_get_tool_uses_filters_and_validation(self) -> None:
        id1 = self.store.record_tool_event(
            conversation_id="conv-a",
            project=r"C:\Users\alice\projects\agy-mem",
            step_idx=1,
            tool_name="edit_file",
            target_path="agy_mem/db.py",
            summary="Added search_summaries",
            error_text=None,
        )
        id2 = self.store.record_tool_event(
            conversation_id="conv-a",
            project="agy-mem",
            step_idx=2,
            tool_name="run_command",
            target_path=None,
            summary="Ran unittest",
            error_text="AssertionError: expected 2 got 1",
        )
        id3 = self.store.record_tool_event(
            conversation_id="conv-b",
            project="other-proj",
            step_idx=1,
            tool_name="read_file",
            target_path="README.md",
            summary="Read readme",
            error_text="",
        )

        all_uses = self.store.get_tool_uses()
        self.assertEqual([e["id"] for e in all_uses], [id3, id2, id1])
        self.assertTrue(all_uses[0]["created_at"].endswith("Z"))
        self.assertIsInstance(all_uses[0]["created_at_epoch"], int)

        # Filters
        by_proj = self.store.get_tool_uses(project="agy-mem")
        self.assertEqual([e["id"] for e in by_proj], [id2, id1])

        by_tool = self.store.get_tool_uses(tool_name="edit_file")
        self.assertEqual([e["id"] for e in by_tool], [id1])

        errors_only = self.store.get_tool_uses(errors_only=True)
        self.assertEqual([e["id"] for e in errors_only], [id2])

        by_conv = self.store.get_tool_uses(conversation_id="conv-b")
        self.assertEqual([e["id"] for e in by_conv], [id3])

        by_ids = self.store.get_tool_uses(ids=[id1, id3])
        self.assertEqual({e["id"] for e in by_ids}, {id1, id3})
        self.assertEqual(self.store.get_tool_uses(ids=[]), [])

        with self.assertRaises(ValueError):
            self.store.get_tool_uses(limit=0)
        with self.assertRaises(ValueError):
            self.store.get_tool_uses(limit=500)
        with self.assertRaises(ValueError):
            self.store.get_tool_uses(ids=list(range(1, 105)))

    def test_list_and_delete_work_state(self) -> None:
        w1 = self.store.write_work_state(
            project="proj-a",
            list_name="checklist",
            fields={"task": "migrate", "done": False},
            updated_at_epoch=1_700_000_010,
        )
        w2 = self.store.write_work_state(
            project="proj-b",
            list_name="decisions",
            fields={"choice": "SQLite WAL"},
            updated_at_epoch=1_700_000_020,
        )

        all_entries = self.store.list_work_state()
        self.assertEqual([e["id"] for e in all_entries], [w2["id"], w1["id"]])
        self.assertEqual(all_entries[0]["updated_at_epoch"], 1_700_000_020)
        self.assertEqual(all_entries[1]["fields"]["task"], "migrate")

        filtered = self.store.list_work_state(project="proj-a", list_name="checklist")
        self.assertEqual([e["id"] for e in filtered], [w1["id"]])

        self.assertTrue(self.store.delete_work_state(w1["id"]))
        self.assertFalse(self.store.delete_work_state(w1["id"]))
        remaining = self.store.list_work_state()
        self.assertEqual([e["id"] for e in remaining], [w2["id"]])

        with self.assertRaises(ValueError):
            self.store.list_work_state(limit=0)
        with self.assertRaises(ValueError):
            self.store.write_work_state(project="proj-a", list_name="bad", fields="not-a-dict")  # type: ignore[arg-type]

    def test_export_and_import_snapshot_roundtrip_idempotency_and_redaction(self) -> None:
        self.store.upsert_session(
            conversation_id="conv-export-1",
            project="agy-mem",
            workspace_path="/tmp/agy-mem",
            model_name="gemini-2.5-pro",
            user_prompt="Build standalone memory store",
            status="completed",
            started_at_epoch=1_700_000_000,
            completed_at_epoch=1_700_000_300,
        )
        self.store.save_observation(
            project="agy-mem",
            title="Portable snapshot format",
            narrative="Export sessions, observations, summaries, and work_state.",
            obs_type="architecture",
            facts=["JSON schema agy-mem-v1"],
            files=["agy_mem/db.py"],
            concepts=["backup", "snapshot"],
            session_id="conv-export-1",
            created_at_epoch=1_700_000_100,
        )
        self.store.save_session_summary(
            conversation_id="conv-export-1",
            project="agy-mem",
            request="Export memory",
            completed="Implemented snapshot export and import",
            learned="Reuse write methods for dedupe and secret redaction",
            next_steps="Verify CLI import-json",
            files_edited=["agy_mem/db.py"],
            created_at_epoch=1_700_000_200,
        )
        self.store.write_work_state(
            project="agy-mem",
            list_name="release",
            fields={"version": "1.0.0", "ready": True},
            updated_at_epoch=1_700_000_250,
        )
        self.store.save_turn(
            conversation_id="conv-export-1",
            project="agy-mem",
            step_index=1,
            role="USER",
            content="Please export snapshot with forensic turns",
            norm_content="please export snapshot with forensic turns",
            media=["diagram.png"],
            created_at_epoch=1_700_000_120,
        )
        self.store.save_code_change(
            conversation_id="conv-export-1",
            project="agy-mem",
            step_index=2,
            tool_name="edit_file",
            file_path="agy_mem/db.py",
            language="python",
            change_kind="edit",
            before_snippet="schema_version = v1",
            after_snippet="schema_version = v2",
            diff_summary="Bump snapshot schema to agy-mem-v2",
            symbols=["export_snapshot", "import_snapshot"],
            created_at_epoch=1_700_000_150,
        )
        self.store.save_asset(
            conversation_id="conv-export-1",
            project="agy-mem",
            asset_kind="upload_image",
            orig_name="forensic-ui.png",
            orig_path="/tmp/forensic-ui.png",
            rel_blob_path="blobs/aa/aa112233.png",
            sha256="aa112233" * 8,
            mime_type="image/png",
            size_bytes=2048,
            preview_text="PNG image 1280x720 obsidian nebula layout",
            step_index=1,
            created_at_epoch=1_700_000_160,
        )
        self.store.upsert_observer_state(
            conversation_id="conv-export-1",
            muted=True,
            linked_conv_ids=["conv-linked-0"],
            last_checkpoint_md="Completed forensic snapshot checkpoint",
            updated_at_epoch=1_700_000_260,
        )
        self.store.record_tool_event(
            conversation_id="conv-export-1",
            project="agy-mem",
            tool_name="run_command",
            step_idx=None,
            target_path=None,
            summary="python -m unittest discover -s tests -v",
            error_text=None,
            exit_code=None,
            output_summary="Ran 48 tests OK",
            created_at_epoch=1_700_000_270,
        )

        snapshot = self.store.export_snapshot()
        self.assertEqual(snapshot["schema_version"], "agy-mem-v2")
        self.assertTrue(snapshot["exported_at"].endswith("Z"))
        self.assertEqual(len(snapshot["sessions"]), 1)
        self.assertEqual(len(snapshot["observations"]), 1)
        self.assertEqual(len(snapshot["session_summaries"]), 1)
        self.assertEqual(len(snapshot["work_state"]), 1)
        self.assertEqual(len(snapshot["conversation_turns"]), 1)
        self.assertEqual(len(snapshot["code_changes"]), 1)
        self.assertEqual(len(snapshot["conversation_assets"]), 1)
        self.assertEqual(len(snapshot["session_observer_state"]), 1)
        self.assertEqual(len(snapshot["tool_events"]), 1)

        expected_one = {
            "sessions": 1,
            "observations": 1,
            "session_summaries": 1,
            "work_state": 1,
            "conversation_turns": 1,
            "code_changes": 1,
            "conversation_assets": 1,
            "session_observer_state": 1,
            "tool_events": 1,
        }
        expected_zero = {k: 0 for k in expected_one}

        with tempfile.TemporaryDirectory() as tmp2:
            dest_store = MemoryStore(Path(tmp2) / "imported.db")
            try:
                first_import = dest_store.import_snapshot(snapshot)
                self.assertEqual(first_import["imported"], expected_one)
                self.assertEqual(first_import["skipped"], expected_zero)

                # Second import must be completely idempotent across all 9 tables (including NULL tool_events)
                second_import = dest_store.import_snapshot(snapshot)
                self.assertEqual(second_import["imported"], expected_zero)
                self.assertEqual(second_import["skipped"], expected_one)
                self.assertEqual(len(dest_store.search_index("snapshot")), 1)
                self.assertEqual(len(dest_store.search_summaries("snapshot")), 1)
                self.assertEqual(len(dest_store.search_turns("forensic turns")), 1)
                self.assertEqual(len(dest_store.search_code_changes("agy-mem-v2")), 1)
                self.assertEqual(len(dest_store.search_assets("obsidian nebula")), 1)
                self.assertEqual(len(dest_store.get_tool_uses(conversation_id="conv-export-1")), 1)

                obs_state = dest_store.get_observer_state("conv-export-1")
                self.assertTrue(obs_state["muted"])
                self.assertEqual(obs_state["linked_conv_ids"], ["conv-linked-0"])
                self.assertIn("forensic snapshot checkpoint", obs_state["last_checkpoint_md"])

                # Stale older observer state must not overwrite newer state
                stale_res = dest_store.import_snapshot(
                    {
                        "session_observer_state": [
                            {
                                "conversation_id": "conv-export-1",
                                "muted": False,
                                "linked_conv_ids": [],
                                "last_checkpoint_md": "Stale older checkpoint",
                                "updated_at_epoch": 1_699_000_000,
                            }
                        ]
                    }
                )
                self.assertEqual(stale_res["imported"]["session_observer_state"], 0)
                self.assertEqual(stale_res["skipped"]["session_observer_state"], 1)
                self.assertTrue(dest_store.get_observer_state("conv-export-1")["muted"])

                # Verify secret redaction during import of external snapshot (observations + forensic tables)
                fake_tok = "sk-proj-" + "A" * 24
                sec_res = dest_store.import_snapshot(
                    {
                        "observations": [
                            {
                                "project": "sec-proj",
                                "title": "Imported secret test",
                                "narrative": f"Leaked token {fake_tok} should be masked",
                                "obs_type": "note",
                            }
                        ],
                        "conversation_turns": [
                            {
                                "conversation_id": "conv-sec-1",
                                "project": "sec-proj",
                                "step_index": 1,
                                "role": "USER",
                                "content": f"Turn containing token {fake_tok}",
                            }
                        ],
                        "tool_events": [
                            {
                                "conversation_id": "conv-sec-1",
                                "project": "sec-proj",
                                "tool_name": "run_command",
                                "summary": f"echo {fake_tok}",
                                "created_at_epoch": 1_700_000_500,
                            }
                        ],
                    }
                )
                self.assertEqual(sec_res["imported"]["observations"], 1)
                self.assertEqual(sec_res["imported"]["conversation_turns"], 1)
                self.assertEqual(sec_res["imported"]["tool_events"], 1)
                found_ids = [r["id"] for r in dest_store.search_index("Imported secret test")]
                full_obs = dest_store.get_observations(found_ids)[0]
                self.assertNotIn(fake_tok, full_obs["narrative"])
                self.assertIn("[REDACTED]", full_obs["narrative"])

                turns = dest_store.search_turns("Turn containing", conversation_id="conv-sec-1")
                self.assertEqual(len(turns), 1)
                self.assertNotIn(fake_tok, turns[0]["content"])
                self.assertIn("[REDACTED]", turns[0]["content"])

                tool_rows = dest_store.get_tool_uses(conversation_id="conv-sec-1")
                self.assertEqual(len(tool_rows), 1)
                self.assertNotIn(fake_tok, tool_rows[0]["summary"])
                self.assertIn("[REDACTED]", tool_rows[0]["summary"])

                # Invalid snapshot inputs must raise ValueError
                with self.assertRaises(ValueError):
                    dest_store.import_snapshot("invalid")  # type: ignore[arg-type]
                with self.assertRaises(ValueError):
                    dest_store.import_snapshot({})
                with self.assertRaises(ValueError):
                    dest_store.import_snapshot({"observations": "not-a-list"})  # type: ignore[dict-item]
            finally:
                dest_store.close()

    def test_import_v1_snapshot_backward_compatibility(self) -> None:
        v1_snapshot = {
            "schema_version": "agy-mem-v1",
            "sessions": [
                {
                    "conversation_id": "conv-v1-legacy",
                    "project": "legacy-app",
                    "status": "completed",
                    "started_at_epoch": 1_700_000_000,
                }
            ],
            "observations": [
                {
                    "project": "legacy-app",
                    "title": "Legacy v1 observation",
                    "narrative": "Must import cleanly under v2 store.",
                    "obs_type": "note",
                    "created_at_epoch": 1_700_000_010,
                }
            ],
        }
        res = self.store.import_snapshot(v1_snapshot)
        self.assertEqual(res["imported"]["sessions"], 1)
        self.assertEqual(res["imported"]["observations"], 1)
        self.assertEqual(res["imported"]["conversation_turns"], 0)
        self.assertEqual(res["imported"]["code_changes"], 0)
        self.assertEqual(res["imported"]["conversation_assets"], 0)
        self.assertEqual(res["imported"]["session_observer_state"], 0)
        self.assertEqual(res["imported"]["tool_events"], 0)
        self.assertEqual(res["skipped"]["conversation_turns"], 0)
        self.assertEqual(len(self.store.search_index("Legacy v1 observation")), 1)

    def test_backup_to_creates_verified_hot_copy(self) -> None:
        self.store.save_observation(
            project="agy-mem",
            title="Backup verification row",
            narrative="Must survive SQLite hot backup in WAL mode.",
            obs_type="decision",
        )
        self.store.save_session_summary(
            conversation_id="conv-bk",
            project="agy-mem",
            request="Verify hot backup",
            completed="Backup completed",
        )
        backup_file = Path(self._tmp.name) / "nested" / "backups" / "agy-mem-backup.db"
        report = self.store.backup_to(backup_file)
        self.assertEqual(Path(report["backup_path"]), backup_file)
        self.assertGreater(report["bytes"], 0)
        self.assertEqual(report["integrity"], "ok")
        self.assertTrue(backup_file.is_file())

        restored = MemoryStore(backup_file)
        try:
            self.assertEqual(restored.get_stats()["observations"], 1)
            self.assertEqual(restored.get_stats()["session_summaries"], 1)
            self.assertEqual(len(restored.search_index("Backup verification")), 1)
        finally:
            restored.close()

        with self.assertRaises(ValueError):
            self.store.backup_to(self.db_path)
        with self.assertRaises(ValueError):
            self.store.backup_to("   ")

    def test_check_health_reports_wal_integrity_fts5_and_counts(self) -> None:
        self.store.upsert_session(conversation_id="c-h", project="agy-mem")
        self.store.save_observation(project="agy-mem", title="Health obs", narrative="Body")
        self.store.save_session_summary(conversation_id="c-h", project="agy-mem", request="Check")
        self.store.write_work_state(project="agy-mem", list_name="todo", fields={"item": 1})
        self.store.record_tool_event(conversation_id="c-h", project="agy-mem", tool_name="read_file")

        health = self.store.check_health()
        self.assertTrue(health["ok"])
        self.assertEqual(health["journal_mode"].lower(), "wal")
        self.assertEqual(health["integrity"], "ok")
        self.assertTrue(health["fts5_ok"])
        self.assertEqual(
            health["counts"],
            {
                "sessions": 1,
                "observations": 1,
                "session_summaries": 1,
                "work_state": 1,
                "tool_events": 1,
            },
        )

        # Simulate missing FTS5 virtual table on a separate temp DB
        with tempfile.TemporaryDirectory() as tmp_bad:
            bad_store = MemoryStore(Path(tmp_bad) / "broken.db")
            try:
                bad_store._conn.execute("DROP TABLE session_summaries_fts;")
                bad_health = bad_store.check_health()
                self.assertFalse(bad_health["fts5_ok"])
                self.assertFalse(bad_health["ok"])
            finally:
                bad_store.close()


if __name__ == "__main__":
    unittest.main()
