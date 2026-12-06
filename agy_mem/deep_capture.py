"""Deep incremental forensic capture of turns, code diffs, commands, plans, and assets."""
from __future__ import annotations

import datetime
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Callable

from agy_mem.arabic_nlp import normalize_text
from agy_mem.asset_vault import resolve_max_asset_bytes, scan_and_archive_conversation_assets
from agy_mem.db import MemoryStore
from agy_mem.sanitize import normalize_project_name, redact_secrets
from agy_mem.transcript import _extract_text, clean_user_input

_WRITE_TOOLS: frozenset[str] = frozenset(
    {"edit_file", "write_file", "replace_file_content", "multi_replace_file_content"}
)
_CMD_TOOLS: frozenset[str] = frozenset({"run_command"})
_PLAN_TOOLS: frozenset[str] = frozenset({"exit_plan_mode", "update_steps"})

_EXT_LANG_MAP: dict[str, str] = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "jsx",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".css": "css",
    ".scss": "scss",
    ".html": "html",
    ".htm": "html",
    ".sql": "sql",
    ".json": "json",
    ".md": "markdown",
    ".svg": "svg",
    ".ps1": "powershell",
    ".sh": "bash",
    ".yaml": "yaml",
    ".yml": "yaml",
}

_SYMBOL_RE = re.compile(
    r"(?:^|\n)\s*(?:export\s+)?(?:async\s+)?"
    r"(?:def|class|function|interface|type|CREATE\s+(?:TABLE|VIRTUAL\s+TABLE))\s+"
    r"([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE,
)
_EXIT_CODE_RE = re.compile(
    r"(?:Command exited with (?:code|status)\s*[:=]?\s*|Exit code[:\s]+)(-?\d+)",
    re.IGNORECASE,
)
_UPLOAD_PATH_RE = re.compile(r"[^\s<>\"']+\.user_uploaded[/\\][^\s<>\"']+", re.IGNORECASE)
_EPOCH_ISO_CACHE: dict[str, int] = {}


