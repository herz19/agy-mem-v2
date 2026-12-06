"""TDD tests for agy-mem standalone CLI maintenance commands."""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from agy_mem.cli import main as cli_main
from agy_mem.cli import run_doctor
from agy_mem.db import MemoryStore


class TestCliMaintenance(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_dir = self.root / "data"
        self.db_path = self.data_dir / "agy-mem.db"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run_cli(self, argv: list[str]) -> tuple[int, str, str]:
        out_buf = io.StringIO()
        err_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
            rc = cli_main(["--data-dir", str(self.data_dir), *argv])
        return rc, out_buf.getvalue(), err_buf.getvalue()

    def _seed_store(self) -> None:
        with MemoryStore(self.db_path) as store:
            store.upsert_session(
                conversation_id="conv-cli-1",
                project="alpha-app",
                workspace_path=str(self.root / "alpha-app"),
                model_name="gemini",
                user_prompt="Audit WAL concurrency and backups",
                status="completed",
                started_at_epoch=1795272000,
                completed_at_epoch=1795272300,
            )
            store.save_observation(
                project="alpha-app",
                title="WAL hot backup safety",
                narrative="Use sqlite3 backup() API to copy active WAL databases safely.",
                summary="Use sqlite3 backup API for WAL databases.",
                obs_type="decision",
                facts=["WAL mode allows online backup"],
                files=["agy_mem/db.py"],
                concepts=["sqlite", "backup"],
                session_id="conv-cli-1",
                created_at_epoch=1795272100,
            )
            store.save_session_summary(
                conversation_id="conv-cli-1",
                project="alpha-app",
                request="Audit WAL concurrency and backup CLI",
                completed="Added hot backup and portable JSON snapshot export.",
                learned="WAL checkpoints are handled cleanly by sqlite3 backup.",
                next_steps="Verify restore idempotency.",
                files_edited=["agy_mem/db.py", "agy_mem/cli.py"],
                created_at_epoch=1795272300,
            )
            store.write_work_state(
                project="alpha-app",
                list_name="release-checklist",
                fields={"status": "ready", "version": "1.0.0"},
                updated_at_epoch=1795272350,
            )

    def test_doctor_reports_healthy_fresh_dir_and_hook_log_lines(self) -> None:
        rc, stdout, _ = self._run_cli(["doctor"])
        self.assertEqual(rc, 0)
        report = json.loads(stdout)
        self.assertTrue(report["ok"])
        self.assertTrue(report["python_ok"])
        self.assertTrue(report["python_version"])
        self.assertTrue(report["sqlite_version"])
        self.assertTrue(report["db_health"]["ok"])
        self.assertTrue(report["app_html"]["exists"])
        self.assertTrue(report["app_html"]["csp_ok"])
        self.assertEqual(report["app_html"]["external_ref_count"], 0)
        self.assertEqual(report["hook_errors"]["line_count"], 0)

        log_dir = self.data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / "hook-errors.log").write_text(
            "[2026-12-04T00:00:00Z] [Stop] OSError: test 1\n"
            "[2026-12-04T00:01:00Z] [Stop] OSError: test 2\n",
            encoding="utf-8",
        )
        rc2, stdout2, _ = self._run_cli(["doctor"])
        self.assertEqual(rc2, 0)
        report2 = json.loads(stdout2)
        self.assertEqual(report2["hook_errors"]["line_count"], 2)

    def test_doctor_detects_csp_external_ref_violation(self) -> None:
        bad_html = self.root / "bad_app.html"
        bad_html.write_text(
            '<html><head><link rel="stylesheet" href="https://cdn.example/a.css"></head>'
            '<body><script src="https://cdn.example/b.js"></script></body></html>',
            encoding="utf-8",
        )
        report = run_doctor(self.data_dir, app_html_path=bad_html)
        self.assertFalse(report["ok"])
        self.assertFalse(report["app_html"]["csp_ok"])
        self.assertEqual(report["app_html"]["external_ref_count"], 2)

    def test_backup_default_and_custom_out(self) -> None:
        self._seed_store()

        rc_default, out_default, _ = self._run_cli(["backup"])
        self.assertEqual(rc_default, 0)
        default_report = json.loads(out_default)
        default_backup = Path(default_report["backup_path"])
        self.assertTrue(default_backup.is_file())
        self.assertEqual(default_backup.parent.resolve(), (self.data_dir / "backups").resolve())
        self.assertGreater(default_report["bytes"], 0)
        self.assertEqual(str(default_report["integrity"]).lower(), "ok")

        custom_path = self.root / "custom-backups" / "manual.db"
        rc_custom, out_custom, _ = self._run_cli(["backup", "--out", str(custom_path)])
        self.assertEqual(rc_custom, 0)
        custom_report = json.loads(out_custom)
        self.assertEqual(Path(custom_report["backup_path"]).resolve(), custom_path.resolve())
        self.assertTrue(custom_path.is_file())

        con = sqlite3.connect(str(custom_path))
        try:
            obs_count = con.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
            self.assertEqual(obs_count, 1)
        finally:
            con.close()

    def test_export_and_import_json_roundtrip_and_idempotency(self) -> None:
        self._seed_store()
        snapshot_path = self.root / "exports" / "snapshot.json"

        rc_exp, out_exp, _ = self._run_cli(["export", "--out", str(snapshot_path)])
        self.assertEqual(rc_exp, 0)
        exp_summary = json.loads(out_exp)
        self.assertTrue(snapshot_path.is_file())
        self.assertEqual(exp_summary["schema_version"], "agy-mem-v2")
        self.assertEqual(exp_summary["counts"]["sessions"], 1)
        self.assertEqual(exp_summary["counts"]["observations"], 1)
        self.assertEqual(exp_summary["counts"]["session_summaries"], 1)
        self.assertEqual(exp_summary["counts"]["work_state"], 1)
        self.assertEqual(exp_summary["counts"]["conversation_turns"], 0)
        self.assertEqual(exp_summary["counts"]["code_changes"], 0)
        self.assertEqual(exp_summary["counts"]["conversation_assets"], 0)
        self.assertEqual(exp_summary["counts"]["session_observer_state"], 0)
        self.assertEqual(exp_summary["counts"]["tool_events"], 0)

        raw_snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
        self.assertEqual(raw_snapshot["schema_version"], "agy-mem-v2")

        # Import into a completely fresh data directory
        target_dir = self.root / "restored-data"
        buf1 = io.StringIO()
        with contextlib.redirect_stdout(buf1):
            rc_imp1 = cli_main(["--data-dir", str(target_dir), "import-json", "--source", str(snapshot_path)])
        self.assertEqual(rc_imp1, 0)
        imp1 = json.loads(buf1.getvalue())
        self.assertEqual(imp1["imported"]["observations"], 1)
        self.assertEqual(imp1["imported"]["session_summaries"], 1)
        self.assertEqual(imp1["imported"]["work_state"], 1)

        # Second import must be idempotent (0 new duplicates)
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc_imp2 = cli_main(["--data-dir", str(target_dir), "import-json", "--source", str(snapshot_path)])
        self.assertEqual(rc_imp2, 0)
        imp2 = json.loads(buf2.getvalue())
        self.assertEqual(imp2["imported"]["observations"], 0)
        self.assertEqual(imp2["skipped"]["observations"], 1)
        self.assertEqual(imp2["imported"]["session_summaries"], 0)
        self.assertEqual(imp2["skipped"]["session_summaries"], 1)
        self.assertEqual(imp2["imported"]["work_state"], 0)
        self.assertEqual(imp2["skipped"]["work_state"], 1)

        with MemoryStore(target_dir / "agy-mem.db") as restored:
            stats = restored.get_stats()
            self.assertEqual(stats["observations"], 1)
            self.assertEqual(stats["session_summaries"], 1)
            self.assertEqual(stats["work_state"], 1)

        # Missing snapshot file returns non-zero cleanly
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            rc_missing = cli_main(
                ["--data-dir", str(target_dir), "import-json", "--source", str(self.root / "missing.json")]
            )
        self.assertEqual(rc_missing, 1)
        self.assertIn("not found", err_buf.getvalue().lower())

    def test_search_scopes_observations_sessions_and_all(self) -> None:
        self._seed_store()

        rc_obs, out_obs, _ = self._run_cli(["search", "WAL", "--project", "alpha-app"])
        self.assertEqual(rc_obs, 0)
        obs_rows = json.loads(out_obs)
        self.assertIsInstance(obs_rows, list)
        self.assertEqual(len(obs_rows), 1)
        self.assertEqual(obs_rows[0]["title"], "WAL hot backup safety")

        rc_sess, out_sess, _ = self._run_cli(
            ["search", "WAL", "--project", "alpha-app", "--scope", "sessions"]
        )
        self.assertEqual(rc_sess, 0)
        sess_rows = json.loads(out_sess)
        self.assertIsInstance(sess_rows, list)
        self.assertEqual(len(sess_rows), 1)
        self.assertIn("Audit WAL concurrency", sess_rows[0]["request"])

        rc_all, out_all, _ = self._run_cli(["search", "WAL", "--project", "alpha-app", "--scope", "all"])
        self.assertEqual(rc_all, 0)
        combined = json.loads(out_all)
        self.assertIsInstance(combined, dict)
        self.assertEqual(len(combined["observations"]), 1)
        self.assertEqual(len(combined["sessions"]), 1)

    def _seed_forensic_and_blob(self) -> tuple[str, bytes]:
        self._seed_store()
        blob_bytes = b"\x89PNG\r\n\x1a\nfake-png-payload-for-transfer"
        sha = hashlib.sha256(blob_bytes).hexdigest()
        rel_blob = f"blobs/{sha[:2]}/{sha}.png"
        blob_file = self.data_dir / "blobs" / sha[:2] / f"{sha}.png"
        blob_file.parent.mkdir(parents=True, exist_ok=True)
        blob_file.write_bytes(blob_bytes)

        with MemoryStore(self.db_path) as store:
            store.save_turn(
                conversation_id="conv-cli-1",
                project="alpha-app",
                step_index=1,
                role="USER",
                content="Check forensic zip export and backup",
                created_at_epoch=1795272150,
            )
            store.save_code_change(
                conversation_id="conv-cli-1",
                project="alpha-app",
                step_index=2,
                tool_name="edit_file",
                file_path="agy_mem/cli.py",
                language="python",
                diff_summary="Added zip export with blobs",
                symbols=["_cmd_export"],
                created_at_epoch=1795272160,
            )
            store.save_asset(
                conversation_id="conv-cli-1",
                project="alpha-app",
                asset_kind="upload_image",
                orig_name="mockup.png",
                orig_path=str(blob_file),
                rel_blob_path=rel_blob,
                sha256=sha,
                mime_type="image/png",
                size_bytes=len(blob_bytes),
                preview_text="PNG image mockup.png",
                step_index=1,
                created_at_epoch=1795272170,
            )
            store.upsert_observer_state(
                conversation_id="conv-cli-1",
                muted=True,
                linked_conv_ids=["conv-0"],
                last_checkpoint_md="CLI forensic checkpoint",
                updated_at_epoch=1795272180,
            )
            store.record_tool_event(
                conversation_id="conv-cli-1",
                project="alpha-app",
                tool_name="run_command",
                step_idx=3,
                summary="python -m agy_mem.cli doctor",
                exit_code=0,
                output_summary="ok",
                created_at_epoch=1795272190,
            )
        return rel_blob, blob_bytes

    def test_export_import_zip_bundle_with_blobs_and_zip_slip_rejection(self) -> None:
        rel_blob, blob_bytes = self._seed_forensic_and_blob()
        bundle_zip = self.root / "exports" / "agy-mem-bundle.zip"

        rc_exp, out_exp, _ = self._run_cli(["export", "--out", str(bundle_zip), "--include-blobs"])
        self.assertEqual(rc_exp, 0)
        exp_summary = json.loads(out_exp)
        self.assertTrue(bundle_zip.is_file())
        self.assertTrue(exp_summary["include_blobs"])
        self.assertEqual(exp_summary["schema_version"], "agy-mem-v2")
        self.assertEqual(exp_summary["blobs_count"], 1)
        self.assertEqual(exp_summary["blobs_bytes"], len(blob_bytes))
        self.assertEqual(exp_summary["counts"]["conversation_turns"], 1)
        self.assertEqual(exp_summary["counts"]["code_changes"], 1)
        self.assertEqual(exp_summary["counts"]["conversation_assets"], 1)
        self.assertEqual(exp_summary["counts"]["session_observer_state"], 1)
        self.assertEqual(exp_summary["counts"]["tool_events"], 1)

        with zipfile.ZipFile(bundle_zip, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("snapshot.json", names)
            self.assertIn("manifest.json", names)
            self.assertIn(rel_blob, names)

        # Import bundle into fresh target dir
        target_dir = self.root / "restored-bundle"
        buf1 = io.StringIO()
        with contextlib.redirect_stdout(buf1):
            rc_imp1 = cli_main(["--data-dir", str(target_dir), "import-json", "--source", str(bundle_zip)])
        self.assertEqual(rc_imp1, 0)
        imp1 = json.loads(buf1.getvalue())
        self.assertEqual(imp1["imported"]["conversation_turns"], 1)
        self.assertEqual(imp1["imported"]["code_changes"], 1)
        self.assertEqual(imp1["imported"]["conversation_assets"], 1)
        self.assertEqual(imp1["imported"]["session_observer_state"], 1)
        self.assertEqual(imp1["imported"]["tool_events"], 1)
        self.assertEqual(imp1["blobs_imported"], 1)
        self.assertEqual(imp1["blobs_skipped"], 0)
        restored_blob = target_dir / Path(rel_blob)
        self.assertTrue(restored_blob.is_file())
        self.assertEqual(restored_blob.read_bytes(), blob_bytes)

        # Second import must be completely idempotent for DB and blobs
        buf2 = io.StringIO()
        with contextlib.redirect_stdout(buf2):
            rc_imp2 = cli_main(["--data-dir", str(target_dir), "import-json", "--source", str(bundle_zip)])
        self.assertEqual(rc_imp2, 0)
        imp2 = json.loads(buf2.getvalue())
        self.assertTrue(all(v == 0 for v in imp2["imported"].values()))
        self.assertEqual(imp2["blobs_imported"], 0)
        self.assertEqual(imp2["blobs_skipped"], 1)

        # Malicious zip-slip archive must be rejected before writing outside target_dir/blobs
        bad_zip = self.root / "malicious.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr(
                "snapshot.json",
                json.dumps({"observations": [{"project": "p", "title": "Should not import", "narrative": "x"}]}),
            )
            zf.writestr("blobs/../../escape.txt", b"pwned")

        bad_target = self.root / "zip-slip-target"
        err_buf = io.StringIO()
        with contextlib.redirect_stderr(err_buf):
            rc_bad = cli_main(["--data-dir", str(bad_target), "import-json", "--source", str(bad_zip)])
        self.assertEqual(rc_bad, 1)
        self.assertFalse((self.root / "escape.txt").exists())
        self.assertFalse((bad_target / "agy-mem.db").exists())

    def test_backup_include_blobs_creates_verified_zip_archive(self) -> None:
        rel_blob, blob_bytes = self._seed_forensic_and_blob()

        rc_bk, out_bk, _ = self._run_cli(["backup", "--include-blobs"])
        self.assertEqual(rc_bk, 0)
        report = json.loads(out_bk)
        backup_zip = Path(report["backup_path"])
        self.assertTrue(backup_zip.is_file())
        self.assertEqual(backup_zip.suffix.lower(), ".zip")
        self.assertEqual(backup_zip.parent.resolve(), (self.data_dir / "backups").resolve())
        self.assertEqual(str(report["integrity"]).lower(), "ok")
        self.assertTrue(report["include_blobs"])
        self.assertEqual(report["blobs_count"], 1)
        self.assertEqual(report["blobs_bytes"], len(blob_bytes))

        with zipfile.ZipFile(backup_zip, "r") as zf:
            names = set(zf.namelist())
            self.assertIn("agy-mem.db", names)
            self.assertIn("manifest.json", names)
            self.assertIn(rel_blob, names)
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            self.assertEqual(manifest["format"], "agy-mem-backup-v1")
            self.assertEqual(manifest["blobs_count"], 1)
            self.assertEqual(zf.read(rel_blob), blob_bytes)


if __name__ == "__main__":
    unittest.main()
