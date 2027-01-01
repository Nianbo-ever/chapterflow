#!/usr/bin/env python3
"""Read-only random logic drill sampler for independent review self-checks.

Draws structured drill questions from `logic-drills/motivation-questions.json`
(Social IQa / Story Cloze / LOT templates) WITHOUT touching any frozen rule module.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DRILL_FILE = SKILL_DIR / "logic-drills" / "motivation-questions.json"
CONTRAST_FILE = SKILL_DIR / "logic-drills" / "contrast-samples.md"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Draw random logic drill questions for independent review")
    parser.add_argument("--count", type=int, default=3, help="Number of questions to draw")
    parser.add_argument("--type", choices=["all", "social_iqa", "story_cloze", "lot_causal"], default="all")
    parser.add_argument("--seed", type=int, default=None, help="Optional reproducible seed")
    parser.add_argument("--stats", action="store_true", help="Print question bank stats only")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    data = json.loads(DRILL_FILE.read_text(encoding="utf-8"))
    items = data.get("questions", [])
    if args.stats:
        by_type: dict[str, int] = {}
        for it in items:
            t = str(it.get("type", "unknown"))
            by_type[t] = by_type.get(t, 0) + 1
        contrast_count = 0
        if CONTRAST_FILE.is_file():
            contrast_count = sum(1 for ln in CONTRAST_FILE.read_text(encoding="utf-8").splitlines() if ln.startswith("### "))
        out = {
            "total_questions": len(items),
            "by_type": by_type,
            "contrast_samples_headings": contrast_count,
            "license_notice": data.get("license_notice", ""),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    pool = [it for it in items if args.type == "all" or it.get("type") == args.type]
    if not pool:
        print(json.dumps({"error": f"no drill questions matched type={args.type}"}, ensure_ascii=False))
        return 1
    rng = random.Random(args.seed)
    k = max(1, min(args.count, len(pool)))
    picked = rng.sample(pool, k)
    if args.json:
        print(json.dumps({"drawn": len(picked), "questions": picked}, ensure_ascii=False, indent=2))
    else:
        for idx, q in enumerate(picked, 1):
            print(f"[{idx}] {q['id']} ({q['type']} / {q['genre']})")
            print(f"    情境：{q['context']}")
            print(f"    问题：{q['question']}")
            for opt_k, opt_v in q["options"].items():
                print(f"      {opt_k}. {opt_v}")
            print(f"    参考答案：{q['answer']} | 原理：{q['rationale']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