def infer_language(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    return _EXT_LANG_MAP.get(ext, "")


def extract_symbols(text: str, limit: int = 12) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    seen: set[str] = set()
    for sym in _SYMBOL_RE.findall(text):
        clean = sym.strip()
        if clean and clean not in seen:
            seen.add(clean)
            found.append(clean)
            if len(found) >= limit:
                break
    return found


def _parse_args_dict(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def extract_code_changes_from_tool_call(
    tool_name: str,
    raw_args: Any,
    *,
    step_index: int = -1,
) -> list[dict[str, Any]]:
    """Extract normalized code diff entries from Antigravity edit/write tool arguments."""
    tname = (tool_name or "").strip().lower()
    args = _parse_args_dict(raw_args)
    if not args or tname not in _WRITE_TOOLS:
        return []

    file_path = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "").strip()
    if not file_path:
        return []
    lang = infer_language(file_path)
    base_name = Path(file_path).name or file_path
    changes: list[dict[str, Any]] = []

    if tname == "edit_file":
        edits = args.get("Edits")
        if isinstance(edits, list) and edits:
            for idx, pair in enumerate(edits[:12]):
                if not isinstance(pair, dict):
                    continue
                before = str(pair.get("Target") or "")
                after = str(pair.get("Replacement") or "")
                if not before and not after:
                    continue
                syms = extract_symbols(before + "\n" + after)
                changes.append(
                    {
                        "step_index": step_index,
                        "tool_name": "edit_file",
                        "file_path": file_path,
                        "language": lang,
                        "change_kind": "edit",
                        "before_snippet": redact_secrets(before)[:2400],
                        "after_snippet": redact_secrets(after)[:2400],
                        "diff_summary": f"edit_file chunk #{idx + 1} on {base_name} ({len(before)} -> {len(after)} chars)",
                        "symbols": syms,
                    }
                )
            return changes

        before = str(args.get("Target") or "")
        after = str(args.get("Replacement") or "")
        if before or after:
            changes.append(
                {
                    "step_index": step_index,
                    "tool_name": "edit_file",
                    "file_path": file_path,
                    "language": lang,
                    "change_kind": "edit",
                    "before_snippet": redact_secrets(before)[:2400],
                    "after_snippet": redact_secrets(after)[:2400],
                    "diff_summary": f"edit_file on {base_name} ({len(before)} -> {len(after)} chars)",
                    "symbols": extract_symbols(before + "\n" + after),
                }
            )
        return changes

    if tname == "replace_file_content":
        before = str(args.get("TargetContent") or "")
        after = str(args.get("ReplacementContent") or "")
        changes.append(
            {
                "step_index": step_index,
                "tool_name": "replace_file_content",
                "file_path": file_path,
                "language": lang,
                "change_kind": "edit",
                "before_snippet": redact_secrets(before)[:2400],
                "after_snippet": redact_secrets(after)[:2400],
                "diff_summary": f"replace_file_content on {base_name}",
                "symbols": extract_symbols(before + "\n" + after),
            }
        )
        return changes

    if tname == "multi_replace_file_content":
        chunks = args.get("ReplacementChunks")
        if isinstance(chunks, list):
            for idx, chunk in enumerate(chunks[:12]):
                if not isinstance(chunk, dict):
                    continue
                before = str(chunk.get("TargetContent") or "")
                after = str(chunk.get("ReplacementContent") or "")
                changes.append(
                    {
                        "step_index": step_index,
                        "tool_name": "multi_replace_file_content",
                        "file_path": file_path,
                        "language": lang,
                        "change_kind": "edit",
                        "before_snippet": redact_secrets(before)[:2400],
                        "after_snippet": redact_secrets(after)[:2400],
                        "diff_summary": f"multi_replace chunk #{idx + 1} on {base_name}",
                        "symbols": extract_symbols(before + "\n" + after),
                    }
                )
        return changes

    if tname == "write_file":
        content = str(args.get("Content") or "")
        kind = "append" if args.get("Append") else ("overwrite" if args.get("Overwrite") else "create")
        changes.append(
            {
                "step_index": step_index,
                "tool_name": "write_file",
                "file_path": file_path,
                "language": lang,
                "change_kind": kind,
                "before_snippet": "",
                "after_snippet": redact_secrets(content)[:2400],
                "diff_summary": f"write_file ({kind}) {base_name} ({len(content)} chars)",
                "symbols": extract_symbols(content),
            }
        )
        return changes

    return []


def _parse_iso_to_epoch(raw_iso: Any) -> int | None:
    if not isinstance(raw_iso, str) or not raw_iso.strip():
        return None
    cached = _EPOCH_ISO_CACHE.get(raw_iso)
    if cached is not None:
        return cached
    try:
        dt = datetime.datetime.fromisoformat(raw_iso.strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        val = int(dt.timestamp())
        if len(_EPOCH_ISO_CACHE) < 256:
            _EPOCH_ISO_CACHE[raw_iso] = val
        return val
    except ValueError:
        return None


def _load_full_step_map(transcript_path: Path, needed_steps: set[int]) -> dict[int, dict[str, Any]]:
    if not needed_steps:
        return {}
    full_path = transcript_path.parent / "transcript_full.jsonl"
    if not full_path.is_file():
        return {}
    found: dict[int, dict[str, Any]] = {}
    try:
        with full_path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    rec = json.loads(stripped)
                except json.JSONDecodeError:
                    continue
                if isinstance(rec, dict):
                    sidx = rec.get("step_index")
                    if isinstance(sidx, int) and sidx in needed_steps:
                        found[sidx] = rec
                        if len(found) == len(needed_steps):
                            break
    except OSError:
        return found
    return found


def _extract_media_from_step(rec: dict[str, Any], raw_text: str, step_idx: int) -> list[dict[str, Any]]:
    refs: list[dict[str, Any]] = []
    media = rec.get("media")
    if isinstance(media, list):
        for item in media:
            if isinstance(item, str) and item.strip():
                refs.append({"path": item.strip(), "step_index": step_idx})
            elif isinstance(item, dict):
                path_val = item.get("path") or item.get("filePath") or item.get("uri") or ""
                if isinstance(path_val, str) and path_val.strip():
                    refs.append(
                        {
                            "path": path_val.strip(),
                            "mimeType": str(item.get("mimeType") or item.get("mime_type") or ""),
                            "step_index": step_idx,
                        }
                    )
    if raw_text:
        for match in _UPLOAD_PATH_RE.findall(raw_text):
            refs.append({"path": match.strip().rstrip(".,);"), "step_index": step_idx})
    return refs


def _parse_exit_code_and_output(rec: dict[str, Any], text: str) -> tuple[int | None, str, str | None]:
    exit_code: int | None = None
    if isinstance(rec.get("exit_code"), int):
        exit_code = int(rec["exit_code"])
    elif text:
        m = _EXIT_CODE_RE.search(text)
        if m:
            try:
                exit_code = int(m.group(1))
            except ValueError:
                exit_code = None

    err = rec.get("error")
    err_str = redact_secrets(err).strip()[:500] if isinstance(err, str) and err.strip() else None
    if not err_str and exit_code not in (None, 0) and text:
        err_str = redact_secrets(text).strip()[:400]
    out_summary = redact_secrets(text).strip()[:450] if text else ""
    return exit_code, out_summary, err_str


def capture_transcript_deep(transcript_path: str | Path, *, byte_offset: int = 0) -> dict[str, Any]:
    """Read complete appended JSONL lines, recovering full text from transcript_full.jsonl."""
    path = Path(transcript_path)
    empty: dict[str, Any] = {
        "turns": [],
        "user_inputs": [],
        "assistant_notes": [],
        "files_modified": [],
        "code_changes": [],
        "tool_events": [],
        "commands_run": [],
        "errors": [],
        "media_refs": [],
        "plan_notes": [],
        "model_name": None,
        "last_step_index": -1,
        "new_offset": max(0, int(byte_offset)),
        "lines_parsed": 0,
    }
    if not path.is_file():
        return empty

    file_size = path.stat().st_size
    start_offset = 0 if byte_offset < 0 or byte_offset > file_size else int(byte_offset)
    if start_offset == file_size:
        empty["new_offset"] = start_offset
        return empty

    with path.open("rb") as fh:
        fh.seek(start_offset)
        raw_chunk = fh.read()

    last_nl = raw_chunk.rfind(b"\n")
    if last_nl == -1:
        empty["new_offset"] = start_offset
        return empty

    complete_bytes = raw_chunk[: last_nl + 1]
    new_offset = start_offset + len(complete_bytes)

    parsed_records: list[dict[str, Any]] = []
    needed_full_steps: set[int] = set()
    for raw_line in complete_bytes.splitlines():
        line_str = raw_line.decode("utf-8", errors="replace").strip()
        if not line_str:
            continue
        try:
            rec = json.loads(line_str)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict):
            continue
        parsed_records.append(rec)
        trunc = rec.get("truncated_fields")
        sidx = rec.get("step_index")
        if isinstance(trunc, list) and trunc and isinstance(sidx, int):
            needed_full_steps.add(sidx)

    full_map = _load_full_step_map(path, needed_full_steps)

    turns: list[dict[str, Any]] = []
    user_inputs: list[str] = []
    assistant_notes: list[str] = []
    files_modified: list[str] = []
    code_changes: list[dict[str, Any]] = []
    tool_events: list[dict[str, Any]] = []
    commands_run: list[str] = []
    errors: list[str] = []
    media_refs: list[dict[str, Any]] = []
    plan_notes: list[str] = []
    model_name: str | None = None
    last_step_index = -1

    pending_by_call_id: dict[str, dict[str, Any]] = {}
    last_cmd_event: dict[str, Any] | None = None

    for rec_idx, rec in enumerate(parsed_records):
        sidx = rec.get("step_index")
        has_explicit_step = isinstance(sidx, int)
        step_index = int(sidx) if has_explicit_step else rec_idx
        if has_explicit_step and step_index > last_step_index:
            last_step_index = step_index
        if has_explicit_step and step_index in full_map:
            rec = full_map[step_index]

        if isinstance(rec.get("model"), str) and rec["model"].strip():
            model_name = rec["model"].strip()

        rec_type = str(rec.get("type") or "").upper()
        raw_text = _extract_text(rec.get("content"))
        step_epoch = _parse_iso_to_epoch(rec.get("created_at"))

        if rec_type == "USER_INPUT":
            step_media = _extract_media_from_step(rec, raw_text, step_index)
            media_refs.extend(step_media)
            cleaned = redact_secrets(clean_user_input(raw_text)).strip()
            media_labels = [Path(m["path"]).name or m["path"] for m in step_media]
            if cleaned or media_labels:
                if cleaned and cleaned not in user_inputs:
                    user_inputs.append(cleaned[:1000])
                turns.append(
                    {
                        "step_index": step_index,
                        "role": "USER_INPUT",
                        "content": cleaned or f"[Uploaded: {', '.join(media_labels)}]",
                        "norm_content": normalize_text(cleaned),
                        "media": media_labels,
                        "created_at_epoch": step_epoch,
                    }
                )
        elif rec_type in {"PLANNER_RESPONSE", "CHECKPOINT"}:
            if raw_text:
                redacted = redact_secrets(raw_text).strip()
                if redacted:
                    if rec_type == "PLANNER_RESPONSE" and redacted not in assistant_notes:
                        assistant_notes.append(redacted[:1200])
                    turns.append(
                        {
                            "step_index": step_index,
                            "role": rec_type,
                            "content": redacted,
                            "norm_content": normalize_text(redacted),
                            "media": [],
                            "created_at_epoch": step_epoch,
                        }
                    )
            tool_calls = rec.get("tool_calls")
            if isinstance(tool_calls, list):
                for tc in tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or "").strip()
                    tlow = tname.lower()
                    args = _parse_args_dict(tc.get("args") or tc.get("arguments"))
                    call_id = str(tc.get("id") or tc.get("call_id") or "")

                    if tlow in _WRITE_TOOLS:
                        fpath = str(args.get("Path") or args.get("path") or args.get("TargetFile") or "").strip()
                        if fpath and fpath not in files_modified:
                            files_modified.append(fpath[:300])
                        extracted_diffs = extract_code_changes_from_tool_call(tlow, args, step_index=step_index)
                        code_changes.extend(extracted_diffs)
                        tool_events.append(
                            {
                                "step_idx": step_index if step_index >= 0 else None,
                                "tool_name": tlow,
                                "target_path": fpath[:300] or None,
                                "summary": extracted_diffs[0]["diff_summary"] if extracted_diffs else fpath[:240],
                                "error_text": None,
                                "exit_code": 0,
                                "output_summary": "",
                            }
                        )
                    elif tlow in _CMD_TOOLS:
                        cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
                        if cmd and cmd not in commands_run:
                            commands_run.append(redact_secrets(cmd)[:240])
                        ev = {
                            "step_idx": step_index if step_index >= 0 else None,
                            "tool_name": "run_command",
                            "target_path": str(args.get("Cwd") or "")[:300] or None,
                            "summary": redact_secrets(cmd)[:240],
                            "error_text": None,
                            "exit_code": None,
                            "output_summary": "",
                        }
                        tool_events.append(ev)
                        last_cmd_event = ev
                        if call_id:
                            pending_by_call_id[call_id] = ev
                    elif tlow in _PLAN_TOOLS:
                        plan_text = str(args.get("plan") or "")
                        if not plan_text and isinstance(args.get("steps"), list):
                            step_titles = [
                                f"{s.get('status', 'pending')}: {s.get('title', '')}"
                                for s in args["steps"]
                                if isinstance(s, dict) and s.get("title")
                            ]
                            plan_text = "; ".join(step_titles)
                        if plan_text.strip():
                            plan_notes.append(redact_secrets(plan_text).strip()[:800])
        elif rec_type == "GENERIC":
            call_id = str(rec.get("tool_call_id") or rec.get("call_id") or "")
            exit_code, out_summary, err_str = _parse_exit_code_and_output(rec, raw_text)
            target_ev = pending_by_call_id.pop(call_id, None) if call_id else None
            if target_ev is None and last_cmd_event is not None and (exit_code is not None or out_summary):
                target_ev = last_cmd_event
                last_cmd_event = None
            if target_ev is not None:
                if exit_code is not None:
                    target_ev["exit_code"] = exit_code
                if out_summary:
                    target_ev["output_summary"] = out_summary
                if err_str:
                    target_ev["error_text"] = err_str
            if err_str and err_str not in errors:
                errors.append(err_str[:300])

        rec_err = rec.get("error")
        if isinstance(rec_err, str) and rec_err.strip():
            clean_err = redact_secrets(rec_err).strip()[:300]
            if clean_err and clean_err not in errors:
                errors.append(clean_err)

    return {
        "turns": turns,
        "user_inputs": user_inputs,
        "assistant_notes": assistant_notes,
        "files_modified": files_modified,
        "code_changes": code_changes,
        "tool_events": tool_events,
        "commands_run": commands_run,
        "errors": errors,
        "media_refs": media_refs,
        "plan_notes": plan_notes,
        "model_name": model_name,
        "last_step_index": last_step_index,
        "new_offset": new_offset,
        "lines_parsed": len(parsed_records),
    }


