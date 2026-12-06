"""TDD tests for agy-mem MCP v2 server and SEP-1865 MCP App UI metadata."""
from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from agy_mem.db import MemoryStore
from agy_mem.server import APP_RESOURCE_URI, create_mcp_server


class TestAgyMemServer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.server = create_mcp_server(self.data_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_tools_and_mcp_app_metadata_conform_to_antigravity_spec(self) -> None:
        self.assertEqual(self.server.version, "1.0.0")

        tools = asyncio.run(self.server.list_tools())
        by_name = {t.name: t.model_dump(by_alias=True, exclude_none=True) for t in tools}

        expected_core = {
            "session_start_context",
            "search",
            "timeline",
            "get_observations",
            "get_tool_uses",
            "get_conversation_dossier",
            "get_code_changes",
            "get_conversation_assets",
            "save_memory",
            "work_state_read",
            "work_state_write",
            "open_memory_panel",
            "app_query_memory",
            "app_get_observation",
            "app_save_observation",
            "app_delete_observation",
            "app_query_summaries",
            "app_get_session_dossier",
            "app_query_work_state",
            "app_write_work_state",
            "app_delete_work_state",
            "app_get_timeline",
            "app_sb_status",
            "app_sb_details",
            "app_sb_toggle",
            "app_sb_find",
            "app_sb_action",
        }
        self.assertTrue(expected_core.issubset(set(by_name.keys())))

        # Verify readOnlyHint on read tools
        for tool_name in (
            "search",
            "timeline",
            "get_observations",
            "get_tool_uses",
            "get_conversation_dossier",
            "get_code_changes",
            "get_conversation_assets",
        ):
            self.assertTrue(by_name[tool_name]["annotations"]["readOnlyHint"])
            self.assertTrue(by_name[tool_name]["annotations"]["idempotentHint"])
            self.assertFalse(by_name[tool_name]["annotations"]["openWorldHint"])

        # Verify MCP App panel entrypoints
        panel_meta = by_name["open_memory_panel"].get("_meta", {})
        self.assertEqual(panel_meta["ui"]["resourceUri"], APP_RESOURCE_URI)
        entrypoints = panel_meta["com.google.antigravity/ui"]["entrypoints"]
        types = {ep["type"] for ep in entrypoints}
        self.assertEqual(types, {"aux_pane", "global"})

        # Verify all app-only tools are hidden from the model
        app_only_names = (
            "app_query_memory",
            "app_get_observation",
            "app_save_observation",
            "app_delete_observation",
            "app_query_summaries",
            "app_get_session_dossier",
            "app_query_work_state",
            "app_write_work_state",
            "app_delete_work_state",
            "app_get_timeline",
            "app_sb_status",
            "app_sb_details",
            "app_sb_toggle",
            "app_sb_find",
            "app_sb_action",
        )
        for name in app_only_names:
            self.assertEqual(by_name[name]["_meta"]["ui"]["visibility"], ["app"])

    def test_ui_resource_serves_self_contained_mcp_app_html(self) -> None:
        resources = asyncio.run(self.server.list_resources())
        uris = {str(r.uri): r.model_dump(by_alias=True, exclude_none=True) for r in resources}
        self.assertIn(APP_RESOURCE_URI, uris)
        self.assertEqual(uris[APP_RESOURCE_URI]["mimeType"], "text/html;profile=mcp-app")

        contents = asyncio.run(self.server.read_resource(APP_RESOURCE_URI))
        html = contents[0].content
        self.assertIn("<!doctype html>", html.lower())
        self.assertLess(len(html.encode("utf-8")), 10 * 1024 * 1024)
        # Strict CSP self-contained check: no external CDN script/link tags
        self.assertNotIn("https://cdn", html.lower())
        self.assertNotIn("https://unpkg", html.lower())

    def test_end_to_end_three_layer_tool_flow(self) -> None:
        async def run_flow() -> None:
            saved = await self.server.call_tool(
                "save_memory",
                {
                    "title": "Isolate agy-mem in scratch workspace",
                    "text": "Keep plugin_bundle isolated until user approves cutover.",
                    "obs_type": "decision",
                    "project": "agy-mem",
                    "facts": ["Zero changes to ~/.gemini/config"],
                    "files": ["agy_mem/server.py"],
                },
            )
            self.assertFalse(saved.is_error)
            obs_id = saved.structured_content["id"]

            idx = await self.server.call_tool("search", {"query": "cutover", "project": "agy-mem"})
            self.assertEqual(len(idx.structured_content["results"]), 1)
            self.assertEqual(idx.structured_content["results"][0]["id"], obs_id)

            tl = await self.server.call_tool("timeline", {"anchor_id": obs_id, "project": "agy-mem"})
            self.assertEqual(len(tl.structured_content["timeline"]), 1)

            full = await self.server.call_tool("get_observations", {"ids": [obs_id]})
            self.assertEqual(full.structured_content["observations"][0]["title"], "Isolate agy-mem in scratch workspace")

            ctx = await self.server.call_tool("session_start_context", {"project": "agy-mem"})
            self.assertIn("Isolate agy-mem", ctx.content[0].text)

            ws_write = await self.server.call_tool(
                "work_state_write",
                {"project": "agy-mem", "list_name": "next", "fields": {"step": "build UI"}},
            )
            self.assertFalse(ws_write.is_error)
            ws_read = await self.server.call_tool("work_state_read", {"project": "agy-mem"})
            self.assertEqual(len(ws_read.structured_content["entries"]), 1)

            # Entrypoint launch calls open_memory_panel with empty {}
            panel = await self.server.call_tool("open_memory_panel", {})
            self.assertFalse(panel.is_error)
            self.assertIn("projects", panel.structured_content)
            self.assertIn("stats", panel.structured_content)
            self.assertIn("summaries", panel.structured_content)
            self.assertIn("work_state", panel.structured_content)
            self.assertIn("work_state", panel.structured_content["stats"])
            self.assertIn("tool_events", panel.structured_content["stats"])

        asyncio.run(run_flow())

    def test_search_scopes_and_validation(self) -> None:
        with MemoryStore(self.data_dir / "agy-mem.db") as store:
            obs = store.save_observation(
                project="agy-mem",
                title="WAL checkpoint architecture",
                narrative="Keep SQLite WAL hot backups reliable.",
                obs_type="architecture",
            )
            summ = store.save_session_summary(
                conversation_id="conv-s1",
                project="agy-mem",
                request="Implement WAL backup",
                completed="Added hot backup and health checks",
                files_edited=["agy_mem/db.py"],
            )

        async def run_scopes() -> None:
            obs_res = await self.server.call_tool("search", {"query": "WAL", "project": "agy-mem"})
            self.assertFalse(obs_res.is_error)
            self.assertEqual(obs_res.structured_content["scope"], "observations")
            self.assertEqual([r["id"] for r in obs_res.structured_content["results"]], [obs["id"]])

            sess_res = await self.server.call_tool(
                "search",
                {"query": "WAL", "project": "agy-mem", "scope": "sessions"},
            )
            self.assertFalse(sess_res.is_error)
            self.assertEqual(sess_res.structured_content["scope"], "sessions")
            self.assertEqual(sess_res.structured_content["count"], 1)
            self.assertEqual([s["id"] for s in sess_res.structured_content["sessions"]], [summ["id"]])

            all_res = await self.server.call_tool(
                "search",
                {"query": "WAL", "project": "agy-mem", "scope": "all"},
            )
            self.assertFalse(all_res.is_error)
            self.assertEqual(all_res.structured_content["scope"], "all")
            self.assertEqual(len(all_res.structured_content["results"]), 1)
            self.assertEqual(len(all_res.structured_content["sessions"]), 1)
            self.assertEqual(all_res.structured_content["count"], 2)

            bad = await self.server.call_tool("search", {"query": "WAL", "scope": "bogus"})
            self.assertTrue(bad.is_error)

        asyncio.run(run_scopes())

    def test_get_tool_uses_and_all_app_only_workbench_endpoints(self) -> None:
        with MemoryStore(self.data_dir / "agy-mem.db") as store:
            o1 = store.save_observation(
                project="agy-mem",
                title="Timeline step 1",
                narrative="First step",
                obs_type="change",
                created_at_epoch=1_700_000_100,
            )
            o2 = store.save_observation(
                project="agy-mem",
                title="Timeline step 2",
                narrative="Second step",
                obs_type="decision",
                created_at_epoch=1_700_000_200,
            )
            o3 = store.save_observation(
                project="agy-mem",
                title="Timeline step 3",
                narrative="Third step",
                obs_type="bugfix",
                created_at_epoch=1_700_000_300,
            )
            store.save_session_summary(
                conversation_id="conv-ui",
                project="agy-mem",
                request="Expand 3-tab workbench",
                completed="Added Sessions and Work State tabs",
                learned="App-only tools keep LLM context clean",
                next_steps="Build UI bundle",
                files_edited=["agy_mem/server.py", "ui/src/app.ts"],
            )
            te_ok = store.record_tool_event(
                conversation_id="conv-ui",
                project="agy-mem",
                step_idx=1,
                tool_name="edit_file",
                target_path="agy_mem/server.py",
                summary="Updated server tools",
            )
            te_err = store.record_tool_event(
                conversation_id="conv-ui",
                project="agy-mem",
                step_idx=2,
                tool_name="run_command",
                summary="Ran tests",
                error_text="ModuleNotFoundError",
            )

        async def run_workbench() -> None:
            # Agent tool: get_tool_uses
            tu_all = await self.server.call_tool("get_tool_uses", {"project": "agy-mem"})
            self.assertFalse(tu_all.is_error)
            self.assertEqual(tu_all.structured_content["count"], 2)
            self.assertEqual({e["id"] for e in tu_all.structured_content["tool_uses"]}, {te_ok, te_err})

            tu_err = await self.server.call_tool(
                "get_tool_uses",
                {"conversation_id": "conv-ui", "errors_only": True},
            )
            self.assertFalse(tu_err.is_error)
            self.assertEqual([e["id"] for e in tu_err.structured_content["tool_uses"]], [te_err])

            tu_bad = await self.server.call_tool("get_tool_uses", {"limit": 0})
            self.assertTrue(tu_bad.is_error)

            # App-only: app_write_work_state -> app_query_work_state -> app_delete_work_state
            ws_saved = await self.server.call_tool(
                "app_write_work_state",
                {"project": "agy-mem", "list_name": "sprint", "fields": {"status": "green"}},
            )
            self.assertFalse(ws_saved.is_error)
            ws_id = ws_saved.structured_content["id"]

            ws_q = await self.server.call_tool("app_query_work_state", {"project": "agy-mem"})
            self.assertFalse(ws_q.is_error)
            self.assertEqual([e["id"] for e in ws_q.structured_content["entries"]], [ws_id])
            self.assertEqual(ws_q.structured_content["stats"]["work_state"], 1)
            self.assertEqual(ws_q.structured_content["stats"]["tool_events"], 2)

            # open_memory_panel returns full 3-tab payload
            panel = await self.server.call_tool("open_memory_panel", {"project": "agy-mem"})
            self.assertFalse(panel.is_error)
            sc = panel.structured_content
            self.assertEqual(len(sc["results"]), 3)
            self.assertEqual(len(sc["summaries"]), 1)
            self.assertEqual(len(sc["work_state"]), 1)
            self.assertEqual(
                sc["stats"],
                {
                    "observations": 3,
                    "sessions": 0,
                    "session_summaries": 1,
                    "work_state": 1,
                    "tool_events": 2,
                },
            )

            # app_query_memory includes work_state & tool_events in stats
            mq = await self.server.call_tool("app_query_memory", {"project": "agy-mem"})
            self.assertFalse(mq.is_error)
            self.assertEqual(mq.structured_content["stats"]["work_state"], 1)
            self.assertEqual(mq.structured_content["stats"]["tool_events"], 2)

            # app_query_summaries
            sq = await self.server.call_tool("app_query_summaries", {"query": "workbench"})
            self.assertFalse(sq.is_error)
            self.assertEqual(len(sq.structured_content["summaries"]), 1)
            self.assertEqual(
                sq.structured_content["summaries"][0]["files_edited"],
                ["agy_mem/server.py", "ui/src/app.ts"],
            )
            self.assertEqual(sq.structured_content["stats"]["session_summaries"], 1)

            # app_get_timeline
            tl = await self.server.call_tool(
                "app_get_timeline",
                {"anchor_id": o2["id"], "depth_before": 1, "depth_after": 1, "project": "agy-mem"},
            )
            self.assertFalse(tl.is_error)
            self.assertEqual(tl.structured_content["anchor_id"], o2["id"])
            self.assertEqual(
                [item["id"] for item in tl.structured_content["timeline"]],
                [o1["id"], o2["id"], o3["id"]],
            )
            self.assertTrue(tl.structured_content["timeline"][1]["is_anchor"])

            tl_bad = await self.server.call_tool(
                "app_get_timeline",
                {"anchor_id": o2["id"], "depth_before": 99},
            )
            self.assertTrue(tl_bad.is_error)

            # app_delete_work_state
            ws_del = await self.server.call_tool("app_delete_work_state", {"id": ws_id})
            self.assertFalse(ws_del.is_error)
            self.assertEqual(ws_del.structured_content, {"id": ws_id, "deleted": True})

            ws_after = await self.server.call_tool("app_query_work_state", {})
            self.assertEqual(ws_after.structured_content["entries"], [])

        asyncio.run(run_workbench())


if __name__ == "__main__":
    unittest.main()
