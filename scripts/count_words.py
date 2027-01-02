#!/usr/bin/env python3
"""ChapterFlow v0.3 — 客观字数与段落节奏体检工具（只读、零外部依赖）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

FRONTMATTER_RE = re.compile(r"\A---\s*\r?\n.*?\r?\n---\s*(?:\r?\n|\Z)", re.DOTALL)
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
HEADING_RE = re.compile(r"^\s*#{1,6}\s+.*$", re.MULTILINE)
HR_RE = re.compile(r"^\s*([-*_])\1{2,}\s*$", re.MULTILINE)

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
ALNUM_TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[._:-][A-Za-z0-9]+)*")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def read_text_strict(path: Path) -> str:
    """严格读取 UTF-8/GB18030 文本；绝不在失败时静默返回空串。"""
    if not path.exists():
        raise FileNotFoundError(f"文件不存在: {path}")
    if not path.is_file():
        raise IsADirectoryError(f"不是普通文件: {path}")
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", raw, 0, min(len(raw), 16), f"无法解码文件: {path}")


def strip_non_prose(text: str) -> str:
    text = FRONTMATTER_RE.sub("", text, count=1)
    text = FENCED_CODE_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = HEADING_RE.sub("", text)
    text = HR_RE.sub("", text)
    return text


def count_segment_words(seg: str) -> int:
    return len(CJK_RE.findall(seg)) + len(ALNUM_TOKEN_RE.findall(seg))


def count_prose(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = [ln.strip() for ln in cleaned.splitlines() if ln.strip()]
    para_counts = [count_segment_words(p) for p in paragraphs]
    pure_words = sum(para_counts)
    chars_with_punct = sum(len(re.sub(r"\s+", "", p)) for p in paragraphs)
    para_n = len(paragraphs)
    avg = round(pure_words / para_n, 1) if para_n else 0.0
    long_over_200 = sum(1 for c in para_counts if c > 200)
    return {
        "pure_words": pure_words,
        "chars_with_punct": chars_with_punct,
        "paragraph_count": para_n,
        "avg_words_per_paragraph": avg,
        "long_paragraphs_over_200": long_over_200,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.3 客观正文字数与段落体检")
    parser.add_argument("file", help="待统计的 Markdown / 文本路径")
    parser.add_argument("--target", type=int, default=2000, help="参考目标字数（仅用于计算差值，不强制报错）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.target <= 0:
        msg = f"target 必须为正整数: {args.target}"
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 2

    path = Path(args.file)
    try:
        text = read_text_strict(path)
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 3

    stats = count_prose(text)
    out = {
        "file": path.name,
        "target": args.target,
        "delta_from_target": stats["pure_words"] - args.target,
        **stats,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(
            f"[STATS] {path.name} | 纯字数: {out['pure_words']} (含标点: {out['chars_with_punct']} | "
            f"参考目标: {out['target']}, 差值: {out['delta_from_target']:+d}) | "
            f"段落: {out['paragraph_count']}, 均段: {out['avg_words_per_paragraph']}, >200字: {out['long_paragraphs_over_200']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
