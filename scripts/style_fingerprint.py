#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 样本风格分布指纹提取、区间偏差校验与改稿 diff 分析工具（只读、零外部依赖）。

设计变更（v0.5.0）：
  - 移除高频词统计，改为分位数分布区间（P10/P25/P50/P75/P90）与句法节奏指标；
  - 偏差判定仅在新章指标落出基线分布区间外时才发出温和提醒，不替作者锁死文体；
  - 严禁保存第三方原文或专名。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from difflib import SequenceMatcher
from pathlib import Path

from count_words import count_segment_words, read_text_strict, split_semantic_paragraphs, strip_non_prose
from lint_prose import AI_CLICHES, DIALOGUE_RE

SENTENCE_SPLIT_RE = re.compile(r"[。！？!?…]+")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return round(float(sorted_vals[0]), 3)
    pos = (len(sorted_vals) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(float(sorted_vals[lo]), 3)
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)
    return round(float(val), 3)


def _distribution_summary(values: list[float]) -> dict:
    sv = sorted(float(v) for v in values)
    if not sv:
        return {"p10": 0.0, "p25": 0.0, "p50": 0.0, "p75": 0.0, "p90": 0.0, "mean": 0.0}
    return {
        "p10": _quantile(sv, 0.10),
        "p25": _quantile(sv, 0.25),
        "p50": _quantile(sv, 0.50),
        "p75": _quantile(sv, 0.75),
        "p90": _quantile(sv, 0.90),
        "mean": round(statistics.mean(sv), 3),
    }


def analyze_single_text(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
    para_words = [count_segment_words(p) for p in paragraphs]
    total_words = sum(para_words)

    sent_words: list[int] = []
    comma_total = 0
    for p in paragraphs:
        for seg in SENTENCE_SPLIT_RE.split(p):
            s = seg.strip()
            w = count_segment_words(s)
            if w > 0:
                sent_words.append(w)
                comma_total += s.count("，") + s.count(",")

    sent_n = len(sent_words)
    short_sent_ratio = round(sum(1 for w in sent_words if w <= 12) / sent_n, 3) if sent_n else 0.0
    long_sent_ratio = round(sum(1 for w in sent_words if w >= 35) / sent_n, 3) if sent_n else 0.0
    comma_per_sentence = round(comma_total / sent_n, 3) if sent_n else 0.0

    exclam_q_count = cleaned.count("！") + cleaned.count("!") + cleaned.count("？") + cleaned.count("?")
    emotion_punct_ratio = round(exclam_q_count / sent_n, 3) if sent_n else 0.0

    dialogue_words = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_words / total_words, 3) if total_words > 0 else 0.0

    cliche_count = sum(cleaned.count(c) for c in AI_CLICHES)
    cliche_per_1k = round(cliche_count * 1000.0 / total_words, 2) if total_words > 0 else 0.0

    return {
        "pure_words": total_words,
        "paragraph_count": len(paragraphs),
        "sentence_count": sent_n,
        "avg_para_words": round(statistics.mean(para_words), 1) if para_words else 0.0,
        "avg_sentence_words": round(statistics.mean(sent_words), 1) if sent_words else 0.0,
        "dialogue_ratio": dialogue_ratio,
        "syntax_rhythm": {
            "short_sentence_ratio": short_sent_ratio,
            "long_sentence_ratio": long_sent_ratio,
            "comma_per_sentence": comma_per_sentence,
            "emotion_punct_ratio": emotion_punct_ratio,
        },
        "ai_cliche_per_1k": cliche_per_1k,
        "_para_words": para_words,
        "_sent_words": sent_words,
    }


def _band(vals: list[float], pad: float) -> list[float]:
    dist = _distribution_summary(vals)
    lo = round(max(0.0, dist["p10"] - pad), 3)
    hi = round(dist["p90"] + pad, 3)
    return [lo, hi]


def extract_fingerprint(files: list[Path], avoid_words: list[str] | None = None) -> dict:
    if not files:
        raise ValueError("至少需要提供 1 个样本章节（推荐作者满意的 3–5 章）")
    per_file = [analyze_single_text(read_text_strict(f)) for f in files]
    all_paras = [w for item in per_file for w in item["_para_words"]]
    all_sents = [w for item in per_file for w in item["_sent_words"]]

    avg_paras = [item["avg_para_words"] for item in per_file]
    avg_sents = [item["avg_sentence_words"] for item in per_file]
    dlg_ratios = [item["dialogue_ratio"] for item in per_file]
    short_ratios = [item["syntax_rhythm"]["short_sentence_ratio"] for item in per_file]
    long_ratios = [item["syntax_rhythm"]["long_sentence_ratio"] for item in per_file]
    comma_dens = [item["syntax_rhythm"]["comma_per_sentence"] for item in per_file]
    emo_ratios = [item["syntax_rhythm"]["emotion_punct_ratio"] for item in per_file]
    cliche_rates = [item["ai_cliche_per_1k"] for item in per_file]

    return {
        "schema": "chapterflow.style_fingerprint.v2",
        "sample_count": len(files),
        "sample_names": [f.name for f in files],
        "distributions": {
            "paragraph_words": _distribution_summary(all_paras),
            "sentence_words": _distribution_summary(all_sents),
            "chapter_dialogue_ratio": _distribution_summary(dlg_ratios),
        },
        "rhythm_bands": {
            "avg_para_words": _band(avg_paras, pad=10.0),
            "avg_sentence_words": _band(avg_sents, pad=2.5),
            "dialogue_ratio": _band(dlg_ratios, pad=0.10),
            "short_sentence_ratio": _band(short_ratios, pad=0.12),
            "long_sentence_ratio": _band(long_ratios, pad=0.10),
            "comma_per_sentence": _band(comma_dens, pad=0.45),
            "emotion_punct_ratio": _band(emo_ratios, pad=0.15),
            "ai_cliche_per_1k": [0.0, round(max(cliche_rates) + 1.0, 2)],
        },
        "avoid_words": avoid_words or [],
    }


