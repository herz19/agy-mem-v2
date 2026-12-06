"""Secret redaction, project path resolution, and input sanitization."""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

REDACTED = "[REDACTED]"

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    # OpenAI / Anthropic style keys
    re.compile(r"\bsk-(?:proj-|ant-|live-|test-)?[A-Za-z0-9_-]{16,}\b"),
    # Google API keys
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    # GitHub tokens
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    # AWS access keys
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    # Bearer tokens & JWTs
    re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/-]{16,}=*"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{4,}\b"),
    # Generic env/config secret assignments
    re.compile(
        r"(?i)(\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|secret[_-]?key|private[_-]?key|password|passwd|client[_-]?secret)\s*[:=]\s*['\"]?)([^\s'\",;]{8,})(['\"]?)"
    ),
)

_PROJECT_MARKERS: tuple[str, ...] = (
    ".git",
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "tsconfig.json",
    "MEMORY.md",
)


def redact_secrets(text: str | None) -> str:
    """Mask known credential, JWT, and API key patterns in free text."""
    if not text:
        return ""
    result = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 1:
            result = pattern.sub(rf"\1{REDACTED}", result)
        elif pattern.groups == 3:
            result = pattern.sub(rf"\1{REDACTED}\3", result)
        else:
            result = pattern.sub(REDACTED, result)
    return result


def normalize_dir_key(path_text: str | None) -> str | None:
    """Return a canonical normalized directory string for comparison."""
    if not path_text or not path_text.strip():
        return None
    try:
        resolved = str(Path(path_text.strip()).resolve()).rstrip("\\/")
    except OSError:
        resolved = path_text.strip().rstrip("\\/")
    return resolved.lower() if os.name == "nt" else resolved


def _generic_directory_keys() -> set[str]:
    home = Path.home()
    candidates = (
        home,
        home / ".gemini",
        home / ".gemini" / "antigravity",
        home / ".gemini" / "antigravity" / "brain",
        home / ".gemini" / "antigravity" / "scratch",
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
    )
    keys: set[str] = set()
    for c in candidates:
        k = normalize_dir_key(str(c))
        if k:
            keys.add(k)
    return keys


def is_generic_directory(path_text: str | None) -> bool:
    """Return True when path_text points to a non-project generic user folder."""
    key = normalize_dir_key(path_text)
    if key is None:
        return True
    return key in _generic_directory_keys()


def normalize_project_name(raw: str | None) -> str:
    """Extract a concise, stable project identifier from a path or plain name."""
    if not raw or not raw.strip():
        return "global"
    cleaned = raw.strip().rstrip("\\/")
    if "/" in cleaned or "\\" in cleaned:
        parts = [p for p in re.split(r"[\\/]+", cleaned) if p]
        name = parts[-1] if parts else "global"
    else:
        name = cleaned
    name = re.sub(r"[^\w.\-\u0600-\u06FF]+", "-", name).strip("-")
    return name or "global"


def resolve_active_workspace(
    workspace_paths: Iterable[str] | None = None,
    cwd: str | None = None,
    target_file: str | None = None,
) -> tuple[str | None, str | None]:
    """Resolve (project_name, workspace_root) while filtering generic user folders."""
    ws_list = [p.strip() for p in (workspace_paths or []) if isinstance(p, str) and p.strip()]

    if target_file and target_file.strip():
        tf = target_file.strip()
        tf_path = Path(tf)
        if not tf_path.is_absolute():
            if cwd and cwd.strip() and not is_generic_directory(cwd):
                tf = str(Path(cwd.strip()) / tf_path)
            else:
                tf = ""
        if tf:
            found = _find_project_root_for_file(tf)
            if found and not is_generic_directory(found):
                return normalize_project_name(found), found

    for ws in ws_list:
        if not is_generic_directory(ws):
            return normalize_project_name(ws), str(Path(ws).resolve())

    if cwd and cwd.strip() and not is_generic_directory(cwd):
        return normalize_project_name(cwd), str(Path(cwd).resolve())

    return None, None


def _find_project_root_for_file(file_path: str) -> str | None:
    try:
        current = Path(file_path).resolve().parent
    except OSError:
        return None
    for _ in range(12):
        if is_generic_directory(str(current)):
            return None
        for marker in _PROJECT_MARKERS:
            if (current / marker).exists():
                return str(current)
        if current.parent == current:
            break
        current = current.parent
    return None
