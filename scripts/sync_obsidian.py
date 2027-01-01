#!/usr/bin/env python3
"""ChapterFlow v0.2.1 Obsidian auto-asset sync.

Security closure:
- Requires explicit `--obsidian-vault` AND `--allow-obsidian-write`.
- Validates BOTH chapter_file AND report_file stay strictly inside project_root (no symlinks).
- Verifies persisted `approved` state & unchanged `draft_hash` instead of trusting a self-reported flag!
- Uses SHA-256 verified block markers; refuses to overwrite forged/user-edited blocks.
- Emits stable JSON errors on invalid CLI arguments.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import ensure_within_base, reject_symlink_path  # noqa: E402
from lib.chapter_utils import extract_chapter_num, validate_chapter_num  # noqa: E402
from lib.encoding import ChapterFlowIOError, configure_utf8_io, read_text_strict  # noqa: E402
from lib.md_blocks import BlockConflictError  # noqa: E402
from lib.metrics import extract_prose_paragraphs  # noqa: E402
from lib.obsidian import resolve_vault_for_operation, upsert_auto_asset_note  # noqa: E402
from lib.permissions import PermissionSet, ScopeDeniedError  # noqa: E402
from lib.reporting import emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from lib.state import InvalidStateTransitionError, verify_approved_chapter  # noqa: E402

INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class JsonFriendlyParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise ValueError(message)


def sanitize_filename(name: str) -> str:
    return INVALID_FS_CHARS_RE.sub("_", name.strip()).strip(". ") or "未命名作品"


def parse_six_line_memory(report_text: str) -> dict[str, str]:
    fields = {"events": "", "character_changes": "", "new_terms": "", "foreshadowing": "", "cooldown": "", "next_hook": ""}
    patterns = [
        ("events", r"(?:核心事件|本章核心事件)"),
        ("character_changes", r"(?:人物状态变化|角色状态(?:/装备/资产/认知)?变化)"),
        ("new_terms", r"(?:新增具名元素(?:（[^）]*）)?|专有名词(?:唯一叫法|锁定)?)"),
        ("foreshadowing", r"(?:伏笔变动|伏笔新增[、/]推进[或/]回收)"),
        ("cooldown", r"(?:本章高频意象(?:/情绪词)?(?:（[^）]*）)?|意象冷却)"),
        ("next_hook", r"(?:下章承接点|下章第\s*1\s*句承接点)"),
    ]
    for line in report_text.splitlines():
        s = line.strip()
        for key, pat in patterns:
            m = re.match(rf"^(?:\d+\.\s*|[-*]\s*)?\*\*?{pat}\*\*?\s*[：:]\s*(.+)$", s)
            if m and not fields[key]:
                val = m.group(1).strip()
                if val and not re.fullmatch(r"\{[^}]+\}", val):
                    fields[key] = val
    return fields


def _meaningful(val: str) -> bool:
    s = val.strip().strip("。.")
    return bool(s) and s not in {"无", "暂无", "None", "N/A", "-"}


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.1 Obsidian 自动资产安全回写脚本")
    parser.add_argument("project_dir")
    parser.add_argument("chapter_file")
    parser.add_argument("--report", default=None)
    parser.add_argument("--book", default=None)
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--allow-obsidian-write", action="store_true")
    parser.add_argument("--allow-unconfirmed-proposal", action="store_true", help="显式允许仅以 UNCONFIRMED_PROPOSAL 标签写入草稿提案")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        perms = PermissionSet.from_grants(["obsidian:write"] if args.allow_obsidian_write else [])
        perms.require("obsidian:write", "pass --allow-obsidian-write to authorize Obsidian writes")

        if not args.obsidian_vault:
            raise ValueError("Obsidian write is disabled by default; pass explicit --obsidian-vault <path>")
        vault_dir = resolve_vault_for_operation(
            explicit_vault=args.obsidian_vault,
            permissions=perms,
            required_scope="obsidian:write",
            dry_run=args.dry_run,
        )
        if vault_dir is None:
            raise ChapterFlowIOError("INVALID_VAULT", "no valid Obsidian vault resolved")

        project_root = Path(args.project_dir)
        reject_symlink_path(project_root)
        project_root = project_root.resolve()

        # P1.1: Strictly validate chapter and report paths inside project_root!
        ch_path = ensure_within_base(Path(args.chapter_file), project_root, reject_symlinks=True)
        prose_raw = read_text_strict(ch_path)
        title, paras = extract_prose_paragraphs(prose_raw)
        ch_num = extract_chapter_num(ch_path.stem) or extract_chapter_num(title)
        if ch_num is None:
            raise ValueError(f"cannot determine valid positive chapter number from {ch_path.name}")
        validate_chapter_num(ch_num)

        # P1.4: Verify persisted approval state & hash instead of trusting a self-reported flag!
        try:
            verify_approved_chapter(project_root, ch_num, ch_path)
            status_tag = "APPROVED"
        except InvalidStateTransitionError as state_exc:
            if not args.allow_unconfirmed_proposal:
                raise InvalidStateTransitionError(
                    f"sync refuses unapproved/tampered chapter without --allow-unconfirmed-proposal: {state_exc}"
                ) from state_exc
            status_tag = "UNCONFIRMED_PROPOSAL"

        if args.report:
            report_path = ensure_within_base(Path(args.report), project_root, reject_symlinks=True)
            report_raw = read_text_strict(report_path)
        else:
            cand = ch_path.with_name(f"{ch_path.stem}_report.md")
            if cand.exists():
                report_path = ensure_within_base(cand, project_root, reject_symlinks=True)
                report_raw = read_text_strict(report_path)
            else:
                report_raw = ""
        mem = parse_six_line_memory(report_raw) if report_raw else {
            "events": "", "character_changes": "", "new_terms": "", "foreshadowing": "", "cooldown": "", "next_hook": "",
        }

        book_title = sanitize_filename(args.book or project_root.name)
        ch_label = f"第{ch_num}章"
        entry_key = f"{book_title}:{ch_label}"
        last_para = paras[-1] if paras else ""

        written: list[dict[str, Any]] = []
        hooks_header = "# 钩子与断章库（自动沉淀复用）\n"
        hook_body = "\n".join([
            f"### 《{book_title}》{title or ch_label} [{status_tag}]",
            f"- **承接卡点**：{mem['next_hook'] if _meaningful(mem['next_hook']) else '见章末实录'}",
            f"- **章末实录**：{last_para}",
        ])
        written.append(upsert_auto_asset_note(vault_dir, "钩子与断章库.md", hooks_header, entry_key, hook_body, permissions=perms, dry_run=args.dry_run))

        mem_header = f"# 《{book_title}》连载记忆提案\n"
        mem_lines = [f"### {title or ch_label} [{status_tag}]"]
        for label, key in [("核心事件", "events"), ("人物状态", "character_changes"), ("伏笔变动", "foreshadowing"), ("重复风险提示", "cooldown"), ("下章承接点", "next_hook")]:
            if _meaningful(mem[key]):
                mem_lines.append(f"- **{label}**：{mem[key]}")
        written.append(upsert_auto_asset_note(vault_dir, f"{book_title}/连载记忆与伏笔.md", mem_header, entry_key, "\n".join(mem_lines), permissions=perms, dry_run=args.dry_run))

        payload = {"status": "dry_run" if args.dry_run else "synced", "entry_status": status_tag, "chapter": ch_label, "written": written}
        emit_output(payload, as_json=as_json, text_lines=[f"[{payload['status'].upper()}] {entry_key} [{status_tag}]"] + [f"  - {w['action']}: {w['file']}" for w in written])
        return exit_codes.OK
    except InvalidStateTransitionError as exc:
        return emit_error(exit_codes.CHECK_FAILED, f"STATE_LOCK_FAILED: {exc}", as_json=as_json)
    except BlockConflictError as exc:
        return emit_error(exit_codes.CHECK_FAILED, f"BLOCK_CONFLICT: {exc}", as_json=as_json)
    except ScopeDeniedError as exc:
        return emit_error(exit_codes.PERMISSION_DENIED, str(exc), as_json=as_json)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
