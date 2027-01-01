#!/usr/bin/env python3
"""ChapterFlow v0.2.2 build_context CLI (default mode=write, hides latest metadata, drafts/ output boundary)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.chapter_utils import extract_chapter_num, validate_chapter_num  # noqa: E402
from lib.context_builder import build_context, render_context_markdown, write_context_output  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.metrics import extract_prose_paragraphs  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, map_exception_to_exit_code  # noqa: E402

safe_read = read_text_strict

__all__ = ["configure_utf8_io", "extract_chapter_num", "extract_prose_paragraphs", "safe_read", "validate_chapter_num", "build_context"]


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.2 安全上下文采集脚本")
    parser.add_argument("project_dir")
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--recent", type=int, default=5)
    parser.add_argument("--mode", choices=["conceive", "write"], default="write", help="默认 write（严格隔离未来事实并隐藏最新章号）；conceive 需显式开启")
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--obsidian-query", default="")
    parser.add_argument("--allow-obsidian-read", action="store_true")
    parser.add_argument("--allow-draft-write", action="store_true", help="显式授予 --out 写入 drafts/ 的 draft:write 权限")
    parser.add_argument("--allow-canon-write", action="store_true", help="显式允许 --out 写到 drafts/ 之外（project:memory:write）")
    parser.add_argument("--force", action="store_true", help="显式允许覆盖已存在目标文件")
    parser.add_argument("--no-obsidian", action="store_true")
    parser.add_argument("--out", default=None, help="默认必须位于 <project_dir>/drafts/ 内且禁止覆盖 .state/")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        if args.obsidian_vault and args.no_obsidian:
            raise ValueError("cannot pass both --obsidian-vault and --no-obsidian")
        if args.chapter is not None:
            validate_chapter_num(args.chapter)
        grants: list[str] = []
        if args.allow_obsidian_read and not args.no_obsidian:
            grants.append("context:obsidian:read")
        if args.allow_draft_write:
            grants.append("draft:write")
        if args.allow_canon_write:
            grants.append("project:memory:write")
        perms = PermissionSet.from_grants(grants)
        queries = [q.strip() for q in re.split(r"[,，;；]+", args.obsidian_query) if q.strip()]
        root = Path(args.project_dir).resolve()
        packet = build_context(
            root=root,
            target_chapter=args.chapter,
            count=args.count,
            recent_k=args.recent,
            mode=args.mode,
            permissions=perms,
            explicit_obsidian_vault=None if args.no_obsidian else args.obsidian_vault,
            obsidian_queries=queries,
            dry_run=args.dry_run,
        )
        rendered = json.dumps(packet, ensure_ascii=False, indent=2) + "\n" if args.json else render_context_markdown(packet)
        if args.out:
            wres = write_context_output(
                args.out,
                root,
                rendered,
                permissions=perms,
                allow_canon_write=args.allow_canon_write,
                force=args.force,
                dry_run=args.dry_run,
            )
            if args.json:
                packet["output_write"] = wres
                print(json.dumps(packet, ensure_ascii=False, indent=2))
            else:
                tag = "[DRY-RUN]" if args.dry_run else "[OK]"
                print(f"{tag} 上下文包已处理: {wres['target']} ({wres['action']}, {wres['bytes']}B)")
        else:
            print(rendered, end="")
        return exit_codes.OK
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
