"""Backend skill orchestrator engine, strict protection policy, and audit trail."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable

from agy_mem.switchboard import guides_data, switchboard_core

PROTECTED_SKILLS: frozenset[str] = frozenset({
    "ponytail-pruner",
    "senior-audit",
    "quick-arena",
    "arena",
    "graphify",
    "headroom",
    "task-observer",
    "claude-mem",
    "find-skills",
    "skill-orchestrator",
    "agy-mem",
})

KNOWN_PROTECTED_PLUGINS: frozenset[str] = frozenset({
    "github-private-only",
    "mistake-guard",
    "claude-mem",
    "chrome-devtools-plugin",
    "gsheets",
    "ruflo-pack",
    "agent-skills",
})

INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "skill:arena": ("تحكيم", "بطولة", "مقارنة", "عطل معقد", "معماري", "خيارات", "arena", "architecture", "tradeoff"),
    "skill:senior-audit": ("تدقيق", "جودة", "اختبار", "أمان", "فحص كود", "tdd", "audit", "security", "review"),
    "skill:ponytail-pruner": ("اختصار", "توكن", "ملف كبير", "فروقات", "diff", "tokens", "prune"),
    "skill:graphify": ("خريطة", "علاقات", "هيكلة", "رسم بياني", "graph", "mermaid", "codebase"),
    "skill:claude-mem": ("ذاكرة", "تذكر", "سابق", "قرارات", "memory", "recall", "history"),
    "mcp:claude-mem": ("ذاكرة", "حفظ ذاكرة", "memory", "mcp"),
    "plugin:mistake-guard": ("أخطاء", "مراجعة أسبوعية", "تقييم", "ميزانية الأخطاء", "mistake", "weekly", "budget"),
    "plugin:github-private-only": ("خصوصية", "جيت هب", "مستودع خاص", "github", "private", "push"),
    "mcp:markitdown": ("تحويل", "يوتيوب", "ملف", "رابط", "markdown", "convert", "youtube", "pdf"),
    "skill:gas-sheets-engineering": ("شيت", "جوجل شيت", "اكسل", "فورم", "واتساب", "apps script", "gas", "sheets", "boq"),
    "skill:device-net-ops": ("ويندوز", "اندرويد", "راوتر", "شبكة", "صوت", "بلوتوث", "router", "adb", "windows"),
    "skill:humanizer": ("صياغة", "كتابة", "نص", "طبيعي", "تقرير", "humanizer", "writing", "prose"),
    "plugin:agent-skills": ("هندسة برمجيات", "تطوير", "مواصفة", "spec", "ship", "review"),
    "rule:global-agents": ("قاعدة", "قواعد", "always_on", "agents.md", "global", "rules"),
    "rule:graphify": ("قاعدة", "قواعد", "خريطة", "رسم بياني", "graphify", "rules", "always_on"),
    "rule:ponytail": ("قاعدة", "قواعد", "اختصار", "فروقات", "ponytail", "diff", "rules", "always_on"),
    "rule:senior-skills": ("قاعدة", "قواعد", "تدقيق", "معايير", "senior", "tdd", "rules", "always_on"),
    "rule:quick-arena": ("قاعدة", "قواعد", "تحكيم", "arena", "rules", "always_on"),
    "rule:private-repos": ("قاعدة", "قواعد", "خصوصية", "github", "private", "rules", "always_on"),
    "rule:skill-orchestrator": ("قاعدة", "قواعد", "منسق", "orchestrator", "rules", "always_on"),
    "rule:task-observer": ("قاعدة", "قواعد", "أخطاء", "مراقب", "observer", "rules", "always_on"),
    "rule:headroom": ("قاعدة", "قواعد", "ضغط", "توكن", "headroom", "rules", "always_on"),
    "rule:mistake-guard--AGENTS": ("قاعدة", "قواعد", "أخطاء", "حواجز", "mistake-guard", "rules", "always_on"),
    "rule:github-private-only--AGENTS": ("قاعدة", "قواعد", "خصوصية", "github", "private", "rules", "always_on"),
}

VALID_ACTORS: frozenset[str] = frozenset({"find-skills", "orchestrator", "session-cleanup", "user"})
VALID_ACTIONS: frozenset[str] = frozenset({
    "enable",
    "disable",
    "install",
    "keep_active",
    "cleanup_disable",
    "pin",
    "unpin",
    "policy",
    "sync_catalog",
})
VALID_SOURCES: frozenset[str] = frozenset({"local", "skills.sh", "policy"})

MAX_LOG_ENTRIES = 500
FIND_TIMEOUT_SECONDS = 15
INSTALL_TIMEOUT_SECONDS = 90
CATALOG_FETCH_TIMEOUT_SECONDS = 20
CATALOG_DEFAULT_LIMIT = 25
CATALOG_API_BASE = "https://skills.sh"

STATE_FILENAME = "skill_orchestrator_state.json"
LOG_FILENAME = "skill_orchestrator_log.jsonl"
CATALOG_INDEX_FILENAME = "skills_catalog_index.json"

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07]*\x07")
SAFE_QUERY_RE = re.compile(r"^[A-Za-z0-9\u0600-\u06FF][A-Za-z0-9\u0600-\u06FF\s._/@:+-]{0,99}$")
PACKAGE_SPEC_RE = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}@[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"
)
REMOTE_ENTRY_RE = re.compile(
    r"^([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?@[A-Za-z0-9_.:-]+)(?:\s+([0-9.,]+[KMBkmb]?)\s+installs?)?\s*$"
)
REMOTE_URL_RE = re.compile(r"https?://\S+")
SITEMAP_LOC_RE = re.compile(r"<loc>([^<]+)</loc>")

_IO_LOCK = threading.RLock()
_CATALOG_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}


def _utc_iso(ts: float | None = None) -> str:
    """Format a UTC timestamp as ISO-8601 Z string."""
    val = time.time() if ts is None else ts
    return datetime.datetime.fromtimestamp(val, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _state_path(gemini_root: Path) -> Path:
    return gemini_root / "config" / STATE_FILENAME


def _log_path(gemini_root: Path) -> Path:
    return gemini_root / "config" / LOG_FILENAME


def _catalog_index_path(gemini_root: Path) -> Path:
    return gemini_root / "config" / CATALOG_INDEX_FILENAME


def _format_installs_compact(count: int) -> str:
    """Format integer install count cleanly (matching skills CLI style)."""
    if count <= 0:
        return ""
    if count >= 1_000_000:
        return f"{count / 1_000_000:.1f}".rstrip("0").rstrip(".") + "M"
    if count >= 1_000:
        return f"{count / 1_000:.1f}".rstrip("0").rstrip(".") + "K"
    return str(count)


def _default_http_fetch(url: str) -> str:
    """Fetch UTF-8 text from an allowed skills.sh HTTPS endpoint with explicit timeout."""
    if not url.startswith(("https://skills.sh/", "https://www.skills.sh/")):
        raise ValueError(f"Disallowed catalog URL: {url!r}")
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Antigravity-SkillSwitchboard/1.0"},
    )
    with urllib.request.urlopen(req, timeout=CATALOG_FETCH_TIMEOUT_SECONDS) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _load_catalog_index(gemini_root: Path) -> dict[str, Any] | None:
    """Load the local skills.sh names-only catalog index with mtime/size memory caching."""
    path = _catalog_index_path(gemini_root)
    if not path.is_file():
        return None
    try:
        st = path.stat()
    except OSError:
        return None

    cache_key = str(path.resolve())
    sig = (st.st_mtime_ns, st.st_size)
    with _IO_LOCK:
        cached = _CATALOG_CACHE.get(cache_key)
        if cached is not None and cached[0] == sig:
            return cached[1]
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            sys.stderr.write(f"Warning: failed reading catalog index {path}: {exc}\n")
            return None
        if not isinstance(raw, dict) or not isinstance(raw.get("skills"), list):
            return None
        _CATALOG_CACHE[cache_key] = (sig, raw)
        return raw


def get_catalog_index_info(gemini_root: Path) -> dict[str, Any]:
    """Return lightweight metadata about the local skills.sh names index."""
    path = _catalog_index_path(gemini_root)
    data = _load_catalog_index(gemini_root)
    if not data:
        return {
            "exists": False,
            "path": str(path),
            "total_skills": 0,
            "ranked_skills": 0,
            "updated_at": None,
            "size_bytes": 0,
        }
    try:
        size_bytes = path.stat().st_size
    except OSError:
        size_bytes = 0
    return {
        "exists": True,
        "path": str(path),
        "total_skills": int(data.get("total_skills") or len(data.get("skills") or [])),
        "ranked_skills": int(data.get("ranked_skills") or 0),
        "updated_at": data.get("updated_at"),
        "size_bytes": size_bytes,
    }


def _parse_sitemap_skill_entries(xml_text: str) -> list[tuple[str, str]]:
    """Extract (owner/repo, skill_id) pairs from a skills.sh sitemap XML body."""
    pairs: list[tuple[str, str]] = []
    for raw_url in SITEMAP_LOC_RE.findall(xml_text or ""):
        url = raw_url.strip()
        if "skills.sh/" not in url:
            continue
        rel = url.split("skills.sh/", 1)[1].strip("/")
        parts = [p for p in rel.split("/") if p]
        if len(parts) == 3:
            source = f"{parts[0]}/{parts[1]}"
            skill_id = parts[2]
            pairs.append((source, skill_id))
    return pairs


def sync_skills_catalog_index(
    gemini_root: Path,
    *,
    fetcher: Callable[[str], str] | None = None,
    max_leaderboard_pages: int = 25,
    include_sitemaps: bool = True,
    max_workers: int = 4,
    actor: str = "user",
) -> dict[str, Any]:
    """Download a lightweight names-only index from skills.sh for instant local search."""
    fetch = fetcher or _default_http_fetch
    entries: dict[tuple[str, str], tuple[int, int]] = {}
    errors: list[str] = []
    ranked_count = 0
    sitemaps_fetched = 0

    def _ingest_leaderboard_page(payload: dict[str, Any]) -> int:
        added = 0
        for row in payload.get("skills") or []:
            if not isinstance(row, dict):
                continue
            source = str(row.get("source") or "").strip()
            skill_id = str(row.get("skillId") or row.get("name") or "").strip()
            if not source or not skill_id:
                continue
            installs = int(row.get("installs") or 0)
            is_official = 1 if row.get("isOfficial") else 0
            key = (source, skill_id)
            prev = entries.get(key)
            if prev is None or installs > prev[0]:
                entries[key] = (installs, max(is_official, prev[1] if prev else 0))
            added += 1
        return added

    # 1. Fetch ranked skills from skills.sh all-time leaderboard (paginated JSON)
    first_page_data: dict[str, Any] = {}
    try:
        first_raw = fetch(f"{CATALOG_API_BASE}/api/skills/all-time/0")
        first_page_data = json.loads(first_raw)
        if isinstance(first_page_data, dict):
            _ingest_leaderboard_page(first_page_data)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        errors.append(f"leaderboard page 0: {exc}")

    page_size = len(first_page_data.get("skills") or []) if isinstance(first_page_data, dict) else 0
    total_ranked = int(first_page_data.get("total") or 0) if isinstance(first_page_data, dict) else 0
    has_more = bool(first_page_data.get("hasMore")) if isinstance(first_page_data, dict) else False

    if has_more and page_size > 0 and max_leaderboard_pages > 1:
        est_pages = math.ceil(total_ranked / page_size) if total_ranked > 0 else max_leaderboard_pages
        target_pages = min(max_leaderboard_pages, max(1, est_pages))
        urls = [f"{CATALOG_API_BASE}/api/skills/all-time/{page}" for page in range(1, target_pages)]
        with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(urls)))) as pool:
            fut_map = {pool.submit(fetch, u): u for u in urls}
            for fut in as_completed(fut_map):
                url = fut_map[fut]
                try:
                    page_obj = json.loads(fut.result())
                    if isinstance(page_obj, dict):
                        _ingest_leaderboard_page(page_obj)
                except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
                    errors.append(f"{url}: {exc}")

    ranked_count = len(entries)

    # 2. Merge full skill names from skills.sh sitemaps (names + repo paths only)
    if include_sitemaps:
        sitemap_urls: list[str] = []
        try:
            index_xml = fetch(f"{CATALOG_API_BASE}/sitemap.xml")
            for loc in SITEMAP_LOC_RE.findall(index_xml or ""):
                clean_loc = loc.strip()
                if "sitemap-skills-" in clean_loc and clean_loc.endswith(".xml"):
                    sitemap_urls.append(clean_loc)
        except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
            errors.append(f"sitemap index: {exc}")

        if sitemap_urls:
            with ThreadPoolExecutor(max_workers=max(1, min(max_workers, len(sitemap_urls)))) as pool:
                fut_map = {pool.submit(fetch, u): u for u in sitemap_urls}
                for fut in as_completed(fut_map):
                    url = fut_map[fut]
                    try:
                        xml_body = fut.result()
                        sitemaps_fetched += 1
                        for source, skill_id in _parse_sitemap_skill_entries(xml_body):
                            entries.setdefault((source, skill_id), (0, 0))
                    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
                        errors.append(f"{url}: {exc}")

    if not entries:
        detail = "; ".join(errors[:3]) or "empty response"
        raise RuntimeError(f"Failed to download skills.sh catalog index: {detail}")

    sorted_rows = sorted(
        (
            [source, skill_id, installs, is_official]
            for (source, skill_id), (installs, is_official) in entries.items()
        ),
        key=lambda r: (-r[2], -r[3], r[1].lower(), r[0].lower()),
    )

    updated_at = _utc_iso()
    payload = {
        "version": 1,
        "source": "skills.sh",
        "updated_at": updated_at,
        "total_skills": len(sorted_rows),
        "ranked_skills": ranked_count,
        "sitemaps_fetched": sitemaps_fetched,
        "skills": sorted_rows,
    }
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    index_path = _catalog_index_path(gemini_root)
    with _IO_LOCK:
        _atomic_write_text(index_path, encoded)
        _CATALOG_CACHE.pop(str(index_path.resolve()), None)

    size_bytes = index_path.stat().st_size if index_path.is_file() else len(encoded.encode("utf-8"))
    record_decision(
        gemini_root,
        actor=actor if actor in VALID_ACTORS else "user",
        action="sync_catalog",
        skill="skills-catalog",
        title="فهرس أسماء مهارات skills.sh المحلي",
        reason=(
            f"تم تحديث فهرس أسماء مهارات Find-Skills محلياً: {len(sorted_rows):,} مهارة "
            f"({ranked_count:,} بإحصاءات التثبيت · {size_bytes / 1024:.0f} KB)"
        ),
        source="skills.sh",
    )
    return {
        "path": str(index_path),
        "total_skills": len(sorted_rows),
        "ranked_skills": ranked_count,
        "sitemaps_fetched": sitemaps_fetched,
        "updated_at": updated_at,
        "size_bytes": size_bytes,
        "warnings": errors[:5],
    }


def _search_catalog_index(
    index_data: dict[str, Any],
    query: str,
    limit: int = CATALOG_DEFAULT_LIMIT,
) -> list[dict[str, Any]]:
    """Fast local tokenized search over the downloaded skills.sh names-only index."""
    q_lower = query.strip().lower()
    terms = [t for t in re.split(r"[\s/_@+-]+", q_lower) if t]
    scored: list[tuple[int, int, str, str, int]] = []

    for row in index_data.get("skills") or []:
        if not isinstance(row, list) or len(row) < 2:
            continue
        source = str(row[0])
        skill_id = str(row[1])
        installs = int(row[2]) if len(row) > 2 else 0
        is_official = int(row[3]) if len(row) > 3 else 0

        skill_l = skill_id.lower()
        source_l = source.lower()
        full_l = f"{source_l}/{skill_l}"

        score = 0
        if q_lower == f"{source_l}@{skill_l}" or q_lower == full_l:
            score += 240
        elif q_lower == skill_l:
            score += 150
        elif skill_l.startswith(q_lower):
            score += 120
        elif q_lower in skill_l:
            score += 95
        elif q_lower in source_l:
            score += 45

        if terms:
            in_skill = sum(1 for t in terms if t in skill_l)
            in_full = sum(1 for t in terms if t in full_l)
            if in_full == len(terms):
                score += 80 + in_skill * 20
            elif len(terms) >= 2 and in_full >= max(1, len(terms) - 1):
                score += in_full * 20 + in_skill * 10
            elif score == 0:
                continue
        elif score == 0:
            continue

        if score <= 0:
            continue

        pop_bonus = min(90, int(math.log10(installs + 1) * 14)) if installs > 0 else 0
        score += pop_bonus + (12 if is_official else 0)
        scored.append((score, installs, source, skill_id, is_official))

    scored.sort(key=lambda item: (-item[0], -item[1], item[3].lower(), item[2].lower()))
    results: list[dict[str, Any]] = []
    for _, installs, source, skill_id, is_official in scored[: max(1, limit)]:
        results.append({
            "pkg": f"{source}@{skill_id}",
            "skill": skill_id,
            "source": source,
            "installs": _format_installs_compact(installs),
            "installs_num": installs,
            "is_official": bool(is_official),
            "url": f"{CATALOG_API_BASE}/{source}/{skill_id}",
            "from_local_index": True,
        })
    return results


def _default_state() -> dict[str, Any]:
    return {
        "auto_cleanup_enabled": True,
        "pinned_skills": [],
        "session_used_skills": [],
        "last_cleanup_at": None,
    }


def _normalize_state(raw: Any) -> dict[str, Any]:
    """Validate and normalize orchestrator state dictionary."""
    if not isinstance(raw, dict):
        return _default_state()
    auto_cleanup = raw.get("auto_cleanup_enabled")
    pinned_raw = raw.get("pinned_skills")
    used_raw = raw.get("session_used_skills")
    last_cleanup = raw.get("last_cleanup_at")

    pinned: list[str] = []
    if isinstance(pinned_raw, list):
        seen_p: set[str] = set()
        for item in pinned_raw:
            if isinstance(item, str) and item.strip() and item not in seen_p and item not in PROTECTED_SKILLS:
                seen_p.add(item)
                pinned.append(item)
        pinned.sort()

    used: list[str] = []
    if isinstance(used_raw, list):
        seen_u: set[str] = set()
        for item in used_raw:
            if isinstance(item, str) and item.strip() and item not in seen_u:
                seen_u.add(item)
                used.append(item)

    return {
        "auto_cleanup_enabled": True if not isinstance(auto_cleanup, bool) else auto_cleanup,
        "pinned_skills": pinned,
        "session_used_skills": used,
        "last_cleanup_at": last_cleanup if isinstance(last_cleanup, str) and last_cleanup else None,
    }


def _atomic_write_text(path: Path, content: str) -> None:
    """Atomically write UTF-8 text to disk using temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_path, path)
    except OSError:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def load_state(gemini_root: Path) -> dict[str, Any]:
    """Read orchestrator state from disk, backing up corrupt files cleanly."""
    path = _state_path(gemini_root)
    with _IO_LOCK:
        if not path.is_file():
            return _default_state()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            backup = path.with_suffix(f".corrupt.{int(time.time())}.json")
            try:
                shutil.copy2(path, backup)
            except OSError as copy_err:
                sys.stderr.write(f"Warning: failed backing up corrupt state {path}: {copy_err}\n")
            return _default_state()
        return _normalize_state(data)


