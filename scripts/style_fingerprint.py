#!/usr/bin/env python3
"""ChapterFlow v0.4.0 — 样本风格指纹提取、新章偏差校验与改稿 diff 回流工具（只读、零外部依赖）。

仅提取统计指纹与抽象模式，绝不保存第三方原文或专名。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from count_words import count_segment_words, read_text_strict, split_semantic_paragraphs, strip_non_prose
from lint_prose import AI_CLICHES, DIALOGUE_RE

SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…]+")
CN_WORD_RE = re.compile(r"[\u4e00-\u9fff]{2,3}")
STOPWORDS = {
    "一个", "这个", "那个", "什么", "怎么", "不是", "没有", "已经", "自己", "他们",
    "我们", "你们", "还是", "但是", "因为", "所以", "如果", "虽然", "然后", "不过",
    "就是", "可以", "这样", "那样", "这里", "那里", "时候", "现在", "知道", "觉得",
    "看着", "说道", "一下", "一点", "起来", "出来", "进去", "过来", "过去", "下来",
}


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def analyze_single_text(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
    para_words = [count_segment_words(p) for p in paragraphs]
    total_words = sum(para_words)

    sentences: list[int] = []
    for p in paragraphs:
        for seg in SENTENCE_SPLIT_RE.split(p):
            w = count_segment_words(seg.strip())
            if w > 0:
                sentences.append(w)

    dialogue_words = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_words / total_words, 3) if total_words > 0 else 0.0

    cliche_count = sum(cleaned.count(c) for c in AI_CLICHES)
    cliche_per_1k = round(cliche_count * 1000.0 / total_words, 2) if total_words > 0 else 0.0

    word_counter: Counter[str] = Counter()
    for p in paragraphs:
        for tok in CN_WORD_RE.findall(p):
            if tok not in STOPWORDS:
                word_counter[tok] += 1

    short_sent_ratio = round(sum(1 for s in sentences if s <= 12) / len(sentences), 3) if sentences else 0.0
    return {
        "pure_words": total_words,
        "paragraph_count": len(paragraphs),
        "avg_para_words": round(statistics.mean(para_words), 1) if para_words else 0.0,
        "median_para_words": round(statistics.median(para_words), 1) if para_words else 0.0,
        "sentence_count": len(sentences),
        "avg_sentence_words": round(statistics.mean(sentences), 1) if sentences else 0.0,
        "median_sentence_words": round(statistics.median(sentences), 1) if sentences else 0.0,
        "short_sentence_ratio": short_sent_ratio,
        "dialogue_ratio": dialogue_ratio,
        "ai_cliche_per_1k": cliche_per_1k,
        "top_tokens": word_counter,
    }


def extract_fingerprint(files: list[Path], avoid_words: list[str] | None = None) -> dict:
    if not files:
        raise ValueError("至少需要提供 1 个样本章节（推荐作者满意的 3–5 章）")
    per_file = []
    agg_counter: Counter[str] = Counter()
    for f in files:
        st = analyze_single_text(read_text_strict(f))
        agg_counter.update(st["top_tokens"])
        per_file.append({k: v for k, v in st.items() if k != "top_tokens"})

    def _avg(key: str) -> float:
        return round(statistics.mean(item[key] for item in per_file), 3)

    return {
        "schema": "chapterflow.style_fingerprint.v1",
        "sample_count": len(files),
        "sample_names": [f.name for f in files],
        "baseline": {
            "avg_para_words": round(_avg("avg_para_words"), 1),
            "avg_sentence_words": round(_avg("avg_sentence_words"), 1),
            "short_sentence_ratio": _avg("short_sentence_ratio"),
            "dialogue_ratio": _avg("dialogue_ratio"),
            "ai_cliche_per_1k": round(_avg("ai_cliche_per_1k"), 2),
        },
        "top_lexical_habits": [{"token": t, "count": c} for t, c in agg_counter.most_common(15)],
        "avoid_words": avoid_words or [],
    }


def compare_against_baseline(baseline_data: dict, chapter_path: Path) -> dict:
    base = baseline_data.get("baseline", {})
    ch = analyze_single_text(read_text_strict(chapter_path))
    avoid_words = baseline_data.get("avoid_words", [])
    raw_clean = strip_non_prose(read_text_strict(chapter_path))

    deltas = {
        "avg_para_words": round(ch["avg_para_words"] - float(base.get("avg_para_words", 0.0)), 1),
        "avg_sentence_words": round(ch["avg_sentence_words"] - float(base.get("avg_sentence_words", 0.0)), 1),
        "short_sentence_ratio": round(ch["short_sentence_ratio"] - float(base.get("short_sentence_ratio", 0.0)), 3),
        "dialogue_ratio": round(ch["dialogue_ratio"] - float(base.get("dialogue_ratio", 0.0)), 3),
        "ai_cliche_per_1k": round(ch["ai_cliche_per_1k"] - float(base.get("ai_cliche_per_1k", 0.0)), 2),
    }

    notices: list[str] = []
    if abs(deltas["avg_para_words"]) >= 25:
        notices.append(f"均段字数偏离基线 {deltas['avg_para_words']:+.1f} 字")
    if abs(deltas["avg_sentence_words"]) >= 5:
        notices.append(f"均句长偏离基线 {deltas['avg_sentence_words']:+.1f} 字")
    if abs(deltas["dialogue_ratio"]) >= 0.20:
        notices.append(f"对话占比偏离基线 {deltas['dialogue_ratio']:+.1%}")
    if deltas["ai_cliche_per_1k"] >= 1.0:
        notices.append(f"AI 套话密度高于基线 {deltas['ai_cliche_per_1k']:+.2f}/千字")

    avoid_hits = {w: raw_clean.count(w) for w in avoid_words if w and raw_clean.count(w) > 0}
    if avoid_hits:
        notices.append(f"命中禁用词：{', '.join(f'{k}×{v}' for k, v in avoid_hits.items())}")

    return {
        "chapter": chapter_path.name,
        "baseline": base,
        "current": {k: v for k, v in ch.items() if k != "top_tokens"},
        "deltas": deltas,
        "avoid_hits": avoid_hits,
        "drift_notices": notices,
    }


def analyze_diff_feedback(draft_path: Path, edited_path: Path) -> dict:
    """分析作者亲手修改稿与初稿的 diff，提炼删词与节奏变化草案（供人工确认回流错题本/风格卡）。"""
    draft_clean = strip_non_prose(read_text_strict(draft_path))
    edited_clean = strip_non_prose(read_text_strict(edited_path))
    d_stats = analyze_single_text(draft_clean)
    e_stats = analyze_single_text(edited_clean)

    matcher = SequenceMatcher(None, draft_clean, edited_clean)
    deleted_chunks: list[str] = []
    inserted_chunks: list[str] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("delete", "replace"):
            chunk = draft_clean[i1:i2].strip()
            if 2 <= len(chunk) <= 40:
                deleted_chunks.append(chunk)
        if tag in ("insert", "replace"):
            chunk = edited_clean[j1:j2].strip()
            if 2 <= len(chunk) <= 40:
                inserted_chunks.append(chunk)

    del_tokens: Counter[str] = Counter()
    for ch in deleted_chunks:
        for tok in CN_WORD_RE.findall(ch):
            if tok not in STOPWORDS:
                del_tokens[tok] += 1

    return {
        "draft": draft_path.name,
        "edited": edited_path.name,
        "word_delta": e_stats["pure_words"] - d_stats["pure_words"],
        "avg_para_delta": round(e_stats["avg_para_words"] - d_stats["avg_para_words"], 1),
        "avg_sentence_delta": round(e_stats["avg_sentence_words"] - d_stats["avg_sentence_words"], 1),
        "dialogue_ratio_delta": round(e_stats["dialogue_ratio"] - d_stats["dialogue_ratio"], 3),
        "frequently_deleted_tokens": [{"token": t, "count": c} for t, c in del_tokens.most_common(10)],
        "sample_deleted_count": len(deleted_chunks),
        "sample_inserted_count": len(inserted_chunks),
        "note": "仅生成回流草案，须经作者确认后再追加至 craft/mistake-log.md 或 distill/style-card.md。",
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.4.0 风格指纹提取与偏差校验")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="从作者满意的 3–5 章样本提取统计指纹")
    p_ext.add_argument("files", nargs="+", help="样本章节文件路径")
    p_ext.add_argument("--avoid", action="append", default=[], help="自定义禁用词（可多次传入）")
    p_ext.add_argument("--json", action="store_true", help="输出 JSON")

    p_cmp = sub.add_parser("compare", help="对比新章与基线指纹 JSON")
    p_cmp.add_argument("baseline_json", help="extract 产出的指纹 JSON 文件路径")
    p_cmp.add_argument("chapter_file", help="待审新章路径")
    p_cmp.add_argument("--json", action="store_true", help="输出 JSON")

    p_diff = sub.add_parser("diff-feedback", help="分析初稿与作者修改稿的 diff 提炼回流草案")
    p_diff.add_argument("draft_file", help="AI 初稿路径")
    p_diff.add_argument("edited_file", help="作者亲手修改后的终稿路径")
    p_diff.add_argument("--json", action="store_true", help="输出 JSON")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "extract":
            res = extract_fingerprint([Path(f) for f in args.files], avoid_words=args.avoid)
        elif args.cmd == "compare":
            base = json.loads(read_text_strict(Path(args.baseline_json)))
            res = compare_against_baseline(base, Path(args.chapter_file))
        else:
            res = analyze_diff_feedback(Path(args.draft_file), Path(args.edited_file))
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
