#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 模式卡留出验证脚本（计算预测命中率 vs 随机基线，不达标自动降级为 observe）。

原理：
  - 对每张 active 模式卡，用其 positioning 在留出章节集合中圈定预测位置；
  - 检验这些被预测章节是否真的出现了该卡宣称的 target_hook_type 或 has_payoff 兑现；
  - 与全留出集上的随机基线（该目标事件在留出集中的先验概率）对比；
  - 若 hit_rate <= random_baseline（或无预测命中），开启 --demote 时自动将该卡 status 降级为 "observe"，移出检索池。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from collect_context import read_text_strict
from distill_extract import validate_jsonl_file


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _event_matched(card: dict, rec: dict) -> bool:
    target_hook = card.get("target_hook_type")
    if target_hook and target_hook != "none":
        if rec.get("cliffhanger_hook_type") == target_hook or rec.get("opening_hook_type") == target_hook:
            return True
    if card.get("positioning") in ("兑现", "高潮", "反转") and rec.get("has_payoff") is True:
        return True
    return False


def validate_holdout(patterns_dir: Path, holdout_jsonl: Path, demote: bool = False) -> dict:
    v_res = validate_jsonl_file(holdout_jsonl)
    if not v_res["valid"]:
        raise ValueError(f"留出集 JSONL 校验失败: {v_res['error_count']} 处错误")

    holdout = [json.loads(ln) for ln in read_text_strict(holdout_jsonl).splitlines() if ln.strip()]
    total_h = len(holdout)
    if total_h == 0:
        raise ValueError("留出集为空")

    reports: list[dict] = []
    demoted_ids: list[str] = []
    passed_count = 0

    for p in sorted(patterns_dir.glob("*.json")):
        card = json.loads(read_text_strict(p))
        if not isinstance(card, dict) or "id" not in card:
            continue

        # 随机基线：整个留出集中满足该模式卡目标事件（钩子/兑现）的先验比例
        baseline_hits = sum(1 for r in holdout if _event_matched(card, r))
        random_baseline = round(baseline_hits / total_h, 4)

        # 模式卡预测集：留出集中与该卡 positioning 匹配的章节
        predicted = [r for r in holdout if r.get("positioning") == card.get("positioning")]
        if predicted:
            true_hits = sum(1 for r in predicted if _event_matched(card, r))
            hit_rate = round(true_hits / len(predicted), 4)
        else:
            true_hits = 0
            hit_rate = 0.0

        beat_baseline = hit_rate > random_baseline and true_hits > 0
        new_status = card.get("status", "active")
        if beat_baseline:
            passed_count += 1
        elif demote and new_status == "active":
            new_status = "observe"
            card["status"] = "observe"
            card["holdout_demote_reason"] = f"hit_rate({hit_rate}) <= random_baseline({random_baseline})"
            p.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            demoted_ids.append(card["id"])

        reports.append({
            "id": card["id"],
            "title": card.get("title", ""),
            "predicted_chapters": len(predicted),
            "true_hits": true_hits,
            "hit_rate": hit_rate,
            "random_baseline": random_baseline,
            "beat_baseline": beat_baseline,
            "status_after": new_status,
        })

    avg_hit = round(sum(r["hit_rate"] for r in reports) / len(reports), 4) if reports else 0.0
    avg_base = round(sum(r["random_baseline"] for r in reports) / len(reports), 4) if reports else 0.0
    return {
        "holdout_chapters": total_h,
        "evaluated_cards": len(reports),
        "passed_cards": passed_count,
        "demoted_cards": demoted_ids,
        "overall_hit_rate": avg_hit,
        "overall_random_baseline": avg_base,
        "reports": reports,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 模式卡留出验证与自动降级")
    parser.add_argument("patterns_dir", help="模式卡 JSON 目录")
    parser.add_argument("holdout_jsonl", help="未参与蒸馏的留出章节抽取 JSONL")
    parser.add_argument("--demote", action="store_true", help="将不优于随机基线的模式卡自动降级为 observe")
    args = parser.parse_args(argv)

    try:
        res = validate_holdout(Path(args.patterns_dir), Path(args.holdout_jsonl), demote=args.demote)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
