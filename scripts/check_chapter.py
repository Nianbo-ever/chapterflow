#!/usr/bin/env python3
"""ChapterFlow 一键统一质检门禁脚本 (v3).

串联运行三项确定性检查（支持任意工作目录调用，自动透传平台与作者风味参数）：
1. count_words.py       -> 精确字数（纯正文/含标点平台双口径）、目标容差、均段与超长文字墙检测
2. lint_prose.py        -> 正文纯净度、新老 AI 味、后半章防缩水与作者风味联动门禁
3. query_benchmarks.py  -> 52 部真实长篇赛道或 9 位大神作者文风指纹横向体检与偏差预警

用法：
  python <SKILL_DIR>/scripts/check_chapter.py drafts/ch01.md --group 末世收集开荒
  python <SKILL_DIR>/scripts/check_chapter.py drafts/ch01.md --target 2000 --author 张小花 --strict
  python <SKILL_DIR>/scripts/check_chapter.py drafts/ch01.md --platform qidian --group 传统史诗升级
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
PLATFORM_DEFAULT_TARGETS = {
    "tomato": 2000,   # 纯正文 2000（允许 1800–2200），对应番茄后台含标点约 2030–2480 字
    "qidian": 3000,   # 纯正文 3000（允许 2700–3300）
    "jjwxc": 3000,    # 纯正文 3000（允许 2700–3300）
}


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def run_step(title: str, cmd: list[str]) -> int:
    print(f"\n--- [{title}] ---")
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.stderr.strip():
        print(proc.stderr.strip(), file=sys.stderr)
    return proc.returncode


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 一键质检门禁（字数 + 纯净度/防缩水 + 52本/作者指纹体检）")
    parser.add_argument("file", help="待检测的章节草稿 Markdown/文本文件")
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato", help="发布平台（默认 tomato）")
    parser.add_argument("--target", type=int, default=None, help="目标字数（默认：tomato=2000纯字 / qidian,jjwxc=3000纯字；配合 --include-punctuation 时按平台含标点字数计）")
    parser.add_argument("--tolerance", type=float, default=0.10, help="字数允许偏差比例（默认 0.10）")
    parser.add_argument("--include-punctuation", action="store_true", help="按含标点非空字符数校核字数（对齐番茄/起点后台统计）")
    parser.add_argument("--group", default="番茄巅峰王牌", help="对标的赛道分组（默认：番茄巅峰王牌）")
    parser.add_argument("--author", default=None, help="可选：改为对标单个或逗号分隔的多位大神作者（肘子/三九/卖报/乌贼/狐尾/杀虫队/佛前献花/张小花/三风11/江南/柳岸花又明）")
    parser.add_argument("--project", default=None, help="可选：作品根目录，联动 memory/ 禁用别名与 3 章意象冷却校验（默认自动探测上级 memory/）")
    parser.add_argument("--no-memory", action="store_true", help="禁用自动探测并联动 memory/ 校验")
    parser.add_argument("--strict", action="store_true", help="严格模式：存在 AI 味、后半章缩水、冷却意象复读或显著文风偏离也返回非零退出码")
    parser.add_argument("--sync-obsidian", action="store_true", help="门禁全部通过后自动调用 sync_obsidian.py 将钩子、记忆与伏笔沉淀进 Obsidian 自动资产区")
    parser.add_argument("--book", default=None, help="配合 --sync-obsidian：可选书名（默认自动识别）")
    parser.add_argument("--obsidian-vault", default=None, help="配合 --sync-obsidian：可选本地 Obsidian Vault 路径（默认 5 级自动探测）")
    args = parser.parse_args()

    target_file = Path(args.file)
    if not target_file.exists():
        print(f"[ERROR] 文件不存在: {target_file}", file=sys.stderr)
        return 2

    if args.target is not None:
        target_words = args.target
    elif args.include_punctuation and args.platform == "tomato":
        target_words = 2300
    else:
        target_words = PLATFORM_DEFAULT_TARGETS[args.platform]

    py = sys.executable

    words_cmd = [py, str(SCRIPTS_DIR / "count_words.py"), str(target_file), "--target", str(target_words)]
    if args.include_punctuation:
        words_cmd.append("--include-punctuation")
    if abs(args.tolerance - 0.10) > 1e-9:
        min_w = int(round(target_words * (1.0 - args.tolerance)))
        max_w = int(round(target_words * (1.0 + args.tolerance)))
        words_cmd.extend(["--min", str(min_w), "--max", str(max_w)])
    rc_words = run_step("1/3 字数与竖屏段落门禁", words_cmd)

    lint_cmd = [py, str(SCRIPTS_DIR / "lint_prose.py"), str(target_file), "--platform", args.platform]
    if args.author:
        lint_cmd.extend(["--author", args.author])
    if args.project:
        lint_cmd.extend(["--project", args.project])
    if args.no_memory:
        lint_cmd.append("--no-memory")
    if args.strict:
        lint_cmd.append("--strict")
    rc_lint = run_step("2/3 纯净度、去 AI 味与半章防缩水门禁", lint_cmd)

    bench_cmd = [
        py,
        str(SCRIPTS_DIR / "query_benchmarks.py"),
        "--compare",
        str(target_file),
        "--platform",
        args.platform,
    ]
    if args.author:
        bench_cmd.extend(["--author", args.author])
    else:
        bench_cmd.extend(["--group", args.group])
    if args.strict:
        bench_cmd.append("--strict")
    rc_bench = run_step("3/3 52本真实文风指纹体检", bench_cmd)

    print("\n=== 综合门禁结论 ===")
    overall = 0 if (rc_words == 0 and rc_lint == 0 and rc_bench == 0) else 1
    if overall == 0:
        print("[ALL PASS] 字数达标、正文纯净零阻断、指纹体检已通过，可进入人工终审或交付。")
        if args.sync_obsidian:
            resolved_target = target_file.resolve()
            if args.project:
                proj_root = Path(args.project).resolve()
            elif resolved_target.parent.name in {"drafts", "chapters"}:
                proj_root = resolved_target.parent.parent
            else:
                proj_root = resolved_target.parent
            sync_cmd = [py, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj_root), str(resolved_target)]
            if args.book:
                sync_cmd.extend(["--book", args.book])
            if args.obsidian_vault:
                sync_cmd.extend(["--obsidian-vault", args.obsidian_vault])
            run_step("4/4 全自动回写 Obsidian 资产沉淀", sync_cmd)
    else:
        fails = []
        if rc_words != 0:
            fails.append(f"字数门禁(exit={rc_words})")
        if rc_lint != 0:
            fails.append(f"纯净度/AI味门禁(exit={rc_lint})")
        if rc_bench != 0:
            fails.append(f"指纹偏离体检(exit={rc_bench})")
        print(f"[NEEDS FIX] 未通过项: {', '.join(fails)}")
        if args.sync_obsidian:
            print("[SKIP SYNC] 门禁未全部通过，暂不回写 Obsidian 自动资产，请修复后复测。")
    return overall


if __name__ == "__main__":
    sys.exit(main())
