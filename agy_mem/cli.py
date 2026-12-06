"""CLI utilities for agy-mem: stats, search, doctor, backup, export/import, and plugin packaging."""
from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from agy_mem.db import MemoryStore
from agy_mem.deep_capture import capture_transcript_deep, persist_deep_stop_capture
from agy_mem.importer import import_claude_mem_db
from agy_mem.paths import resolve_data_dir
from agy_mem.sanitize import resolve_active_workspace

_EXTERNAL_SCRIPT_RE = re.compile(
    r"<script\b[^>]*\bsrc\s*=\s*['\"]?https?://[^'\"\s>]+['\"]?",
    re.IGNORECASE,
)
_EXTERNAL_LINK_RE = re.compile(
    r"<link\b[^>]*\bhref\s*=\s*['\"]?https?://[^'\"\s>]+['\"]?",
    re.IGNORECASE,
)


def _default_data_dir() -> Path:
    return resolve_data_dir()


def _default_app_html_path() -> Path:
    return Path(__file__).resolve().parent / "assets" / "app.html"


def _inspect_app_html(app_html_path: Path) -> dict[str, Any]:
    if not app_html_path.is_file():
        return {
            "path": str(app_html_path),
            "exists": False,
            "bytes": 0,
            "external_refs": [],
            "external_ref_count": 0,
            "csp_ok": False,
        }
    try:
        html_text = app_html_path.read_text(encoding="utf-8", errors="replace")
        size = app_html_path.stat().st_size
    except OSError as exc:
        return {
            "path": str(app_html_path),
            "exists": False,
            "bytes": 0,
            "external_refs": [],
            "external_ref_count": 0,
            "csp_ok": False,
            "error": str(exc),
        }
    external_refs = _EXTERNAL_SCRIPT_RE.findall(html_text) + _EXTERNAL_LINK_RE.findall(html_text)
    return {
        "path": str(app_html_path),
        "exists": True,
        "bytes": int(size),
        "external_refs": external_refs,
        "external_ref_count": len(external_refs),
        "csp_ok": len(external_refs) == 0,
    }


def _inspect_hook_error_log(data_dir: Path) -> dict[str, Any]:
    log_path = data_dir / "logs" / "hook-errors.log"
    if not log_path.is_file():
        return {"path": str(log_path), "exists": False, "line_count": 0}
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
        line_count = sum(1 for line in text.splitlines() if line.strip())
    except OSError as exc:
        return {"path": str(log_path), "exists": True, "line_count": -1, "error": str(exc)}
    return {"path": str(log_path), "exists": True, "line_count": line_count}


def run_doctor(data_dir: str | Path, *, app_html_path: Path | None = None) -> dict[str, Any]:
    """Run standalone health and CSP diagnostics for agy-mem."""
    data_root = Path(data_dir)
    db_path = data_root / "agy-mem.db"
    python_ok = sys.version_info >= (3, 10)

    try:
        with MemoryStore(db_path) as store:
            db_health = store.check_health()
    except (sqlite3.Error, OSError) as exc:
        db_health = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    html_check = _inspect_app_html(app_html_path or _default_app_html_path())
    hook_errors = _inspect_hook_error_log(data_root)
    overall_ok = bool(python_ok and db_health.get("ok") and html_check["exists"] and html_check["csp_ok"])

    return {
        "ok": overall_ok,
        "python_version": platform.python_version(),
        "python_ok": python_ok,
        "sqlite_version": sqlite3.sqlite_version,
        "db_path": str(db_path),
        "db_health": db_health,
        "app_html": html_check,
        "hook_errors": hook_errors,
    }


def _cmd_stats(args: argparse.Namespace) -> int:
    db_path = Path(args.data_dir) / "agy-mem.db"
    with MemoryStore(db_path) as store:
        print(json.dumps(store.get_stats(), ensure_ascii=False, indent=2))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    db_path = Path(args.data_dir) / "agy-mem.db"
    scope = str(args.scope or "observations")
    try:
        with MemoryStore(db_path) as store:
            if scope == "observations":
                payload: Any = store.search_index(
                    args.query,
                    project=args.project or None,
                    obs_type=args.obs_type or None,
                    limit=args.limit,
                )
            elif scope == "sessions":
                payload = store.search_summaries(
                    args.query,
                    project=args.project or None,
                    limit=args.limit,
                )
            elif scope == "turns":
                payload = store.search_turns(args.query, project=args.project or None, limit=args.limit)
            elif scope == "code":
                payload = store.search_code_changes(args.query, project=args.project or None, limit=args.limit)
            elif scope == "assets":
                payload = store.search_assets(args.query, project=args.project or None, limit=args.limit)
            else:
                payload = {
                    "observations": store.search_index(
                        args.query,
                        project=args.project or None,
                        obs_type=args.obs_type or None,
                        limit=args.limit,
                    ),
                    "sessions": store.search_summaries(
                        args.query,
                        project=args.project or None,
                        limit=args.limit,
                    ),
                    "turns": store.search_turns(args.query, project=args.project or None, limit=args.limit),
                    "code_changes": store.search_code_changes(args.query, project=args.project or None, limit=args.limit),
                    "assets": store.search_assets(args.query, project=args.project or None, limit=args.limit),
                }
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    report = run_doctor(Path(args.data_dir))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


