#!/usr/bin/env python3
"""ChapterFlow v0.2 prose word counter (compatible wrapper over scripts/lib/).

Exit codes:
  0 OK | 1 TOO_SHORT/TOO_LONG | 2 BAD_ARGS | 3 IO_ERROR | 4 PERMISSION_DENIED
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.config import load_defaults  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.metrics import (  # noqa: E402
    CJK_RE,
    WORD_RE,
    count_prose,
    count_segment_words,
    extract_paragraphs,
    strip_non_prose,
)
from lib.reporting import JsonFriendlyParser, emit_error, map_exception_to_exit_code  # noqa: E402

# Re-exported for backwards compatibility with callers importing count_words.
__all__ = [
    "CJK_RE",
    "WORD_RE",
    "count_prose",
    "count_segment_words",
    "extract_paragraphs",
    "read_text_auto",
    "strip_non_prose",
    "evaluate",
]


def read_text_auto(path: Path) -> str:
    """Strict reader (v0.2): never returns empty string or silently masks decode/IO errors."""
    return read_text_strict(path)


def evaluate(
    file_path: Path,
    target: int,
    min_words: int | None,
    max_words: int | None,
    include_punctuation: bool = False,
    draft_mode: bool = False,
) -> tuple[dict, int]:
    if target <= 0:
        return {"error": f"target must be positive: {target}"}, exit_codes.BAD_ARGS

    try:
        raw = read_text_strict(file_path)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return {"error": msg}, code

    stats = count_prose(raw, include_punctuation=include_punctuation)
    total = stats["total_words"]

    if min_words is None and max_words is None:
        tol = max(100, int(round(target * 0.10)))
        min_words = max(1, target - tol)
        headroom = float(load_defaults()["platforms"]["tomato"].get("draft_headroom_ratio", 0.15))
        max_words = int(round(target * (1.0 + headroom))) if draft_mode else (target + tol)

    if min_words is not None and total < min_words:
        status = "TOO_SHORT"
        action = (
            f"当前正文偏短（距目标 {target} 差 {target - total} 字，下限 {min_w_s(min_words)}）。"
            "仅允许补因果行动、对手反应、选择代价或必要信息；不得新增无关名字、比喻或设定。"
        )
        code = exit_codes.CHECK_FAILED
    elif max_words is not None and total > max_words:
        status = "TOO_LONG"
        action = (
            f"当前正文偏长（超目标 {target} 共 {total - target} 字，上限 {max_words}）。"
            "缩字优先级：先删重复信息、无效反应和装饰性比喻；严禁删主语、宾语、连接词与因果桥梁。"
        )
        code = exit_codes.CHECK_FAILED
    else:
        status = "PASS"
        action = "字数达标。"
        code = exit_codes.OK

    result = {
        "file": file_path.name,
        "method": "chapterflow_platform_chars_v4" if include_punctuation else "chapterflow_pure_words_v4",
        "draft_mode": draft_mode,
        "target": target,
        "min": min_words,
        "max": max_words,
        **stats,
        "delta_from_target": total - target,
        "status": status,
        "action": action,
    }
    return result, code


def min_w_s(val: int | None) -> str:
    return str(val) if val is not None else "0"


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.2 正文字数统计与门禁")
    parser.add_argument("file")
    parser.add_argument("--target", type=int, default=2000)
    parser.add_argument("--min", dest="min_words", type=int, default=None)
    parser.add_argument("--max", dest="max_words", type=int, default=None)
    parser.add_argument("--include-punctuation", action="store_true")
    parser.add_argument("--draft-mode", action="store_true", help="初稿模式：允许比目标多 15%，先保逻辑与句子完整")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args()
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)

    result, exit_code = evaluate(
        Path(args.file),
        args.target,
        args.min_words,
        args.max_words,
        include_punctuation=args.include_punctuation,
        draft_mode=args.draft_mode,
    )
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return exit_code
    if "error" in result:
        return emit_error(exit_code, result["error"], as_json=False)
    mode_tag = "含标点平台字数" if args.include_punctuation else "纯正文字数"
    print(
        f"[{result['status']}] {mode_tag}: {result['total_words']} 字 "
        f"(纯字:{result['pure_words']} / 含标点:{result['platform_chars_with_punct']} | "
        f"目标:{result['target']}，范围:{result['min']}-{result['max']}，偏差:{result['delta_from_target']:+d} | "
        f"段落:{result['paragraph_count']}，均段:{result['avg_words_per_paragraph']}，>200字:{result['long_paragraphs_over_200']})"
    )
    print(f"建议: {result['action']}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
