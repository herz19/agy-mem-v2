"""Self-contained adapter bridging agy-mem MCP App tools to the embedded Switchboard engine."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from agy_mem.switchboard import orchestrator_core, switchboard_core

MAX_DECISION_LIMIT = 500
VALID_ACTIONS: frozenset[str] = frozenset({
    "activate",
    "deactivate",
    "install",
    "pin",
    "policy",
    "cleanup",
    "sync_catalog",
})


def resolve_gemini_root(override: str | Path | None = None) -> Path:
    """Resolve the Antigravity ~/.gemini root directory cleanly without hardcoded user names."""
    if override is not None:
        text = str(override).strip()
        if text:
            return Path(text).expanduser()
    env_root = os.environ.get("AGY_MEM_GEMINI_ROOT", "").strip()
    if env_root:
        return Path(env_root).expanduser()
    return Path.home() / ".gemini"


def get_status(gemini_root: Path, *, limit: int = 80) -> dict[str, Any]:
    """Return full Switchboard inventory, orchestrator summary, policy, and decision log."""
    lim = int(limit)
    if lim < 0 or lim > MAX_DECISION_LIMIT:
        raise ValueError(f"'limit' must be between 0 and {MAX_DECISION_LIMIT}")
    return orchestrator_core.get_orchestrator_status(gemini_root, limit=lim)


def get_details(gemini_root: Path, kind: str, item_id: str) -> dict[str, Any]:
    """Return Arabic guide, sub-items, and rule content preview for a single Switchboard card."""
    norm_kind = switchboard_core.validate_kind(str(kind or ""))
    norm_id = switchboard_core.validate_item_id(str(item_id or ""))
    return switchboard_core.get_item_details(gemini_root, norm_kind, norm_id)


def toggle_item(
    gemini_root: Path,
    kind: str,
    key: str,
    enable: bool,
    *,
    reason: str = "",
) -> dict[str, Any]:
    """Safely toggle a skill, plugin, MCP server, or standalone rule without editing config.json."""
    if not isinstance(enable, bool):
        raise ValueError("'enable' must be a boolean")

    norm_kind = switchboard_core.validate_kind(str(kind or ""))
    norm_key = switchboard_core.validate_item_id(str(key or ""))

    prev_card = switchboard_core.get_item_details(gemini_root, norm_kind, norm_key)
    was_enabled = bool(prev_card.get("enabled"))
    tokens_est = int(prev_card.get("tokens_est") or 0)
    title = str(prev_card.get("title") or norm_key)

    result = switchboard_core.toggle_item(gemini_root, norm_kind, norm_key, enable)
    now_enabled = bool(result.get("enabled"))
    tokens_delta = (tokens_est if now_enabled else -tokens_est) if now_enabled != was_enabled else 0
    skill_ref = norm_key if norm_kind == "skill" else f"{norm_kind}:{norm_key}"
    default_reason = (
        f"تبديل يدوي من لوحة agy-mem: تشغيل {title}"
        if enable
        else f"تبديل يدوي من لوحة agy-mem: إطفاء {title}"
    )
    custom_reason = reason.strip()

    if not result.get("blocked_by_override"):
        orchestrator_core.record_decision(
            gemini_root,
            actor="user",
            action="enable" if enable else "disable",
            skill=skill_ref,
            reason=custom_reason or default_reason,
            source="local",
            tokens_delta=tokens_delta,
            title=title,
        )

    orch = orchestrator_core.get_orchestrator_status(gemini_root)
    return {"result": result, "inventory": orch["inventory"], "orchestrator": orch}


def find_skills(
    gemini_root: Path,
    query: str,
    *,
    remote: bool = False,
    local_only: bool = False,
) -> dict[str, Any]:
    """Search local skills/plugins/MCPs/rules plus the offline skills.sh catalog index."""
    if not isinstance(query, str):
        raise ValueError("'query' must be a string")
    return orchestrator_core.find_skills_catalog(
        gemini_root,
        query,
        prefer_remote=bool(remote),
        local_only=bool(local_only),
    )


def run_action(
    gemini_root: Path,
    action: str,
    *,
    skill: str = "",
    package: str = "",
    reason: str = "",
    query: str = "",
    pinned: bool = False,
    auto_cleanup_enabled: bool = False,
    dry_run: bool = False,
    respect_policy: bool = False,
    session_id: str = "",
) -> dict[str, Any]:
    """Execute one Switchboard orchestrator action and return refreshed orchestrator state."""
    norm_action = str(action or "").strip().lower()
    if norm_action not in VALID_ACTIONS:
        raise ValueError(f"Unsupported action '{action}'. Expected one of: {', '.join(sorted(VALID_ACTIONS))}.")

    if norm_action == "activate":
        res = orchestrator_core.activate_skill(
            gemini_root,
            skill,
            reason=reason,
            query=query,
            source="local",
            session_id=session_id,
            actor="find-skills",
        )
    elif norm_action == "deactivate":
        res = orchestrator_core.deactivate_skill(
            gemini_root,
            skill,
            reason=reason,
            session_id=session_id,
            actor="orchestrator",
        )
    elif norm_action == "install":
        res = orchestrator_core.install_and_activate_skill(
            gemini_root,
            package or skill,
            reason=reason,
            query=query,
            session_id=session_id,
            actor="find-skills",
        )
    elif norm_action == "pin":
        res = orchestrator_core.set_skill_pin(
            gemini_root,
            skill,
            bool(pinned),
            reason=reason,
        )
    elif norm_action == "policy":
        res = orchestrator_core.update_policy(
            gemini_root,
            bool(auto_cleanup_enabled),
            reason=reason,
        )
    elif norm_action == "cleanup":
        res = orchestrator_core.cleanup_unused_session_skills(
            gemini_root,
            session_id=session_id,
            dry_run=bool(dry_run),
            respect_policy=bool(respect_policy),
        )
    else:
        res = orchestrator_core.sync_skills_catalog_index(gemini_root, actor="user")

    orch = orchestrator_core.get_orchestrator_status(gemini_root)
    return {"action": norm_action, "result": res, "orchestrator": orch}