_SNAPSHOT_SECTIONS: tuple[str, ...] = (
    "sessions",
    "observations",
    "session_summaries",
    "work_state",
    "conversation_turns",
    "code_changes",
    "conversation_assets",
    "session_observer_state",
    "tool_events",
)


def _ensure_zip_path(path: Path) -> Path:
    if path.suffix.lower() == ".zip":
        return path
    if path.suffix:
        return path.with_suffix(".zip")
    return Path(f"{path}.zip")


def _collect_blob_files(data_dir: Path) -> list[tuple[Path, str]]:
    blobs_root = data_dir / "blobs"
    if not blobs_root.is_dir():
        return []
    collected: list[tuple[Path, str]] = []
    for item in sorted(blobs_root.rglob("*")):
        if not item.is_file():
            continue
        if item.name.startswith(".") or item.name.endswith(".tmp"):
            continue
        rel_parts = item.relative_to(blobs_root).parts
        if any(part.startswith(".") for part in rel_parts):
            continue
        arcname = "blobs/" + "/".join(rel_parts)
        collected.append((item, arcname))
    return collected


def _collect_safe_blob_zip_entries(
    zf: zipfile.ZipFile,
    data_dir: Path,
) -> list[tuple[zipfile.ZipInfo, Path]]:
    blobs_root = (data_dir / "blobs").resolve()
    entries: list[tuple[zipfile.ZipInfo, Path]] = []
    for info in zf.infolist():
        fname = info.filename
        if info.is_dir() or fname.endswith("/"):
            continue
        if not fname.startswith("blobs/"):
            continue
        if "\\" in fname or ":" in fname or fname.startswith("/"):
            raise ValueError(f"Unsafe blob archive path rejected: {fname}")
        pure = PurePosixPath(fname)
        if ".." in pure.parts:
            raise ValueError(f"Path traversal in blob archive rejected: {fname}")
        rel_inside = pure.relative_to("blobs")
        if not rel_inside.parts or any(part in {"", ".", ".."} or part.startswith(".") for part in rel_inside.parts):
            raise ValueError(f"Invalid blob archive entry rejected: {fname}")
        dest = (blobs_root / Path(*rel_inside.parts)).resolve()
        if not dest.is_relative_to(blobs_root):
            raise ValueError(f"Blob destination escapes data directory: {fname}")
        entries.append((info, dest))
    return entries


def _extract_blobs_from_zip(zf: zipfile.ZipFile, data_dir: Path) -> dict[str, int]:
    entries = _collect_safe_blob_zip_entries(zf, data_dir)
    blobs_imported = 0
    blobs_skipped = 0
    blobs_bytes = 0
    for idx, (info, dest) in enumerate(entries):
        if dest.is_file():
            blobs_skipped += 1
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = dest.parent / f".import-{os.getpid()}-{idx}.tmp"
        try:
            with zf.open(info, "r") as src_fh, tmp_path.open("wb") as dst_fh:
                shutil.copyfileobj(src_fh, dst_fh, length=64 * 1024)
            os.replace(tmp_path, dest)
            blobs_imported += 1
            blobs_bytes += int(dest.stat().st_size)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
    return {
        "blobs_imported": blobs_imported,
        "blobs_skipped": blobs_skipped,
        "blobs_bytes": blobs_bytes,
    }


