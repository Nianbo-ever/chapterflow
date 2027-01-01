"""Atomic file writes, symlink rejection, path boundary validation, and multi-file transactions."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .encoding import ChapterFlowIOError


def _is_reparse_or_symlink(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    file_attrs = getattr(st, "st_file_attributes", 0)
    reparse_flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)
    if file_attrs and (file_attrs & reparse_flag):
        return True
    return False


def reject_symlink_path(path: Path, *, base_dir: Path | None = None) -> None:
    """Reject symlinks and Windows reparse points along the target path."""
    p = Path(path)
    if _is_reparse_or_symlink(p):
        raise ChapterFlowIOError("SYMLINK_REJECTED", f"symlink/reparse point refused: {p.name}")

    stop_at = base_dir.resolve() if base_dir is not None else None
    cur = p
    visited: set[str] = set()
    while True:
        key = str(cur)
        if key in visited:
            break
        visited.add(key)
        if _is_reparse_or_symlink(cur):
            raise ChapterFlowIOError("SYMLINK_REJECTED", f"symlink/reparse point in path: {cur.name}")
        if stop_at is not None:
            try:
                if cur.resolve() == stop_at:
                    break
            except OSError:
                pass
        parent = cur.parent
        if parent == cur:
            break
        cur = parent


def ensure_within_base(target: Path, base_dir: Path, *, reject_symlinks: bool = True) -> Path:
    """Ensure target resolves strictly inside base_dir without symlink escape."""
    base_resolved = Path(base_dir).resolve()
    raw_target = Path(target)
    candidate = raw_target if raw_target.is_absolute() else (base_resolved / raw_target)
    if reject_symlinks:
        reject_symlink_path(candidate, base_dir=base_resolved)
    resolved = candidate.resolve()
    if resolved == base_resolved:
        return resolved
    try:
        resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise ChapterFlowIOError(
            "PATH_ESCAPE",
            f"path escapes allowed root boundary: {raw_target.name}",
            exc,
        )
    return resolved


def atomic_write_text(
    path: Path,
    content: str,
    *,
    base_dir: Path | None = None,
    backup: bool = True,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Atomically write UTF-8 text via same-dir temp file, flush, fsync, optional backup, and os.replace.

    When dry_run=True, performs validation checks only and makes zero filesystem mutations.
    """
    target = Path(path)
    if base_dir is not None:
        target = ensure_within_base(target, base_dir, reject_symlinks=True)
    else:
        reject_symlink_path(target)
        target = target.resolve()

    existed = target.exists()
    backup_path: Path | None = None
    if backup and existed:
        backup_path = target.with_name(f".{target.name}.bak-{uuid.uuid4().hex[:8]}")

    if dry_run:
        return {
            "target": target.name,
            "action": "would_update" if existed else "would_create",
            "bytes": len(content.encode("utf-8")),
            "backup": backup_path.name if backup_path else None,
            "dry_run": True,
        }

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except PermissionError as exc:
        raise ChapterFlowIOError("PERMISSION_DENIED", f"cannot create directory for {target.name}", exc)
    except OSError as exc:
        raise ChapterFlowIOError("OS_WRITE_ERROR", f"cannot create directory for {target.name}: {exc}", exc)

    if backup_path is not None:
        try:
            shutil.copy2(target, backup_path)
        except OSError as exc:
            raise ChapterFlowIOError("BACKUP_FAILED", f"failed creating backup for {target.name}: {exc}", exc)

    tmp_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(target.parent),
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_name = fh.name
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, target)
        tmp_name = None
    except PermissionError as exc:
        raise ChapterFlowIOError("PERMISSION_DENIED", f"permission denied writing {target.name}", exc)
    except OSError as exc:
        raise ChapterFlowIOError("OS_WRITE_ERROR", f"atomic write failed for {target.name}: {exc}", exc)
    finally:
        if tmp_name is not None:
            try:
                Path(tmp_name).unlink(missing_ok=True)
            except OSError:
                pass

    return {
        "target": target.name,
        "action": "updated" if existed else "created",
        "bytes": len(content.encode("utf-8")),
        "backup": str(backup_path) if backup_path else None,
        "dry_run": False,
    }


@dataclass
class PendingWrite:
    path: Path
    content: str
    base_dir: Path | None = None


