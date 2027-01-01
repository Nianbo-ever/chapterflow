#!/usr/bin/env python3
"""ChapterFlow v0.2 safe chapter promotion (requires explicit scopes, atomic multi-file commit)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import MultiFileTransaction, ensure_within_base, reject_symlink_path  # noqa: E402
from lib.chapter_utils import extract_chapter_num, validate_chapter_num  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.metrics import extract_prose_paragraphs  # noqa: E402
from lib.permissions import PermissionSet, ScopeDeniedError  # noqa: E402
from lib.reporting import emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from sync_obsidian import parse_six_line_memory  # noqa: E402


def _clean_title(raw_title: str, ch_num: int) -> str:
    t = re.sub(r"^第\s*(?:\d+|[零〇一二两三四五六七八九十百千]+)\s*章\s*[·:：\-—\s]*", "", raw_title).strip()
    return t or f"第{ch_num}章"


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.2 定稿安全转正脚本")
    parser.add_argument("project_dir")
    parser.add_argument("draft_file")
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--allow-promote", action="store_true", help="显式授予 chapter:promote 与 project:memory:write 权限")
    parser.add_argument("--dry-run", action="store_true", help="零副作用预演")
    parser.add_argument("--force", action="store_true", help="允许覆盖已有同名定稿")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        grants = ["chapter:promote", "project:memory:write"] if args.allow_promote else []
        perms = PermissionSet.from_grants(grants)
        perms.require("chapter:promote", "pass --allow-promote after author confirmation")
        perms.require("project:memory:write", "pass --allow-promote to update project memory files")

        root = Path(args.project_dir)
        reject_symlink_path(root)
        root = root.resolve()

        draft_path = ensure_within_base(Path(args.draft_file), root, reject_symlinks=True)
        prose_text = read_text_strict(draft_path)
        title, paras = extract_prose_paragraphs(prose_text)
        if not paras:
            raise ValueError(f"draft chapter has empty prose: {draft_path.name}")

        ch_num = args.chapter if args.chapter is not None else (extract_chapter_num(draft_path.stem) or extract_chapter_num(title))
        validate_chapter_num(ch_num)
        assert ch_num is not None

        dest_path = ensure_within_base(root / "chapters" / draft_path.name, root, reject_symlinks=True)
        if dest_path.exists() and dest_path != draft_path and not args.force:
            return emit_error(
                exit_codes.CHECK_FAILED,
                f"target finalized chapter already exists (refusing overwrite without --force): {dest_path.name}",
                as_json=args.json,
            )

        report_path = Path(args.report) if args.report else draft_path.with_name(f"{draft_path.stem}_report.md")
        if not report_path.is_absolute():
            report_path = root / report_path
        inc = parse_six_line_memory(read_text_strict(report_path)) if report_path.is_file() else {
            "events": "", "character_changes": "", "new_terms": "", "foreshadowing": "", "cooldown": "", "next_hook": "",
        }

        short_title = _clean_title(title or draft_path.stem, ch_num)
        last_para = paras[-1]
        tail_block = "\n".join(paras[-3:])

        tx = MultiFileTransaction(dry_run=args.dry_run)
        if dest_path != draft_path:
            tx.add_text(dest_path, prose_text, base_dir=root)

        summaries_path = root / "memory" / "summaries.md"
        if summaries_path.is_file():
            orig_sum = read_text_strict(summaries_path)
            entry = (
                f"### 第 {ch_num} 章 · {short_title}\n"
                f"- **核心推进**：{inc['events'] or '（定稿入库）'}\n"
                f"- **不可逆变化**：{inc['character_changes'] or '见台账'}\n"
                f"- **章末卡点**：{inc['next_hook'] or last_para}\n"
            )
            anchor = (
                "## 上一章断章原文锚点（无缝咬合用）\n"
                f"- **上一章编号与标题**：第 {ch_num} 章 {short_title}\n"
                "```text\n"
                f"{tail_block}\n"
                "```\n"
            )
            if re.search(r"##\s*上一章断章原文锚点[^\n]*\n.*?(?=\n---|\n##\s|$)", orig_sum, flags=re.DOTALL):
                new_sum = re.sub(
                    r"##\s*上一章断章原文锚点[^\n]*\n.*?(?=\n---|\n##\s|$)",
                    lambda _: anchor.rstrip(),
                    orig_sum,
                    count=1,
                    flags=re.DOTALL,
                )
            else:
                new_sum = anchor + "\n---\n\n" + orig_sum
            if not re.search(rf"(?m)^###\s*第\s*{ch_num}\s*章\b", new_sum):
                new_sum = new_sum.rstrip() + "\n\n" + entry
            elif args.force:
                new_sum = re.sub(
                    rf"(?m)^###\s*第\s*{ch_num}\s*章\b.*?(?=\n###\s|\Z)",
                    lambda _: entry.rstrip(),
                    new_sum,
                    count=1,
                    flags=re.DOTALL,
                )
            tx.add_text(summaries_path, new_sum.rstrip() + "\n", base_dir=root)

        ledger_path = root / "memory" / "ledger.md"
        if ledger_path.is_file() and inc["cooldown"] and inc["cooldown"] not in {"无", "暂无"}:
            orig_led = read_text_strict(ledger_path)
            marker = f"### 第 {ch_num} 章入库提案备忘"
            if marker not in orig_led:
                note = (
                    f"\n\n{marker}\n"
                    f"- **状态变化**：{inc['character_changes'] or '无'}\n"
                    f"- **伏笔变动**：{inc['foreshadowing'] or '无'}\n"
                    f"- **新实体候选（需人工批准后才入 registry）**：{inc['new_terms'] or '无'}\n"
                    f"- **重复风险提示**：{inc['cooldown']}\n"
                )
                tx.add_text(ledger_path, orig_led.rstrip() + note, base_dir=root)

        tx_res = tx.commit(keep_backups=False)
        if tx_res.status == "preflight_failed":
            return emit_error(exit_codes.IO_ERROR, f"preflight failed: {tx_res.failed}", as_json=args.json)
        if tx_res.status == "partial_rolled_back":
            return emit_error(exit_codes.PARTIAL, f"partial write rolled back: {tx_res.failed}", as_json=args.json)

        payload = {
            "status": tx_res.status,
            "chapter": ch_num,
            "title": short_title,
            "applied": tx_res.applied,
            "dry_run": args.dry_run,
        }
        emit_output(
            payload,
            as_json=args.json,
            text_lines=[f"[{tx_res.status.upper()}] 第 {ch_num} 章 {short_title} (files={len(tx_res.applied)})"],
        )
        return exit_codes.OK
    except ScopeDeniedError as exc:
        return emit_error(exit_codes.PERMISSION_DENIED, str(exc), as_json=args.json)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=args.json)


if __name__ == "__main__":
    sys.exit(main())
