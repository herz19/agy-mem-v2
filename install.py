"""Cross-platform isolated installer for the agy-mem Antigravity plugin."""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from agy_mem.cli import main as cli_main
from agy_mem.paths import resolve_data_dir


def default_plugin_dir() -> Path:
    """Return the default Antigravity plugins destination for agy-mem."""
    return Path.home() / ".gemini" / "config" / "plugins" / "agy-mem"


def _set_plugin_enabled(plugin_dir: Path, enabled: bool) -> None:
    manifest_path = plugin_dir / "plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid plugin.json structure")
    data["disabled"] = not enabled
    manifest_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _swap_directory(staged_dir: Path, target_dir: Path) -> None:
    backup_dir: Path | None = None
    if target_dir.exists():
        backup_dir = target_dir.parent / f".agy-mem-backup-{os.getpid()}"
        if backup_dir.exists():
            shutil.rmtree(backup_dir)
        os.replace(target_dir, backup_dir)
    try:
        os.replace(staged_dir, target_dir)
    except OSError:
        if backup_dir is not None and backup_dir.exists() and not target_dir.exists():
            os.replace(backup_dir, target_dir)
        raise
    if backup_dir is not None and backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)


def install_plugin(
    *,
    plugin_dir: Path,
    data_dir: Path,
    enable: bool = False,
    dry_run: bool = False,
    skip_dep_check: bool = False,
) -> dict[str, Any]:
    """Package and install agy-mem into plugin_dir atomically."""
    if sys.version_info < (3, 10):
        raise RuntimeError(f"Python 3.10+ is required (found {sys.version.split()[0]})")

    mcp_installed = importlib.util.find_spec("mcp") is not None
    if not mcp_installed and not skip_dep_check:
        raise RuntimeError("Missing required dependency 'mcp>=2.0.0'. Run: pip install -r requirements.txt")

    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "installed_plugin_dir": str(plugin_dir),
            "data_dir": str(data_dir),
            "enabled": bool(enable),
            "mcp_installed": mcp_installed,
            "files_count": 0,
        }

    plugin_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp_parent = Path(tempfile.mkdtemp(prefix=".agy-mem-stage-", dir=str(plugin_dir.parent)))
    staged_dir = tmp_parent / "agy-mem"
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli_main(["package-plugin", "--out", str(staged_dir)])
        if rc != 0:
            raise RuntimeError(f"package-plugin failed with exit code {rc}")
        _set_plugin_enabled(staged_dir, enable)
        files_count = sum(1 for item in staged_dir.rglob("*") if item.is_file())
        _swap_directory(staged_dir, plugin_dir)
    finally:
        if tmp_parent.exists():
            shutil.rmtree(tmp_parent, ignore_errors=True)

    return {
        "ok": True,
        "dry_run": False,
        "installed_plugin_dir": str(plugin_dir),
        "data_dir": str(data_dir),
        "enabled": bool(enable),
        "mcp_installed": mcp_installed,
        "files_count": files_count,
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for installing agy-mem onto a new machine."""
    parser = argparse.ArgumentParser(description="Install the agy-mem Antigravity plugin")
    parser.add_argument(
        "--plugin-dir",
        default="",
        help="Target Antigravity plugin directory (defaults to ~/.gemini/config/plugins/agy-mem)",
    )
    parser.add_argument(
        "--data-dir",
        default="",
        help="Persistent agy-mem data directory (defaults to AGY_MEM_DATA_DIR or ~/.gemini/agy-mem)",
    )
    parser.add_argument(
        "--enable",
        action="store_true",
        help="Set disabled=false in installed plugin.json (default leaves disabled=true)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate environment and print install summary without modifying files",
    )
    parser.add_argument(
        "--skip-dep-check",
        action="store_true",
        help="Allow install check even if 'mcp' package is not yet installed",
    )
    args = parser.parse_args(argv)

    plugin_dir = Path(args.plugin_dir).expanduser() if args.plugin_dir.strip() else default_plugin_dir()
    data_dir = resolve_data_dir(args.data_dir)
    try:
        report = install_plugin(
            plugin_dir=plugin_dir,
            data_dir=data_dir,
            enable=bool(args.enable),
            dry_run=bool(args.dry_run),
            skip_dep_check=bool(args.skip_dep_check),
        )
    except (RuntimeError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
