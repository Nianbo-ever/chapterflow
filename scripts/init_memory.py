#!/usr/bin/env python3
"""ChapterFlow v0.2 project memory & governance initializer (safe atomic writes, no overwrites)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import MultiFileTransaction, reject_symlink_path  # noqa: E402
from lib.config import TEMPLATES_DIR  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.reporting import emit_error, emit_output, map_exception_to_exit_code  # noqa: E402

MEMORY_FILES = {
    "setting.md": "memory-setting.md",
    "ledger.md": "memory-ledger.md",
    "summaries.md": "memory-summaries.md",
}


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.2 连载目录与模板初始化脚本")
    parser.add_argument("project_dir")
    parser.add_argument("--title", default=None)
    parser.add_argument("--genre", default=None)
    parser.add_argument("--author", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--allow-overwrite", action="store_true", help="配合 --force 显式授予 project:memory:write 权限")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        if args.force:
            perms = PermissionSet.from_grants(["project:memory:write"] if args.allow_overwrite else [])
            perms.require("project:memory:write", "init --force requires explicit --allow-overwrite authorization")
        raw_root = Path(args.project_dir)
        reject_symlink_path(raw_root)
        root = raw_root.resolve()
        if not args.dry_run:
            for sub in ("memory", "outline", "chapters", "drafts"):
                (root / sub).mkdir(parents=True, exist_ok=True)

        tx = MultiFileTransaction(dry_run=args.dry_run)
        skipped: list[str] = []
        planned: list[str] = []

        for dest_name, tmpl_name in MEMORY_FILES.items():
            tmpl_path = TEMPLATES_DIR / tmpl_name
            dest_path = root / "memory" / dest_name
            if dest_path.exists() and not args.force:
                skipped.append(f"memory/{dest_name}")
                continue
            content = read_text_strict(tmpl_path)
            if dest_name == "setting.md":
                if args.title:
                    content = content.replace("{书名}", args.title)
                if args.genre:
                    content = content.replace("{如：cyberpunk-scifi / apocalypse-survival / urban-system / mystery-rules / romance-emotion / general-tomato}", args.genre)
                if args.author:
                    content = content.replace("{无 / 机制包名}", args.author)
            tx.add_text(dest_path, content, base_dir=root)
            planned.append(f"memory/{dest_name}")

        # Seed empty entity registry JSON if missing.
        reg_path = root / "memory" / "entity_registry.json"
        if not reg_path.exists() or args.force:
            reg_content = json.dumps({
                "schema_version": "2.0.0",
                "book_title": args.title or "未命名",
                "naming_style": {
                    "era": "",
                    "region": "",
                    "forbidden_patterns": ["生僻字堆叠", "无意义英文", "功能说明伪装专名"],
                },
                "example_pollution_blocklist": [],
                "entities": [],
            }, ensure_ascii=False, indent=2) + "\n"
            tx.add_text(reg_path, reg_content, base_dir=root)
            planned.append("memory/entity_registry.json")
        else:
            skipped.append("memory/entity_registry.json")

        tx_res = tx.commit(keep_backups=False)
        if tx_res.status == "preflight_failed":
            return emit_error(exit_codes.IO_ERROR, f"preflight failed: {tx_res.failed}", as_json=args.json)
        if tx_res.status == "partial_rolled_back":
            return emit_error(exit_codes.PARTIAL, f"partial write rolled back: {tx_res.failed}", as_json=args.json)

        payload = {
            "status": tx_res.status,
            "project_dir": root.name,
            "created_or_planned": planned,
            "skipped": skipped,
            "dry_run": args.dry_run,
        }
        emit_output(
            payload,
            as_json=args.json,
            text_lines=[
                f"[{tx_res.status.upper()}] 目录初始化完成: {root.name}",
                f"  - 计划/写入: {', '.join(planned) or '无'}",
                f"  - 跳过保留: {', '.join(skipped) or '无'}",
            ],
        )
        return exit_codes.OK
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=args.json)


if __name__ == "__main__":
    sys.exit(main())
