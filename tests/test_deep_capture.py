"""Isolated forensic tests for deep capture, asset vault, PreInvocation, CLI backfill, and MCP dossier tools."""
from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agy_mem.asset_vault import archive_file
from agy_mem.cli import main as cli_main
from agy_mem.db import MemoryStore
from agy_mem.hooks import handle_hook_payload
from agy_mem.server import create_mcp_server


def _fake_png_bytes(width: int = 16, height: int = 24, payload: bytes = b"RAW_PNG_BODY") -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    ihdr_chunk = struct.pack(">I", len(ihdr_data)) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"
    return b"\x89PNG\r\n\x1a\n" + ihdr_chunk + payload


class TestDeepForensicMemory(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_dir = self.root / "agy_data"
        self.brain_dir = self.root / "brain"
        self.conv_id = "conv-forensic-001"
        self.conv_dir = self.brain_dir / self.conv_id
        self.logs_dir = self.conv_dir / ".system_generated" / "logs"
        self.uploads_dir = self.conv_dir / ".user_uploaded"
        self.logs_dir.mkdir(parents=True)
        self.uploads_dir.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _write_synthetic_conversation(self, conv_dir: Path, cid: str) -> tuple[Path, bytes]:
        logs = conv_dir / ".system_generated" / "logs"
        uploads = conv_dir / ".user_uploaded"
        scratch = conv_dir / "scratch"
        logs.mkdir(parents=True, exist_ok=True)
        uploads.mkdir(parents=True, exist_ok=True)
        scratch.mkdir(parents=True, exist_ok=True)

        png_bytes = _fake_png_bytes(32, 48, b"MOCKUP_DESIGN_BYTES")
        mockup_path = uploads / "media_mockup.png"
        mockup_path.write_bytes(png_bytes)
        (uploads / "spec.pdf").write_bytes(b"%PDF-1.4\n/Title (Switchboard Nebula Spec)\n%%EOF")

        (conv_dir / "ui_preview.html").write_text(
            "<!doctype html><html><head><title>Nebula Workbench</title>"
            "<script>const ignored=1;</script></head>"
            "<body><h1>Obsidian Nebula Session Dossier</h1></body></html>",
            encoding="utf-8",
        )
        (conv_dir / "plan.md").write_text("# Deep Capture Plan\n- Preserve diffs & blobs.\n", encoding="utf-8")
        # Metadata & resolved snapshots must be ignored by scanner
        (conv_dir / "plan.md.metadata.json").write_text('{"summary": "skip"}', encoding="utf-8")
        (conv_dir / "plan.md.resolved.0").write_text("old resolved copy", encoding="utf-8")
        (scratch / "shot_v1.png").write_bytes(_fake_png_bytes(100, 80, b"SCRATCH_SHOT"))

        secret_tok = "sk-" + "proj-" + "999988887777666655554444"
        full_step_1 = {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "model": "gemini-2.5-pro",
            "created_at": "2026-12-04T20:01:00Z",
            "content": (
                f"تم تطبيق تصميم Obsidian Nebula بالكامل وتحديث الدالة compute_panel مع إخفاء {secret_tok}."
            ),
            "tool_calls": [
                {
                    "id": "call_edit_1",
                    "name": "edit_file",
                    "args": {
                        "Path": "agy_mem/engine.py",
                        "Target": "def compute_panel(x):\n    return x",
                        "Replacement": "def compute_panel(x: int) -> int:\n    return x * 2",
                    },
                },
                {
                    "id": "call_edit_2",
                    "name": "edit_file",
                    "args": {
                        "Path": "ui/src/panel.ts",
                        "Edits": [
                            {
                                "Target": "class OldController {}",
                                "Replacement": "export class PanelController { render() {} }",
                            }
                        ],
                    },
                },
                {
                    "id": "call_write_1",
                    "name": "write_file",
                    "args": {
                        "Path": "agy_mem/notes.py",
                        "Content": f"def helper_note():\n    token = '{secret_tok}'\n    return token\n",
                        "Overwrite": True,
                    },
                },
                {
                    "id": "call_cmd_fail",
                    "name": "run_command",
                    "args": {"CommandLine": "python -m unittest tests/test_engine.py"},
                },
                {
                    "id": "call_plan_1",
                    "name": "exit_plan_mode",
                    "args": {"plan": "Implement Obsidian Nebula dossier panel & deep diffs."},
                },
            ],
        }
        compact_step_1 = {
            "step_index": 1,
            "type": "PLANNER_RESPONSE",
            "model": "gemini-2.5-pro",
            "truncated_fields": ["content", "tool_calls"],
            "content": "TRUNCATED SHORT PREVIEW...",
        }

        records = [
            {
                "step_index": 0,
                "type": "USER_INPUT",
                "created_at": "2026-12-04T20:00:00Z",
                "media": [{"path": str(mockup_path), "mimeType": "image/png"}],
                "content": (
                    "<ADDITIONAL_METADATA>Uploaded image: media_mockup.png</ADDITIONAL_METADATA>"
                    "<USER_REQUEST>طوّر نظام انتي جرافتي ميم لحفظ كل التفاصيل والتصاميم</USER_REQUEST>"
                ),
            },
            compact_step_1,
            {
                "step_index": 2,
                "type": "GENERIC",
                "tool_call_id": "call_cmd_fail",
                "exit_code": 1,
                "error": "AssertionError: expected 4 got 2",
                "content": "Command exited with code 1\nAssertionError: expected 4 got 2",
            },
            {
                "step_index": 3,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-12-04T20:02:00Z",
                "content": "Fixed assertion and verified Obsidian Nebula UI builds cleanly.",
                "tool_calls": [
                    {
                        "id": "call_cmd_pass",
                        "name": "run_command",
                        "args": {"CommandLine": "python -m unittest discover -s tests"},
                    }
                ],
            },
            {
                "step_index": 4,
                "type": "GENERIC",
                "tool_call_id": "call_cmd_pass",
                "content": "Command exited with code 0\nRan 43 tests OK",
            },
            {
                "step_index": 5,
                "type": "CHECKPOINT",
                "created_at": "2026-12-04T20:03:00Z",
                "content": "Checkpoint: UI and engine capture complete.",
            },
        ]

        tpath = logs / "transcript.jsonl"
        tpath.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
            encoding="utf-8",
        )
        full_path = logs / "transcript_full.jsonl"
        full_path.write_text(json.dumps(full_step_1, ensure_ascii=False) + "\n", encoding="utf-8")
        return tpath, png_bytes

    def test_stop_capture_workspaceless_and_zero_loss_after_source_deletion(self) -> None:
        tpath, orig_png = self._write_synthetic_conversation(self.conv_dir, self.conv_id)

        # Workspace-less chat (home directory only -> falls back to antigravity-global)
        stop_payload = {
            "hookEventName": "Stop",
            "conversationId": self.conv_id,
            "workspacePaths": [str(Path.home())],
            "cwd": str(Path.home()),
            "transcriptPath": str(tpath),
            "terminationReason": "NO_TOOL_CALL",
            "continuationActive": False,
        }
        out = handle_hook_payload(stop_payload, data_dir=self.data_dir)
        self.assertEqual(out, {"decision": "allow"})

        # Delete source conversation folder completely to prove zero-loss durability
        shutil.rmtree(self.conv_dir)
        self.assertFalse(self.conv_dir.exists())

        with MemoryStore(self.data_dir / "agy-mem.db") as store:
            dossier = store.get_conversation_dossier(self.conv_id, depth="full")
            self.assertEqual(dossier["session"]["project"], "antigravity-global")

            # Verify full untruncated turn recovery from transcript_full.jsonl + secret redaction
            turns = dossier["turns"]
            self.assertGreaterEqual(len(turns), 3)
            turn1 = next(t for t in turns if t["step_index"] == 1)
            self.assertIn("Obsidian Nebula", turn1["content"])
            self.assertNotIn("TRUNCATED SHORT PREVIEW", turn1["content"])
            self.assertNotIn("9999888877776666", turn1["content"])
            self.assertIn("[REDACTED]", turn1["content"])

            # Verify code diffs + symbols + secret redaction
            diffs = dossier["code_changes"]
            self.assertEqual(len(diffs), 3)
            py_diff = next(d for d in diffs if d["file_path"] == "agy_mem/engine.py")
            self.assertIn("compute_panel", py_diff["symbols"])
            self.assertIn("return x * 2", py_diff["after_snippet"])
            write_diff = next(d for d in diffs if d["file_path"] == "agy_mem/notes.py")
            self.assertNotIn("9999888877776666", write_diff["after_snippet"])
            self.assertIn("[REDACTED]", write_diff["after_snippet"])

            # Verify command exit codes paired from GENERIC responses
            cmd_events = [e for e in dossier["tool_events"] if e["tool_name"] == "run_command"]
            self.assertEqual([e["exit_code"] for e in cmd_events], [1, 0])
            self.assertIn("AssertionError", cmd_events[0]["error_text"] or "")

            # Verify archived uploads, designs, scratch shot & ignored .metadata.json/.resolved.0
            asset_names = {a["orig_name"]: a for a in dossier["assets"]}
            self.assertIn("media_mockup.png", asset_names)
            self.assertIn("spec.pdf", asset_names)
            self.assertIn("ui_preview.html", asset_names)
            self.assertIn("plan.md", asset_names)
            self.assertIn("shot_v1.png", asset_names)
            self.assertNotIn("plan.md.metadata.json", asset_names)
            self.assertNotIn("plan.md.resolved.0", asset_names)

            mockup_asset = asset_names["media_mockup.png"]
            self.assertEqual(mockup_asset["asset_kind"], "upload_image")
            self.assertIn("32x48", mockup_asset["preview_text"])
            archived_blob = self.data_dir / mockup_asset["rel_blob_path"]
            self.assertTrue(archived_blob.is_file())
            self.assertEqual(archived_blob.read_bytes(), orig_png)

            html_asset = asset_names["ui_preview.html"]
            self.assertIn("Nebula Workbench", html_asset["preview_text"])
            self.assertNotIn("const ignored=1", html_asset["preview_text"])

            self.assertIn("Stop Checkpoint", dossier["checkpoint_md"])

    def test_asset_vault_deduplication_and_size_cap(self) -> None:
        sample = self.root / "shared_design.png"
        sample.write_bytes(_fake_png_bytes(64, 64, b"IDENTICAL_BYTES"))

        res1 = archive_file(sample, data_dir=self.data_dir, max_bytes=1024)
        res2 = archive_file(sample, data_dir=self.data_dir, max_bytes=1024)
        assert res1 is not None and res2 is not None
        self.assertEqual(res1["sha256"], res2["sha256"])
        self.assertEqual(res1["rel_blob_path"], res2["rel_blob_path"])

        # Count files under blobs/ -> strictly 1 blob stored
        blob_files = [p for p in (self.data_dir / "blobs").rglob("*") if p.is_file()]
        self.assertEqual(len(blob_files), 1)

        # Oversized asset stores metadata + cap warning without copying blob
        large = self.root / "huge_diagram.png"
        large.write_bytes(_fake_png_bytes(200, 200, b"X" * 512))
        over = archive_file(large, data_dir=self.data_dir, max_bytes=64)
        assert over is not None
        self.assertTrue(over["truncated_by_cap"])
        self.assertEqual(over["rel_blob_path"], "")
        self.assertIn("exceeds max blob cap", over["preview_text"])

    def test_pre_invocation_observer_tiers_typos_and_clean_slate_mute(self) -> None:
        tpath, _ = self._write_synthetic_conversation(self.conv_dir, self.conv_id)
        handle_hook_payload(
            {
                "hookEventName": "Stop",
                "conversationId": self.conv_id,
                "workspacePaths": [str(self.root / "agy-mem")],
                "transcriptPath": str(tpath),
                "terminationReason": "NO_TOOL_CALL",
                "continuationActive": False,
            },
            data_dir=self.data_dir,
        )

        # 1) High-confidence bilingual match in a NEW conversation
        high_out = handle_hook_payload(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-new-chat",
                "lastUserInput": "كمّل على تصميم Obsidian Nebula في انتي جرافتي ميم",
                "workspacePaths": [str(self.root / "agy-mem")],
            },
            data_dir=self.data_dir,
        )
        self.assertIn("injectSteps", high_out)
        sys_entry = high_out["injectSteps"][0]["systemMessage"]
        self.assertIn(self.conv_id, sys_entry["systemMessage"])
        self.assertIn("metadata", sys_entry)
        self.assertIn("user_markdown", sys_entry["metadata"])

        # 2) Arabic typo tolerance ("جرافيتي ميمي" -> matches "انتي جرافتي ميم")
        typo_out = handle_hook_payload(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-new-chat-typo",
                "lastUserInput": "انتي جرافتي ميمي",
                "workspacePaths": [],
            },
            data_dir=self.data_dir,
        )
        self.assertIn("injectSteps", typo_out)
        self.assertIn(self.conv_id, typo_out["injectSteps"][0]["systemMessage"]["systemMessage"])

        # 3) Unrelated prompt stays silent ({})
        unrelated = handle_hook_payload(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-unrelated",
                "lastUserInput": "Calculate triangle area in pure Euclidean geometry",
                "workspacePaths": [],
            },
            data_dir=self.data_dir,
        )
        self.assertEqual(unrelated, {})

        # 4) Clean-slate phrase mutes the conversation permanently
        mute_out = handle_hook_payload(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-muted-1",
                "lastUserInput": "ابدأ نظيف بدون أي سياق سابق",
                "workspacePaths": [str(self.root / "agy-mem")],
            },
            data_dir=self.data_dir,
        )
        self.assertIn("injectSteps", mute_out)
        self.assertIn("clean-slate mode", mute_out["injectSteps"][0]["systemMessage"]["systemMessage"].lower())

        after_mute = handle_hook_payload(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-muted-1",
                "lastUserInput": "كمّل على Obsidian Nebula",
                "workspacePaths": [str(self.root / "agy-mem")],
            },
            data_dir=self.data_dir,
        )
        self.assertEqual(after_mute, {})

    def test_post_tool_use_workspaceless_and_migration_on_old_db(self) -> None:
        # Simulate pre-upgrade DB missing exit_code & output_summary columns
        import sqlite3

        legacy_db = self.root / "legacy.db"
        con = sqlite3.connect(str(legacy_db))
        con.execute(
            """
            CREATE TABLE tool_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                project TEXT NOT NULL,
                step_idx INTEGER,
                tool_name TEXT NOT NULL,
                target_path TEXT,
                summary TEXT NOT NULL DEFAULT '',
                error_text TEXT,
                created_at_epoch INTEGER NOT NULL
            )
            """
        )
        con.execute(
            "INSERT INTO tool_events (conversation_id, project, step_idx, tool_name, summary, created_at_epoch) VALUES ('c1', 'p1', 1, 'read_file', 'old', 1700000000)"
        )
        con.commit()
        con.close()

        with MemoryStore(legacy_db) as upgraded:
            health = upgraded.check_health()
            self.assertTrue(health["ok"])
            self.assertEqual(
                set(health["counts"].keys()),
                {"sessions", "observations", "session_summaries", "work_state", "tool_events"},
            )
            self.assertIn("deep_counts", health)
            old_events = upgraded.get_tool_uses(conversation_id="c1")
            self.assertEqual(len(old_events), 1)
            self.assertIsNone(old_events[0]["exit_code"])

        # Workspace-less PostToolUse records diff under antigravity-global
        out = handle_hook_payload(
            {
                "hookEventName": "PostToolUse",
                "conversationId": "conv-pt-global",
                "workspacePaths": [],
                "cwd": str(Path.home()),
                "stepIdx": 7,
                "toolCall": {
                    "name": "edit_file",
                    "args": {
                        "Path": "scratch_helper.py",
                        "Target": "def old_fn():\n    return 1",
                        "Replacement": "def new_fn():\n    return 2",
                    },
                },
            },
            data_dir=self.data_dir,
        )
        self.assertEqual(out, {})
        with MemoryStore(self.data_dir / "agy-mem.db") as store:
            diffs = store.search_code_changes("new_fn", conversation_id="conv-pt-global")
            self.assertEqual(len(diffs), 1)
            self.assertEqual(diffs[0]["project"], "antigravity-global")
            self.assertIn("new_fn", diffs[0]["symbols"])

    def test_cli_deep_backfill_and_mcp_dossier_tools(self) -> None:
        self._write_synthetic_conversation(self.conv_dir, self.conv_id)

        # Dry run writes nothing
        buf_dry = io.StringIO()
        with contextlib.redirect_stdout(buf_dry):
            rc_dry = cli_main(
                ["--data-dir", str(self.data_dir), "deep-backfill", "--brain-dir", str(self.brain_dir), "--dry-run"]
            )
        self.assertEqual(rc_dry, 0)
        dry_report = json.loads(buf_dry.getvalue())
        self.assertTrue(dry_report["dry_run"])
        self.assertEqual(dry_report["scanned"], 1)
        self.assertFalse((self.data_dir / "agy-mem.db").exists())

        # Live backfill writes turns, diffs, assets
        buf_live = io.StringIO()
        with contextlib.redirect_stdout(buf_live):
            rc_live = cli_main(
                ["--data-dir", str(self.data_dir), "deep-backfill", "--brain-dir", str(self.brain_dir), "--limit", "5"]
            )
        self.assertEqual(rc_live, 0)
        live_report = json.loads(buf_live.getvalue())
        self.assertFalse(live_report["dry_run"])
        self.assertGreaterEqual(live_report["turns"], 3)
        self.assertEqual(live_report["code_changes"], 3)
        self.assertGreaterEqual(live_report["assets"], 4)

        server = create_mcp_server(self.data_dir)

        async def run_mcp_checks() -> None:
            t_res = await server.call_tool("search", {"query": "Obsidian", "scope": "turns"})
            self.assertFalse(t_res.is_error)
            self.assertGreaterEqual(t_res.structured_content["count"], 1)

            c_res = await server.call_tool("search", {"query": "compute_panel", "scope": "code"})
            self.assertFalse(c_res.is_error)
            self.assertEqual(c_res.structured_content["count"], 1)

            a_res = await server.call_tool("search", {"query": "Nebula", "scope": "assets"})
            self.assertFalse(a_res.is_error)
            self.assertGreaterEqual(a_res.structured_content["count"], 1)

            all_res = await server.call_tool("search", {"query": "Nebula", "scope": "all"})
            self.assertFalse(all_res.is_error)
            self.assertIn("turns", all_res.structured_content)
            self.assertIn("code_changes", all_res.structured_content)
            self.assertIn("assets", all_res.structured_content)

            dossier_compact = await server.call_tool(
                "get_conversation_dossier", {"conversation_id": self.conv_id, "depth": "compact"}
            )
            self.assertFalse(dossier_compact.is_error)
            self.assertEqual(dossier_compact.structured_content["depth"], "compact")

            bad_depth = await server.call_tool(
                "get_conversation_dossier", {"conversation_id": self.conv_id, "depth": "invalid"}
            )
            self.assertTrue(bad_depth.is_error)

            changes = await server.call_tool(
                "get_code_changes", {"conversation_id": self.conv_id, "file_path": "panel.ts"}
            )
            self.assertFalse(changes.is_error)
            self.assertEqual(changes.structured_content["count"], 1)
            self.assertEqual(changes.structured_content["code_changes"][0]["language"], "typescript")

            assets = await server.call_tool(
                "get_conversation_assets", {"conversation_id": self.conv_id, "asset_kind": "upload_image"}
            )
            self.assertFalse(assets.is_error)
            self.assertEqual(assets.structured_content["count"], 1)
            self.assertEqual(assets.structured_content["assets"][0]["orig_name"], "media_mockup.png")

            app_dos = await server.call_tool("app_get_session_dossier", {"conversation_id": self.conv_id})
            self.assertFalse(app_dos.is_error)
            self.assertEqual(app_dos.structured_content["depth"], "full")
            self.assertEqual(app_dos.structured_content["counts"]["code_changes"], 3)

        asyncio.run(run_mcp_checks())


if __name__ == "__main__":
    unittest.main()
