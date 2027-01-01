#!/usr/bin/env python3
"""ChapterFlow v0.2.3 safe chapter promotion with HMAC state lock & unified transaction/PARTIAL.

Security guarantees:
- Requires `--allow-promote` (chapter:promote + project:memory:write + draft:write).
- Verifies HMAC-signed state, full history, promote_count, draft/packet/evidence SHA-256.
- Persists the updated `promoted` state record INSIDE the SAME MultiFileTransaction as
  `chapters/` + `memory/summaries.md` + `memory/ledger.md` so failure rolls back atomically
  or reports PARTIAL=5 with written/unwritten/recovery paths!
"""

from __future__ import annotations

import json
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
from lib.reporting import JsonFriendlyParser, emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from lib.state import (  # noqa: E402
    InvalidStateTransitionError,
    build_next_chapter_state,
    state_file_path,
    verify_approved_chapter,
)
from sync_obsidian import parse_six_line_memory  # noqa: E402


def _clean_title(raw_title: str, ch_num: int) -> str:
    t = re.sub(r"^第\s*(?:\d+|[零〇一二两三四五六七八九十百千]+)\s*章\s*[·:：\-—\s]*", "", raw_title).strip()
    return t or f"第{ch_num}章"


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.3 定稿事务安全转正脚本")
    parser.add_argument("project_dir")
    parser.add_argument("draft_file")
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--report", default=None)
    parser.add_argument("--packet", default=None)
    parser.add_argument("--packet-hash", default=None)
    parser.add_argument("--evidence", default=None)
    parser.add_argument("--allow-promote", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        as_json = args.json
        grants = ["chapter:promote", "project:memory:write", "draft:write"] if args.allow_promote else []
        perms = PermissionSet.from_grants(grants)
        perms.require("chapter:promote", "pass --allow-promote after author approval")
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

        if args.packet_hash is not None and not args.packet_hash.strip():
            raise ValueError("empty --packet-hash is forbidden")
        if not args.packet:
            raise InvalidStateTransitionError("promote REQUIRES real --packet file inside project_root (cannot skip Packet SHA-256 verification)")
        if not args.evidence:
            raise InvalidStateTransitionError("promote REQUIRES real --evidence file inside project_root (cannot skip review evidence SHA-256 verification)")
        pkt_path = ensure_within_base(Path(args.packet), root, reject_symlinks=True)
        ev_path = ensure_within_base(Path(args.evidence), root, reject_symlinks=True)
        if not pkt_path.is_file():
            raise InvalidStateTransitionError(f"required --packet file does not exist: {pkt_path.name}")
        if not ev_path.is_file():
            raise InvalidStateTransitionError(f"required --evidence file does not exist: {ev_path.name}")

        state_rec = verify_approved_chapter(
            root, ch_num, draft_path,
            expected_packet_hash=args.packet_hash,
            packet_path=pkt_path,
            evidence_path=ev_path,
        )
        is_repeat = state_rec.get("status") == "promoted"
        promote_kind = "repeat" if is_repeat else "first"
        if is_repeat and not args.force:
            return emit_error(
                exit_codes.CHECK_FAILED,
                f"chapter {ch_num} is already promoted (repeat promote requires --force and valid signed hash lock)",
                as_json=as_json,
            )

        dest_path = ensure_within_base(root / "chapters" / draft_path.name, root, reject_symlinks=True)
        if dest_path.exists() and dest_path != draft_path and not args.force:
            return emit_error(
                exit_codes.CHECK_FAILED,
                f"target finalized chapter already exists (refusing overwrite without --force): {dest_path.name}",
                as_json=as_json,
            )

        if args.report:
            report_path = ensure_within_base(Path(args.report), root, reject_symlinks=True)
            report_raw = read_text_strict(report_path)
        else:
            cand = draft_path.with_name(f"{draft_path.stem}_report.md")
            if cand.exists():
                report_path = ensure_within_base(cand, root, reject_symlinks=True)
                report_raw = read_text_strict(report_path)
            else:
                report_raw = ""
        inc = parse_six_line_memory(report_raw) if report_raw else {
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
            safe_sum = ensure_within_base(summaries_path, root, reject_symlinks=True)
            orig_sum = read_text_strict(safe_sum)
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
                new_sum = re.sub(r"##\s*上一章断章原文锚点[^\n]*\n.*?(?=\n---|\n##\s|$)", lambda _: anchor.rstrip(), orig_sum, count=1, flags=re.DOTALL)
            else:
                new_sum = anchor + "\n---\n\n" + orig_sum
            if not re.search(rf"(?m)^###\s*第\s*{ch_num}\s*章\b", new_sum):
                new_sum = new_sum.rstrip() + "\n\n" + entry
            elif args.force:
                new_sum = re.sub(rf"(?m)^###\s*第\s*{ch_num}\s*章\b.*?(?=\n###\s|\Z)", lambda _: entry.rstrip(), new_sum, count=1, flags=re.DOTALL)
            tx.add_text(safe_sum, new_sum.rstrip() + "\n", base_dir=root)

        ledger_path = root / "memory" / "ledger.md"
        if ledger_path.is_file() and inc["cooldown"] and inc["cooldown"] not in {"无", "暂无"}:
            safe_led = ensure_within_base(ledger_path, root, reject_symlinks=True)
            orig_led = read_text_strict(safe_led)
            marker = f"### 第 {ch_num} 章入库提案备忘"
            if marker not in orig_led:
                note = (
                    f"\n\n{marker}\n"
                    f"- **状态变化**：{inc['character_changes'] or '无'}\n"
                    f"- **伏笔变动**：{inc['foreshadowing'] or '无'}\n"
                    f"- **新实体候选（需人工批准后才入 registry）**：{inc['new_terms'] or '无'}\n"
                    f"- **重复风险提示**：{inc['cooldown']}\n"
                )
                tx.add_text(safe_led, orig_led.rstrip() + note, base_dir=root)

        # Include signed `promoted` state file update inside the SAME transaction!
        if state_rec.get("status") == "approved":
            next_state = build_next_chapter_state(
                root,
                chapter_number=ch_num,
                new_status="promoted",
                draft_path=draft_path,
                packet_path=pkt_path,
                permissions=perms,
                note="promoted via promote_chapter.py",
            )
            tx.add_text(
                state_file_path(root, ch_num),
                json.dumps(next_state, ensure_ascii=False, indent=2) + "\n",
                base_dir=root,
            )

        tx_res = tx.commit(keep_backups=False)
        if tx_res.status == "preflight_failed":
            return emit_error(exit_codes.IO_ERROR, f"preflight failed: {tx_res.failed}", as_json=as_json)
        if tx_res.status in {"partial_rolled_back", "partial_needs_recovery"}:
            emit_output({
                "status": "PARTIAL",
                "exit_code": exit_codes.PARTIAL,
                "exit_name": "PARTIAL",
                "tx_status": tx_res.status,
                "written_files": tx_res.written_files,
                "unwritten_files": tx_res.unwritten_files,
                "failed": tx_res.failed,
                "rollback_errors": tx_res.rollback_errors,
                "recovery_paths": tx_res.recovery_paths,
            }, as_json=as_json)
            return exit_codes.PARTIAL

        payload = {
            "status": tx_res.status,
            "promote_kind": promote_kind,
            "chapter": ch_num,
            "title": short_title,
            "written_files": tx_res.written_files,
            "unwritten_files": tx_res.unwritten_files,
            "dry_run": args.dry_run,
        }
        emit_output(payload, as_json=as_json, text_lines=[f"[{tx_res.status.upper()}:{promote_kind}] 第 {ch_num} 章 {short_title} (files={len(tx_res.written_files)})"])
        return exit_codes.OK
    except InvalidStateTransitionError as exc:
        return emit_error(exit_codes.CHECK_FAILED, f"STATE_LOCK_FAILED: {exc}", as_json=as_json)
    except ScopeDeniedError as exc:
        return emit_error(exit_codes.PERMISSION_DENIED, str(exc), as_json=as_json)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
