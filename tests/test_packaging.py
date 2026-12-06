"""End-to-end packaging and subprocess fail-open verification tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import install as install_script
from agy_mem import cli, hooks, server
from agy_mem.cli import main as cli_main

_ALLOWED_PLUGIN_FIELDS = frozenset(
    {
        "name",
        "displayName",
        "version",
        "description",
        "logo",
        "suggestedPrompts",
        "author",
        "homepage",
        "repository",
        "disabled",
    }
)


class TestPluginPackaging(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.bundle_dir = Path(self._tmp.name) / "agy-mem"
        self.data_dir = Path(self._tmp.name) / "plugin-data"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_package_plugin_produces_valid_antigravity_bundle(self) -> None:
        rc = cli_main(["package-plugin", "--out", str(self.bundle_dir)])
        self.assertEqual(rc, 0)

        plugin_json = json.loads((self.bundle_dir / "plugin.json").read_text(encoding="utf-8"))
        self.assertTrue(set(plugin_json.keys()).issubset(_ALLOWED_PLUGIN_FIELDS))
        self.assertEqual(plugin_json["name"], "agy-mem")
        self.assertEqual(plugin_json["version"], "2.0.0")
        self.assertTrue(plugin_json["disabled"])

        mcp_json = json.loads((self.bundle_dir / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("agy_mem", mcp_json["mcpServers"])
        self.assertEqual(mcp_json["mcpServers"]["agy_mem"]["args"], ["${PLUGIN_ROOT}/run_server.py"])

        hooks_json = json.loads((self.bundle_dir / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("agy-mem-lifecycle", hooks_json)

        self.assertTrue((self.bundle_dir / "assets" / "logo.svg").is_file())
        self.assertTrue((self.bundle_dir / "skills" / "agy-mem" / "SKILL.md").is_file())
        self.assertTrue((self.bundle_dir / "rules" / "AGENTS.md").is_file())
        self.assertTrue((self.bundle_dir / "agy_mem" / "paths.py").is_file())
        self.assertTrue((self.bundle_dir / "agy_mem" / "assets" / "app.html").is_file())

    def test_packaged_hook_entrypoint_fails_open_on_corrupt_stdin(self) -> None:
        cli_main(["package-plugin", "--out", str(self.bundle_dir)])
        proc = subprocess.run(
            [sys.executable, str(self.bundle_dir / "run_hook.py"), "--data-dir", str(self.data_dir)],
            input="{not valid json",
            text=True,
            capture_output=True,
            cwd=str(self.bundle_dir),
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout), {})
        self.assertTrue((self.data_dir / "logs" / "hook-errors.log").is_file())

    def test_unified_default_data_dir_ignores_plugin_data_and_honors_override(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if k != "AGY_MEM_DATA_DIR"}
        clean_env["PLUGIN_DATA"] = str(Path(self._tmp.name) / "split-brain-plugin-data")
        expected_default = Path.home() / ".gemini" / "agy-mem"

        with mock.patch.dict(os.environ, clean_env, clear=True):
            self.assertEqual(hooks._resolve_default_data_dir(), expected_default)
            self.assertEqual(server._default_data_dir(), expected_default)
            self.assertEqual(cli._default_data_dir(), expected_default)

        custom_dir = str(Path(self._tmp.name) / "custom-agy-mem-data")
        with mock.patch.dict(os.environ, {**clean_env, "AGY_MEM_DATA_DIR": custom_dir}, clear=True):
            self.assertEqual(hooks._resolve_default_data_dir(), Path(custom_dir))
            self.assertEqual(server._default_data_dir(), Path(custom_dir))
            self.assertEqual(cli._default_data_dir(), Path(custom_dir))

    def test_install_script_dry_run_and_enable_into_custom_dir(self) -> None:
        target = Path(self._tmp.name) / "installed-agy-mem"
        custom_data = Path(self._tmp.name) / "custom-data"

        rc_dry = install_script.main(
            ["--plugin-dir", str(target), "--data-dir", str(custom_data), "--dry-run"]
        )
        self.assertEqual(rc_dry, 0)
        self.assertFalse(target.exists())

        rc_real = install_script.main(
            ["--plugin-dir", str(target), "--data-dir", str(custom_data), "--enable"]
        )
        self.assertEqual(rc_real, 0)
        self.assertTrue(target.is_dir())
        plugin_json = json.loads((target / "plugin.json").read_text(encoding="utf-8"))
        self.assertFalse(plugin_json["disabled"])
        self.assertTrue((target / "agy_mem" / "paths.py").is_file())
        self.assertTrue((target / "agy_mem" / "assets" / "app.html").is_file())


if __name__ == "__main__":
    unittest.main()
