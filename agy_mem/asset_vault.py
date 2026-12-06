"""Content-addressed SHA-256 asset vault for uploaded files and generated designs."""
from __future__ import annotations

import hashlib
import html
import mimetypes
import os
import re
import shutil
import struct
import sys
from pathlib import Path
from typing import Any, Sequence
from urllib.parse import unquote, urlparse

from agy_mem.db import MemoryStore
from agy_mem.sanitize import redact_secrets

DEFAULT_MAX_ASSET_BYTES = 15 * 1024 * 1024
_CHUNK_BYTES = 64 * 1024
_MAX_PREVIEW_CHARS = 2000

_IMAGE_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg"})
_DOC_EXTS: frozenset[str] = frozenset({".pdf", ".docx", ".xlsx", ".pptx", ".csv", ".txt", ".md"})
_DESIGN_EXTS: frozenset[str] = frozenset({".html", ".htm", ".svg", ".css", ".png", ".jpg", ".jpeg", ".webp"})
_TEXT_EXTS: frozenset[str] = frozenset(
    {".md", ".txt", ".json", ".css", ".scss", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".sql", ".yaml", ".yml", ".csv", ".xml", ".svg"}
)
_SCRATCH_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg", ".html", ".htm", ".md", ".json"})

_SKIP_FILENAMES: frozenset[str] = frozenset({".ds_store", "thumbs.db", "desktop.ini"})
_SKIP_SUFFIXES: tuple[str, ...] = (".metadata.json", ".resolved", ".tmp", ".log", ".lock")
_SKIP_PREFIXES: tuple[str, ...] = ("edge_profile", "tmp_", ".tmp")

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>[\s\S]*?</\1>", re.IGNORECASE)
_TITLE_RE = re.compile(r"<title\b[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_PDF_TITLE_RE = re.compile(r"/Title\s*\(([^)]{1,200})\)")


def resolve_max_asset_bytes(override: int | None = None) -> int:
    """Resolve per-file byte limit for blob archiving from override or environment."""
    if override is not None:
        val = int(override)
        if val <= 0:
            raise ValueError("max_bytes must be a positive integer")
        return val
    raw_env = os.environ.get("AGY_MEM_MAX_ASSET_BYTES", "").strip()
    if raw_env:
        try:
            parsed = int(raw_env)
            if parsed > 0:
                return parsed
        except ValueError as exc:
            sys.stderr.write(f"agy-mem ignoring invalid AGY_MEM_MAX_ASSET_BYTES='{raw_env}': {exc}\n")
    return DEFAULT_MAX_ASSET_BYTES


def _should_skip_filename(name: str) -> bool:
    low = name.lower()
    if low in _SKIP_FILENAMES:
        return True
    if low.startswith(_SKIP_PREFIXES) or low.endswith(_SKIP_SUFFIXES):
        return True
    if ".resolved" in low:
        return True
    return False


def _classify_upload_kind(ext: str) -> str:
    low = ext.lower()
    if low in _IMAGE_EXTS:
        return "upload_image"
    if low in _DOC_EXTS:
        return "upload_doc"
    return "upload_file"


def _classify_artifact_kind(ext: str, *, in_scratch: bool = False) -> str:
    low = ext.lower()
    prefix = "scratch" if in_scratch else "artifact"
    if low in _DESIGN_EXTS:
        return f"{prefix}_design"
    if low in _DOC_EXTS or low == ".json":
        return f"{prefix}_doc"
    return f"{prefix}_file"


def _read_png_dimensions(raw: bytes) -> tuple[int, int] | None:
    if len(raw) >= 24 and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR":
        w, h = struct.unpack(">II", raw[16:24])
        return int(w), int(h)
    return None


