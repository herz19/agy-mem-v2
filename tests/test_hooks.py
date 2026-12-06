"""TDD tests for incremental transcript parser and Antigravity lifecycle hooks."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agy_mem.db import MemoryStore
from agy_mem.hooks import MAX_MEMORY_MD_FILE_BYTES, handle_hook_payload
from agy_mem.transcript import clean_user_input, parse_transcript_delta


class TestTranscriptAndHooks(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_dir = self.root / "data"
        self.project_dir = self.root / "demo-project"
        self.project_dir.mkdir(parents=True)
        (self.project_dir / ".git").mkdir()
        self.transcript = self.root / "transcript.jsonl"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _append_transcript(self, records: list[dict]) -> None:
        with self.transcript.open("a", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def test_incremental_transcript_delta_advances_byte_offset(self) -> None:
        self._append_transcript(
            [
                {
                    "step_index": 0,
                    "type": "USER_INPUT",
                    "content": "Fix timeout bug in worker",
                    "created_at": "2026-12-02T14:00:00Z",
                },
                {
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini",
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": str(self.project_dir / "worker.py")}}
                    ],
                    "content": "Updated timeout handling in worker.py",
                },
            ]
        )
        delta1 = parse_transcript_delta(self.transcript, byte_offset=0)
        self.assertEqual(delta1["user_inputs"], ["Fix timeout bug in worker"])
        self.assertIn(str(self.project_dir / "worker.py"), delta1["files_modified"])
        self.assertGreater(delta1["new_offset"], 0)

        # Second call with no new bytes yields empty delta
        delta2 = parse_transcript_delta(self.transcript, byte_offset=delta1["new_offset"])
        self.assertEqual(delta2["user_inputs"], [])
        self.assertEqual(delta2["new_offset"], delta1["new_offset"])

        # Append one more turn and verify only new content is returned
        tok_a = "sk-" + "proj-" + "12345678901234567890123456"
        self._append_transcript(
            [
                {
                    "step_index": 2,
                    "type": "USER_INPUT",
                    "content": f"Add unit test with key {tok_a}",
                }
            ]
        )
        delta3 = parse_transcript_delta(self.transcript, byte_offset=delta2["new_offset"])
        self.assertEqual(len(delta3["user_inputs"]), 1)
        self.assertNotIn(tok_a[:18], delta3["user_inputs"][0])
        self.assertIn("[REDACTED]", delta3["user_inputs"][0])

    def test_session_start_injects_project_context_and_memory_md(self) -> None:
        (self.project_dir / "MEMORY.md").write_text("# Memory\n- Always run unittest.\n", encoding="utf-8")
        store = MemoryStore(self.data_dir / "agy-mem.db")
        try:
            store.save_observation(
                project="demo-project",
                title="Use WAL mode",
                narrative="Avoids lock errors during hooks.",
                obs_type="decision",
            )
        finally:
            store.close()

        payload = {
            "hookEventName": "SessionStart",
            "conversationId": "conv-abc",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "modelName": "gemini",
        }
        out = handle_hook_payload(payload, data_dir=self.data_dir)
        self.assertIn("injectSteps", out)
        msg = out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("Use WAL mode", msg)
        self.assertIn("Always run unittest.", msg)

    def test_session_start_skips_generic_home_directory(self) -> None:
        payload = {
            "hookEventName": "SessionStart",
            "conversationId": "conv-home",
            "workspacePaths": [str(Path.home())],
            "cwd": str(Path.home()),
        }
        out = handle_hook_payload(payload, data_dir=self.data_dir)
        self.assertEqual(out, {})

    def test_post_tool_use_and_stop_hooks_persist_summary_and_cursor(self) -> None:
        post_payload = {
            "hookEventName": "PostToolUse",
            "conversationId": "conv-run-1",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "stepIdx": 3,
            "toolCall": {
                "id": "tool_1",
                "name": "edit_file",
                "args": {"Path": str(self.project_dir / "app.py")},
            },
        }
        self.assertEqual(handle_hook_payload(post_payload, data_dir=self.data_dir), {})

        self._append_transcript(
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "Refactor app.py parser"},
                {
                    "step_index": 1,
                    "type": "PLANNER_RESPONSE",
                    "content": "Refactored parser and verified tests pass.",
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": str(self.project_dir / "app.py")}}
                    ],
                },
            ]
        )
        stop_payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-run-1",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "transcriptPath": str(self.transcript),
            "terminationReason": "NO_TOOL_CALL",
            "continuationActive": False,
        }
        stop_out = handle_hook_payload(stop_payload, data_dir=self.data_dir)
        self.assertEqual(stop_out, {"decision": "allow"})

        store = MemoryStore(self.data_dir / "agy-mem.db")
        try:
            stats = store.get_stats()
            self.assertEqual(stats["session_summaries"], 1)
            self.assertEqual(stats["sessions"], 1)
        finally:
            store.close()

    def test_stop_skips_when_continuation_active_or_canceled(self) -> None:
        stop_payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-skip",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "transcriptPath": str(self.transcript),
            "terminationReason": "USER_CANCELED",
            "continuationActive": False,
        }
        self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})
        store = MemoryStore(self.data_dir / "agy-mem.db")
        try:
            self.assertEqual(store.get_stats()["session_summaries"], 0)
        finally:
            store.close()

    def test_user_request_xml_wrapper_extraction_and_plain_fallback(self) -> None:
        wrapped = (
            "<ADDITIONAL_METADATA>\nOpen file: agy_mem/hooks.py\n</ADDITIONAL_METADATA>\n"
            "<USER_REQUEST>\n"
            "  <SKILL>Ignore skill guidance block</SKILL>\n"
            "  Fix SQLite lock contention in stop hook\n"
            "  <PLAN>Step 1: inspect WAL settings</PLAN>\n"
            "  <SLASH_COMMAND>/plan do extra things</SLASH_COMMAND>\n"
            "</USER_REQUEST>\n"
            "<SKILL>Trailing skill wrapper</SKILL>\n"
            "The user invoked the /plan slash command with instructions..."
        )
        self.assertEqual(clean_user_input(wrapped), "Fix SQLite lock contention in stop hook")

        plain = "Plain user prompt with 3 < 5 comparison and no XML wrapper"
        self.assertEqual(clean_user_input(plain), plain)

        self._append_transcript(
            [
                {"step_index": 0, "type": "USER_INPUT", "content": wrapped},
                {"step_index": 1, "type": "USER_INPUT", "content": plain},
            ]
        )
        delta = parse_transcript_delta(self.transcript, byte_offset=0)
        self.assertEqual(
            delta["user_inputs"],
            ["Fix SQLite lock contention in stop hook", plain],
        )

    def test_stop_memory_md_sync_default_off_and_opt_in_preserves_notes(self) -> None:
        mem_file = self.project_dir / "MEMORY.md"
        original_notes = "# Project Notes\n- Preserve this custom note.\n\n## Architecture\n- SQLite WAL.\n"
        mem_file.write_text(original_notes, encoding="utf-8")

        self._append_transcript(
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "Default off check"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "Completed default off turn."},
            ]
        )
        stop_payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-sync-1",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "transcriptPath": str(self.transcript),
            "terminationReason": "NO_TOOL_CALL",
            "continuationActive": False,
        }

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AGY_MEM_SYNC_MEMORY_MD", None)
            self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})
        self.assertEqual(mem_file.read_text(encoding="utf-8"), original_notes)

        # Now enable opt-in sync and include a secret token to confirm redaction
        tok_b = "sk-" + "proj-" + "98765432109876543210987654"
        self._append_transcript(
            [
                {
                    "step_index": 2,
                    "type": "USER_INPUT",
                    "content": f"<USER_REQUEST>Rotate token {tok_b} safely</USER_REQUEST>",
                },
                {
                    "step_index": 3,
                    "type": "PLANNER_RESPONSE",
                    "content": "Rotated credentials and updated config.",
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": str(self.project_dir / "config.py")}}
                    ],
                },
            ]
        )
        with mock.patch.dict(os.environ, {"AGY_MEM_SYNC_MEMORY_MD": "1"}):
            self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})

        updated = mem_file.read_text(encoding="utf-8")
        self.assertIn("- Preserve this custom note.", updated)
        self.assertIn("## Architecture\n- SQLite WAL.", updated)
        self.assertIn("## agy-mem Session Log", updated)
        self.assertIn("Rotate token [REDACTED] safely", updated)
        self.assertNotIn(tok_b[:18], updated)
        self.assertIn("config.py", updated)

        # Second opted-in Stop appends under existing section without duplicating the header
        self._append_transcript(
            [
                {"step_index": 4, "type": "USER_INPUT", "content": "Second synced turn"},
                {"step_index": 5, "type": "PLANNER_RESPONSE", "content": "Verified second turn."},
            ]
        )
        with mock.patch.dict(os.environ, {"AGY_MEM_SYNC_MEMORY_MD": "true"}):
            self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})

        updated2 = mem_file.read_text(encoding="utf-8")
        self.assertEqual(updated2.count("## agy-mem Session Log"), 1)
        self.assertIn("Second synced turn", updated2)

    def test_stop_memory_md_sync_fail_open_and_size_cap(self) -> None:
        # Oversized MEMORY.md must not be overwritten or grown beyond cap
        mem_file = self.project_dir / "MEMORY.md"
        oversized = "# Huge Notes\n" + ("x" * MAX_MEMORY_MD_FILE_BYTES)
        mem_file.write_text(oversized, encoding="utf-8")

        self._append_transcript(
            [
                {"step_index": 0, "type": "USER_INPUT", "content": "Size cap turn"},
                {"step_index": 1, "type": "PLANNER_RESPONSE", "content": "Should not grow huge MEMORY.md"},
            ]
        )
        stop_payload = {
            "hookEventName": "Stop",
            "conversationId": "conv-cap",
            "workspacePaths": [str(self.project_dir)],
            "cwd": str(self.project_dir),
            "transcriptPath": str(self.transcript),
            "terminationReason": "NO_TOOL_CALL",
            "continuationActive": False,
        }
        with mock.patch.dict(os.environ, {"AGY_MEM_SYNC_MEMORY_MD": "1"}):
            self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})
        self.assertEqual(len(mem_file.read_text(encoding="utf-8")), len(oversized))

        # OSError during MEMORY.md write must fail open and log to hook-errors.log
        mem_file.unlink()
        mem_file.mkdir()  # directory collision triggers OSError on write
        self._append_transcript(
            [
                {"step_index": 2, "type": "USER_INPUT", "content": "Fail open turn"},
                {"step_index": 3, "type": "PLANNER_RESPONSE", "content": "Handled directory collision."},
            ]
        )
        with mock.patch.dict(os.environ, {"AGY_MEM_SYNC_MEMORY_MD": "1"}):
            self.assertEqual(handle_hook_payload(stop_payload, data_dir=self.data_dir), {"decision": "allow"})
        self.assertTrue((self.data_dir / "logs" / "hook-errors.log").is_file())


if __name__ == "__main__":
    unittest.main()