def _cmd_backup(args: argparse.Namespace) -> int:
    data_root = Path(args.data_dir)
    db_path = data_root / "agy-mem.db"
    raw_out = str(args.out or "").strip()
    include_blobs = bool(getattr(args, "include_blobs", False)) or (
        bool(raw_out) and Path(raw_out).suffix.lower() == ".zip"
    )
    stamp = datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")

    if not include_blobs:
        out_path = Path(raw_out) if raw_out else (data_root / "backups" / f"agy-mem-{stamp}.db")
        try:
            with MemoryStore(db_path) as store:
                report = store.backup_to(out_path)
        except (sqlite3.Error, OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
            return 1
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if str(report.get("integrity", "")).lower() == "ok" else 1

    out_path = _ensure_zip_path(Path(raw_out)) if raw_out else (data_root / "backups" / f"agy-mem-{stamp}.zip")
    tmp_zip: Path | None = None
    try:
        if out_path.exists() and out_path.is_dir():
            raise ValueError(f"Backup destination is a directory: {out_path}")
        if out_path.resolve() == db_path.resolve():
            raise ValueError("Backup destination must differ from the active database path")

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_db = Path(tmp_dir) / "agy-mem.db"
            with MemoryStore(db_path) as store:
                db_report = store.backup_to(tmp_db)
            if str(db_report.get("integrity", "")).lower() != "ok":
                raise ValueError(f"SQLite backup failed integrity check: {db_report.get('integrity')}")

            blob_files = _collect_blob_files(data_root)
            blobs_bytes = sum(int(src.stat().st_size) for src, _ in blob_files)
            manifest = {
                "format": "agy-mem-backup-v1",
                "created_at": datetime.datetime.now(tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "db_bytes": int(db_report["bytes"]),
                "db_integrity": db_report["integrity"],
                "blobs_count": len(blob_files),
                "blobs_bytes": blobs_bytes,
            }

            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_zip = out_path.parent / f".{out_path.name}.{os.getpid()}.tmp"
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(tmp_db, arcname="agy-mem.db")
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
                for src_path, arcname in blob_files:
                    zf.write(src_path, arcname=arcname)
            os.replace(tmp_zip, out_path)
            tmp_zip = None
    except (sqlite3.Error, OSError, ValueError) as exc:
        if tmp_zip is not None and tmp_zip.exists():
            tmp_zip.unlink(missing_ok=True)
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 1

    report = {
        "backup_path": str(out_path),
        "bytes": int(out_path.stat().st_size),
        "integrity": db_report["integrity"],
        "include_blobs": True,
        "blobs_count": len(blob_files),
        "blobs_bytes": blobs_bytes,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    data_root = Path(args.data_dir)
    db_path = data_root / "agy-mem.db"
    out_path = Path(args.out)
    include_blobs = bool(getattr(args, "include_blobs", False)) or out_path.suffix.lower() == ".zip"
    tmp_zip: Path | None = None
    try:
        with MemoryStore(db_path) as store:
            snapshot = store.export_snapshot()
        counts = {key: len(snapshot.get(key, [])) for key in _SNAPSHOT_SECTIONS}
        encoded = json.dumps(snapshot, ensure_ascii=False, indent=2)

        if not include_blobs:
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(encoded, encoding="utf-8")
            summary: dict[str, Any] = {
                "out_path": str(out_path),
                "schema_version": snapshot.get("schema_version", "agy-mem-v2"),
                "exported_at": snapshot.get("exported_at", ""),
                "counts": counts,
                "bytes": int(out_path.stat().st_size),
            }
        else:
            out_path = _ensure_zip_path(out_path)
            if out_path.exists() and out_path.is_dir():
                raise ValueError(f"Export destination is a directory: {out_path}")
            blob_files = _collect_blob_files(data_root)
            blobs_bytes = sum(int(src.stat().st_size) for src, _ in blob_files)
            manifest = {
                "format": "agy-mem-export-v2",
                "schema_version": snapshot.get("schema_version", "agy-mem-v2"),
                "exported_at": snapshot.get("exported_at", ""),
                "counts": counts,
                "blobs_count": len(blob_files),
                "blobs_bytes": blobs_bytes,
            }
            out_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_zip = out_path.parent / f".{out_path.name}.{os.getpid()}.tmp"
            with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("snapshot.json", encoded.encode("utf-8"))
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
                for src_path, arcname in blob_files:
                    zf.write(src_path, arcname=arcname)
            os.replace(tmp_zip, out_path)
            tmp_zip = None
            summary = {
                "out_path": str(out_path),
                "schema_version": snapshot.get("schema_version", "agy-mem-v2"),
                "exported_at": snapshot.get("exported_at", ""),
                "counts": counts,
                "include_blobs": True,
                "blobs_count": len(blob_files),
                "blobs_bytes": blobs_bytes,
                "bytes": int(out_path.stat().st_size),
            }
    except (sqlite3.Error, OSError, ValueError) as exc:
        if tmp_zip is not None and tmp_zip.exists():
            tmp_zip.unlink(missing_ok=True)
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _cmd_import_json(args: argparse.Namespace) -> int:
    src_path = Path(args.source)
    if not src_path.is_file():
        print(
            json.dumps({"ok": False, "error": f"Snapshot file not found: {src_path}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1
    data_root = Path(args.data_dir)
    db_path = data_root / "agy-mem.db"
    try:
        is_zip = src_path.suffix.lower() == ".zip" or zipfile.is_zipfile(src_path)
        if is_zip:
            with zipfile.ZipFile(src_path, "r") as zf:
                names = set(zf.namelist())
                if "snapshot.json" not in names:
                    if "agy-mem.db" in names:
                        raise ValueError("Archive is a SQLite backup bundle (agy-mem.db), not a JSON export snapshot")
                    raise ValueError("Zip bundle is missing snapshot.json")
                _collect_safe_blob_zip_entries(zf, data_root)
                raw_text = zf.read("snapshot.json").decode("utf-8")
                data = json.loads(raw_text)
                if not isinstance(data, dict):
                    raise ValueError("Snapshot JSON root must be an object")
                with MemoryStore(db_path) as store:
                    report = store.import_snapshot(data)
                blob_report = _extract_blobs_from_zip(zf, data_root)
                report.update(blob_report)
        else:
            raw_text = src_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
            if not isinstance(data, dict):
                raise ValueError("Snapshot JSON root must be an object")
            with MemoryStore(db_path) as store:
                report = store.import_snapshot(data)
    except (OSError, json.JSONDecodeError, ValueError, sqlite3.Error, zipfile.BadZipFile) as exc:
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 1

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _cmd_import(args: argparse.Namespace) -> int:
    src = Path(args.source)
    dst = Path(args.data_dir) / "agy-mem.db"
    report = import_claude_mem_db(src, dst, dry_run=bool(args.dry_run))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _infer_project_for_brain_dir(transcript_path: Path, delta_files: list[str]) -> tuple[str, str | None]:
    for fpath in delta_files:
        proj, root = resolve_active_workspace(target_file=fpath)
        if proj:
            return proj, root
    return "antigravity-global", None


def _cmd_deep_backfill(args: argparse.Namespace) -> int:
    brain_dir = Path(args.brain_dir)
    data_dir = Path(args.data_dir)
    if not brain_dir.is_dir():
        print(
            json.dumps({"ok": False, "error": f"Brain directory not found: {brain_dir}"}, ensure_ascii=False),
            file=sys.stderr,
        )
        return 1

    conv_dirs = sorted(
        (d for d in brain_dir.iterdir() if d.is_dir() and (d / ".system_generated" / "logs" / "transcript.jsonl").is_file()),
        key=lambda d: (d / ".system_generated" / "logs" / "transcript.jsonl").stat().st_mtime,
        reverse=True,
    )
    if int(args.limit) > 0:
        conv_dirs = conv_dirs[: int(args.limit)]

    totals = {"turns": 0, "code_changes": 0, "assets": 0, "processed": 0}
    if args.dry_run:
        for conv_dir in conv_dirs:
            tpath = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
            delta = capture_transcript_deep(tpath, byte_offset=0)
            totals["processed"] += 1
            totals["turns"] += len(delta["turns"])
            totals["code_changes"] += len(delta["code_changes"])
            totals["assets"] += len(delta["media_refs"])
        report = {"ok": True, "dry_run": True, "brain_dir": str(brain_dir), "scanned": len(conv_dirs), **totals}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    db_path = data_dir / "agy-mem.db"
    with MemoryStore(db_path) as store:
        for conv_dir in conv_dirs:
            tpath = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
            preview = capture_transcript_deep(tpath, byte_offset=0)
            proj, ws_root = _infer_project_for_brain_dir(tpath, preview["files_modified"])
            res = persist_deep_stop_capture(
                store=store,
                data_dir=data_dir,
                conversation_id=conv_dir.name,
                project=proj,
                workspace_root=ws_root,
                model_name=preview["model_name"],
                transcript_path=tpath,
                artifact_dir=conv_dir,
            )
            totals["processed"] += 1
            totals["turns"] += int(res["turns_saved"])
            totals["code_changes"] += int(res["code_changes_saved"])
            totals["assets"] += int(res["assets_saved"])

    report = {"ok": True, "dry_run": False, "brain_dir": str(brain_dir), "scanned": len(conv_dirs), **totals}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _cmd_package_plugin(args: argparse.Namespace) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    src_pkg = repo_root / "agy_mem"
    template_dir = repo_root / "plugin_template"
    out_dir = Path(args.out).resolve()

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Copy plugin metadata/hooks/skills/rules/entrypoints from plugin_template
    if template_dir.is_dir():
        shutil.copytree(template_dir, out_dir, dirs_exist_ok=True)

    # Copy agy_mem Python package excluding bytecode caches
    shutil.copytree(
        src_pkg,
        out_dir / "agy_mem",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )

    manifest = {
        "packaged_dir": str(out_dir),
        "files": sorted(str(p.relative_to(out_dir)).replace("\\", "/") for p in out_dir.rglob("*") if p.is_file()),
    }
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agy-mem", description="Antigravity-native persistent memory CLI")
    parser.add_argument(
        "--data-dir",
        default="",
        help="Directory holding agy-mem.db (defaults to AGY_MEM_DATA_DIR or ~/.gemini/agy-mem)",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_stats = sub.add_parser("stats", help="Show SQLite WAL/FTS5 statistics")
    p_stats.set_defaults(func=_cmd_stats)

    p_search = sub.add_parser("search", help="Run FTS5 Layer-1 search")
    p_search.add_argument("query", nargs="?", default="", help="Search query")
    p_search.add_argument("--project", default="", help="Project filter")
    p_search.add_argument("--obs-type", default="", help="Observation type filter")
    p_search.add_argument(
        "--scope",
        choices=("observations", "sessions", "turns", "code", "assets", "all"),
        default="observations",
        help="Search scope: observations, sessions, turns, code, assets, or all",
    )
    p_search.add_argument("--limit", type=int, default=20, help="Max results")
    p_search.set_defaults(func=_cmd_search)

    p_doctor = sub.add_parser("doctor", help="Run standalone SQLite, FTS5, CSP, and hook log diagnostics")
    p_doctor.set_defaults(func=_cmd_doctor)

    p_backup = sub.add_parser("backup", help="Create a hot SQLite backup (optionally bundled with blobs/)")
    p_backup.add_argument(
        "--out",
        default="",
        help="Optional backup .db or .zip destination (defaults to <data_dir>/backups/agy-mem-<YYYYMMDD-HHMMSS>.db)",
    )
    p_backup.add_argument(
        "--include-blobs",
        action="store_true",
        help="Bundle agy-mem.db, manifest.json, and blobs/ into a compressed .zip archive",
    )
    p_backup.set_defaults(func=_cmd_backup)

    p_export = sub.add_parser("export", help="Export portable UTF-8 JSON snapshot (or .zip bundle with blobs/)")
    p_export.add_argument("--out", required=True, help="Output JSON snapshot or .zip bundle file path")
    p_export.add_argument(
        "--include-blobs",
        action="store_true",
        help="Bundle snapshot.json, manifest.json, and blobs/ into a portable .zip archive",
    )
    p_export.set_defaults(func=_cmd_export)

    p_import_json = sub.add_parser("import-json", help="Import portable JSON snapshot or .zip bundle idempotently")
    p_import_json.add_argument("--source", required=True, help="Input JSON snapshot or .zip bundle file path")
    p_import_json.set_defaults(func=_cmd_import_json)

    p_imp = sub.add_parser("import-claude-mem", help="Read-only idempotent import from claude-mem.db")
    p_imp.add_argument(
        "--source",
        default=str(Path.home() / ".claude-mem" / "claude-mem.db"),
        help="Path to source claude-mem.db",
    )
    p_imp.add_argument("--dry-run", action="store_true", help="Inspect counts without writing destination DB")
    p_imp.set_defaults(func=_cmd_import)

    p_bf = sub.add_parser("deep-backfill", help="Read-only forensic backfill from Antigravity brain directory")
    p_bf.add_argument(
        "--brain-dir",
        default=str(Path.home() / ".gemini" / "antigravity" / "brain"),
        help="Path to Antigravity brain directory",
    )
    p_bf.add_argument("--limit", type=int, default=0, help="Max conversations to scan (0 = all)")
    p_bf.add_argument("--dry-run", action="store_true", help="Inspect counts without writing DB or blobs")
    p_bf.set_defaults(func=_cmd_deep_backfill)

    p_pkg = sub.add_parser("package-plugin", help="Assemble self-contained Antigravity plugin bundle")
    p_pkg.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent.parent / "plugin_bundle"),
        help="Output plugin bundle directory",
    )
    p_pkg.set_defaults(func=_cmd_package_plugin)

    args = parser.parse_args(argv)
    args.data_dir = str(resolve_data_dir(args.data_dir))
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
