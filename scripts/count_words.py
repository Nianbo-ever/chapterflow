#!/usr/bin/env python3
"""ChapterFlow v0.4.0 — 客观字数与语义段落节奏体检工具（只读、零外部依赖）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# 仅剥离合法 YAML frontmatter（开头 ---，中间至少包含一行 key: value，闭合 ---）
FRONTMATTER_RE = re.compile(
    r"\A---[ \t]*\r?\n((?:(?!--+[ \t]*\r?$).*\r?\n)*?)[ \t]*---[ \t]*(?:\r?\n|\Z)",
    re.MULTILINE,
)
YAML_KV_LINE_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fff]+\s*:")

# 围栏代码块（支持 ``` 与 ~~~，至少 3 个同符号成对）
FENCED_BACKTICK_RE = re.compile(r"(?m)^[ \t]*(`{3,})[^\r\n]*\r?\n.*?\r?\n[ \t]*\1[ \t]*$", re.DOTALL)
FENCED_TILDE_RE = re.compile(r"(?m)^[ \t]*(~{3,})[^\r\n]*\r?\n.*?\r?\n[ \t]*\1[ \t]*$", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\r\n]+`")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# Setext 标题（正文行紧跟 === 或 --- 标尺行）
SETEXT_HEADING_RE = re.compile(r"(?m)^[^\r\n]+\r?\n[ \t]*(=+|-+)[ \t]*$")
ATX_HEADING_RE = re.compile(r"^[ \t]*#{1,6}[ \t]+.*$", re.MULTILINE)
HR_RE = re.compile(r"^[ \t]*([-*_])(?:[ \t]*\1){2,}[ \t]*$", re.MULTILINE)
# Markdown 图片与链接：图片整体剥离，链接保留可见锚文本、剥离 URL
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
BARE_URL_RE = re.compile(r"https?://[^\s<>)\]]+", re.I)

FULLWIDTH_ALNUM_TRANS = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)

# 完整 CJK 表意文字范围（基本区 + 扩展 A + 兼容区 + 扩展 B）
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0002a6df]")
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


def _strip_valid_frontmatter(text: str) -> str:
    m = FRONTMATTER_RE.match(text)
    if not m:
        return text
    body = m.group(1)
    non_empty = [ln.strip() for ln in body.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    # 必须至少有一行是 key: value 且不能全是不含冒号的正文句子
    if non_empty and any(YAML_KV_LINE_RE.match(ln) for ln in non_empty):
        return text[m.end():]
    return text


def strip_non_prose(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _strip_valid_frontmatter(text)
    text = FENCED_BACKTICK_RE.sub("\n", text)
    text = FENCED_TILDE_RE.sub("\n", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = SETEXT_HEADING_RE.sub("", text)
    text = ATX_HEADING_RE.sub("", text)
    text = HR_RE.sub("", text)
    text = MD_IMAGE_RE.sub("", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = BARE_URL_RE.sub("", text)
    text = INLINE_CODE_RE.sub("", text)
    return text


def count_segment_words(seg: str) -> int:
    norm = seg.translate(FULLWIDTH_ALNUM_TRANS)
    return len(CJK_RE.findall(norm)) + len(ALNUM_TOKEN_RE.findall(norm))


def split_semantic_paragraphs(cleaned: str) -> list[str]:
    """按空行切分语义段，段内软换行合并为空格/紧邻文本。"""
    blocks = re.split(r"\r?\n[ \t]*\r?\n+", cleaned)
    paragraphs: list[str] = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        merged = "".join(lines)
        if merged:
            paragraphs.append(merged)
    return paragraphs


def count_prose(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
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
    parser = argparse.ArgumentParser(description="ChapterFlow v0.4.0 客观正文字数与语义段落体检")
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
            f"语义段: {out['paragraph_count']}, 均段: {out['avg_words_per_paragraph']}, >200字: {out['long_paragraphs_over_200']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
