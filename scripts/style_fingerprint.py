#!/usr/bin/env python3
"""ChapterFlow v0.6.0 — 文风八维分布指纹提取、题材基线增量筛与区间偏差校验工具（零外部依赖）。

八维分布指标（全输出分布区间，不输出词频碎片）：
  1. 句长分布（sentence_words）
  2. 段长分布（paragraph_words）
  3. 对话占比分布（dialogue_ratio）
  4. 情感色调分布（词典法：冷峻/紧张/幽默/温情）
  5. 意象词类分布（物理器械/自然气候/身体感官/社会器物）
  6. 人物称谓习惯（人称代词密度 / 职业身份称谓密度）
  7. 句式复杂度（短句比 / 长句比 / 逗号密度 / 复句连接词密度）
  8. 段落节奏曲线（前/中/后三段均段长相对曲线）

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

# 词典法：情感色调（四类）
TONE_LEXICON = {
    "cold_grim": ("冰冷", "死寂", "铁锈", "血腥", "冷笑", "僵硬", "漆黑", "阴冷", "残骸", "冷酷", "麻木"),
    "tense_urgent": ("急促", "猛地", "骤然", "警报", "倒计时", "来不及", "冲进", "扑来", "嘶吼", "紧盯", "呼吸"),
    "humorous_light": ("吐槽", "嘿嘿", "乐了", "离谱", "无语", "翻白眼", "调侃", "扯淡", "笑死", "顺手"),
    "warm_tender": ("热气", "温暖", "轻声", "笑着", "安心", "温柔", "热粥", "暖意", "柔软", "笑意"),
}

# 词典法：意象词类（四类）
IMAGERY_LEXICON = {
    "mechanical_tech": ("铁门", "齿轮", "电路", "屏幕", "芯片", "扳手", "警报", "金属", "管道", "发动机", "电线"),
    "nature_weather": ("暴雨", "寒风", "积雪", "乌云", "雷声", "雾气", "阳光", "夜色", "山风", "霜"),
    "body_sensory": ("呼吸", "指节", "喉结", "心跳", "额头", "瞳孔", "耳膜", "掌心", "脊椎", "太阳穴"),
    "social_daily": ("房租", "合同", "账本", "便利店", "物业", "钞票", "发票", "外卖", "电话", "工牌"),
}

PRONOUN_RE = re.compile(r"[他她它我你咱]")
ROLE_TITLE_RE = re.compile(r"(?:队长|主任|经理|老板|师傅|保安|医生|警官|老爷|大人|师兄|掌门|站长|主管|大妈|老头)")
CLAUSE_CONNECTOR_RE = re.compile(r"(?:因为|所以|但是|虽然|不过|然而|如果|只要|除非|于是|否则|尽管)")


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


def _lexicon_distribution(text: str, lexicon: dict[str, tuple[str, ...]]) -> dict[str, float]:
    counts = {k: sum(text.count(w) for w in words) for k, words in lexicon.items()}
    total = sum(counts.values())
    if total == 0:
        return {k: 0.0 for k in lexicon}
    return {k: round(v / total, 3) for k, v in counts.items()}


def _para_rhythm_curve(para_words: list[int]) -> dict[str, float]:
    n = len(para_words)
    if n == 0:
        return {"open": 0.0, "mid": 0.0, "end": 0.0}
    if n < 3:
        m = round(statistics.mean(para_words), 1)
        return {"open": m, "mid": m, "end": m}
    a = max(1, n // 3)
    b = max(a + 1, (2 * n) // 3)
    return {
        "open": round(statistics.mean(para_words[:a]), 1),
        "mid": round(statistics.mean(para_words[a:b]), 1),
        "end": round(statistics.mean(para_words[b:]), 1),
    }


def analyze_single_text(text: str) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
    para_words = [count_segment_words(p) for p in paragraphs]
    total_words = sum(para_words)

    sent_words: list[int] = []
    comma_total = 0
    connector_total = 0
    for p in paragraphs:
        for seg in SENTENCE_SPLIT_RE.split(p):
            s = seg.strip()
            w = count_segment_words(s)
            if w > 0:
                sent_words.append(w)
                comma_total += s.count("，") + s.count(",")
                connector_total += len(CLAUSE_CONNECTOR_RE.findall(s))

    sent_n = len(sent_words)
    short_sent_ratio = round(sum(1 for w in sent_words if w <= 12) / sent_n, 3) if sent_n else 0.0
    long_sent_ratio = round(sum(1 for w in sent_words if w >= 35) / sent_n, 3) if sent_n else 0.0
    comma_per_sentence = round(comma_total / sent_n, 3) if sent_n else 0.0
    connector_per_sentence = round(connector_total / sent_n, 3) if sent_n else 0.0

    exclam_q_count = cleaned.count("！") + cleaned.count("!") + cleaned.count("？") + cleaned.count("?")
    emotion_punct_ratio = round(exclam_q_count / sent_n, 3) if sent_n else 0.0

    dialogue_words = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_words / total_words, 3) if total_words > 0 else 0.0

    cliche_count = sum(cleaned.count(c) for c in AI_CLICHES)
    cliche_per_1k = round(cliche_count * 1000.0 / total_words, 2) if total_words > 0 else 0.0

    pronoun_per_1k = round(len(PRONOUN_RE.findall(cleaned)) * 1000.0 / total_words, 2) if total_words else 0.0
    role_title_per_1k = round(len(ROLE_TITLE_RE.findall(cleaned)) * 1000.0 / total_words, 2) if total_words else 0.0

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
            "connector_per_sentence": connector_per_sentence,
            "emotion_punct_ratio": emotion_punct_ratio,
        },
        "tone_distribution": _lexicon_distribution(cleaned, TONE_LEXICON),
        "imagery_distribution": _lexicon_distribution(cleaned, IMAGERY_LEXICON),
        "addressing_habits": {
            "pronoun_per_1k": pronoun_per_1k,
            "role_title_per_1k": role_title_per_1k,
        },
        "para_rhythm_curve": _para_rhythm_curve(para_words),
        "ai_cliche_per_1k": cliche_per_1k,
        "_para_words": para_words,
        "_sent_words": sent_words,
    }


def _band(vals: list[float], pad: float) -> list[float]:
    dist = _distribution_summary(vals)
    lo = round(max(0.0, dist["p10"] - pad), 3)
    hi = round(dist["p90"] + pad, 3)
    return [lo, hi]


def _mean_dict(dicts: list[dict[str, float]]) -> dict[str, float]:
    if not dicts:
        return {}
    keys = dicts[0].keys()
    return {k: round(statistics.mean(d[k] for d in dicts), 3) for k in keys}


def extract_fingerprint(
    files: list[Path],
    avoid_words: list[str] | None = None,
    genre_baseline: dict | None = None,
) -> dict:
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
    conn_dens = [item["syntax_rhythm"]["connector_per_sentence"] for item in per_file]
    emo_ratios = [item["syntax_rhythm"]["emotion_punct_ratio"] for item in per_file]
    cliche_rates = [item["ai_cliche_per_1k"] for item in per_file]

    tone_mean = _mean_dict([it["tone_distribution"] for it in per_file])
    imagery_mean = _mean_dict([it["imagery_distribution"] for it in per_file])
    addr_mean = _mean_dict([it["addressing_habits"] for it in per_file])
    curve_mean = _mean_dict([it["para_rhythm_curve"] for it in per_file])

    out = {
        "schema": "chapterflow.style_fingerprint.v3",
        "dimensions": 8,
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
            "connector_per_sentence": _band(conn_dens, pad=0.20),
            "emotion_punct_ratio": _band(emo_ratios, pad=0.15),
            "ai_cliche_per_1k": [0.0, round(max(cliche_rates) + 1.0, 2)],
        },
        "eight_dim_profile": {
            "1_sentence_words_mean": round(statistics.mean(avg_sents), 2),
            "2_paragraph_words_mean": round(statistics.mean(avg_paras), 2),
            "3_dialogue_ratio_mean": round(statistics.mean(dlg_ratios), 3),
            "4_tone_distribution": tone_mean,
            "5_imagery_distribution": imagery_mean,
            "6_addressing_habits": addr_mean,
            "7_syntax_complexity": {
                "short_sentence_ratio": round(statistics.mean(short_ratios), 3),
                "long_sentence_ratio": round(statistics.mean(long_ratios), 3),
                "comma_per_sentence": round(statistics.mean(comma_dens), 3),
                "connector_per_sentence": round(statistics.mean(conn_dens), 3),
            },
            "8_para_rhythm_curve": curve_mean,
        },
        "avoid_words": avoid_words or [],
    }

    # A 类增量筛：对比题材基线，只保留显著偏差维度，无偏差维度不入风格卡
    if genre_baseline is not None:
        gb_bands = genre_baseline.get("rhythm_bands", {})
        cur_means = {
            "avg_para_words": out["eight_dim_profile"]["2_paragraph_words_mean"],
            "avg_sentence_words": out["eight_dim_profile"]["1_sentence_words_mean"],
            "dialogue_ratio": out["eight_dim_profile"]["3_dialogue_ratio_mean"],
            "short_sentence_ratio": out["eight_dim_profile"]["7_syntax_complexity"]["short_sentence_ratio"],
            "comma_per_sentence": out["eight_dim_profile"]["7_syntax_complexity"]["comma_per_sentence"],
        }
        sig_dev: dict[str, dict] = {}
        filtered_out: list[str] = []
        for k, v in cur_means.items():
            if k not in gb_bands:
                continue
            lo, hi = float(gb_bands[k][0]), float(gb_bands[k][1])
            if v < lo:
                sig_dev[k] = {"value": v, "genre_band": [lo, hi], "direction": "低于题材均值"}
            elif v > hi:
                sig_dev[k] = {"value": v, "genre_band": [lo, hi], "direction": "高于题材均值"}
            else:
                filtered_out.append(k)
        out["increment_filter"] = {
            "significant_deviations": sig_dev,
            "filtered_no_deviation": filtered_out,
            "write_to_style_card": bool(sig_dev),
        }

    return out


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
        "connector_per_sentence": ch["syntax_rhythm"]["connector_per_sentence"],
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
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.0 文风八维分布指纹与增量筛工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract", help="从作者自有样本提取八维分布指纹（可选对比题材基线做增量筛）")
    p_ext.add_argument("files", nargs="+", help="样本章节文件路径")
    p_ext.add_argument("--avoid", action="append", default=[], help="自定义禁用词（可多次传入）")
    p_ext.add_argument("--genre-baseline", help="可选题材平均基线指纹 JSON，开启 A 类增量筛")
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
            gb = json.loads(read_text_strict(Path(args.genre_baseline))) if args.genre_baseline else None
            res = extract_fingerprint([Path(f) for f in args.files], avoid_words=args.avoid, genre_baseline=gb)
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
