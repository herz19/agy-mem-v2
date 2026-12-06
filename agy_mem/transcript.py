"""Incremental, zero-API transcript.jsonl parser for Antigravity sessions."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agy_mem.sanitize import redact_secrets

_WRITE_TOOLS: frozenset[str] = frozenset({"edit_file", "write_file", "replace_file_content", "multi_replace_file_content"})
_CMD_TOOLS: frozenset[str] = frozenset({"run_command"})
_USER_REQUEST_RE = re.compile(
    r"<USER_REQUEST(?:\s[^>]*)?>(.*?)</USER_REQUEST>",
    re.IGNORECASE | re.DOTALL,
)
_WRAPPER_BLOCK_RE = re.compile(
    r"<(?P<tag>ADDITIONAL_METADATA|SKILL|PLAN|SLASH[_-]COMMAND|COMMAND(?:[_-](?:NAME|ARGS|MESSAGE|INSTRUCTIONS))?|WORKFLOW)(?:\s[^>]*)?>.*?</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)
_TRAILING_SLASH_CMD_RE = re.compile(
    r"(?:\r?\n)+\s*(?:<(?:SLASH[_-]COMMAND|COMMAND(?:[_-](?:NAME|ARGS|MESSAGE|INSTRUCTIONS))?|WORKFLOW)[^>]*>[\s\S]*|(?:#+\s*)?The user invoked the /[^\n]+[\s\S]*)$",
    re.IGNORECASE,
)
_EXCESS_BLANKS_RE = re.compile(r"\n{3,}")


def clean_user_input(raw_text: str) -> str:
    """Extract trimmed <USER_REQUEST> body when Antigravity XML wrappers are present."""
    if not raw_text:
        return ""
    matches = _USER_REQUEST_RE.findall(raw_text)
    if not matches:
        return raw_text.strip()
    cleaned_parts: list[str] = []
    for body in matches:
        stripped = _WRAPPER_BLOCK_RE.sub("", body)
        stripped = _TRAILING_SLASH_CMD_RE.sub("", stripped)
        stripped = _EXCESS_BLANKS_RE.sub("\n\n", stripped).strip()
        if stripped:
            cleaned_parts.append(stripped)
    return "\n\n".join(cleaned_parts).strip()


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                txt = item.get("text") or item.get("content") or ""
                if isinstance(txt, str) and txt.strip():
                    parts.append(txt.strip())
        return "\n".join(parts).strip()
    if isinstance(content, dict):
        txt = content.get("text") or content.get("content") or ""
        return str(txt).strip() if txt else ""
    return ""


def _append_unique(items: list[str], value: str, max_len: int = 400) -> None:
    cleaned = redact_secrets(value).strip()[:max_len]
    if cleaned and cleaned not in items:
        items.append(cleaned)


def parse_transcript_delta(transcript_path: str | Path, *, byte_offset: int = 0) -> dict[str, Any]:
    """Read only newly appended complete JSONL lines starting at byte_offset."""
    path = Path(transcript_path)
    empty = {
        "user_inputs": [],
        "assistant_notes": [],
        "files_modified": [],
        "commands_run": [],
        "errors": [],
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

    user_inputs: list[str] = []
    assistant_notes: list[str] = []
    files_modified: list[str] = []
    commands_run: list[str] = []
    errors: list[str] = []
    model_name: str | None = None
    last_step_index = -1
    lines_parsed = 0

    with path.open("rb") as fh:
        fh.seek(start_offset)
        raw_chunk = fh.read()

    # Only advance past the last complete newline so partial writes are retried safely.
    last_nl = raw_chunk.rfind(b"\n")
    if last_nl == -1:
        empty["new_offset"] = start_offset
        return empty

    complete_bytes = raw_chunk[: last_nl + 1]
    new_offset = start_offset + len(complete_bytes)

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

        lines_parsed += 1
        step_idx = rec.get("step_index")
        if isinstance(step_idx, int) and step_idx > last_step_index:
            last_step_index = step_idx

        if isinstance(rec.get("model"), str) and rec["model"].strip():
            model_name = rec["model"].strip()

        rec_type = str(rec.get("type") or "").upper()
        text = _extract_text(rec.get("content"))

        if rec_type == "USER_INPUT" and text:
            cleaned_input = clean_user_input(text)
            if cleaned_input:
                _append_unique(user_inputs, cleaned_input, max_len=1000)
        elif rec_type == "PLANNER_RESPONSE":
            if text:
                _append_unique(assistant_notes, text, max_len=1200)
            tool_calls = rec.get("tool_calls")
            if isinstance(tool_calls, list):
                for tc in tool_calls:
                    if not isinstance(tc, dict):
                        continue
                    tname = str(tc.get("name") or "").lower()
                    args = tc.get("args") or tc.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    if not isinstance(args, dict):
                        continue
                    if tname in _WRITE_TOOLS:
                        fpath = args.get("Path") or args.get("path") or args.get("TargetFile")
                        if isinstance(fpath, str) and fpath.strip():
                            _append_unique(files_modified, fpath, max_len=300)
                    elif tname in _CMD_TOOLS:
                        cmd = args.get("CommandLine") or args.get("command")
                        if isinstance(cmd, str) and cmd.strip():
                            _append_unique(commands_run, cmd, max_len=240)

        err = rec.get("error")
        if isinstance(err, str) and err.strip():
            _append_unique(errors, err, max_len=300)

    return {
        "user_inputs": user_inputs,
        "assistant_notes": assistant_notes,
        "files_modified": files_modified,
        "commands_run": commands_run,
        "errors": errors,
        "model_name": model_name,
        "last_step_index": last_step_index,
        "new_offset": new_offset,
        "lines_parsed": lines_parsed,
    }
