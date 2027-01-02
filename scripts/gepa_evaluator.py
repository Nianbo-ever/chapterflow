#!/usr/bin/env python3
"""ChapterFlow v0.6.7 — 预留 GEPA `optimize_anything` 评估器接口与 skill-creator 方差分析工具（零外部依赖）。

设计目的：
  1. 预留标准 GEPA evaluator 接口 `evaluate(candidate_text, example=None) -> tuple[float, dict]`：
     - 输入：待优化的规程/提示词文本（candidate_text）+ 可选样章文件路径列表；
     - 输出：(综合分 0.0–1.0, side_info 含各维得分、均值/标准差与可执行诊断反馈)；
     - 未来接入 `pip install gepa` 与 LLM API key 时，可直接作为 `optimize_anything(evaluator=evaluate)` 回调使用。
  2. 支持本地零 API 跑通「改前 vs 改后」客观指标均值与标准差对比（服务 skill-creator eval 方差分析）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

from count_words import read_text_strict
from lint_prose import lint_text
from metrics import compute_text_metrics

VAGUE_ADJ_RE = re.compile(r"(?:节奏紧凑|人物立体|对话生动|文笔优美|张力十足|层次丰富|代入感强)")
NUMERIC_BAND_RE = re.compile(r"(?:\d+\s*[-–—]\s*\d+|≥\s*\d+|≤\s*\d+|>=?\s*\d+|<=?\s*\d+|\d+%)")
EXAMPLE_MARKER_RE = re.compile(r"(?:正例|反例|示例|例如|例：)")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def evaluate_rule_text(candidate_text: str) -> tuple[float, dict]:
    """评估单份规程文本的操作化颗粒度（数字带 / 正反例 / 去空泛形容词 / 篇幅精炼度）。"""
    chars = len(candidate_text.strip())
    if chars == 0:
        return 0.0, {"error": "空规程文本", "feedback": ["规程内容为空"]}

    num_hits = len(NUMERIC_BAND_RE.findall(candidate_text))
    ex_hits = len(EXAMPLE_MARKER_RE.findall(candidate_text))
    vague_hits = VAGUE_ADJ_RE.findall(candidate_text)

    s_numeric = min(1.0, num_hits / 6.0)
    s_examples = min(1.0, ex_hits / 3.0)
    s_no_vague = max(0.0, 1.0 - 0.25 * len(vague_hits))
    s_concise = 1.0 if chars <= 6000 else max(0.4, 1.0 - (chars - 6000) / 10000.0)

    score = round(0.35 * s_numeric + 0.30 * s_examples + 0.25 * s_no_vague + 0.10 * s_concise, 4)
    feedback: list[str] = []
    if num_hits < 4:
        feedback.append("缺少可检查的数字带/轮次/阈值，建议补充具体区间")
    if ex_hits < 2:
        feedback.append("缺少正反例对照，建议至少补充 1 对正反例")
    if vague_hits:
        feedback.append(f"检出空泛形容词要求：{sorted(set(vague_hits))}，请改写为可执行动作")
    if not feedback:
        feedback.append("规程操作化颗粒度达标，无空泛形容词要求")

    return score, {
        "rule_chars": chars,
        "numeric_bands": num_hits,
        "example_markers": ex_hits,
        "vague_adjectives": vague_hits,
        "subscores": {
            "numeric": round(s_numeric, 3),
            "examples": round(s_examples, 3),
            "no_vague": round(s_no_vague, 3),
            "concise": round(s_concise, 3),
        },
        "feedback": feedback,
    }


def evaluate_draft_batch(draft_paths: list[Path], platform: str | None = "tomato") -> dict:
    """对一组样章计算客观指标均值与标准差（skill-creator 方差分析），主观分强制留空。"""
    per_file: list[dict] = []
    for p in draft_paths:
        txt = read_text_strict(p)
        m = compute_text_metrics(txt)
        lt = lint_text(txt, platform=platform)
        per_file.append({
            "file": p.name,
            "pure_words": m["pure_words"],
            "avg_para": m["avg_words_per_paragraph"],
            "dialogue_ratio": m["dialogue_ratio"],
            "distinct_2": m["distinct_2"],
            "repeat_4": m["fourgram_repeat_rate"],
            "lint_status": lt["status"],
            "soft_warnings": len(lt["soft_warnings"]),
            "warning_codes": [w["code"] for w in lt["soft_warnings"]],
        })

    def _agg(vals: list[float]) -> dict:
        if not vals:
            return {"mean": 0.0, "stdev": 0.0}
        return {
            "mean": round(statistics.mean(vals), 4),
            "stdev": round(statistics.stdev(vals), 4) if len(vals) >= 2 else 0.0,
        }

    return {
        "count": len(per_file),
        "per_file": per_file,
        "summary": {
            "avg_para": _agg([x["avg_para"] for x in per_file]),
            "distinct_2": _agg([x["distinct_2"] for x in per_file]),
            "repeat_4": _agg([x["repeat_4"] for x in per_file]),
            "soft_warnings": _agg([float(x["soft_warnings"]) for x in per_file]),
        },
        "subjective_scores": "TBD (never auto-filled by AI)",
    }


def evaluate(candidate_text: str, example: dict | None = None) -> tuple[float, dict]:
    """预留给 gepa.optimize_anything 的标准 evaluator 入口。"""
    rule_score, info = evaluate_rule_text(candidate_text)
    drafts = (example or {}).get("draft_paths") or []
    if drafts:
        batch = evaluate_draft_batch([Path(x) for x in drafts])
        d2_mean = batch["summary"]["distinct_2"]["mean"]
        warn_mean = batch["summary"]["soft_warnings"]["mean"]
        draft_score = max(0.0, min(1.0, (d2_mean / 0.85) * 0.6 + max(0.0, 1.0 - warn_mean * 0.2) * 0.4))
        total = round(0.4 * rule_score + 0.6 * draft_score, 4)
        info["draft_batch"] = batch
        info["draft_score"] = round(draft_score, 4)
        return total, info
    return rule_score, info


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.7 GEPA 评估器接口与 skill-creator 方差分析工具")
    parser.add_argument("rule_file", help="待评估的规程文件路径（如 craft/write-positive.md）")
    parser.add_argument("--drafts", nargs="*", default=[], help="可选：待统计均值/标准差的样章文件列表")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        txt = read_text_strict(Path(args.rule_file))
        score, info = evaluate(txt, example={"draft_paths": args.drafts} if args.drafts else None)
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3

    out = {"rule_file": Path(args.rule_file).name, "score": score, "side_info": info}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"[EVALUATOR] {out['rule_file']} | score={score:.4f} | feedback={'; '.join(info['feedback'])}")
        if "draft_batch" in info:
            s = info["draft_batch"]["summary"]
            print(
                f"  drafts(n={info['draft_batch']['count']}): "
                f"avg_para={s['avg_para']['mean']:.1f}±{s['avg_para']['stdev']:.1f} | "
                f"Distinct-2={s['distinct_2']['mean']:.3f}±{s['distinct_2']['stdev']:.3f} | "
                f"warnings={s['soft_warnings']['mean']:.2f}±{s['soft_warnings']['stdev']:.2f}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