def build_checkpoint_markdown(
    *,
    conversation_id: str,
    project: str,
    user_inputs: list[str],
    assistant_notes: list[str],
    files_modified: list[str],
    code_changes: list[dict[str, Any]],
    assets: list[dict[str, Any]],
    errors: list[str],
    plan_notes: list[str],
) -> str:
    """Build a compact, secret-redacted Stop checkpoint summary for instant recall."""
    lines: list[str] = [f"### Stop Checkpoint (`{conversation_id[:16]}` | `{project}`)"]
    if user_inputs:
        lines.append(f"- **Last Request:** {user_inputs[-1][:260]}")
    if assistant_notes:
        lines.append(f"- **Latest Outcome:** {assistant_notes[-1][:340]}")
    if plan_notes:
        lines.append(f"- **Plan / Steps:** {plan_notes[-1][:260]}")
    if files_modified or code_changes:
        syms: list[str] = []
        for ch in code_changes:
            for s in ch.get("symbols") or []:
                if s not in syms:
                    syms.append(s)
        file_list = ", ".join(Path(f).name or f for f in files_modified[:6])
        sym_note = f" | symbols: {', '.join(syms[:6])}" if syms else ""
        lines.append(f"- **Code Diffs ({len(code_changes)}):** {file_list}{sym_note}")
    if assets:
        asset_desc = ", ".join(
            f"{a['orig_name']} [{a['asset_kind']}]" for a in assets[:6]
        )
        lines.append(f"- **Archived Uploads & Designs ({len(assets)}):** {asset_desc}")
    if errors:
        lines.append(f"- **Open Errors:** {'; '.join(errors[:2])}")
    return redact_secrets("\n".join(lines))[:2500]


