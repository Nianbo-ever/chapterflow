#!/usr/bin/env python3
"""ChapterFlow v0.6.0 — 模式卡留出验证与生命周期状态机脚本（零外部依赖）。

生命周期规则：
  - 每卡记录 lifecycle: used_count / review_cited_count / author_override_count / consecutive_pass_rounds；
  - 留出复测不达标（hit_rate <= random_baseline）或 作者推翻率 >= 50%（used_count >= 2）-> 降级 observe；
  - observe 观察项连续两轮留出验证达标（consecutive_pass_rounds >= 2）-> 升回 active；
  - 输出全库变更清单 lifecycle_changes。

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
    pos = card.get("positioning")
    target_hook = card.get("target_hook_type")
    if target_hook and target_hook != "none":
        if rec.get("cliffhanger_hook_type") == target_hook or rec.get("opening_hook_type") == target_hook:
            return True
    if pos in ("兑现", "高潮", "反转") and (rec.get("has_payoff") is True or int(rec.get("emotion_intensity", 0)) >= 4):
        return True
    if pos == "喘息" and int(rec.get("emotion_intensity", 3)) <= 2:
        return True
    if pos == "入局" and rec.get("opening_hook_type") not in (None, "", "none"):
        return True
    if pos == "推进" and rec.get("cliffhanger_hook_type") not in (None, "", "none") and int(rec.get("emotion_intensity", 0)) == 3:
        return True
    return False


def _ensure_lifecycle(card: dict) -> dict:
    lc = card.setdefault("lifecycle", {})
    lc.setdefault("used_count", 0)
    lc.setdefault("review_cited_count", 0)
    lc.setdefault("author_override_count", 0)
    lc.setdefault("consecutive_pass_rounds", 0)
    return lc


def validate_holdout(patterns_dir: Path, holdout_jsonls: list[Path], demote: bool = False) -> dict:
    holdout: list[dict] = []
    for hp in holdout_jsonls:
        v_res = validate_jsonl_file(hp)
        if not v_res["valid"]:
            raise ValueError(f"留出集 {hp.name} 校验失败: {v_res['error_count']} 处错误")
        holdout.extend(json.loads(ln) for ln in read_text_strict(hp).splitlines() if ln.strip())

    total_h = len(holdout)
    if total_h == 0:
        raise ValueError("留出集为空")

    reports: list[dict] = []
    demoted_ids: list[str] = []
    promoted_ids: list[str] = []
    lifecycle_changes: list[dict] = []
    passed_count = 0

    for p in sorted(patterns_dir.glob("*.json")):
        card = json.loads(read_text_strict(p))
        if not isinstance(card, dict) or "id" not in card:
            continue
        lc = _ensure_lifecycle(card)
        old_status = card.get("status", "active")

        baseline_hits = sum(1 for r in holdout if _event_matched(card, r))
        random_baseline = round(baseline_hits / total_h, 4)

        predicted = [r for r in holdout if r.get("positioning") == card.get("positioning")]
        if predicted:
            true_hits = sum(1 for r in predicted if _event_matched(card, r))
            hit_rate = round(true_hits / len(predicted), 4)
        else:
            true_hits = 0
            hit_rate = 0.0

        beat_baseline = hit_rate > random_baseline and true_hits > 0
        used_n = int(lc["used_count"])
        override_n = int(lc["author_override_count"])
        override_rate = (override_n / used_n) if used_n >= 2 else 0.0
        override_failed = override_rate >= 0.50

        new_status = old_status
        change_reason = None
        if beat_baseline and not override_failed:
            passed_count += 1
            lc["consecutive_pass_rounds"] = int(lc["consecutive_pass_rounds"]) + 1
            if demote and old_status == "observe" and lc["consecutive_pass_rounds"] >= 2:
                new_status = "active"
                change_reason = "观察项连续两轮留出验证达标，自动升回检索池"
                promoted_ids.append(card["id"])
        else:
            lc["consecutive_pass_rounds"] = 0
            if demote and old_status == "active":
                new_status = "observe"
                change_reason = (
                    f"作者改稿推翻率 {override_rate:.0%} >= 50%"
                    if override_failed
                    else f"hit_rate({hit_rate}) <= random_baseline({random_baseline})"
                )
                demoted_ids.append(card["id"])

        if demote:
            card["status"] = new_status
            if change_reason:
                card["lifecycle_last_change"] = change_reason
                lifecycle_changes.append({"id": card["id"], "from": old_status, "to": new_status, "reason": change_reason})
            p.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        reports.append({
            "id": card["id"],
            "title": card.get("title", ""),
            "predicted_chapters": len(predicted),
            "true_hits": true_hits,
            "hit_rate": hit_rate,
            "random_baseline": random_baseline,
            "beat_baseline": beat_baseline,
            "override_rate": round(override_rate, 3),
            "status_before": old_status,
            "status_after": new_status,
        })

    avg_hit = round(sum(r["hit_rate"] for r in reports) / len(reports), 4) if reports else 0.0
    avg_base = round(sum(r["random_baseline"] for r in reports) / len(reports), 4) if reports else 0.0
    return {
        "holdout_chapters": total_h,
        "evaluated_cards": len(reports),
        "passed_cards": passed_count,
        "demoted_cards": demoted_ids,
        "promoted_cards": promoted_ids,
        "lifecycle_changes": lifecycle_changes,
        "overall_hit_rate": avg_hit,
        "overall_random_baseline": avg_base,
        "reports": reports,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.0 模式卡留出验证与生命周期状态机")
    parser.add_argument("patterns_dir", help="模式卡 JSON 目录")
    parser.add_argument("holdout_jsonls", nargs="+", help="一个或多个未参与蒸馏的留出章节抽取 JSONL")
    parser.add_argument("--demote", action="store_true", help="启用自动降级/升级状态写回")
    args = parser.parse_args(argv)

    try:
        res = validate_holdout(Path(args.patterns_dir), [Path(x) for x in args.holdout_jsonls], demote=args.demote)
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
