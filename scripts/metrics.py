#!/usr/bin/env python3
"""ChapterFlow v0.6.3 — 客观文本指标与多稿重叠率评测脚本（零外部依赖）。

计算指标：
  - 单文件：纯字数、段均字数、对话占比、Distinct-2、Distinct-3、4-gram 重复率
  - 多文件：两两 4-gram Jaccard 重叠率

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
        "files": file_results,
        "pairwise_overlap": pairwise,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.3 客观文本指标与多稿重叠率评测工具")
    parser.add_argument("files", nargs="+", help="待评测的一个或多个章节文件路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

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