def _save_auto_observations(
    store: MemoryStore,
    *,
    conversation_id: str,
    project: str,
    delta: dict[str, Any],
    assets: list[dict[str, Any]],
    now_epoch: int,
) -> list[dict[str, Any]]:
    saved: list[dict[str, Any]] = []
    if delta["plan_notes"]:
        latest_plan = delta["plan_notes"][-1]
        saved.append(
            store.save_observation(
                project=project,
                title=f"Plan captured ({conversation_id[:8]}): {latest_plan[:72]}",
                narrative=latest_plan,
                obs_type="architecture",
                files=delta["files_modified"][:8],
                concepts=["plan", "deep-capture"],
                session_id=conversation_id,
                created_at_epoch=now_epoch,
            )
        )
    if delta["errors"]:
        saved.append(
            store.save_observation(
                project=project,
                title=f"Command/tool error in {project}: {delta['errors'][0][:68]}",
                narrative="\n".join(delta["errors"][:3]),
                obs_type="bugfix",
                facts=delta["commands_run"][:4],
                files=delta["files_modified"][:8],
                concepts=["error-trace"],
                session_id=conversation_id,
                created_at_epoch=now_epoch,
            )
        )
    if delta["code_changes"]:
        all_syms: list[str] = []
        for ch in delta["code_changes"]:
            for sym in ch.get("symbols") or []:
                if sym not in all_syms:
                    all_syms.append(sym)
        diff_lines = [ch["diff_summary"] for ch in delta["code_changes"][:5] if ch.get("diff_summary")]
        saved.append(
            store.save_observation(
                project=project,
                title=f"Code changes ({len(delta['code_changes'])} diff(s)) in {project}",
                narrative="; ".join(diff_lines) or f"Updated {len(delta['files_modified'])} file(s).",
                obs_type="change",
                facts=all_syms[:8],
                files=delta["files_modified"][:10],
                concepts=["code-diff", *all_syms[:4]],
                session_id=conversation_id,
                created_at_epoch=now_epoch,
            )
        )
    if assets and len(saved) < 5:
        names = [a["orig_name"] for a in assets[:6]]
        kinds = sorted({a["asset_kind"] for a in assets})
        saved.append(
            store.save_observation(
                project=project,
                title=f"Archived {len(assets)} conversation asset(s) in {project}",
                narrative="Preserved uploads & designs: " + ", ".join(names),
                obs_type="discovery",
                facts=[f"{a['orig_name']} ({a['asset_kind']}, {a['size_bytes']}B)" for a in assets[:6]],
                files=names,
                concepts=kinds[:6],
                session_id=conversation_id,
                created_at_epoch=now_epoch,
            )
        )
    return saved[:5]