@dataclass
class TransactionResult:
    status: str  # committed | dry_run | partial_rolled_back | partial_needs_recovery | preflight_failed
    applied: list[dict[str, Any]] = field(default_factory=list)
    written_files: list[str] = field(default_factory=list)
    unwritten_files: list[str] = field(default_factory=list)
    failed: list[dict[str, Any]] = field(default_factory=list)
    rollback_errors: list[dict[str, Any]] = field(default_factory=list)
    recovery_backups: list[str] = field(default_factory=list)
    recovery_paths: list[str] = field(default_factory=list)


class MultiFileTransaction:
    """Preflight-then-commit multi-file writer with rollback and partial-failure reporting."""

    def __init__(self, *, dry_run: bool = False) -> None:
        self.dry_run = dry_run
        self._ops: list[PendingWrite] = []

    def add_text(self, path: Path, content: str, *, base_dir: Path | None = None) -> None:
        self._ops.append(PendingWrite(path=Path(path), content=content, base_dir=base_dir))

    def preflight(self) -> list[dict[str, str]]:
        errors: list[dict[str, str]] = []
        seen: set[str] = set()
        for op in self._ops:
            try:
                resolved = (
                    ensure_within_base(op.path, op.base_dir, reject_symlinks=True)
                    if op.base_dir is not None
                    else op.path.resolve()
                )
                if op.base_dir is None:
                    reject_symlink_path(op.path)
                if resolved.exists() and resolved.is_dir():
                    errors.append({"target": op.path.name, "error": "target is a directory"})
                key = str(resolved)
                if key in seen:
                    errors.append({"target": op.path.name, "error": "duplicate write target in transaction"})
                seen.add(key)
            except ChapterFlowIOError as exc:
                errors.append({"target": op.path.name, "error": f"{exc.category}: {exc}"})
        return errors

    def commit(self, *, keep_backups: bool = False) -> TransactionResult:
        errors = self.preflight()
        if errors:
            return TransactionResult(
                status="preflight_failed",
                unwritten_files=[op.path.name for op in self._ops],
                failed=errors,
            )

        if self.dry_run:
            applied = [
                atomic_write_text(op.path, op.content, base_dir=op.base_dir, backup=True, dry_run=True)
                for op in self._ops
            ]
            return TransactionResult(
                status="dry_run",
                applied=applied,
                unwritten_files=[op.path.name for op in self._ops],
            )

        applied: list[dict[str, Any]] = []
        written_files: list[str] = []
        undo_stack: list[tuple[Path, str | None, bool]] = []
        failed: list[dict[str, Any]] = []
        rollback_errors: list[dict[str, Any]] = []
        recovery_backups: list[str] = []

        for idx, op in enumerate(self._ops):
            target = (
                ensure_within_base(op.path, op.base_dir, reject_symlinks=True)
                if op.base_dir is not None
                else op.path.resolve()
            )
            existed = target.exists()
            try:
                res = atomic_write_text(op.path, op.content, base_dir=op.base_dir, backup=True, dry_run=False)
                applied.append(res)
                written_files.append(target.name)
                bpath = res.get("backup")
                undo_stack.append((target, bpath, existed))
                if bpath:
                    recovery_backups.append(bpath)
            except ChapterFlowIOError as exc:
                failed.append({"target": target.name, "category": exc.category, "error": str(exc)})
                unwritten = [u.path.name for u in self._ops[idx:]]
                break
        else:
            unwritten = []

        if failed:
            for target, bpath, existed in reversed(undo_stack):
                try:
                    if existed and bpath and Path(bpath).is_file():
                        os.replace(bpath, target)
                    elif not existed and target.exists():
                        target.unlink()
                except OSError as exc:
                    rollback_errors.append({"target": target.name, "error": str(exc)})
            final_status = "partial_needs_recovery" if rollback_errors else "partial_rolled_back"
            return TransactionResult(
                status=final_status,
                applied=applied,
                written_files=written_files if rollback_errors else [],
                unwritten_files=unwritten,
                failed=failed,
                rollback_errors=rollback_errors,
                recovery_backups=recovery_backups,
                recovery_paths=list(recovery_backups),
            )

        if not keep_backups:
            for bpath in recovery_backups:
                try:
                    Path(bpath).unlink(missing_ok=True)
                except OSError:
                    pass
            recovery_backups = []

        return TransactionResult(
            status="committed",
            applied=applied,
            written_files=written_files,
            unwritten_files=[],
            recovery_backups=recovery_backups,
            recovery_paths=list(recovery_backups),
        )