def extract_asset_preview(src_path: Path, size_bytes: int) -> str:
    """Extract a compact, secret-redacted textual summary or dimensions for indexing."""
    ext = src_path.suffix.lower()
    try:
        if ext == ".png":
            with src_path.open("rb") as fh:
                head = fh.read(32)
            dims = _read_png_dimensions(head)
            if dims:
                return f"PNG image {dims[0]}x{dims[1]} ({size_bytes} bytes): {src_path.name}"
            return f"PNG image ({size_bytes} bytes): {src_path.name}"

        if ext in {".html", ".htm"}:
            with src_path.open("rb") as fh:
                raw_text = fh.read(32 * 1024).decode("utf-8", errors="replace")
            title_match = _TITLE_RE.search(raw_text)
            title = html.unescape(title_match.group(1)).strip() if title_match else ""
            no_scripts = _SCRIPT_STYLE_RE.sub(" ", raw_text)
            plain = html.unescape(_TAG_RE.sub(" ", no_scripts))
            collapsed = " ".join(plain.split())
            combined = f"[{title}] {collapsed}" if title else collapsed
            return redact_secrets(combined)[:_MAX_PREVIEW_CHARS]

        if ext in _TEXT_EXTS:
            with src_path.open("rb") as fh:
                raw_text = fh.read(16 * 1024).decode("utf-8", errors="replace")
            collapsed = "\n".join(line.rstrip() for line in raw_text.splitlines()[:80]).strip()
            return redact_secrets(collapsed)[:_MAX_PREVIEW_CHARS]

        if ext == ".pdf":
            with src_path.open("rb") as fh:
                raw_pdf = fh.read(16 * 1024).decode("latin-1", errors="ignore")
            title_match = _PDF_TITLE_RE.search(raw_pdf)
            if title_match:
                title = redact_secrets(title_match.group(1).strip())
                return f"PDF document ({size_bytes} bytes) Title: {title}"[:_MAX_PREVIEW_CHARS]
            return f"PDF document ({size_bytes} bytes): {src_path.name}"
    except OSError as exc:
        return f"Unreadable asset {src_path.name} ({size_bytes} bytes): {type(exc).__name__}"

    label = ext.lstrip(".").upper() or "Binary"
    return f"{label} asset ({size_bytes} bytes): {src_path.name}"


def archive_file(
    src_path: Path,
    *,
    data_dir: Path,
    max_bytes: int | None = None,
) -> dict[str, Any] | None:
    """Copy a file atomically into <data_dir>/blobs/<sha[:2]>/<sha><ext> if <= cap."""
    try:
        if not src_path.is_file():
            return None
        cap = resolve_max_asset_bytes(max_bytes)
        hasher = hashlib.sha256()
        total_size = 0
        with src_path.open("rb") as fh:
            while True:
                chunk = fh.read(_CHUNK_BYTES)
                if not chunk:
                    break
                hasher.update(chunk)
                total_size += len(chunk)
    except OSError as exc:
        sys.stderr.write(f"agy-mem asset scan skipped {src_path}: {exc}\n")
        return None

    sha256 = hasher.hexdigest()
    mime_guess, _ = mimetypes.guess_type(str(src_path))
    mime_type = mime_guess or "application/octet-stream"
    ext = src_path.suffix.lower()[:16]
    preview = extract_asset_preview(src_path, total_size)

    if total_size > cap:
        return {
            "orig_name": src_path.name,
            "orig_path": str(src_path),
            "rel_blob_path": "",
            "sha256": sha256,
            "mime_type": mime_type,
            "size_bytes": total_size,
            "preview_text": f"[Asset exceeds max blob cap: {total_size} > {cap} bytes] {preview}"[:_MAX_PREVIEW_CHARS],
            "truncated_by_cap": True,
        }

    rel_blob = f"blobs/{sha256[:2]}/{sha256}{ext}"
    dest = Path(data_dir) / "blobs" / sha256[:2] / f"{sha256}{ext}"
    try:
        if not dest.is_file():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp_dest = dest.parent / f".{sha256}.{os.getpid()}.tmp"
            with src_path.open("rb") as src_fh, tmp_dest.open("wb") as dst_fh:
                shutil.copyfileobj(src_fh, dst_fh, length=_CHUNK_BYTES)
            os.replace(tmp_dest, dest)
    except OSError as exc:
        sys.stderr.write(f"agy-mem blob write failed for {src_path}: {exc}\n")
        return None

    return {
        "orig_name": src_path.name,
        "orig_path": str(src_path),
        "rel_blob_path": rel_blob,
        "sha256": sha256,
        "mime_type": mime_type,
        "size_bytes": total_size,
        "preview_text": preview,
        "truncated_by_cap": False,
    }


def _resolve_media_path(raw_ref: str) -> Path | None:
    cleaned = raw_ref.strip()
    if not cleaned:
        return None
    if cleaned.lower().startswith("file://"):
        parsed = urlparse(cleaned)
        local_path = unquote(parsed.path or "")
        if os.name == "nt" and len(local_path) >= 3 and local_path[0] == "/" and local_path[2] == ":":
            local_path = local_path[1:]
        return Path(local_path) if local_path else None
    return Path(cleaned)


