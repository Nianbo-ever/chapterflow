#!/usr/bin/env python3
"""ChapterFlow v0.6.0 — 统一命令行入口（零外部依赖）。

子命令：
  write   — 组装正向执笔包（转发 assemble_pack.py）
  review  — 字数/体检/风格分布偏差检查（转发 count_words.py / lint_prose.py / style_fingerprint.py）
  distill — 蒸馏切章校验、聚合、留出验证与稀疏检索（转发 distill_*.py / pattern_index.py）
  eval    — A/B/C 三组盲测一键组装与客观指标表（转发 eval_run.py）
  gate    — 三处流程硬门控检查与事件登记（转发 gate_check.py）
  state   — 候选变更提取、确认入账、投影台账、信念查询与遗忘提醒（转发 merge_memory.py）

Exit codes: 透传子脚本退出码（0 OK | 1 FAIL | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY/GATE_BLOCKED）
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _forward(script_name: str, extra_args: list[str]) -> int:
    proc = subprocess.run([sys.executable, str(SCRIPTS / script_name), *extra_args])
    return proc.returncode


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(
        prog="chapterflow",
        description="ChapterFlow v0.6.0 统一 CLI 入口（支持 write / review / distill / eval / gate / state）",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_w = sub.add_parser("write", help="组装正向执笔包（透传 assemble_pack.py 参数）")
    p_w.add_argument("rest", nargs=argparse.REMAINDER, help="透传给 assemble_pack.py 的参数")

    p_r = sub.add_parser("review", help="执行字数/体检/分布指纹对比/客观指标（动作: count | lint | compare | metrics）")
    p_r.add_argument("action", choices=("count", "lint", "compare", "metrics"), help="审稿/体检动作")
    p_r.add_argument("rest", nargs=argparse.REMAINDER, help="透传给对应脚本的参数")

    p_d = sub.add_parser("distill", help="蒸馏管线（动作: extract | aggregate | validate | search | feedback）")
    p_d.add_argument("action", choices=("extract", "aggregate", "validate", "search", "feedback"), help="蒸馏动作")
    p_d.add_argument("rest", nargs=argparse.REMAINDER, help="透传给对应蒸馏脚本的参数")

    p_e = sub.add_parser("eval", help="A/B/C 三组盲测一键组装与客观指标汇总（透传 eval_run.py）")
    p_e.add_argument("rest", nargs=argparse.REMAINDER, help="透传给 eval_run.py 的参数")

    p_g = sub.add_parser("gate", help="三处流程硬门控（透传 gate_check.py）")
    p_g.add_argument("rest", nargs=argparse.REMAINDER, help="透传给 gate_check.py 的参数")

    p_s = sub.add_parser("state", help="单一事实源状态管理（propose / apply / project / query-belief / check-stale）")
    p_s.add_argument("rest", nargs=argparse.REMAINDER, help="透传给 merge_memory.py 的参数")

    args = parser.parse_args(argv)

    if args.cmd == "write":
        return _forward("assemble_pack.py", args.rest)
    if args.cmd == "review":
        mapping = {
            "count": "count_words.py",
            "lint": "lint_prose.py",
            "compare": "style_fingerprint.py",
            "metrics": "metrics.py",
        }
        extra = (["compare"] + args.rest) if args.action == "compare" and (not args.rest or args.rest[0] != "compare") else args.rest
        return _forward(mapping[args.action], extra)
    if args.cmd == "distill":
        mapping = {
            "extract": "distill_extract.py",
            "aggregate": "distill_aggregate.py",
            "validate": "distill_validate.py",
            "search": "pattern_index.py",
            "feedback": "feedback_loop.py",
        }
        return _forward(mapping[args.action], args.rest)
    if args.cmd == "eval":
        return _forward("eval_run.py", args.rest)
    if args.cmd == "gate":
        return _forward("gate_check.py", args.rest)
    if args.cmd == "state":
        return _forward("merge_memory.py", args.rest)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
