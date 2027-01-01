#!/usr/bin/env python3
"""ChapterFlow 连载作品目录与轻量化记忆库一键初始化脚本。

在指定作品目录下创建标准四目录（memory/、outline/、chapters/、drafts/）并复制
memory/setting.md、memory/ledger.md、memory/summaries.md 模板。
默认采用安全模式：已存在的文件绝不覆盖（除非显式传入 --force）。

用法：
  python <SKILL_DIR>/scripts/init_memory.py D:/novels/my-book
  python <SKILL_DIR>/scripts/init_memory.py . --title "霓虹维修工" --genre cyberpunk-scifi
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_DIR / "templates"

MEMORY_FILES = {
    "setting.md": "memory-setting.md",
    "ledger.md": "memory-ledger.md",
    "summaries.md": "memory-summaries.md",
}


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 连载目录与记忆模板初始化脚本")
    parser.add_argument("project_dir", help="作品根目录路径（不存在会自动创建）")
    parser.add_argument("--title", default=None, help="可选：预填书名")
    parser.add_argument("--genre", default=None, help="可选：预填主题材微包名")
    parser.add_argument("--author", default=None, help="可选：预填大神风味名")
    parser.add_argument("--force", action="store_true", help="强制覆盖已有 memory 模板文件（慎用）")
    args = parser.parse_args()

    root = Path(args.project_dir).resolve()
    for sub in ("memory", "outline", "chapters", "drafts"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    skipped: list[str] = []

    for dest_name, tmpl_name in MEMORY_FILES.items():
        tmpl_path = TEMPLATES_DIR / tmpl_name
        if not tmpl_path.exists():
            print(f"[ERROR] 缺少模板文件: {tmpl_path}", file=sys.stderr)
            return 2

        dest_path = root / "memory" / dest_name
        if dest_path.exists() and not args.force:
            skipped.append(str(dest_path.relative_to(root)))
            continue

        content = tmpl_path.read_text(encoding="utf-8")
        if dest_name == "setting.md":
            if args.title:
                content = content.replace("{书名}", args.title)
            if args.genre:
                content = content.replace(
                    "{如：cyberpunk-scifi / apocalypse-survival / urban-system / mystery-rules / romance-emotion / general-tomato}",
                    args.genre,
                )
            if args.author:
                content = content.replace(
                    "{无 / 肘子 / 三九 / 卖报 / 乌贼 / 狐尾 / 杀虫队 / 佛前献花 / 张小花 / 三风11}",
                    args.author,
                )

        dest_path.write_text(content, encoding="utf-8")
        created.append(str(dest_path.relative_to(root)))

    print(f"[OK] 作品目录已就绪: {root}")
    print(f"  - 目录结构: memory/, outline/, chapters/, drafts/")
    if created:
        print(f"  - 已创建: {', '.join(created)}")
    if skipped:
        print(f"  - 已跳过（保留原文件）: {', '.join(skipped)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