def scan_and_archive_conversation_assets(
    artifact_dir: str | Path | None,
    *,
    data_dir: str | Path,
    conversation_id: str,
    project: str,
    store: MemoryStore,
    media_refs: Sequence[Any] | None = None,
    max_bytes: int | None = None,
) -> list[dict[str, Any]]:
    """Archive uploaded files, designs, docs, and media refs for a conversation."""
    data_root = Path(data_dir)
    cap = resolve_max_asset_bytes(max_bytes)
    candidates: list[tuple[Path, str, int]] = []
    seen_paths: set[str] = set()

    def add_candidate(file_path: Path, kind: str, step_idx: int) -> None:
        try:
            key = str(file_path.resolve()).lower() if os.name == "nt" else str(file_path.resolve())
        except OSError:
            key = str(file_path)
        if key in seen_paths:
            return
        seen_paths.add(key)
        candidates.append((file_path, kind, step_idx))

    if artifact_dir:
        art_root = Path(artifact_dir)
        if art_root.is_dir():
            uploads_dir = art_root / ".user_uploaded"
            if uploads_dir.is_dir():
                for child in sorted(uploads_dir.iterdir()):
                    if child.is_file() and not _should_skip_filename(child.name):
                        add_candidate(child, _classify_upload_kind(child.suffix), -1)

            for child in sorted(art_root.iterdir()):
                if not child.is_file() or _should_skip_filename(child.name):
                    continue
                add_candidate(child, _classify_artifact_kind(child.suffix, in_scratch=False), -1)

            scratch_dir = art_root / "scratch"
            if scratch_dir.is_dir():
                for child in sorted(scratch_dir.iterdir()):
                    if (
                        child.is_file()
                        and not _should_skip_filename(child.name)
                        and child.suffix.lower() in _SCRATCH_EXTS
                    ):
                        add_candidate(child, _classify_artifact_kind(child.suffix, in_scratch=True), -1)

    extra_unbacked_refs: list[tuple[str, int, str]] = []
    for ref in media_refs or ():
        step_idx = -1
        raw_path = ""
        mime_hint = ""
        if isinstance(ref, str):
            raw_path = ref
        elif isinstance(ref, dict):
            raw_path = str(ref.get("path") or ref.get("filePath") or ref.get("uri") or "")
            if isinstance(ref.get("step_index"), int):
                step_idx = ref["step_index"]
            mime_hint = str(ref.get("mimeType") or ref.get("mime_type") or "")
        if not raw_path.strip():
            continue
        resolved = _resolve_media_path(raw_path)
        if resolved is not None and resolved.is_file():
            add_candidate(resolved, _classify_upload_kind(resolved.suffix), step_idx)
        else:
            extra_unbacked_refs.append((raw_path.strip(), step_idx, mime_hint))

    saved_records: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for src_path, kind, step_idx in candidates:
        archived = archive_file(src_path, data_dir=data_root, max_bytes=cap)
        if archived is None:
            continue
        seen_names.add(archived["orig_name"].lower())
        db_res = store.save_asset(
            conversation_id=conversation_id,
            project=project,
            asset_kind=kind,
            orig_name=archived["orig_name"],
            orig_path=archived["orig_path"],
            rel_blob_path=archived["rel_blob_path"],
            sha256=archived["sha256"],
            mime_type=archived["mime_type"],
            size_bytes=archived["size_bytes"],
            preview_text=archived["preview_text"],
            step_index=step_idx,
        )
        saved_records.append({**archived, "id": db_res["id"], "asset_kind": kind, "duplicate": db_res["duplicate"]})

    for raw_ref, step_idx, mime_hint in extra_unbacked_refs:
        name = Path(raw_ref).name or raw_ref[:80]
        if name.lower() in seen_names or _should_skip_filename(name):
            continue
        seen_names.add(name.lower())
        synthetic_sha = hashlib.sha256(raw_ref.encode("utf-8")).hexdigest()
        ext = Path(name).suffix.lower()
        kind = _classify_upload_kind(ext)
        mime_val = mime_hint or mimetypes.guess_type(name)[0] or "application/octet-stream"
        db_res = store.save_asset(
            conversation_id=conversation_id,
            project=project,
            asset_kind=kind,
            orig_name=name,
            orig_path=raw_ref,
            rel_blob_path="",
            sha256=synthetic_sha,
            mime_type=mime_val,
            size_bytes=0,
            preview_text=f"Referenced upload/media ({kind}): {redact_secrets(name)}",
            step_index=step_idx,
        )
        saved_records.append(
            {
                "id": db_res["id"],
                "orig_name": name,
                "orig_path": raw_ref,
                "rel_blob_path": "",
                "sha256": synthetic_sha,
                "mime_type": mime_val,
                "size_bytes": 0,
                "asset_kind": kind,
                "preview_text": f"Referenced upload/media ({kind}): {name}",
                "duplicate": db_res["duplicate"],
            }
        )

    return saved_records
