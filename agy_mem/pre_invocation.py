"""Three-tier Arabic/English typo-tolerant PreInvocation cross-conversation observer."""
from __future__ import annotations

from typing import Any

from agy_mem.arabic_nlp import (
    best_token_trigram_similarity,
    extract_entities,
    normalize_arabic,
    tokenize,
)
from agy_mem.db import MemoryStore
from agy_mem.sanitize import normalize_project_name, redact_secrets
from agy_mem.transcript import clean_user_input

HIGH_THRESHOLD = 0.65
MEDIUM_THRESHOLD = 0.35
MAX_SYSTEM_MESSAGE_CHARS = 3500

_MUTE_PHRASES: tuple[str, ...] = tuple(
    normalize_arabic(phrase)
    for phrase in (
        "ابدأ نظيف",
        "ابدا نظيف",
        "من الصفر",
        "بدون ذاكرة",
        "تجاهل الذاكرة",
        "لا تتذكر",
        "start fresh",
        "clean slate",
        "ignore memory",
        "without memory",
        "no prior context",
    )
)


def _is_mute_request(prompt_text: str) -> bool:
    norm = normalize_arabic(prompt_text)
    if not norm:
        return False
    return any(phrase in norm for phrase in _MUTE_PHRASES)


def _candidate_text(profile: dict[str, Any]) -> str:
    parts = [
        str(profile.get("project") or ""),
        str(profile.get("user_prompt") or ""),
        str(profile.get("request") or ""),
        str(profile.get("completed") or ""),
        str(profile.get("learned") or ""),
        " ".join(str(f) for f in (profile.get("files_edited") or [])),
        " ".join(str(a) for a in (profile.get("asset_names") or [])),
        " ".join(str(p) for p in (profile.get("asset_previews") or [])),
        str(profile.get("checkpoint_md") or ""),
    ]
    return " ".join(p for p in parts if p).strip()


def _profile_from_dossier(dossier: dict[str, Any]) -> dict[str, Any] | None:
    sess = dossier.get("session")
    summaries = dossier.get("summaries") or []
    first_sum = summaries[0] if summaries else {}
    assets = dossier.get("assets") or []
    code_changes = dossier.get("code_changes") or []
    turns = dossier.get("turns") or []
    project = (
        (sess or {}).get("project")
        or first_sum.get("project")
        or (assets[0].get("project") if assets else "")
        or (code_changes[0].get("project") if code_changes else "")
    )
    if not project:
        return None
    files_edited = list(first_sum.get("files_edited") or [])
    for ch in code_changes:
        fp = ch.get("file_path")
        if fp and fp not in files_edited:
            files_edited.append(fp)
    user_turn = next((t.get("content", "") for t in turns if t.get("role") == "USER_INPUT"), "")
    return {
        "conversation_id": dossier["conversation_id"],
        "project": project,
        "user_prompt": (sess or {}).get("user_prompt") or user_turn,
        "started_at": (sess or {}).get("started_at") or first_sum.get("created_at") or "",
        "completed_at": (sess or {}).get("completed_at") or first_sum.get("created_at") or "",
        "epoch": int((sess or {}).get("completed_at_epoch") or (sess or {}).get("started_at_epoch") or first_sum.get("created_at_epoch") or 0),
        "checkpoint_md": dossier.get("checkpoint_md") or "",
        "request": first_sum.get("request") or user_turn,
        "completed": first_sum.get("completed") or "",
        "learned": first_sum.get("learned") or "",
        "files_edited": files_edited[:12],
        "asset_names": [a.get("orig_name", "") for a in assets[:8] if a.get("orig_name")],
        "asset_previews": [a.get("preview_text", "")[:160] for a in assets[:8] if a.get("preview_text")],
    }


def _collect_fts_hit_cids(store: MemoryStore, query: str, exclude_cid: str) -> set[str]:
    fts_cids: set[str] = set()
    q_clean = " ".join(tokenize(query)[:8]) or query
    for row in store.search_summaries(q_clean, limit=10):
        cid = row.get("conversation_id")
        if cid and cid != exclude_cid:
            fts_cids.add(cid)
    for row in store.search_turns(q_clean, limit=12):
        cid = row.get("conversation_id")
        if cid and cid != exclude_cid:
            fts_cids.add(cid)
    for row in store.search_code_changes(q_clean, limit=10):
        cid = row.get("conversation_id")
        if cid and cid != exclude_cid:
            fts_cids.add(cid)
    for row in store.search_assets(q_clean, limit=10):
        cid = row.get("conversation_id")
        if cid and cid != exclude_cid:
            fts_cids.add(cid)
    return fts_cids


def _score_candidate(
    *,
    prompt: str,
    q_tokens: list[str],
    q_entities: set[str],
    profile: dict[str, Any],
    in_fts: bool,
    active_project: str | None,
) -> float:
    cand_text = _candidate_text(profile)
    if not cand_text:
        return 0.0
    c_tokens = set(tokenize(cand_text))
    c_entities = extract_entities(cand_text)

    tok_overlap = (
        len(set(q_tokens) & c_tokens) / max(1, len(set(q_tokens)))
        if q_tokens
        else 0.0
    )
    tri_sim = best_token_trigram_similarity(prompt, cand_text)
    if q_entities:
        ent_overlap = len(q_entities & c_entities) / len(q_entities)
        core = 0.50 * max(tok_overlap, tri_sim) + 0.25 * tri_sim + 0.25 * ent_overlap
    else:
        core = 0.60 * max(tok_overlap, tri_sim) + 0.40 * tri_sim

    bonus = 0.0
    if in_fts and (tok_overlap > 0.0 or tri_sim >= 0.28):
        bonus += 0.16
    if (
        active_project
        and active_project not in {"global", "antigravity-global"}
        and normalize_project_name(profile.get("project")) == active_project
        and (tok_overlap > 0.0 or tri_sim >= 0.30 or bool(q_entities & c_entities))
    ):
        bonus += 0.10

    return min(1.0, round(core + bonus, 4))


