#!/usr/bin/env python3
"""ChapterFlow 确定性网文正文字数统计与门禁校验脚本 (v3).

特性与口径：
1. 自动剔除非正文元素：YAML frontmatter、HTML 注释、Markdown 标题行、分隔线、围栏代码块。
2. 兼容空行分段与中文网文单换行分段（每个非空正文行即视作一个自然段）。
3. 默认采用纯正文字数口径（每个中文汉字计 1 字 + 每个连续英文/数字词项计 1 字，不含标点与空白）；
   番茄默认推荐纯正文字数 2000（允许 1800–2200，对应番茄后台含标点约 2070–2530 字，默认对齐 2300）；
   也支持 `--include-punctuation` 直接按番茄/起点后台含标点非空字符数计，并始终同时汇报两种参考值。
4. 退出码：
   - 0: PASS（字数在允许范围内）
   - 1: TOO_SHORT 或 TOO_LONG
   - 2: 参数或文件读取错误
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
WORD_RE = re.compile(r"[A-Za-z0-9]+")
NON_SPACE_RE = re.compile(r"\S")
FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
HEADING_OR_HR_RE = re.compile(r"^\s*(?:#{1,6}\s+.*|[-*_]{3,}\s*)$", re.MULTILINE)


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def read_text_auto(path: Path) -> str:
    """优先按 UTF-8 读取，自动兼容 Windows/网文常见的 GBK/GB18030 文本。"""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="gb18030", errors="replace")


def strip_non_prose(text: str) -> str:
    text = text.lstrip("\ufeff")
    text = FRONTMATTER_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = FENCED_CODE_RE.sub("", text)
    text = HEADING_OR_HR_RE.sub("", text)
    return text


def extract_paragraphs(prose: str) -> list[str]:
    """同时兼容空行分段与中文网文单换行分段。"""
    return [line.strip() for line in prose.splitlines() if line.strip()]


def count_segment_words(segment: str) -> int:
    return len(CJK_RE.findall(segment)) + len(WORD_RE.findall(segment))


def count_prose(text: str, include_punctuation: bool = False) -> dict[str, int]:
    prose = strip_non_prose(text)
    cjk_count = len(CJK_RE.findall(prose))
    alnum_words = len(WORD_RE.findall(prose))
    pure_total = cjk_count + alnum_words
    platform_total = len(NON_SPACE_RE.findall(prose))
    paragraphs = extract_paragraphs(prose)

    para_lengths = [count_segment_words(p) for p in paragraphs]
    long_paras = sum(1 for n in para_lengths if n > 200)
    total = platform_total if include_punctuation else pure_total
    avg_para = round(pure_total / len(paragraphs)) if paragraphs else 0

    return {
        "total_words": total,
        "pure_words": pure_total,
        "platform_chars_with_punct": platform_total,
        "cjk_chars": cjk_count,
        "alnum_tokens": alnum_words,
        "paragraph_count": len(paragraphs),
        "avg_words_per_paragraph": avg_para,
        "long_paragraphs_over_200": long_paras,
    }


def evaluate(
    file_path: Path,
    target: int,
    min_words: int | None,
    max_words: int | None,
    include_punctuation: bool = False,
) -> tuple[dict, int]:
    if not file_path.exists():
        return {"error": f"文件不存在: {file_path}"}, 2
    if target <= 0:
        return {"error": f"目标字数必须为正整数: {target}"}, 2

    raw = read_text_auto(file_path)
    stats = count_prose(raw, include_punctuation=include_punctuation)
    total = stats["total_words"]

    if min_words is None and max_words is None:
        tol = max(100, int(round(target * 0.10)))
        min_words = max(1, target - tol)
        max_words = target + tol

    if min_words is not None and total < min_words:
        status = "TOO_SHORT"
        delta = total - target
        needed = target - total
        action = (
            f"当前正文偏短，距目标 {target} 字差 {needed} 字（下限 {min_words}）。"
            "请在不灌水且不新增伪线索的前提下，回到核心对手戏加实 2-3 轮短对话交锋、一次反咬试探或具体现场反应。"
        )
        exit_code = 1
    elif max_words is not None and total > max_words:
        status = "TOO_LONG"
        delta = total - target
        excess = total - target
        action = (
            f"当前正文偏长，超出目标 {target} 字共 {excess} 字（上限 {max_words}）。"
            "请净删重复解释、无效过渡句与无关摆设，完整保留所有剧情转折与章末钩子。"
        )
        exit_code = 1
    else:
        status = "PASS"
        delta = total - target
        action = "字数达标，无需因长度返工。"
        exit_code = 0

    result = {
        "file": str(file_path),
        "method": "chapterflow_platform_chars_v3" if include_punctuation else "chapterflow_pure_words_v3",
        "target": target,
        "min": min_words,
        "max": max_words,
        **stats,
        "delta_from_target": delta,
        "status": status,
        "action": action,
    }
    return result, exit_code


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 网文正文字数统计与门禁脚本 (v3)")
    parser.add_argument("file", help="待检测的章节 Markdown/文本文件路径")
    parser.add_argument("--target", type=int, default=2000, help="目标字数（番茄纯字默认 2000，对应含标点约 2300；起点默认 3000）")
    parser.add_argument("--min", dest="min_words", type=int, default=None, help="允许最小字数（默认 target -10%%）")
    parser.add_argument("--max", dest="max_words", type=int, default=None, help="允许最大字数（默认 target +10%%）")
    parser.add_argument(
        "--include-punctuation",
        action="store_true",
        help="按含标点非空字符数计（对齐番茄/起点后台显示字数）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    args = parser.parse_args()

    result, exit_code = evaluate(
        Path(args.file),
        args.target,
        args.min_words,
        args.max_words,
        include_punctuation=args.include_punctuation,
    )

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if "error" in result:
            print(f"[ERROR] {result['error']}", file=sys.stderr)
            return exit_code
        mode_tag = "含标点平台字数" if args.include_punctuation else "纯正文字数"
        other_tag = (
            f"纯正文参考: {result['pure_words']}"
            if args.include_punctuation
            else f"含标点平台参考: {result['platform_chars_with_punct']}"
        )
        print(
            f"[{result['status']}] {mode_tag}: {result['total_words']} 字 "
            f"({other_tag} | "
            f"目标: {result['target']}，允许: {result['min']}-{result['max']}，"
            f"偏差: {result['delta_from_target']:+d} 字 | "
            f"段落: {result['paragraph_count']}，均段: {result['avg_words_per_paragraph']} 字，"
            f">200字长段: {result['long_paragraphs_over_200']})"
        )
        print(f"建议: {result['action']}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
