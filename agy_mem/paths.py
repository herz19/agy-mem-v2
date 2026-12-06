"""Portable persistent data-directory resolution for agy-mem."""
from __future__ import annotations

import os
from pathlib import Path


def resolve_data_dir(explicit: str | Path | None = None) -> Path:
    """Resolve the persistent agy-mem data directory across MCP, hooks, and CLI.

    Precedence:
    1. Explicit non-empty ``--data-dir`` / argument override
    2. ``AGY_MEM_DATA_DIR`` environment variable
    3. ``~/.gemini/agy-mem`` (user-home default, ignoring ``PLUGIN_DATA`` to
       prevent split-brain storage when MCP and hooks receive different env vars)
    """
    if explicit is not None:
        raw = str(explicit).strip()
        if raw:
            return Path(raw).expanduser()
    env_override = os.environ.get("AGY_MEM_DATA_DIR", "").strip()
    if env_override:
        return Path(env_override).expanduser()
    return Path.home() / ".gemini" / "agy-mem"