def compare_against_baseline(baseline_data: dict, chapter_path: Path) -> dict:
    bands = baseline_data.get("rhythm_bands", {})
    raw_text = read_text_strict(chapter_path)
    ch = analyze_single_text(raw_text)
    avoid_words = baseline_data.get("avoid_words", [])
    raw_clean = strip_non_prose(raw_text)

    current_metrics = {
        "avg_para_words": ch["avg_para_words"],
        "avg_sentence_words": ch["avg_sentence_words"],
        "dialogue_ratio": ch["dialogue_ratio"],
        "short_sentence_ratio": ch["syntax_rhythm"]["short_sentence_ratio"],
        "long_sentence_ratio": ch["syntax_rhythm"]["long_sentence_ratio"],
        "comma_per_sentence": ch["syntax_rhythm"]["comma_per_sentence"],
        "emotion_punct_ratio": ch["syntax_rhythm"]["emotion_punct_ratio"],
        "ai_cliche_per_1k": ch["ai_cliche_per_1k"],
    }

    notices: list[str] = []
    out_of_band: dict[str, dict] = {}
    for metric, val in current_metrics.items():
        if metric not in bands:
            continue
        lo, hi = float(bands[metric][0]), float(bands[metric][1])
        if val < lo or val > hi:
            direction = "偏低" if val < lo else "偏高"
            out_of_band[metric] = {"value": val, "band": [lo, hi], "direction": direction}
            notices.append(f"{metric}={val} 落在基线区间 [{lo}, {hi}] 之外（{direction}）")

    avoid_hits = {w: raw_clean.count(w) for w in avoid_words if w and raw_clean.count(w) > 0}
    if avoid_hits:
        notices.append(f"命中禁用词：{', '.join(f'{k}×{v}' for k, v in avoid_hits.items())}")

    return {
        "chapter": chapter_path.name,
        "current": current_metrics,
        "rhythm_bands": bands,
        "out_of_band": out_of_band,
        "avoid_hits": avoid_hits,
        "drift_notices": notices,
    }


def analyze_diff_feedback(draft_path: Path, edited_path: Path) -> dict:
    """计算初稿与作者修改稿的改动率与节奏变化，供回流闭环判定。"""
    draft_clean = strip_non_prose(read_text_strict(draft_path))
    edited_clean = strip_non_prose(read_text_strict(edited_path))
    d_stats = analyze_single_text(draft_clean)
    e_stats = analyze_single_text(edited_clean)

    sim = SequenceMatcher(None, draft_clean, edited_clean).ratio()
    change_ratio = round(1.0 - sim, 4)

    return {
        "draft": draft_path.name,
        "edited": edited_path.name,
        "change_ratio": change_ratio,
        "word_delta": e_stats["pure_words"] - d_stats["pure_words"],
        "avg_para_delta": round(e_stats["avg_para_words"] - d_stats["avg_para_words"], 1),
        "avg_sentence_delta": round(e_stats["avg_sentence_words"] - d_stats["avg_sentence_words"], 1),
        "dialogue_ratio_delta": round(e_stats["dialogue_ratio"] - d_stats["dialogue_ratio"], 3),
        "short_sentence_delta": round(
            e_stats["syntax_rhythm"]["short_sentence_ratio"] - d_stats["syntax_rhythm"]["short_sentence_ratio"], 3
        ),
        "note": "仅生成回流草案，须经作者确认后再更新风格卡与错题本。",
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 风格分布指纹提取与区间偏差校验")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="从作者满意的 3–5 章样本提取分布指纹")
    p_ext.add_argument("files", nargs="+", help="样本章节文件路径")
    p_ext.add_argument("--avoid", action="append", default=[], help="自定义禁用词（可多次传入）")
    p_ext.add_argument("--json", action="store_true", help="输出 JSON")

    p_cmp = sub.add_parser("compare", help="对比新章是否落出基线分布区间")
    p_cmp.add_argument("baseline_json", help="extract 产出的指纹 JSON 文件路径")
    p_cmp.add_argument("chapter_file", help="待审新章路径")
    p_cmp.add_argument("--json", action="store_true", help="输出 JSON")

    p_diff = sub.add_parser("diff-feedback", help="分析初稿与作者修改稿的改动率与节奏变化")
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

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