def match_prompt_for_observer(
    store: MemoryStore,
    *,
    prompt_text: str,
    current_conversation_id: str,
    project: str | None = None,
    max_matches: int = 3,
) -> dict[str, Any]:
    """Evaluate a user prompt against cross-conversation forensic memory (3-tier)."""
    cleaned = redact_secrets(clean_user_input(prompt_text or "")).strip()
    if not cleaned:
        return {"action": "none", "score": 0.0, "matches": [], "system_message": "", "user_markdown": ""}

    if _is_mute_request(cleaned):
        store.set_observer_muted(current_conversation_id, True)
        notice_md = (
            "[agy-mem Observer] تم تفعيل الوضع النظيف لهذه المحادثة — لن يتم حقن سياق المحادثات السابقة.\n"
            "[agy-mem Observer] Clean-slate mode enabled for this conversation; prior context muted."
        )
        return {
            "action": "mute",
            "score": 0.0,
            "matches": [],
            "system_message": "User explicitly requested clean-slate mode. Do NOT inject or rely on prior conversation memory for this conversation unless asked.",
            "user_markdown": notice_md,
        }

    obs_state = store.get_observer_state(current_conversation_id)
    if obs_state.get("muted"):
        return {"action": "none", "score": 0.0, "matches": [], "system_message": "", "user_markdown": ""}

    norm_prompt = normalize_arabic(cleaned)
    q_tokens = tokenize(cleaned)
    if len(norm_prompt) < 4 or not q_tokens:
        return {"action": "none", "score": 0.0, "matches": [], "system_message": "", "user_markdown": ""}

    q_entities = extract_entities(cleaned)
    active_proj = normalize_project_name(project) if project else None

    recent_profiles = store.list_recent_sessions_for_observer(
        limit=30, exclude_conversation_id=current_conversation_id
    )
    profiles_by_cid: dict[str, dict[str, Any]] = {
        p["conversation_id"]: p for p in recent_profiles
    }
    fts_cids = _collect_fts_hit_cids(store, cleaned, current_conversation_id)
    for cid in fts_cids:
        if cid not in profiles_by_cid:
            dossier = store.get_conversation_dossier(cid, depth="compact")
            prof = _profile_from_dossier(dossier)
            if prof is not None:
                profiles_by_cid[cid] = prof

    scored: list[dict[str, Any]] = []
    for cid, profile in profiles_by_cid.items():
        score = _score_candidate(
            prompt=cleaned,
            q_tokens=q_tokens,
            q_entities=q_entities,
            profile=profile,
            in_fts=(cid in fts_cids),
            active_project=active_proj,
        )
        if score >= MEDIUM_THRESHOLD:
            scored.append({**profile, "score": score})

    scored.sort(key=lambda item: (item["score"], int(item.get("epoch") or 0)), reverse=True)
    top = scored[: max(1, min(5, int(max_matches)))]
    if not top:
        return {"action": "none", "score": 0.0, "matches": [], "system_message": "", "user_markdown": ""}

    best_score = float(top[0]["score"])
    action = "inject_high" if best_score >= HIGH_THRESHOLD else "inject_medium"

    sys_lines: list[str] = [
        f"[agy-mem Deep Observer | confidence={best_score:.2f} | mode={action}]",
        "Relevant prior conversation dossiers detected. Call `get_conversation_dossier(conversation_id=\"...\", depth=\"standard\")`, `get_code_changes`, or `get_conversation_assets` before editing if deeper diffs or assets are needed:",
    ]
    user_lines: list[str] = [
        f"**agy-mem Observer** ({'مطابقة عالية' if action == 'inject_high' else 'سياق مقترح'} · score `{best_score:.2f}`):"
    ]
    for m in top:
        cid = m["conversation_id"]
        proj = m["project"]
        date_str = str(m.get("completed_at") or m.get("started_at") or "")[:10]
        req_line = (m.get("request") or m.get("user_prompt") or "").replace("\n", " ")[:140]
        files_part = ", ".join(m.get("files_edited") or [])[:120]
        assets_part = ", ".join(m.get("asset_names") or [])[:120]

        sys_lines.append(f"- `{cid}` | project=`{proj}` | date={date_str} | score={m['score']:.2f}")
        if req_line:
            sys_lines.append(f"  Request: {req_line}")
        if m.get("completed"):
            sys_lines.append(f"  Outcome: {str(m['completed']).replace(chr(10), ' ')[:200]}")
        if files_part:
            sys_lines.append(f"  Files: {files_part}")
        if assets_part:
            sys_lines.append(f"  Assets: {assets_part}")
        if action == "inject_high" and m.get("checkpoint_md"):
            sys_lines.append(f"  Checkpoint: {str(m['checkpoint_md'])[:360]}")

        user_lines.append(f"- `{proj}` (`{cid[:10]}` · {date_str}): {req_line[:90]}")

    user_lines.append("_(اكتب `ابدأ نظيف` أو `start fresh` لإيقاف حقن الذاكرة في هذه المحادثة)_")

    system_msg = redact_secrets("\n".join(sys_lines))[:MAX_SYSTEM_MESSAGE_CHARS]
    user_md = redact_secrets("\n".join(user_lines))[:1200]
    return {
        "action": action,
        "score": best_score,
        "matches": top,
        "system_message": system_msg,
        "user_markdown": user_md,
    }
