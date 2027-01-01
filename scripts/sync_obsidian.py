#!/usr/bin/env python3
"""ChapterFlow v0.2.3 Obsidian auto-asset sync with unified transactional dual-write & PARTIAL=5.

Security guarantees:
- Requires explicit `--obsidian-vault` AND `--allow-obsidian-write`.
- Validates BOTH chapter_file AND report_file stay strictly inside project_root (no symlinks).
- Verifies HMAC-signed `approved` state & real draft/packet/evidence SHA-256 unless
  explicit `--allow-unconfirmed-proposal` is supplied.
- Commits BOTH auto-asset notes inside ONE MultiFileTransaction; rollback failure emits PARTIAL=5.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import MultiFileTransaction, ensure_within_base, reject_symlink_path  # noqa: E402
from lib.chapter_utils import extract_chapter_num, validate_chapter_num  # noqa: E402
from lib.encoding import ChapterFlowIOError, configure_utf8_io, read_text_strict  # noqa: E402
from lib.md_blocks import BlockConflictError  # noqa: E402
from lib.metrics import extract_prose_paragraphs  # noqa: E402
from lib.obsidian import prepare_auto_asset_upsert, resolve_vault_for_operation  # noqa: E402
from lib.permissions import PermissionSet, ScopeDeniedError  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from lib.state import InvalidStateTransitionError, verify_approved_chapter  # noqa: E402

INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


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
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.3 Obsidian 自动资产事务安全回写脚本")
    parser.add_argument("project_dir")
    parser.add_argument("chapter_file")
    parser.add_argument("--report", default=None)
    parser.add_argument("--packet", default=None)
    parser.add_argument("--evidence", default=None)
    parser.add_argument("--book", default=None)
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--allow-obsidian-write", action="store_true")
    parser.add_argument("--allow-unconfirmed-proposal", action="store_true")
    parser.add_argument("--unconfirmed-reason", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        as_json = args.json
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

        ch_path = ensure_within_base(Path(args.chapter_file), project_root, reject_symlinks=True)
        prose_raw = read_text_strict(ch_path)
        title, paras = extract_prose_paragraphs(prose_raw)
        ch_num = extract_chapter_num(ch_path.stem) or extract_chapter_num(title)
        if ch_num is None:
            raise ValueError(f"cannot determine valid positive chapter number from {ch_path.name}")
        validate_chapter_num(ch_num)

        if args.allow_unconfirmed_proposal:
            # P1 host gate: unconfirmed sync requires explicit reason + exact host token match
            # (`hmac.compare_digest` against CHAPTERFLOW_EXPECTED_SYNC_TOKEN >= 16 chars, NOT just length!),
            # and writes strictly to segregated `未确认提案/` quarantine notes (NEVER main asset notes!).
            import hmac as _hmac
            import os as _os
            reason = (args.unconfirmed_reason or "").strip()
            if not reason:
                raise InvalidStateTransitionError(
                    "unconfirmed proposal sync requires non-empty --unconfirmed-reason"
                )
            expected_tok = _os.environ.get("CHAPTERFLOW_EXPECTED_SYNC_TOKEN", "").strip()
            host_tok = _os.environ.get("CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN", "").strip()
            if len(expected_tok) < 16:
                raise InvalidStateTransitionError(
                    "unconfirmed proposal sync requires host-configured CHAPTERFLOW_EXPECTED_SYNC_TOKEN (>=16 chars)"
                )
            if not host_tok or not _hmac.compare_digest(host_tok, expected_tok):
                raise InvalidStateTransitionError(
                    "unconfirmed proposal sync token rejected: CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN does not match CHAPTERFLOW_EXPECTED_SYNC_TOKEN"
                )
            pkt_path = ensure_within_base(Path(args.packet), project_root, reject_symlinks=True) if args.packet else None
            ev_path = ensure_within_base(Path(args.evidence), project_root, reject_symlinks=True) if args.evidence else None
            try:
                if pkt_path is not None and ev_path is not None:
                    verify_approved_chapter(project_root, ch_num, ch_path, packet_path=pkt_path, evidence_path=ev_path)
                    status_tag = "APPROVED"
                else:
                    status_tag = "UNCONFIRMED_PROPOSAL"
            except InvalidStateTransitionError:
                status_tag = "UNCONFIRMED_PROPOSAL"
        else:
            if not args.packet:
                raise InvalidStateTransitionError(
                    "sync refuses approved write without real --packet file inside project_root (or pass --allow-unconfirmed-proposal)"
                )
            if not args.evidence:
                raise InvalidStateTransitionError(
                    "sync refuses approved write without real --evidence file inside project_root (or pass --allow-unconfirmed-proposal)"
                )
            pkt_path = ensure_within_base(Path(args.packet), project_root, reject_symlinks=True)
            ev_path = ensure_within_base(Path(args.evidence), project_root, reject_symlinks=True)
            if not pkt_path.is_file():
                raise InvalidStateTransitionError(f"required --packet file does not exist: {pkt_path.name}")
            if not ev_path.is_file():
                raise InvalidStateTransitionError(f"required --evidence file does not exist: {ev_path.name}")
            verify_approved_chapter(project_root, ch_num, ch_path, packet_path=pkt_path, evidence_path=ev_path)
            status_tag = "APPROVED"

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

        hooks_header = "# 钩子与断章库（自动沉淀复用）\n"
        hook_body = "\n".join([
            f"### 《{book_title}》{title or ch_label} [{status_tag}]",
            f"- **承接卡点**：{mem['next_hook'] if _meaningful(mem['next_hook']) else '见章末实录'}",
            f"- **章末实录**：{last_para}",
        ])
        mem_header = f"# 《{book_title}》连载记忆提案\n"
        mem_lines = [f"### {title or ch_label} [{status_tag}]"]
        for label, key in [("核心事件", "events"), ("人物状态", "character_changes"), ("伏笔变动", "foreshadowing"), ("重复风险提示", "cooldown"), ("下章承接点", "next_hook")]:
            if _meaningful(mem[key]):
                mem_lines.append(f"- **{label}**：{mem[key]}")

        # Quarantine unconfirmed proposals strictly outside main hooks/memory notes!
        if status_tag == "UNCONFIRMED_PROPOSAL":
            unconf_reason = (args.unconfirmed_reason or "").strip()
            mem_lines.append(f"- **未确认放行原因**：{unconf_reason}")
            p1 = prepare_auto_asset_upsert(vault_dir, f"未确认提案/{book_title}_钩子提案.md", hooks_header, entry_key, hook_body, permissions=perms)
            p2 = prepare_auto_asset_upsert(vault_dir, f"未确认提案/{book_title}_记忆提案.md", mem_header, entry_key, "\n".join(mem_lines), permissions=perms)
        else:
            p1 = prepare_auto_asset_upsert(vault_dir, "钩子与断章库.md", hooks_header, entry_key, hook_body, permissions=perms)
            p2 = prepare_auto_asset_upsert(vault_dir, f"{book_title}/连载记忆与伏笔.md", mem_header, entry_key, "\n".join(mem_lines), permissions=perms)

        tx = MultiFileTransaction(dry_run=args.dry_run)
        written_meta: list[dict[str, Any]] = []
        for prep in (p1, p2):
            if prep["action"] != "unchanged":
                tx.add_text(prep["target"], prep["content"], base_dir=prep["auto_root"])
            written_meta.append({"file": prep["rel_file"], "action": prep["action"], "digest": prep["digest"]})

        tx_res = tx.commit(keep_backups=False)
        if tx_res.status == "preflight_failed":
            return emit_error(exit_codes.IO_ERROR, f"obsidian dual-write preflight failed: {tx_res.failed}", as_json=as_json)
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
            "status": "dry_run" if args.dry_run else "synced",
            "entry_status": status_tag,
            "chapter": ch_label,
            "written": written_meta,
        }
        emit_output(payload, as_json=as_json, text_lines=[f"[{payload['status'].upper()}] {entry_key} [{status_tag}]"] + [f"  - {w['action']}: {w['file']}" for w in written_meta])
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