def _sync_tool_events(store: MemoryStore, *, conversation_id: str, project: str, new_events: list[dict[str, Any]]) -> None:
    if not new_events:
        return
    existing = store.get_tool_uses(conversation_id=conversation_id, limit=100)
    existing_keys = {
        (e.get("step_idx"), e.get("tool_name"), e.get("target_path") or "", e.get("summary") or "")
        for e in existing
    }
    for ev in new_events:
        key = (ev.get("step_idx"), ev["tool_name"], ev.get("target_path") or "", ev.get("summary") or "")
        if key in existing_keys:
            continue
        existing_keys.add(key)
        store.record_tool_event(
            conversation_id=conversation_id,
            project=project,
            tool_name=ev["tool_name"],
            step_idx=ev.get("step_idx"),
            target_path=ev.get("target_path"),
            summary=ev.get("summary") or "",
            error_text=ev.get("error_text"),
            exit_code=ev.get("exit_code"),
            output_summary=ev.get("output_summary") or "",
        )


def persist_deep_stop_capture(
    *,
    store: MemoryStore,
    data_dir: str | Path,
    conversation_id: str,
    project: str,
    workspace_root: str | None,
    model_name: str | None,
    transcript_path: str | Path,
    artifact_dir: str | Path | None = None,
    on_new_summary: Callable[[str, str, list[str], int], None] | None = None,
    max_asset_bytes: int | None = None,
    now_epoch: int | None = None,
) -> dict[str, Any]:
    """Capture transcript delta, code diffs, commands, and vault assets idempotently."""
    tpath_str = str(transcript_path)
    prev_offset, prev_step = store.get_transcript_cursor(conversation_id, tpath_str)
    delta = capture_transcript_deep(transcript_path, byte_offset=prev_offset)

    effective_proj = normalize_project_name(project or "antigravity-global")
    epoch = int(now_epoch) if now_epoch is not None else int(time.time())
    cap = resolve_max_asset_bytes(max_asset_bytes)

    art_path = Path(artifact_dir) if artifact_dir else None
    has_art_dir = bool(art_path and art_path.is_dir())
    archived_assets: list[dict[str, Any]] = []
    if has_art_dir or delta["media_refs"]:
        archived_assets = scan_and_archive_conversation_assets(
            art_path if has_art_dir else None,
            data_dir=data_dir,
            conversation_id=conversation_id,
            project=effective_proj,
            store=store,
            media_refs=delta["media_refs"],
            max_bytes=cap,
        )

    should_persist = bool(
        (delta["lines_parsed"] > 0 and (delta["user_inputs"] or delta["files_modified"] or delta["assistant_notes"]))
        or archived_assets
        or delta["code_changes"]
    )

    if should_persist:
        store.upsert_session(
            conversation_id=conversation_id,
            project=effective_proj,
            workspace_path=workspace_root,
            model_name=delta["model_name"] or model_name,
            user_prompt=delta["user_inputs"][0] if delta["user_inputs"] else None,
            status="completed",
            completed_at_epoch=epoch,
        )
        for turn in delta["turns"]:
            store.save_turn(
                conversation_id=conversation_id,
                project=effective_proj,
                step_index=turn["step_index"],
                role=turn["role"],
                content=turn["content"],
                norm_content=turn["norm_content"],
                media=turn["media"],
                created_at_epoch=turn.get("created_at_epoch") or epoch,
            )
        for ch in delta["code_changes"]:
            store.save_code_change(
                conversation_id=conversation_id,
                project=effective_proj,
                step_index=ch["step_index"],
                tool_name=ch["tool_name"],
                file_path=ch["file_path"],
                language=ch["language"],
                change_kind=ch["change_kind"],
                before_snippet=ch["before_snippet"],
                after_snippet=ch["after_snippet"],
                diff_summary=ch["diff_summary"],
                symbols=ch["symbols"],
                created_at_epoch=epoch,
            )
        _sync_tool_events(
            store,
            conversation_id=conversation_id,
            project=effective_proj,
            new_events=delta["tool_events"],
        )

        request_text = " | ".join(delta["user_inputs"][-3:]) or (
            f"Captured {len(archived_assets)} asset(s)" if archived_assets else ""
        )
        completed_text = delta["assistant_notes"][-1] if delta["assistant_notes"] else ""
        learned_parts: list[str] = []
        if delta["files_modified"]:
            learned_parts.append(f"Modified {len(delta['files_modified'])} file(s).")
        if delta["code_changes"]:
            learned_parts.append(f"Captured {len(delta['code_changes'])} diff(s).")
        if archived_assets:
            learned_parts.append(f"Archived {len(archived_assets)} upload/design asset(s).")
        if delta["errors"]:
            learned_parts.append("Errors observed: " + "; ".join(delta["errors"][:3]))

        summary_res = store.save_session_summary(
            conversation_id=conversation_id,
            project=effective_proj,
            request=request_text,
            completed=completed_text,
            learned=" ".join(learned_parts),
            next_steps=delta["plan_notes"][-1][:400] if delta["plan_notes"] else "",
            files_edited=delta["files_modified"],
            created_at_epoch=epoch,
        )
        _save_auto_observations(
            store,
            conversation_id=conversation_id,
            project=effective_proj,
            delta=delta,
            assets=archived_assets,
            now_epoch=epoch,
        )
        checkpoint_md = build_checkpoint_markdown(
            conversation_id=conversation_id,
            project=effective_proj,
            user_inputs=delta["user_inputs"],
            assistant_notes=delta["assistant_notes"],
            files_modified=delta["files_modified"],
            code_changes=delta["code_changes"],
            assets=archived_assets,
            errors=delta["errors"],
            plan_notes=delta["plan_notes"],
        )
        store.update_observer_checkpoint(conversation_id, checkpoint_md)

        if on_new_summary is not None and not summary_res.get("duplicate", False):
            on_new_summary(request_text, completed_text, delta["files_modified"], epoch)

    if delta["new_offset"] != prev_offset:
        store.set_transcript_cursor(
            conversation_id,
            tpath_str,
            delta["new_offset"],
            max(prev_step, delta["last_step_index"]),
        )

    return {
        "conversation_id": conversation_id,
        "project": effective_proj,
        "lines_parsed": delta["lines_parsed"],
        "turns_saved": len(delta["turns"]),
        "code_changes_saved": len(delta["code_changes"]),
        "assets_saved": len(archived_assets),
        "new_offset": delta["new_offset"],
    }
