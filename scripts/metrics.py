#!/usr/bin/env python3
"""ChapterFlow v0.6.4 — 客观文本指标与多稿重叠率评测脚本（零外部依赖）。

统一计算口径（METRICS_SPEC，所有历史基线与新稿必须对齐同一口径）：
  1. 字数口径（pure_words）：不含标点与空白；先剥离合法 YAML frontmatter、Markdown 标题/代码块/URL/图片，
     再按完整 CJK 表意字符数 + 连续英文数字词数统计（与 count_words.py 完全同源）。
  2. 段落切分（paragraph_count / avg_words_per_paragraph）：规范化 \\r\\n -> \\n 后按一个或多个空行
     （\\n\\s*\\n+）切分语义段，段内单换行折叠为空格；段均字数 = pure_words / paragraph_count（保留 1 位小数）。
  3. n-gram 字符集（Distinct-2 / Distinct-3 / 4-gram 重复率 / 两两重叠率）：对剥离后的正文提取
     [\\u4e00-\\u9fffA-Za-z0-9] 连续字符流（不含标点、空白与 Markdown 符号）构造滑动字符 n-gram；
     Distinct-N = len(set(gN)) / len(gN)（保留 3 位小数）；
     4-gram 重复率 = (len(g4) - len(set(g4))) / len(g4)（百分比保留 2 位小数）；
     两两重叠率 = |set(g4_A) & set(g4_B)| / |set(g4_A) | set(g4_B)|（Jaccard 交并比，保留 4 位小数）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from itertools import combinations
from pathlib import Path

from count_words import count_segment_words, read_text_strict, split_semantic_paragraphs, strip_non_prose

DIALOGUE_RE = re.compile(r"“[^”]*”|「[^」]*」")
TOKEN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")

METRICS_SPEC = {
    "version": "chapterflow.metrics.v1",
    "word_count": "exclude_punctuation_and_whitespace; strip frontmatter/markdown/code/url/image; count CJK ideographs + alphanumeric tokens (same as count_words.py)",
    "paragraph_split": "normalize CRLF->LF; split on one or more blank lines (semantic paragraphs); single newline inside a paragraph folds into space",
    "ngram_charset": "regex [\\u4e00-\\u9fffA-Za-z0-9] extracted from stripped prose (excludes punctuation/whitespace)",
    "distinct_n": "unique_ngrams / total_ngrams (char-level sliding window)",
    "fourgram_repeat_rate": "(total_4grams - unique_4grams) / total_4grams",
    "pairwise_overlap": "Jaccard similarity of 4-gram sets: |A & B| / |A | B|",
}


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _extract_char_stream(cleaned_text: str) -> list[str]:
    """提取去标点后的连续中文字符/数字字母流，用于计算 Distinct-N 与 4-gram 指标。"""
    return TOKEN_CHAR_RE.findall(cleaned_text)


def _ngrams(chars: list[str], n: int) -> list[str]:
    if len(chars) < n:
        return []
    return ["".join(chars[i:i + n]) for i in range(len(chars) - n + 1)]


def compute_text_metrics(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
    para_words = [count_segment_words(p) for p in paragraphs]
    total_words = sum(para_words)
    avg_para = round(total_words / len(paragraphs), 1) if paragraphs else 0.0

    dialogue_chars = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_chars / total_words, 4) if total_words > 0 else 0.0

    chars = _extract_char_stream(cleaned)
    g2 = _ngrams(chars, 2)
    g3 = _ngrams(chars, 3)
    g4 = _ngrams(chars, 4)

    distinct_2 = round(len(set(g2)) / len(g2), 3) if g2 else 0.0
    distinct_3 = round(len(set(g3)) / len(g3), 3) if g3 else 0.0
    repeat_4 = round((len(g4) - len(set(g4))) / len(g4), 4) if g4 else 0.0

    return {
        "pure_words": total_words,
        "paragraph_count": len(paragraphs),
        "avg_words_per_paragraph": avg_para,
        "dialogue_ratio": dialogue_ratio,
        "distinct_2": distinct_2,
        "distinct_3": distinct_3,
        "fourgram_repeat_rate": repeat_4,
        "_fourgram_set": set(g4),
    }


def compute_pairwise_overlap(metrics_by_name: dict[str, dict]) -> list[dict]:
    pairs: list[dict] = []
    names = list(metrics_by_name.keys())
    for a, b in combinations(names, 2):
        sa = metrics_by_name[a]["_fourgram_set"]
        sb = metrics_by_name[b]["_fourgram_set"]
        union = len(sa | sb)
        overlap = round(len(sa & sb) / union, 4) if union > 0 else 0.0
        pairs.append({
            "pair": f"{a}-{b}",
            "file_a": a,
            "file_b": b,
            "overlap_rate": overlap,
        })
    return pairs


def evaluate_files(paths: list[Path]) -> dict:
    raw_by_name: dict[str, dict] = {}
    file_results: list[dict] = []
    for p in paths:
        txt = read_text_strict(p)
        m = compute_text_metrics(txt)
        label = p.stem
        if label in raw_by_name:
            label = p.name
        raw_by_name[label] = m
        public = {k: v for k, v in m.items() if not k.startswith("_")}
        public["label"] = label
        public["file"] = p.name
        file_results.append(public)

    pairwise = compute_pairwise_overlap(raw_by_name) if len(raw_by_name) >= 2 else []
    return {
        "spec": METRICS_SPEC,
        "files": file_results,
        "pairwise_overlap": pairwise,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.4 客观文本指标与多稿重叠率评测工具")
    parser.add_argument("files", nargs="*", help="待评测的一个或多个章节文件路径")
    parser.add_argument("--describe-spec", action="store_true", help="输出指标计算口径规范 JSON 后退出")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.describe_spec:
        print(json.dumps(METRICS_SPEC, ensure_ascii=False, indent=2))
        return 0
    if not args.files:
        print("[ERROR] 请提供至少一个章节文件，或使用 --describe-spec 查看口径规范", file=sys.stderr)
        return 2

    paths = [Path(f) for f in args.files]
    try:
        report = evaluate_files(paths)
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[IO_ERROR] {msg}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        for r in report["files"]:
            print(
                f"{r['label']}: 字数{r['pure_words']} 段均{r['avg_words_per_paragraph']:.1f} "
                f"对话{r['dialogue_ratio']:.1%} Distinct-2={r['distinct_2']:.3f} "
                f"Distinct-3={r['distinct_3']:.3f} 重复率{r['fourgram_repeat_rate']:.2%}"
            )
        for p in report["pairwise_overlap"]:
            print(f"{p['pair']} 重叠率: {p['overlap_rate']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
