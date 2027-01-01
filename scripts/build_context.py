#!/usr/bin/env python3
"""ChapterFlow v0.2 context builder CLI (compatible wrapper over scripts/lib/context_builder.py).

Safety fixes:
- Strict file reading (never silently returns empty string).
- Obsidian read is OFF by default; requires explicit `--obsidian-vault` + `--allow-obsidian-read`.
- Invalid explicit vault hard-fails (exit 3) — never falls back.
- `--out` validates path stays strictly inside project_dir (rejects traversal and symlinks).
- Chapter numbers validated strictly (rejects 0, negative, extreme outliers).
- Future facts filtered across all sources.
- `--dry-run` causes zero side effects (no cache writes, no output writes).
- Cache stored outside SKILL_DIR in OS local cache dir.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.chapter_utils import extract_chapter_num, validate_chapter_num  # noqa: E402
from lib.context_builder import (  # noqa: E402
    build_context,
    render_context_markdown,
    write_context_output,
)
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.metrics import extract_prose_paragraphs  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.reporting import emit_error, map_exception_to_exit_code  # noqa: E402

# Re-exported helpers for backwards compatibility.
safe_read = read_text_strict

__all__ = [
    "configure_utf8_io",
    "extract_chapter_num",
    "extract_prose_paragraphs",
    "safe_read",
    "validate_chapter_num",
    "build_context",
]


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.2 安全上下文采集脚本")
    parser.add_argument("project_dir", help="作品根目录路径")
    parser.add_argument("--chapter", type=int, default=None, help="目标章号（正整数，默认自动推算最新章+1）")
    parser.add_argument("--count", type=int, default=1, help="连贯构思章数（1–20）")
    parser.add_argument("--recent", type=int, default=5, help="读取最近几章摘要（1–20）")
    parser.add_argument("--obsidian-vault", default=None, help="显式 Obsidian Vault 路径（默认关闭；无效路径硬失败）")
    parser.add_argument("--obsidian-query", default="", help="Obsidian 检索关键词（逗号分隔）")
    parser.add_argument("--allow-obsidian-read", action="store_true", help="显式授予 context:obsidian:read 权限")
    parser.add_argument("--no-obsidian", action="store_true", help="兼容参数（v0.2 默认已关闭）")
    parser.add_argument("--out", default=None, help="输出路径（必须位于 project_dir 内）")
    parser.add_argument("--dry-run", action="store_true", help="零副作用预演")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    args = parser.parse_args()

    try:
        if args.obsidian_vault and args.no_obsidian:
            raise ValueError("cannot pass both --obsidian-vault and --no-obsidian")
        if args.chapter is not None:
            validate_chapter_num(args.chapter)
        extra_scopes = ["context:obsidian:read"] if (args.allow_obsidian_read and not args.no_obsidian) else []
        perms = PermissionSet.from_grants(extra_scopes)
        queries = [q.strip() for q in re.split(r"[,，;；]+", args.obsidian_query) if q.strip()]
        root = Path(args.project_dir).resolve()
        packet = build_context(
            root=root,
            target_chapter=args.chapter,
            count=args.count,
            recent_k=args.recent,
            permissions=perms,
            explicit_obsidian_vault=None if args.no_obsidian else args.obsidian_vault,
            obsidian_queries=queries,
            dry_run=args.dry_run,
        )
        rendered = json.dumps(packet, ensure_ascii=False, indent=2) + "\n" if args.json else render_context_markdown(packet)
        if args.out:
            wres = write_context_output(args.out, root, rendered, dry_run=args.dry_run)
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
        return emit_error(code, msg, as_json=args.json)


if __name__ == "__main__":
    sys.exit(main())