def save_state(gemini_root: Path, state: dict[str, Any]) -> dict[str, Any]:
    """Normalize and atomically persist orchestrator state."""
    clean = _normalize_state(state)
    with _IO_LOCK:
        _atomic_write_text(_state_path(gemini_root), json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
    return clean


def _read_decisions(gemini_root: Path) -> list[dict[str, Any]]:
    """Read decision audit entries from JSONL log (oldest first)."""
    path = _log_path(gemini_root)
    with _IO_LOCK:
        if not path.is_file():
            return []
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
    entries: list[dict[str, Any]] = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            entries.append(obj)
    return entries


def _resolve_display_title(skill: str, title: str | None = None) -> str:
    """Resolve user-friendly Arabic title for a skill, plugin, MCP server, or policy item."""
    if title is not None and str(title).strip():
        return str(title).strip()
    if skill in {"policy", "auto_cleanup_enabled"}:
        return "سياسة التنظيف التلقائي بعد الجلسة"
    bare = skill.split(":", 1)[1] if ":" in skill else skill
    if skill.startswith("mcp:"):
        return switchboard_core.MCP_ARABIC_TITLES.get(bare, (f"خادم MCP: {bare}", ""))[0]
    if skill.startswith("rule:"):
        return switchboard_core.RULE_ARABIC_TITLES.get(bare, (f"قاعدة دائمة: {bare}", ""))[0]
    if bare in switchboard_core.ARABIC_TITLES:
        return switchboard_core.ARABIC_TITLES[bare][0]
    if bare in switchboard_core.MCP_ARABIC_TITLES:
        return switchboard_core.MCP_ARABIC_TITLES[bare][0]
    return bare


def _skill_dir_exists(gemini_root: Path, key: str) -> bool:
    """Check whether a standalone skill exists in active or disabled shelf."""
    return (gemini_root / "config" / "skills" / key).is_dir() or (
        gemini_root / "config" / "skills_disabled" / key
    ).is_dir()


def _plugin_dir_exists(gemini_root: Path, key: str) -> bool:
    """Check whether a plugin directory exists in active or disabled shelf."""
    return (gemini_root / "config" / "plugins" / key).is_dir() or (
        gemini_root / "config" / "plugins_disabled" / key
    ).is_dir()


def _mcp_server_names(gemini_root: Path) -> set[str]:
    """Collect active and disabled MCP server names configured under gemini_root."""
    names: set[str] = set()
    for rel in ("mcp_config.json", "mcp_config_disabled.json"):
        cfg = gemini_root / "config" / rel
        if not cfg.is_file():
            continue
        try:
            doc = json.loads(cfg.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        servers = doc.get("mcpServers") if isinstance(doc, dict) else None
        if isinstance(servers, dict):
            names.update(k for k in servers if isinstance(k, str))
    return names


def _parse_target_key(raw_key: str) -> tuple[str | None, str]:
    """Validate and split optional kind prefix ('skill:'/'plugin:'/'mcp:'/'builtin:') from identifier."""
    if not isinstance(raw_key, str) or not raw_key.strip():
        raise ValueError(f"Invalid skill identifier: {raw_key!r}")
    text = raw_key.strip()
    if ".." in text or "/" in text or "\\" in text:
        raise ValueError(f"Invalid skill identifier: {raw_key!r}")
    if ":" in text:
        prefix, bare = text.split(":", 1)
        if prefix not in {"skill", "plugin", "mcp", "builtin", "rule"}:
            raise ValueError(f"Unsupported identifier prefix: {prefix!r}")
        switchboard_core.validate_item_id(bare)
        return prefix, bare
    switchboard_core.validate_item_id(text)
    return None, text


def is_skill_protected(
    gemini_root: Path,
    skill_key: str,
    state: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Return (is_protected, arabic_reason) enforcing strict core/plugin/MCP/rule/builtin/pin policy."""
    prefix, bare = _parse_target_key(skill_key)

    if prefix == "plugin":
        return True, "الإضافات والحزم (Plugins) محمية ولا يعطّلها المنسّق التلقائي"
    if prefix == "mcp":
        return True, "خوادم MCP محمية ولا يعطّلها المنسّق التلقائي"
    if prefix == "rule":
        return True, "القواعد الدائمة (Rules) محمية ولا يعطّلها المنسّق التلقائي — التحكم يدوي من اللوحة فقط"
    if prefix == "builtin" or bare == "builtin-pack":
        return True, "المهارات المدمجة بالنظام (builtin-pack) محمية دائماً"

    if bare in PROTECTED_SKILLS:
        return True, f"مهارة نواة محمية دائماً ({bare}) — لا يعطّلها التنظيف التلقائي"

    effective_state = _normalize_state(state) if state is not None else load_state(gemini_root)
    if bare in set(effective_state["pinned_skills"]):
        return True, f"مهارة مثبّتة من قِبل المستخدم ({bare}) — محمية من التنظيف التلقائي"

    if prefix == "skill":
        return False, ""

    # Bare identifier without prefix: protect known/installed plugins and MCP servers
    # whenever they are not an independent standalone skill directory.
    has_standalone_skill = _skill_dir_exists(gemini_root, bare)
    if not has_standalone_skill:
        if bare in KNOWN_PROTECTED_PLUGINS or _plugin_dir_exists(gemini_root, bare):
            return True, f"الإضافة ({bare}) محمية ولا يعطّلها المنسّق التلقائي"
        if bare in _mcp_server_names(gemini_root):
            return True, f"خادم MCP ({bare}) محمي ولا يعطّله المنسّق التلقائي"

    return False, ""


def record_decision(
    gemini_root: Path,
    *,
    actor: str,
    action: str,
    skill: str,
    reason: str,
    source: str = "local",
    query: str = "",
    session_id: str = "",
    tokens_delta: int = 0,
    title: str | None = None,
) -> dict[str, Any]:
    """Append a structured decision entry to the JSONL audit log (retaining latest 500)."""
    if actor not in VALID_ACTORS:
        raise ValueError(f"Unsupported actor: {actor!r}")
    if action not in VALID_ACTIONS:
        raise ValueError(f"Unsupported action: {action!r}")
    if source not in VALID_SOURCES:
        raise ValueError(f"Unsupported source: {source!r}")
    if not isinstance(skill, str) or not skill.strip():
        raise ValueError("skill must be a non-empty string")
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        raise ValueError("reason must be a non-empty string")

    ts = round(time.time(), 3)
    entry: dict[str, Any] = {
        "id": f"dec-{int(ts * 1000)}-{uuid.uuid4().hex[:8]}",
        "ts": ts,
        "iso_time": _utc_iso(ts),
        "actor": actor,
        "action": action,
        "skill": skill.strip(),
        "title": _resolve_display_title(skill.strip(), title),
        "source": source,
        "reason": clean_reason,
        "query": str(query or "").strip(),
        "session_id": str(session_id or "").strip(),
        "tokens_delta": int(tokens_delta),
    }

    with _IO_LOCK:
        existing = _read_decisions(gemini_root)
        existing.append(entry)
        trimmed = existing[-MAX_LOG_ENTRIES:]
        payload = "\n".join(json.dumps(row, ensure_ascii=False) for row in trimmed) + "\n"
        _atomic_write_text(_log_path(gemini_root), payload)
    return entry


def get_orchestrator_status(gemini_root: Path, limit: int = 80) -> dict[str, Any]:
    """Return full orchestrator status, protected vs managed partition, summary, and decisions."""
    inventory = switchboard_core.build_inventory(gemini_root)
    state = load_state(gemini_root)
    all_decisions = _read_decisions(gemini_root)
    newest_first = list(reversed(all_decisions))

    last_by_skill: dict[str, dict[str, Any]] = {}
    for dec in newest_first:
        skey = str(dec.get("skill") or "")
        bare_skey = skey.split(":", 1)[1] if ":" in skey else skey
        if skey and skey not in last_by_skill:
            last_by_skill[skey] = dec
        if bare_skey and bare_skey not in last_by_skill:
            last_by_skill[bare_skey] = dec

    pinned_set = set(state["pinned_skills"])
    used_set = set(state["session_used_skills"])

    protected_items: list[dict[str, Any]] = []
    managed_skills: list[dict[str, Any]] = []

    for card in inventory["items"]:
        kind = card.get("kind")
        key = str(card.get("key") or "")
        if kind != "skill" or key in PROTECTED_SKILLS:
            _, prot_reason = is_skill_protected(gemini_root, str(card.get("id") or key), state)
            item_copy = dict(card)
            item_copy["is_protected"] = True
            item_copy["protection_reason"] = prot_reason
            protected_items.append(item_copy)
            continue

        is_used = key in used_set
        is_pinned = key in pinned_set
        last_dec = last_by_skill.get(key)
        managed_copy = dict(card)
        managed_copy["is_protected"] = False
        managed_copy["is_used_in_session"] = is_used
        managed_copy["is_pinned"] = is_pinned
        managed_copy["will_cleanup"] = bool(card.get("enabled") and not is_pinned and not is_used)
        managed_copy["last_reason"] = str(last_dec.get("reason") or "") if last_dec else ""
        managed_copy["last_action"] = str(last_dec.get("action") or "") if last_dec else ""
        managed_copy["last_ts"] = float(last_dec.get("ts") or 0.0) if last_dec else 0.0
        managed_copy["last_iso_time"] = last_dec.get("iso_time") if last_dec else None
        managed_skills.append(managed_copy)

    managed_skills.sort(
        key=lambda x: (
            not x["enabled"],
            not x["is_used_in_session"],
            not x["is_pinned"],
            str(x["key"]).lower(),
        )
    )

    managed_active = sum(1 for x in managed_skills if x["enabled"])
    managed_disabled = len(managed_skills) - managed_active
    pending_cleanup = [x for x in managed_skills if x["will_cleanup"]]
    pending_cleanup_tokens = sum(int(x.get("tokens_est") or 0) for x in pending_cleanup)

    safe_limit = max(0, int(limit))
    policy_out = dict(state)
    policy_out["protected_skills"] = sorted(PROTECTED_SKILLS)

    return {
        "policy": policy_out,
        "catalog_index": get_catalog_index_info(gemini_root),
        "summary": {
            "protected_count": len(protected_items),
            "managed_total": len(managed_skills),
            "managed_active": managed_active,
            "managed_disabled": managed_disabled,
            "used_this_session": len(state["session_used_skills"]),
            "pending_cleanup_count": len(pending_cleanup),
            "pending_cleanup_tokens": pending_cleanup_tokens,
            "total_decisions": len(all_decisions),
        },
        "protected_items": protected_items,
        "managed_skills": managed_skills,
        "decisions": newest_first[:safe_limit],
        "inventory": inventory,
    }


def activate_skill(
    gemini_root: Path,
    skill_key: str,
    reason: str = "",
    query: str = "",
    source: str = "local",
    session_id: str = "",
    actor: str = "find-skills",
) -> dict[str, Any]:
    """Enable/use a local skill (secondary or core) or plugin (never disabling protected items) and log the reason."""
    prefix, bare = _parse_target_key(skill_key)
    if prefix is not None and prefix not in {"skill", "plugin"}:
        raise ValueError(f"activate_skill only operates on skills or plugins, got: {skill_key!r}")

    is_plugin = prefix == "plugin" or (
        prefix is None and not _skill_dir_exists(gemini_root, bare) and _plugin_dir_exists(gemini_root, bare)
    )
    target_kind = "plugin" if is_plugin else "skill"

    if is_plugin:
        if not _plugin_dir_exists(gemini_root, bare):
            raise FileNotFoundError(f"Plugin not found: {bare}")
        before_card = switchboard_core.get_item_details(gemini_root, "plugin", bare)
        was_enabled = bool(before_card.get("enabled"))
    else:
        active_dir = gemini_root / "config" / "skills" / bare
        disabled_dir = gemini_root / "config" / "skills_disabled" / bare
        if not active_dir.is_dir() and not disabled_dir.is_dir():
            raise FileNotFoundError(f"Skill not found: {bare}")
        was_enabled = active_dir.is_dir()

    clean_query = str(query or "").strip()
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        clean_reason = (
            f"تفعيل المهارة استجابة لبحث: {clean_query}"
            if clean_query
            else "تفعيل المهارة عبر منسّق المهارات (Find-Skills)"
        )

    if not was_enabled:
        switchboard_core.toggle_item(gemini_root, target_kind, bare, True)

    card = switchboard_core.get_item_details(gemini_root, target_kind, bare)
    tokens_est = int(card.get("tokens_est") or 0)
    action = "keep_active" if was_enabled else "enable"
    tokens_delta = 0 if was_enabled else tokens_est
    logged_skill = f"plugin:{bare}" if is_plugin else bare

    if not is_plugin:
        with _IO_LOCK:
            state = load_state(gemini_root)
            if bare not in state["session_used_skills"]:
                state["session_used_skills"].append(bare)
                save_state(gemini_root, state)

    decision = record_decision(
        gemini_root,
        actor=actor,
        action=action,
        skill=logged_skill,
        reason=clean_reason,
        source=source,
        query=clean_query,
        session_id=session_id,
        tokens_delta=tokens_delta,
        title=str(card.get("title") or bare),
    )
    return {
        "skill": bare,
        "kind": target_kind,
        "title": str(card.get("title") or bare),
        "action": action,
        "enabled": True,
        "was_enabled": was_enabled,
        "tokens_delta": tokens_delta,
        "used_in_session": not is_plugin,
        "decision": decision,
    }


def deactivate_skill(
    gemini_root: Path,
    skill_key: str,
    reason: str = "",
    session_id: str = "",
    actor: str = "orchestrator",
) -> dict[str, Any]:
    """Disable an unprotected secondary standalone skill and log freed tokens."""
    state = load_state(gemini_root)
    protected, prot_reason = is_skill_protected(gemini_root, skill_key, state)
    if protected:
        raise PermissionError(f"Cannot deactivate protected item '{skill_key}': {prot_reason}")

    _, bare = _parse_target_key(skill_key)
    active_dir = gemini_root / "config" / "skills" / bare
    disabled_dir = gemini_root / "config" / "skills_disabled" / bare
    if not active_dir.is_dir() and not disabled_dir.is_dir():
        raise FileNotFoundError(f"Skill not found: {bare}")

    clean_reason = str(reason or "").strip() or "تعطيل المهارة الثانوية لتوفير سياق الجلسة"
    card = switchboard_core.get_item_details(gemini_root, "skill", bare)
    was_enabled = bool(card.get("enabled"))
    tokens_est = int(card.get("tokens_est") or 0)

    if was_enabled:
        switchboard_core.toggle_item(gemini_root, "skill", bare, False)
    tokens_delta = -tokens_est if was_enabled else 0

    with _IO_LOCK:
        cur_state = load_state(gemini_root)
        if bare in cur_state["session_used_skills"]:
            cur_state["session_used_skills"] = [s for s in cur_state["session_used_skills"] if s != bare]
            save_state(gemini_root, cur_state)

    action = "cleanup_disable" if actor == "session-cleanup" else "disable"
    decision = record_decision(
        gemini_root,
        actor=actor,
        action=action,
        skill=bare,
        reason=clean_reason,
        source="policy" if actor == "session-cleanup" else "local",
        query="",
        session_id=session_id,
        tokens_delta=tokens_delta,
        title=str(card.get("title") or bare),
    )
    return {
        "skill": bare,
        "title": str(card.get("title") or bare),
        "action": action,
        "enabled": False,
        "was_enabled": was_enabled,
        "tokens_delta": tokens_delta,
        "decision": decision,
    }


def _resolve_skills_cli() -> str | None:
    """Locate the skills CLI executable on PATH (preferring skills.cmd on Windows)."""
    if sys.platform == "win32":
        return shutil.which("skills.cmd") or shutil.which("skills")
    return shutil.which("skills") or shutil.which("skills.cmd")


def _run_skills_cli(cmd: list[str], timeout: int = FIND_TIMEOUT_SECONDS) -> subprocess.CompletedProcess[str]:
    """Execute the skills CLI safely with shell=False and explicit timeout."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        shell=False,
        check=False,
    )


def _strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text or "")


def _parse_remote_find_output(raw_output: str) -> list[dict[str, str]]:
    """Parse ANSI-stripped output of `skills find <query>` into structured catalog items."""
    clean = _strip_ansi(raw_output)
    lines = [line.strip() for line in clean.splitlines()]
    results: list[dict[str, str]] = []
    seen_pkgs: set[str] = set()

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        match = REMOTE_ENTRY_RE.match(line)
        if match:
            pkg = match.group(1)
            installs = match.group(2) or ""
            skill_name = pkg.split("@", 1)[1]
            url = ""
            if idx + 1 < len(lines):
                url_match = REMOTE_URL_RE.search(lines[idx + 1])
                if url_match:
                    url = url_match.group(0)
                    idx += 1
            if pkg not in seen_pkgs:
                seen_pkgs.add(pkg)
                results.append({
                    "pkg": pkg,
                    "skill": skill_name,
                    "installs": installs,
                    "url": url,
                })
        idx += 1
    return results


def _read_skill_english_desc(gemini_root: Path, key: str, enabled: bool) -> str:
    """Read raw SKILL.md frontmatter description for richer bilingual local matching."""
    shelf = "skills" if enabled else "skills_disabled"
    skill_md = gemini_root / "config" / shelf / key / "SKILL.md"
    if not skill_md.is_file():
        return ""
    _, desc, _ = switchboard_core._parse_frontmatter(skill_md)  # noqa: SLF001
    return desc


def _extract_usage_tip(card: dict[str, Any], guide: dict[str, str] | None = None) -> str:
    """Return a concise single-line Arabic practical usage tip for a card."""
    resolved = guide if guide is not None else guides_data.build_guide_for_card(card)
    raw_how = str(resolved.get("how_to_use") or resolved.get("activation") or "")
    for line in raw_how.splitlines():
        cleaned = line.replace("**", "").strip()
        if cleaned:
            if len(cleaned) <= 180:
                return cleaned
            return cleaned[:177].rstrip() + "..."
    return ""


def _search_local_skills(gemini_root: Path, query: str) -> list[dict[str, Any]]:
    """Search installed (active and disabled) skills, plugins, and MCPs with practical usage tips."""
    inventory = switchboard_core.build_inventory(gemini_root)
    state = load_state(gemini_root)
    pinned_set = set(state["pinned_skills"])
    q_lower = query.lower()
    terms = [t for t in re.split(r"[\s/_-]+", q_lower) if t]

    matches: list[dict[str, Any]] = []
    for card in inventory["items"]:
        kind = str(card.get("kind") or "")
        if kind not in {"skill", "plugin", "mcp", "rule"}:
            continue
        card_id = str(card.get("id") or "")
        key = str(card.get("key") or "")
        key_l = key.lower()
        tech_l = str(card.get("technical_name") or "").lower()
        title_l = str(card.get("title") or "").lower()
        summary_l = str(card.get("summary") or "").lower()
        trigger_label = str(card.get("trigger_label") or "")
        guide = guides_data.build_guide_for_card(card)
        en_desc_l = _read_skill_english_desc(gemini_root, key, bool(card.get("enabled"))).lower() if kind == "skill" else ""
        rule_default_kw = ("قاعدة", "قواعد", "rules", "always_on") if kind == "rule" else ()
        intent_kw = [kw.lower() for kw in (*INTENT_KEYWORDS.get(card_id, ()), *rule_default_kw)]

        haystack = " ".join((
            key_l,
            tech_l,
            title_l,
            summary_l,
            trigger_label.lower(),
            en_desc_l,
            str(guide.get("purpose") or "").lower(),
            str(guide.get("how_to_use") or "").lower(),
            *intent_kw,
        ))

        score = 0
        if q_lower == key_l or q_lower == tech_l:
            score += 100
        elif q_lower in key_l:
            score += 60
        elif q_lower in haystack:
            score += 35

        matched_terms = sum(1 for term in terms if term in haystack)
        if terms and matched_terms > 0:
            score += matched_terms * 15
            if matched_terms == len(terms):
                score += 20

        if intent_kw and any(kw in q_lower or any(t in kw for t in terms) for kw in intent_kw):
            score += 30

        if score <= 0:
            continue

        is_pinned = kind == "skill" and key in pinned_set
        is_protected = bool(
            card.get("is_protected")
            or (kind == "skill" and key in PROTECTED_SKILLS)
            or (kind == "plugin" and key in KNOWN_PROTECTED_PLUGINS)
            or kind in {"mcp", "rule"}
        )
        matches.append({
            "id": card_id,
            "key": key,
            "kind": kind,
            "rule_scope": card.get("rule_scope"),
            "read_only": bool(card.get("read_only")),
            "activate_target": key if kind == "skill" else f"{kind}:{key}",
            "title": card["title"],
            "technical_name": card["technical_name"],
            "summary": card["summary"],
            "trigger_label": trigger_label,
            "usage_tip": _extract_usage_tip(card, guide=guide),
            "enabled": bool(card["enabled"]),
            "ui_override": card.get("ui_override"),
            "is_protected": is_protected,
            "is_pinned": is_pinned,
            "tokens_est": int(card.get("tokens_est") or 0),
            "category": card.get("category") or "tool",
            "score": score,
        })

    matches.sort(key=lambda x: (-x["score"], not x["enabled"], x["kind"] != "skill", x["key"].lower()))
    return matches


def find_skills_catalog(
    gemini_root: Path,
    query: str,
    runner: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None,
    *,
    prefer_remote: bool = False,
    local_only: bool = False,
    limit: int = CATALOG_DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Search local skills, plugins, MCPs + local skills.sh names index first (falling back to skills CLI)."""
    if not isinstance(query, str):
        raise ValueError("Search query must be a string")
    clean_query = query.strip()
    if not clean_query or not SAFE_QUERY_RE.fullmatch(clean_query) or ".." in clean_query:
        raise ValueError(f"Invalid search query: {query!r}")

    local_matches = _search_local_skills(gemini_root, clean_query)
    catalog_info = get_catalog_index_info(gemini_root)
    remote_items: list[dict[str, Any]] = []
    remote_error: str | None = None
    catalog_source = "local_only" if local_only else "none"

    if not local_only:
        index_data = None if prefer_remote else _load_catalog_index(gemini_root)
        if index_data is not None:
            remote_items = _search_catalog_index(index_data, clean_query, limit=limit)
            catalog_source = "local_index"
        else:
            try:
                if runner is not None:
                    proc = runner(["skills.cmd", "find", clean_query])
                else:
                    skills_exe = _resolve_skills_cli()
                    if not skills_exe:
                        raise FileNotFoundError("skills CLI not found on PATH")
                    proc = _run_skills_cli([skills_exe, "find", clean_query], timeout=FIND_TIMEOUT_SECONDS)

                if proc.returncode != 0:
                    err_msg = _strip_ansi(proc.stderr or proc.stdout).strip()
                    remote_error = f"skills find failed (exit {proc.returncode}): {err_msg or 'unknown error'}"
                else:
                    remote_items = _parse_remote_find_output(proc.stdout)
                    catalog_source = "remote_cli"
            except subprocess.TimeoutExpired:
                remote_error = f"skills find timed out after {FIND_TIMEOUT_SECONDS}s"
            except (FileNotFoundError, OSError, RuntimeError) as exc:
                remote_error = str(exc)

    return {
        "query": clean_query,
        "local": local_matches,
        "remote": remote_items,
        "remote_error": remote_error,
        "catalog_source": catalog_source,
        "catalog_info": catalog_info,
    }


def _ensure_installed_skill_in_config(gemini_root: Path, skill_name: str) -> Path:
    """Verify SKILL.md exists in config/skills/<skill>, copying from fallback agent dirs if needed."""
    target_dir = gemini_root / "config" / "skills" / skill_name
    if (target_dir / "SKILL.md").is_file():
        return target_dir

    fallbacks = [
        gemini_root / "antigravity" / "skills" / skill_name,
        gemini_root.parent / ".agents" / "skills" / skill_name,
    ]
    for candidate in fallbacks:
        if (candidate / "SKILL.md").is_file():
            target_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(candidate, target_dir, dirs_exist_ok=True)
            return target_dir

    raise FileNotFoundError(f"Installed skill SKILL.md not found at {target_dir / 'SKILL.md'}")


def install_and_activate_skill(
    gemini_root: Path,
    package_spec: str,
    reason: str = "",
    query: str = "",
    session_id: str = "",
    actor: str = "find-skills",
    runner: Callable[[list[str]], subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Validate owner/repo@skill, install via skills CLI, verify SKILL.md, and log decision."""
    if not isinstance(package_spec, str) or not PACKAGE_SPEC_RE.fullmatch(package_spec.strip()) or ".." in package_spec:
        raise ValueError(f"Invalid package spec (expected owner/repo@skill): {package_spec!r}")
    clean_pkg = package_spec.strip()
    skill_name = clean_pkg.split("@", 1)[1]
    switchboard_core.validate_item_id(skill_name)

    clean_query = str(query or "").strip()
    clean_reason = str(reason or "").strip()
    if not clean_reason:
        clean_reason = (
            f"تثبيت وتفعيل المهارة من skills.sh استجابة لبحث: {clean_query}"
            if clean_query
            else f"تثبيت وتفعيل المهارة ({skill_name}) من skills.sh"
        )

    if runner is not None:
        skills_exe = _resolve_skills_cli() or "skills.cmd"
        cmd = [skills_exe, "add", clean_pkg, "-g", "-a", "antigravity", "--copy", "-y"]
        proc = runner(cmd)
    else:
        skills_exe = _resolve_skills_cli()
        if not skills_exe:
            raise RuntimeError("skills CLI not found on PATH")
        cmd = [skills_exe, "add", clean_pkg, "-g", "-a", "antigravity", "--copy", "-y"]
        proc = _run_skills_cli(cmd, timeout=INSTALL_TIMEOUT_SECONDS)

    clean_stdout = _strip_ansi(proc.stdout).strip()
    clean_stderr = _strip_ansi(proc.stderr).strip()
    if proc.returncode != 0:
        raise RuntimeError(f"skills add failed (exit {proc.returncode}): {clean_stderr or clean_stdout}")

    _ensure_installed_skill_in_config(gemini_root, skill_name)
    card = switchboard_core.get_item_details(gemini_root, "skill", skill_name)
    tokens_est = int(card.get("tokens_est") or 0)

    with _IO_LOCK:
        state = load_state(gemini_root)
        if skill_name not in state["session_used_skills"]:
            state["session_used_skills"].append(skill_name)
            save_state(gemini_root, state)

    decision = record_decision(
        gemini_root,
        actor=actor,
        action="install",
        skill=skill_name,
        reason=clean_reason,
        source="skills.sh",
        query=clean_query,
        session_id=session_id,
        tokens_delta=tokens_est,
        title=str(card.get("title") or skill_name),
    )
    return {
        "package": clean_pkg,
        "skill": skill_name,
        "title": str(card.get("title") or skill_name),
        "action": "install",
        "enabled": True,
        "tokens_delta": tokens_est,
        "used_in_session": True,
        "decision": decision,
        "stdout": clean_stdout,
    }


def cleanup_unused_session_skills(
    gemini_root: Path,
    used_skills: set[str] | None = None,
    session_id: str = "",
    dry_run: bool = False,
    respect_policy: bool = False,
) -> dict[str, Any]:
    """Disable unused, non-protected, non-pinned active secondary skills after a session."""
    state = load_state(gemini_root)
    if respect_policy and not state["auto_cleanup_enabled"]:
        return {
            "disabled": [],
            "disabled_details": [],
            "skipped_used": [],
            "skipped_protected": [],
            "tokens_freed": 0,
            "dry_run": bool(dry_run),
            "skipped_by_policy": True,
            "last_cleanup_at": state["last_cleanup_at"],
        }

    effective_used = set(state["session_used_skills"]) if used_skills is None else {str(s) for s in used_skills}
    inventory = switchboard_core.build_inventory(gemini_root)

    disabled: list[str] = []
    disabled_details: list[dict[str, Any]] = []
    skipped_used: list[str] = []
    skipped_protected: list[str] = []
    tokens_freed = 0

    for card in inventory["items"]:
        if not card.get("enabled"):
            continue
        kind = card.get("kind")
        key = str(card.get("key") or "")
        card_id = str(card.get("id") or key)

        if kind != "skill":
            skipped_protected.append(card_id)
            continue

        protected, _ = is_skill_protected(gemini_root, f"skill:{key}", state)
        if protected:
            skipped_protected.append(key)
            continue

        if key in effective_used:
            skipped_used.append(key)
            continue

        tokens_est = int(card.get("tokens_est") or 0)
        title = str(card.get("title") or key)
        decision_id = ""
        if not dry_run:
            switchboard_core.toggle_item(gemini_root, "skill", key, False)
            reason = (
                f"تنظيف تلقائي بعد الجلسة: المهارة لم تُستخدم خلال الجلسة وتم تعطيلها لتوفير ~{tokens_est} توكن"
            )
            dec = record_decision(
                gemini_root,
                actor="session-cleanup",
                action="cleanup_disable",
                skill=key,
                reason=reason,
                source="policy",
                query="",
                session_id=session_id,
                tokens_delta=-tokens_est,
                title=title,
            )
            decision_id = str(dec["id"])

        disabled.append(key)
        tokens_freed += tokens_est
        disabled_details.append({
            "skill": key,
            "title": title,
            "tokens_freed": tokens_est,
            "decision_id": decision_id,
        })

    last_cleanup_at = state["last_cleanup_at"]
    if not dry_run:
        with _IO_LOCK:
            updated = load_state(gemini_root)
            updated["session_used_skills"] = []
            updated["last_cleanup_at"] = _utc_iso()
            saved = save_state(gemini_root, updated)
            last_cleanup_at = saved["last_cleanup_at"]

    return {
        "disabled": disabled,
        "disabled_details": disabled_details,
        "skipped_used": skipped_used,
        "skipped_protected": skipped_protected,
        "tokens_freed": tokens_freed,
        "dry_run": bool(dry_run),
        "skipped_by_policy": False,
        "last_cleanup_at": last_cleanup_at,
    }


def set_skill_pin(
    gemini_root: Path,
    skill_key: str,
    pinned: bool,
    reason: str = "",
) -> dict[str, Any]:
    """Pin or unpin a standalone secondary skill to exempt it from auto-cleanup."""
    if not isinstance(pinned, bool):
        raise ValueError("'pinned' must be a boolean")
    prefix, bare = _parse_target_key(skill_key)
    if prefix is not None and prefix != "skill":
        raise PermissionError(f"Non-skill item '{skill_key}' is permanently protected")
    if bare in PROTECTED_SKILLS:
        raise PermissionError(f"Core skill '{bare}' is permanently protected and cannot be pinned/unpinned")
    if not _skill_dir_exists(gemini_root, bare):
        raise FileNotFoundError(f"Skill not found: {bare}")

    with _IO_LOCK:
        state = load_state(gemini_root)
        pinned_set = set(state["pinned_skills"])
        if pinned:
            pinned_set.add(bare)
        else:
            pinned_set.discard(bare)
        state["pinned_skills"] = sorted(pinned_set)
        saved = save_state(gemini_root, state)

    default_reason = (
        "تثبيت المهارة من قِبل المستخدم لحمايتها من التعطيل التلقائي بعد الجلسة"
        if pinned
        else "إلغاء تثبيت المهارة وإعادتها لسياسة التنظيف التلقائي بعد الجلسة"
    )
    decision = record_decision(
        gemini_root,
        actor="user",
        action="pin" if pinned else "unpin",
        skill=bare,
        reason=str(reason or "").strip() or default_reason,
        source="policy",
    )
    return {
        "skill": bare,
        "pinned": pinned,
        "pinned_skills": saved["pinned_skills"],
        "decision": decision,
    }


def update_policy(
    gemini_root: Path,
    auto_cleanup_enabled: bool,
    reason: str = "",
) -> dict[str, Any]:
    """Enable or disable automatic post-session cleanup policy."""
    if not isinstance(auto_cleanup_enabled, bool):
        raise ValueError("'auto_cleanup_enabled' must be a boolean")
    with _IO_LOCK:
        state = load_state(gemini_root)
        state["auto_cleanup_enabled"] = auto_cleanup_enabled
        saved = save_state(gemini_root, state)

    default_reason = (
        "تفعيل التنظيف التلقائي للمهارات الثانوية غير المستخدمة بعد نهاية كل جلسة"
        if auto_cleanup_enabled
        else "إيقاف التنظيف التلقائي للمهارات الثانوية بعد الجلسة"
    )
    decision = record_decision(
        gemini_root,
        actor="user",
        action="policy",
        skill="auto_cleanup_enabled",
        title="سياسة التنظيف التلقائي بعد الجلسة",
        reason=str(reason or "").strip() or default_reason,
        source="policy",
    )
    return {
        "auto_cleanup_enabled": saved["auto_cleanup_enabled"],
        "policy": saved,
        "decision": decision,
    }


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Antigravity Skill Orchestrator CLI")
    parser.add_argument(
        "--gemini-root",
        type=Path,
        default=Path.home() / ".gemini",
        help="Path to .gemini root directory (default: ~/.gemini)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Show orchestrator status, protected items, and decision log")
    p_status.add_argument("--limit", type=int, default=80, help="Max decision entries to return")

    p_act = sub.add_parser("activate", help="Activate a local skill and log why it was selected")
    p_act.add_argument("skill", help="Standalone skill key")
    p_act.add_argument("--reason", required=True, help="Reason why the skill was selected")
    p_act.add_argument("--query", default="", help="Search query that triggered activation")
    p_act.add_argument("--source", default="local", choices=sorted(VALID_SOURCES))
    p_act.add_argument("--session-id", default="", help="Optional session identifier")
    p_act.add_argument("--actor", default="find-skills", choices=sorted(VALID_ACTORS))

    p_deact = sub.add_parser("deactivate", help="Deactivate an unprotected secondary skill")
    p_deact.add_argument("skill", help="Standalone secondary skill key")
    p_deact.add_argument("--reason", required=True, help="Reason for deactivation")
    p_deact.add_argument("--session-id", default="", help="Optional session identifier")
    p_deact.add_argument("--actor", default="orchestrator", choices=sorted(VALID_ACTORS))

    p_find = sub.add_parser("find", help="Search local skills/plugins/MCPs and local skills.sh names index")
    p_find.add_argument("query", help="Search query")
    p_find.add_argument("--remote", action="store_true", help="Force live skills.sh CLI lookup instead of local index")
    p_find.add_argument("--local-only", action="store_true", help="Search installed local skills, plugins, and MCPs only")
    p_find.add_argument("--limit", type=int, default=CATALOG_DEFAULT_LIMIT, help="Max catalog results")

    p_sync_cat = sub.add_parser("sync-catalog", help="Download names-only skills.sh index locally for offline search")
    p_sync_cat.add_argument("--no-sitemaps", action="store_true", help="Skip sitemap merge (leaderboard only)")
    p_sync_cat.add_argument("--max-pages", type=int, default=25, help="Max leaderboard pages to fetch")

    p_inst = sub.add_parser("install", help="Install owner/repo@skill from skills.sh and activate")
    p_inst.add_argument("package", help="Package spec in owner/repo@skill format")
    p_inst.add_argument("--reason", required=True, help="Reason why the skill is being installed")
    p_inst.add_argument("--query", default="", help="Search query that led to installation")
    p_inst.add_argument("--session-id", default="", help="Optional session identifier")
    p_inst.add_argument("--actor", default="find-skills", choices=sorted(VALID_ACTORS))

    p_clean = sub.add_parser("cleanup", help="Disable unused secondary skills after a session")
    p_clean.add_argument("--dry-run", action="store_true", help="Preview without changing disk state")
    p_clean.add_argument("--respect-policy", action="store_true", help="Skip if auto_cleanup_enabled is false")
    p_clean.add_argument("--session-id", default="", help="Optional session identifier")
    p_clean.add_argument("--used", default="", help="Comma-separated override of used skills")
    p_clean.add_argument("--fail-open", action="store_true", help="Always exit 0 even if an error occurs")

    p_pin = sub.add_parser("pin", help="Pin or unpin a secondary skill against auto-cleanup")
    p_pin.add_argument("skill", help="Standalone secondary skill key")
    pin_group = p_pin.add_mutually_exclusive_group(required=True)
    pin_group.add_argument("--on", action="store_true", help="Pin skill (protect from cleanup)")
    pin_group.add_argument("--off", action="store_true", help="Unpin skill (allow cleanup)")
    p_pin.add_argument("--reason", default="", help="Optional reason")

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for skill-orchestrator automation and hooks."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            reconf(encoding="utf-8", errors="replace")

    parser = _build_cli_parser()
    args = parser.parse_args(argv)
    gemini_root: Path = args.gemini_root
    fail_open = bool(getattr(args, "fail_open", False))

    try:
        if args.command == "status":
            result: dict[str, Any] = get_orchestrator_status(gemini_root, limit=args.limit)
        elif args.command == "activate":
            result = activate_skill(
                gemini_root,
                args.skill,
                reason=args.reason,
                query=args.query,
                source=args.source,
                session_id=args.session_id,
                actor=args.actor,
            )
        elif args.command == "deactivate":
            result = deactivate_skill(
                gemini_root,
                args.skill,
                reason=args.reason,
                session_id=args.session_id,
                actor=args.actor,
            )
        elif args.command == "find":
            result = find_skills_catalog(
                gemini_root,
                args.query,
                prefer_remote=bool(args.remote),
                local_only=bool(args.local_only),
                limit=int(args.limit),
            )
        elif args.command == "sync-catalog":
            result = sync_skills_catalog_index(
                gemini_root,
                max_leaderboard_pages=int(args.max_pages),
                include_sitemaps=not bool(args.no_sitemaps),
                actor="find-skills",
            )
        elif args.command == "install":
            result = install_and_activate_skill(
                gemini_root,
                args.package,
                reason=args.reason,
                query=args.query,
                session_id=args.session_id,
                actor=args.actor,
            )
        elif args.command == "cleanup":
            used_override = (
                {item.strip() for item in args.used.split(",") if item.strip()}
                if args.used.strip()
                else None
            )
            result = cleanup_unused_session_skills(
                gemini_root,
                used_skills=used_override,
                session_id=args.session_id,
                dry_run=args.dry_run,
                respect_policy=args.respect_policy,
            )
        elif args.command == "pin":
            result = set_skill_pin(gemini_root, args.skill, pinned=bool(args.on), reason=args.reason)
        else:
            raise ValueError(f"Unknown command: {args.command}")

        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (PermissionError, ValueError, FileNotFoundError, RuntimeError, OSError) as exc:
        err_payload = {"error": str(exc), "type": type(exc).__name__}
        if fail_open:
            print(json.dumps(err_payload, ensure_ascii=False))
            return 0
        print(json.dumps(err_payload, ensure_ascii=False), file=sys.stderr)
        return 2 if isinstance(exc, (PermissionError, ValueError)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
