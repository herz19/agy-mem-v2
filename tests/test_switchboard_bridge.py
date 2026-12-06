"""Isolated unit & MCP integration tests for agy_mem.switchboard_bridge and app_sb_* tools."""
from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agy_mem import switchboard_bridge
from agy_mem.server import create_mcp_server


def _seed_mock_gemini_root(root: Path) -> Path:
    """Populate a self-contained mock ~/.gemini tree inside a temporary directory."""
    (root / "config" / "skills" / "demo-skill").mkdir(parents=True, exist_ok=True)
    (root / "config" / "skills" / "demo-skill" / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo active skill for local Find-Skills query matching.\n---\n\n# Demo Skill\n",
        encoding="utf-8",
    )

    (root / "config" / "skills_disabled" / "off-skill").mkdir(parents=True, exist_ok=True)
    (root / "config" / "skills_disabled" / "off-skill" / "SKILL.md").write_text(
        "---\nname: off-skill\ndescription: Disabled secondary skill ready for activation.\n---\n\n# Off Skill\n",
        encoding="utf-8",
    )

    (root / "config" / "rules").mkdir(parents=True, exist_ok=True)
    (root / "config" / "rules" / "active-rule.md").write_text(
        "# Active Rule\n\nAlways validate inputs cleanly.\n",
        encoding="utf-8",
    )

    (root / "config" / "rules_disabled").mkdir(parents=True, exist_ok=True)
    (root / "config" / "rules_disabled" / "paused-rule.md").write_text(
        "# Paused Rule\n\nPaused rule content.\n",
        encoding="utf-8",
    )

    (root / "config" / "plugins" / "locked-plugin").mkdir(parents=True, exist_ok=True)
    (root / "config" / "plugins" / "locked-plugin" / "plugin.json").write_text(
        json.dumps(
            {
                "name": "locked-plugin",
                "displayName": "Locked Plugin",
                "description": "Plugin disabled via config.json plugin override.",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    (root / "config" / "config.json").write_text(
        json.dumps({"plugins": {"locked-plugin": {"enabled": False}}}, indent=2) + "\n",
        encoding="utf-8",
    )

    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config" / "mcp_config.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "sample-mcp": {
                        "command": "python",
                        "args": ["-m", "sample_server"],
                    }
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    (root / "config" / "skills_catalog_index.json").write_text(
        json.dumps(
            {
                "skills": [
                    ["vercel-labs/agent-skills", "demo-catalog-skill", 12500, 1],
                    ["antigravity/pack", "unrelated-tool", 500, 0],
                ],
                "updated_at": "2026-12-04T00:00:00Z",
                "total_skills": 2,
                "ranked_skills": 1,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return root


class TestSwitchboardBridge(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.gemini_root = _seed_mock_gemini_root(base / "mock_gemini")
        self.data_dir = base / "mem_data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_resolve_gemini_root_and_status_metrics(self) -> None:
        self.assertEqual(switchboard_bridge.resolve_gemini_root(self.gemini_root), self.gemini_root)
        with patch.dict(os.environ, {"AGY_MEM_GEMINI_ROOT": str(self.gemini_root)}):
            self.assertEqual(switchboard_bridge.resolve_gemini_root(None), self.gemini_root)

        status = switchboard_bridge.get_status(self.gemini_root)
        for expected_key in ("inventory", "summary", "policy", "decisions"):
            self.assertIn(expected_key, status)

        stats = status["inventory"]["stats"]
        self.assertEqual(stats["rules_total"], 2)
        self.assertEqual(stats["rules_active"], 1)
        self.assertEqual(stats["rules_disabled"], 1)
        self.assertGreater(stats["rules_active_tokens"], 0)

        items_by_id = {item["id"]: item for item in status["inventory"]["items"]}
        self.assertIn("plugin:locked-plugin", items_by_id)
        self.assertFalse(items_by_id["plugin:locked-plugin"]["enabled"])
        self.assertIs(items_by_id["plugin:locked-plugin"]["ui_override"], False)
        self.assertIn("mcp:sample-mcp", items_by_id)

    def test_rule_preview_and_safe_toggles_preserve_config_json(self) -> None:
        details = switchboard_bridge.get_details(self.gemini_root, "rule", "active-rule")
        self.assertIn("Always validate inputs cleanly.", details.get("content", ""))

        # Disable standalone active-rule -> moves to rules_disabled and logs audit decision
        res_off = switchboard_bridge.toggle_item(
            self.gemini_root,
            "rule",
            "active-rule",
            False,
            reason="Pause rule in test",
        )
        self.assertFalse(res_off["result"]["enabled"])
        self.assertTrue((self.gemini_root / "config" / "rules_disabled" / "active-rule.md").is_file())
        self.assertFalse((self.gemini_root / "config" / "rules" / "active-rule.md").exists())
        latest = res_off["orchestrator"]["decisions"][0]
        self.assertEqual(latest["action"], "disable")
        self.assertEqual(latest["skill"], "rule:active-rule")

        # Re-enable standalone active-rule
        res_on = switchboard_bridge.toggle_item(self.gemini_root, "rule", "active-rule", True)
        self.assertTrue(res_on["result"]["enabled"])
        self.assertTrue((self.gemini_root / "config" / "rules" / "active-rule.md").is_file())

        # Blocked plugin toggle respects config.json override and never edits config.json
        cfg_path = self.gemini_root / "config" / "config.json"
        cfg_before = cfg_path.read_bytes()
        blocked = switchboard_bridge.toggle_item(self.gemini_root, "plugin", "locked-plugin", True)
        self.assertTrue(blocked["result"]["blocked_by_override"])
        self.assertFalse(blocked["result"]["enabled"])
        self.assertEqual(cfg_path.read_bytes(), cfg_before)

        # Toggle standalone MCP server safely
        mcp_off = switchboard_bridge.toggle_item(self.gemini_root, "mcp", "sample-mcp", False)
        self.assertFalse(mcp_off["result"]["enabled"])
        mcp_on = switchboard_bridge.toggle_item(self.gemini_root, "mcp", "sample-mcp", True)
        self.assertTrue(mcp_on["result"]["enabled"])

    def test_find_skills_and_run_actions(self) -> None:
        found = switchboard_bridge.find_skills(
            self.gemini_root,
            "demo",
            remote=False,
            local_only=False,
        )
        self.assertEqual(found["catalog_source"], "local_index")
        local_keys = {item["key"]: item for item in found["local"]}
        self.assertIn("demo-skill", local_keys)
        self.assertTrue(local_keys["demo-skill"]["trigger_label"])
        self.assertTrue(local_keys["demo-skill"]["usage_tip"])

        remote_pkgs = [item["pkg"] for item in found["remote"]]
        self.assertIn("vercel-labs/agent-skills@demo-catalog-skill", remote_pkgs)

        # Activate off-skill
        act = switchboard_bridge.run_action(
            self.gemini_root,
            "activate",
            skill="off-skill",
            reason="Activate helper skill for test",
            query="demo",
        )
        self.assertTrue(act["result"]["enabled"])
        self.assertTrue((self.gemini_root / "config" / "skills" / "off-skill" / "SKILL.md").is_file())

        # Pin off-skill
        pinned = switchboard_bridge.run_action(
            self.gemini_root,
            "pin",
            skill="off-skill",
            pinned=True,
            reason="Pin during test",
        )
        self.assertIn("off-skill", pinned["orchestrator"]["policy"]["pinned_skills"])

        # Pinned skills are protected against deactivate
        with self.assertRaises(PermissionError):
            switchboard_bridge.run_action(self.gemini_root, "deactivate", skill="off-skill")

        # Update policy auto_cleanup_enabled -> False and run dry-run cleanup
        pol = switchboard_bridge.run_action(
            self.gemini_root,
            "policy",
            auto_cleanup_enabled=False,
            reason="Disable auto cleanup in test",
        )
        self.assertFalse(pol["orchestrator"]["policy"]["auto_cleanup_enabled"])

        clean = switchboard_bridge.run_action(
            self.gemini_root,
            "cleanup",
            dry_run=True,
            respect_policy=False,
        )
        self.assertTrue(clean["result"]["dry_run"])

        # Unpin then deactivate off-skill back to skills_disabled
        switchboard_bridge.run_action(self.gemini_root, "pin", skill="off-skill", pinned=False)
        deact = switchboard_bridge.run_action(
            self.gemini_root,
            "deactivate",
            skill="off-skill",
            reason="Cleanup helper skill",
        )
        self.assertFalse(deact["result"]["enabled"])
        self.assertTrue((self.gemini_root / "config" / "skills_disabled" / "off-skill" / "SKILL.md").is_file())

        with self.assertRaises(ValueError):
            switchboard_bridge.run_action(self.gemini_root, "unsupported_action")

    def test_mcp_app_sb_tools_end_to_end(self) -> None:
        server = create_mcp_server(self.data_dir, gemini_root=self.gemini_root)

        async def exercise() -> None:
            st = await server.call_tool("app_sb_status", {"limit": 50})
            self.assertFalse(st.is_error)
            self.assertEqual(st.structured_content["inventory"]["stats"]["rules_total"], 2)

            det = await server.call_tool("app_sb_details", {"kind": "rule", "id": "active-rule"})
            self.assertFalse(det.is_error)
            self.assertIn("Always validate inputs cleanly.", det.structured_content["content"])

            tog = await server.call_tool(
                "app_sb_toggle",
                {"kind": "rule", "key": "active-rule", "enable": False, "reason": "Disable via MCP"},
            )
            self.assertFalse(tog.is_error)
            self.assertFalse(tog.structured_content["result"]["enabled"])

            tog_back = await server.call_tool(
                "app_sb_toggle",
                {"kind": "rule", "key": "active-rule", "enable": True},
            )
            self.assertFalse(tog_back.is_error)
            self.assertTrue(tog_back.structured_content["result"]["enabled"])

            find_res = await server.call_tool(
                "app_sb_find",
                {"query": "demo", "remote": False, "local_only": False},
            )
            self.assertFalse(find_res.is_error)
            self.assertEqual(find_res.structured_content["catalog_source"], "local_index")
            self.assertTrue(any(x["key"] == "demo-skill" for x in find_res.structured_content["local"]))

            act = await server.call_tool(
                "app_sb_action",
                {"action": "activate", "skill": "off-skill", "reason": "Activate via MCP"},
            )
            self.assertFalse(act.is_error)
            self.assertTrue(act.structured_content["result"]["enabled"])

            pin_res = await server.call_tool(
                "app_sb_action",
                {"action": "pin", "skill": "off-skill", "pinned": True, "reason": "Pin via MCP"},
            )
            self.assertFalse(pin_res.is_error)
            self.assertIn("off-skill", pin_res.structured_content["orchestrator"]["policy"]["pinned_skills"])

            # Invalid action and invalid kind surface clean tool errors
            bad_act = await server.call_tool("app_sb_action", {"action": "not_an_action"})
            self.assertTrue(bad_act.is_error)

            bad_kind = await server.call_tool("app_sb_details", {"kind": "unknown_kind", "id": "x"})
            self.assertTrue(bad_kind.is_error)

        asyncio.run(exercise())


if __name__ == "__main__":
    unittest.main()
