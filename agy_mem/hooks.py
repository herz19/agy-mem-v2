"""Fail-open Antigravity lifecycle hooks handler (SessionStart, PreInvocation, PostToolUse, Stop)."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from agy_mem.db import MemoryStore, utc_iso
from agy_mem.deep_capture import extract_code_changes_from_tool_call, persist_deep_stop_capture
from agy_mem.paths import resolve_data_dir
from agy_mem.pre_invocation import match_prompt_for_observer
from agy_mem.sanitize import redact_secrets, resolve_active_workspace

MAX_MEMORY_MD_CHARS = 8000
MAX_MEMORY_MD_ENTRY_CHARS = 400
MAX_MEMORY_MD_FILE_BYTES = 256 * 1024
MEMORY_MD_SECTION_HEADER = "## agy-mem Session Log"
_SESSION_LOG_HEADING_RE = re.compile(r"(?m)^##\s+agy-mem Session Log[ \t]*\r?$")
_NEXT_H2_HEADING_RE = re.compile(r"(?m)^#{1,2}\s+\S")


def _should_sync_memory_md() -> bool:
    raw = os.environ.get("AGY_MEM_SYNC_MEMORY_MD", "").strip().lower()
    return raw in {"1", "true"}


def _format_memory_md_entry(
    *,
    epoch: int,
    request_text: str,
    completed_text: str,
    files_edited: list[str],
) -> str:
    ts = utc_iso(epoch)
    req_clean = " ".join(redact_secrets(request_text).split())[:140]
    comp_clean = " ".join(redact_secrets(completed_text).split())[:160]

    parts: list[str] = []
    if req_clean:
        parts.append(req_clean)
    if comp_clean and comp_clean != req_clean:
        parts.append(comp_clean)

    summary_body = " — ".join(parts) if parts else f"Updated {len(files_edited)} file(s)"
    file_suffix = ""
    if files_edited:
        names = [Path(f).name or f for f in files_edited[:3]]
        extra = f" +{len(files_edited) - 3}" if len(files_edited) > 3 else ""
        file_suffix = f" (files: {', '.join(names)}{extra})"

    raw_line = f"- [{ts}] {summary_body}{file_suffix}"
    safe_line = " ".join(redact_secrets(raw_line).split())
    if len(safe_line) > MAX_MEMORY_MD_ENTRY_CHARS:
        safe_line = safe_line[: MAX_MEMORY_MD_ENTRY_CHARS - 3].rstrip() + "..."
    return safe_line


def _append_workspace_memory_md(
    workspace_root: str | None,
    *,
    data_dir: str | Path,
    epoch: int,
    request_text: str,
    completed_text: str,
    files_edited: list[str],
) -> bool:
    """Append a concise, secret-redacted entry to <ws_root>/MEMORY.md (fail-open)."""
    if not workspace_root:
        return False
    ws_dir = Path(workspace_root)
    if not ws_dir.is_dir():
        return False

    mem_file = ws_dir / "MEMORY.md"
    entry_line = _format_memory_md_entry(
        epoch=epoch,
        request_text=request_text,
        completed_text=completed_text,
        files_edited=files_edited,
    )

    try:
        if mem_file.exists():
            if not mem_file.is_file():
                raise OSError(f"{mem_file} exists and is not a regular file")
            if mem_file.stat().st_size >= MAX_MEMORY_MD_FILE_BYTES:
                return False
            existing = mem_file.read_text(encoding="utf-8", errors="replace")
        else:
            existing = ""

        heading_match = _SESSION_LOG_HEADING_RE.search(existing)
        if heading_match is not None:
            after_heading_pos = heading_match.end()
            next_heading = _NEXT_H2_HEADING_RE.search(existing, pos=after_heading_pos)
            if next_heading is not None:
                before = existing[: next_heading.start()].rstrip("\r\n")
                after = existing[next_heading.start() :]
                updated = f"{before}\n{entry_line}\n\n{after}"
            else:
                sep = "" if existing.endswith("\n") else "\n"
                updated = f"{existing}{sep}{entry_line}\n"
        elif existing.strip():
            updated = f"{existing.rstrip()}\n\n{MEMORY_MD_SECTION_HEADER}\n{entry_line}\n"
        else:
            updated = f"{MEMORY_MD_SECTION_HEADER}\n{entry_line}\n"

        mem_file.write_text(updated, encoding="utf-8")
        return True
    except OSError as exc:
        _log_hook_error(Path(data_dir), "Stop:memory_md", exc)
        return False


def _read_workspace_memory_md(workspace_root: str | None) -> str:
    if not workspace_root:
        return ""
    mem_file = Path(workspace_root) / "MEMORY.md"
    if not mem_file.is_file():
        return ""
    try:
        text = mem_file.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""
    if not text:
        return ""
    if len(text) > MAX_MEMORY_MD_CHARS:
        text = "...(older entries truncated)\n" + text[-MAX_MEMORY_MD_CHARS:]
    return f"### Workspace MEMORY.md ({mem_file})\n{redact_secrets(text)}"


def _extract_tool_target(tool_call: dict[str, Any]) -> tuple[str, str | None, str]:
    tool_name = str(tool_call.get("name") or "")
    args = tool_call.get("args") or {}
    if not isinstance(args, dict):
        return tool_name, None, ""
    target_path = args.get("Path") or args.get("path") or args.get("TargetFile")
    target_str = str(target_path) if isinstance(target_path, str) and target_path.strip() else None
    cmd = args.get("CommandLine") or args.get("command") or ""
    summary = str(cmd)[:240] if cmd else (target_str or "")
    return tool_name, target_str, summary


def _extract_prompt_text(payload: dict[str, Any]) -> str:
    for key in ("lastUserInput", "userPrompt", "prompt", "user_input"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val
        if isinstance(val, dict):
            nested = val.get("text") or val.get("content") or ""
            if isinstance(nested, str) and nested.strip():
                return nested
    return ""


def _resolve_artifact_dir(payload: dict[str, Any], transcript_path: str) -> Path | None:
    explicit = payload.get("artifactDirectoryPath") or payload.get("artifactDir")
    if isinstance(explicit, str) and explicit.strip():
        cand = Path(explicit.strip())
        if cand.is_dir():
            return cand
    tp = Path(transcript_path)
    if (
        tp.name == "transcript.jsonl"
        and tp.parent.name == "logs"
        and tp.parent.parent.name == ".system_generated"
    ):
        parent_dir = tp.parent.parent.parent
        if parent_dir.is_dir():
            return parent_dir
    return None


def handle_hook_payload(payload: dict[str, Any], *, data_dir: str | Path) -> dict[str, Any]:
    """Process one Antigravity hook stdin JSON payload and return stdout JSON response."""
    event = str(payload.get("hookEventName") or "")
    conv_id = str(payload.get("conversationId") or "default")
    workspace_paths = payload.get("workspacePaths") if isinstance(payload.get("workspacePaths"), list) else []
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    model_name = payload.get("modelName") if isinstance(payload.get("modelName"), str) else None

    db_path = Path(data_dir) / "agy-mem.db"

    if event == "SessionStart":
        project, ws_root = resolve_active_workspace(workspace_paths=workspace_paths, cwd=cwd)
        if not project:
            return {}
        sections: list[str] = []
        with MemoryStore(db_path) as store:
            store.upsert_session(
                conversation_id=conv_id,
                project=project,
                workspace_path=ws_root,
                model_name=model_name,
                status="active",
            )
            ctx = store.build_session_context(project=project, observation_limit=12, summary_limit=4)
            if ctx["markdown"]:
                sections.append(ctx["markdown"])

        mem_md = _read_workspace_memory_md(ws_root)
        if mem_md:
            sections.append(mem_md)

        if not sections:
            return {}
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": "\n\n---\n\n".join(sections),
                    }
                }
            ]
        }

    if event == "PreInvocation":
        prompt_text = _extract_prompt_text(payload)
        if not prompt_text.strip():
            return {}
        project, _ = resolve_active_workspace(workspace_paths=workspace_paths, cwd=cwd)
        with MemoryStore(db_path) as store:
            match_res = match_prompt_for_observer(
                store,
                prompt_text=prompt_text,
                current_conversation_id=conv_id,
                project=project,
            )
        if match_res["action"] in {"mute", "inject_high", "inject_medium"}:
            sys_msg: dict[str, Any] = {"systemMessage": match_res["system_message"]}
            if match_res.get("user_markdown"):
                sys_msg["metadata"] = {"user_markdown": match_res["user_markdown"]}
            return {"injectSteps": [{"systemMessage": sys_msg}]}
        return {}

    if event == "PostToolUse":
        tool_call = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
        tool_name, target_path, summary = _extract_tool_target(tool_call)
        if not tool_name:
            return {}
        project, ws_root = resolve_active_workspace(
            workspace_paths=workspace_paths,
            cwd=cwd,
            target_file=target_path,
        )
        effective_proj = project or "antigravity-global"
        step_idx = payload.get("stepIdx") if isinstance(payload.get("stepIdx"), int) else None
        error_text = payload.get("error") if isinstance(payload.get("error"), str) and payload.get("error") else None
        exit_code = (
            payload.get("exitCode")
            if isinstance(payload.get("exitCode"), int)
            else (payload.get("exit_code") if isinstance(payload.get("exit_code"), int) else None)
        )
        raw_out = payload.get("output") or payload.get("toolOutput") or ""
        out_summary = redact_secrets(str(raw_out)).strip()[:450] if raw_out else ""

        with MemoryStore(db_path) as store:
            store.upsert_session(
                conversation_id=conv_id,
                project=effective_proj,
                workspace_path=ws_root,
                model_name=model_name,
                status="active",
            )
            store.record_tool_event(
                conversation_id=conv_id,
                project=effective_proj,
                step_idx=step_idx,
                tool_name=tool_name,
                target_path=target_path,
                summary=summary,
                error_text=error_text,
                exit_code=exit_code,
                output_summary=out_summary,
            )
            raw_args = tool_call.get("args") or tool_call.get("arguments") or {}
            for ch in extract_code_changes_from_tool_call(
                tool_name,
                raw_args,
                step_index=step_idx if step_idx is not None else -1,
            ):
                store.save_code_change(
                    conversation_id=conv_id,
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
                )
        return {}

    if event == "Stop":
        term_reason = str(payload.get("terminationReason") or "")
        cont_active = bool(payload.get("continuationActive", False))
        if term_reason != "NO_TOOL_CALL" or cont_active:
            return {"decision": "allow"}

        project, ws_root = resolve_active_workspace(workspace_paths=workspace_paths, cwd=cwd)
        transcript_path = payload.get("transcriptPath")
        if not isinstance(transcript_path, str) or not transcript_path.strip():
            return {"decision": "allow"}

        effective_proj = project or "antigravity-global"
        artifact_dir = _resolve_artifact_dir(payload, transcript_path)

        def _sync_md_cb(req: str, comp: str, files: list[str], ep: int) -> None:
            if _should_sync_memory_md():
                _append_workspace_memory_md(
                    ws_root,
                    data_dir=data_dir,
                    epoch=ep,
                    request_text=req,
                    completed_text=comp,
                    files_edited=files,
                )

        with MemoryStore(db_path) as store:
            persist_deep_stop_capture(
                store=store,
                data_dir=data_dir,
                conversation_id=conv_id,
                project=effective_proj,
                workspace_root=ws_root,
                model_name=model_name,
                transcript_path=transcript_path,
                artifact_dir=artifact_dir,
                on_new_summary=_sync_md_cb if ws_root else None,
            )
        return {"decision": "allow"}

    return {}


def _log_hook_error(data_dir: Path, event_name: str, exc: Exception) -> None:
    try:
        log_dir = data_dir / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now(tz=datetime.timezone.utc).isoformat()
        with (log_dir / "hook-errors.log").open("a", encoding="utf-8") as fh:
            fh.write(f"[{ts}] [{event_name or 'unknown'}] {type(exc).__name__}: {exc}\n")
    except OSError as log_exc:
        sys.stderr.write(f"agy-mem hook error logging failed: {log_exc}; original: {exc}\n")


def _resolve_default_data_dir() -> Path:
    return resolve_data_dir()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Antigravity lifecycle hook entrypoint for agy-mem")
    parser.add_argument("--data-dir", default="", help="Directory holding agy-mem.db and logs")
    args = parser.parse_args(argv)
    data_dir = resolve_data_dir(args.data_dir)

    event_name = ""
    try:
        raw_stdin = sys.stdin.read().lstrip("\ufeff").strip()
        if not raw_stdin:
            sys.stdout.write("{}")
            return 0
        payload = json.loads(raw_stdin)
        if not isinstance(payload, dict):
            sys.stdout.write("{}")
            return 0
        event_name = str(payload.get("hookEventName") or "")
        result = handle_hook_payload(payload, data_dir=data_dir)
        sys.stdout.write(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - hooks MUST fail open to protect Antigravity loop
        _log_hook_error(data_dir, event_name, exc)
        fallback = {"decision": "allow"} if event_name == "Stop" else {}
        sys.stdout.write(json.dumps(fallback))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
