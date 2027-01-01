"""Safe Obsidian integration: OFF by default, split read/write scopes, hard failure on invalid explicit vault,
zero side effects in dry-run, external local cache, and metadata-first scanning for 10,000+ notes."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any

from .atomic_io import _is_reparse_or_symlink, atomic_write_text, ensure_within_base, reject_symlink_path
from .chapter_utils import filter_future_lines, path_has_future_chapter
from .config import get_local_cache_dir
from .encoding import ChapterFlowIOError, read_text_strict
from .md_blocks import upsert_verified_block
from .permissions import PermissionSet, ScopeDeniedError

AUTO_ROOT_DIRNAME = "ChapterFlow自动资产"
OBSIDIAN_SKIP_DIRS = frozenset({".obsidian", ".trash", ".git", ".agents", "node_modules", "__pycache__"})
OBSIDIAN_COMMENT_RE = re.compile(r"%%.*?%%", re.DOTALL)
OBSIDIAN_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|([^\]]+))?\]\]")
OBSIDIAN_EMBED_RE = re.compile(r"!\[\[[^\]]+\]\]")
OBSIDIAN_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)


def _cache_file_path() -> Path:
    return get_local_cache_dir() / "obsidian_vault_cache.json"


def save_cached_vault(vault_dir: Path, *, dry_run: bool = False) -> None:
    """Persist last valid vault to local OS cache dir (NEVER inside SKILL_DIR; zero write on dry_run)."""
    if dry_run:
        return
    cpath = _cache_file_path()
    payload = json.dumps({"vault_path": str(vault_dir.resolve())}, ensure_ascii=False, indent=2) + "\n"
    atomic_write_text(cpath, payload, backup=False, dry_run=False)


def resolve_explicit_vault(explicit_vault: str | None) -> Path:
    """Validate an explicit vault path strictly. Hard-fail if invalid — NEVER fall back to another vault."""
    if not explicit_vault or not explicit_vault.strip():
        raise ValueError("explicit obsidian vault path is empty")
    raw = Path(explicit_vault).expanduser()
    reject_symlink_path(raw)
    if not raw.exists() or not raw.is_dir():
        raise ChapterFlowIOError("NOT_FOUND", f"explicit obsidian vault path does not exist or is not a directory: {raw.name}")
    if not (raw / ".obsidian").is_dir():
        raise ChapterFlowIOError("INVALID_VAULT", f"explicit path is not a valid Obsidian vault (missing .obsidian/): {raw.name}")
    return raw.resolve()


def resolve_vault_for_operation(
    *,
    explicit_vault: str | None,
    permissions: PermissionSet | None,
    required_scope: str,
    dry_run: bool = False,
) -> Path | None:
    """Resolve Obsidian vault ONLY when authorized and explicitly enabled.

    Returns None ONLY when no explicit vault is provided and Obsidian is not enabled.
    Raises ScopeDeniedError when permissions is None or scope is missing; hard-fails when explicit vault is invalid.
    """
    env_vault = os.environ.get("CHAPTERFLOW_OBSIDIAN_VAULT", "").strip()
    if explicit_vault is None and not env_vault:
        return None
    if permissions is None:
        raise ScopeDeniedError(required_scope, "explicit PermissionSet is required (permissions=None never auto-grants)")
    permissions.require(required_scope, "Obsidian access requires explicit scope authorization")
    target = explicit_vault if explicit_vault is not None else env_vault
    resolved = resolve_explicit_vault(target)
    if not dry_run:
        try:
            save_cached_vault(resolved, dry_run=False)
        except OSError:
            pass
    return resolved


def strip_obsidian_syntax(raw: str) -> str:
    body = OBSIDIAN_FRONTMATTER_RE.sub("", raw)
    body = OBSIDIAN_COMMENT_RE.sub("", body)
    body = OBSIDIAN_EMBED_RE.sub("", body)
    body = OBSIDIAN_WIKILINK_RE.sub(lambda mm: (mm.group(2) or mm.group(1)).strip(), body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def index_and_query_notes(
    vault_dir: Path,
    *,
    queries: list[str],
    target_chapter: int | None = None,
    mode: str = "conceive",
    max_body_reads: int = 20,
    max_excerpt_chars: int = 420,
) -> dict[str, Any]:
    """Metadata-first scan: avoids reading all note bodies even when a vault has 10,000+ notes.

    Also filters Obsidian filenames and relative paths referencing chapters >= target_chapter!
    """
    t0 = time.perf_counter()
    reject_symlink_path(vault_dir)
    norm_queries = [q.strip().lower() for q in queries if q.strip()]
    base_kws = ("钩子", "断章", "伏笔", "设定", "人物", "hook", "lore")
    kws = tuple(dict.fromkeys(norm_queries + list(base_kws)))

    scanned_files = 0
    redacted_paths = 0
    candidate_entries: list[tuple[int, int, Path, str]] = []
    # Walk directory pruning skipped dirs and symlinks without reading file contents.
    for dirpath, dirnames, filenames in os.walk(vault_dir, followlinks=False):
        dp = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in OBSIDIAN_SKIP_DIRS and not d.startswith(".") and not _is_reparse_or_symlink(dp / d)
        )
        for fn in sorted(filenames):
            if not fn.lower().endswith(".md"):
                continue
            fpath = dp / fn
            if _is_reparse_or_symlink(fpath):
                continue
            scanned_files += 1
            rel = fpath.relative_to(vault_dir).as_posix()
            if target_chapter is not None and path_has_future_chapter(rel, target_chapter):
                redacted_paths += 1
                continue
            rel_l = rel.lower()
            score = 0
            for q in norm_queries:
                if q in rel_l:
                    score += 10
            for k in base_kws:
                if k in rel_l:
                    score += 4
            if score > 0:
                try:
                    mtime = int(fpath.stat().st_mtime)
                except OSError:
                    mtime = 0
                candidate_entries.append((score, mtime, fpath, rel))

    candidate_entries.sort(key=lambda x: (-x[0], -x[1], x[3]))
    picked_paths = candidate_entries[:max_body_reads]

    bytes_read = 0
    results: list[dict[str, Any]] = []
    redacted_future_lines = 0
    for score, _mtime, fpath, rel in picked_paths:
        reject_symlink_path(fpath, base_dir=vault_dir)
        raw = read_text_strict(fpath)
        bytes_read += len(raw.encode("utf-8"))
        cleaned = strip_obsidian_syntax(raw)
        if target_chapter is not None:
            cleaned, red = filter_future_lines(cleaned, target_chapter, mode=mode)
            redacted_future_lines += red
        if not cleaned:
            continue
        excerpt = cleaned[:max_excerpt_chars]
        if len(cleaned) > max_excerpt_chars:
            excerpt = excerpt.rstrip() + "…"
        results.append({
            "file": rel,
            "score": score,
            "excerpt": excerpt,
            "matched_keywords": [k for k in kws if k in rel.lower() or k in cleaned[:400].lower()][:5],
        })

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "scanned_files": scanned_files,
        "body_reads": len(picked_paths),
        "bytes_read": bytes_read,
        "elapsed_ms": elapsed_ms,
        "redacted_future_lines": redacted_future_lines,
        "redacted_future_paths": redacted_paths,
        "notes": results,
    }


def prepare_auto_asset_upsert(
    vault_dir: Path,
    rel_note_path: str,
    header_block: str,
    entry_key: str,
    section_body: str,
    *,
    permissions: PermissionSet | None,
) -> dict[str, Any]:
    """Prepare a verified auto-asset upsert in memory for inclusion inside a MultiFileTransaction."""
    if permissions is None:
        raise ScopeDeniedError("obsidian:write", "explicit PermissionSet is required (permissions=None never auto-grants)")
    permissions.require("obsidian:write", "writing to Obsidian auto-asset zone requires obsidian:write scope")
    auto_root = ensure_within_base(vault_dir / AUTO_ROOT_DIRNAME, vault_dir, reject_symlinks=True)
    target = ensure_within_base(auto_root / rel_note_path, auto_root, reject_symlinks=True)
    existing = read_text_strict(target) if target.exists() else ""
    res = upsert_verified_block(existing, header_block, entry_key, section_body)
    return {
        "auto_root": auto_root,
        "target": target,
        "rel_file": target.relative_to(vault_dir).as_posix(),
        "action": res.action,
        "digest": res.digest,
        "content": res.content,
    }


def upsert_auto_asset_note(
    vault_dir: Path,
    rel_note_path: str,
    header_block: str,
    entry_key: str,
    section_body: str,
    *,
    permissions: PermissionSet | None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Safely upsert a verified section strictly inside <vault>/ChapterFlow自动资产/."""
    prep = prepare_auto_asset_upsert(
        vault_dir, rel_note_path, header_block, entry_key, section_body, permissions=permissions
    )
    if prep["action"] == "unchanged":
        return {"file": prep["rel_file"], "action": "unchanged", "digest": prep["digest"], "dry_run": dry_run}
    write_res = atomic_write_text(prep["target"], prep["content"], base_dir=prep["auto_root"], backup=True, dry_run=dry_run)
    return {
        "file": prep["rel_file"],
        "action": f"would_{prep['action']}" if dry_run else prep["action"],
        "digest": prep["digest"],
        "bytes": write_res["bytes"],
        "dry_run": dry_run,
    }
