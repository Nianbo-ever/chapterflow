#!/usr/bin/env python3
"""Read-only random sampler & distribution auditor for ChapterFlow v0.2.7 logic-drills."""

from __future__ import annotations

import argparse
import collections
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS_FILE = ROOT / "logic-drills" / "motivation-questions.json"
CONTRAST_FILE = ROOT / "logic-drills" / "contrast-samples.md"


def load_questions() -> dict:
    return json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))


def compute_stats(data: dict) -> dict:
    qs = data["questions"]
    by_type = collections.Counter(q["type"] for q in qs)
    by_ans = collections.Counter(q["answer"] for q in qs)
    by_genre = collections.Counter(q["genre"] for q in qs)
    by_opt_cnt = collections.Counter(len(q["options"]) for q in qs)
    by_type_ans: dict[str, dict[str, int]] = {}
    for t in sorted(by_type):
        c = collections.Counter(q["answer"] for q in qs if q["type"] == t)
        by_type_ans[t] = dict(sorted(c.items()))
    total = len(qs)
    ans_pct = {k: round(v / total * 100, 1) for k, v in sorted(by_ans.items())} if total else {}
    # Expected accuracy under optimal constant guess = max answer share
    # Expected accuracy under uniform random guess = sum(1/len(opts)) / total
    uniform_rand_acc = round(sum(1.0 / len(q["options"]) for q in qs) / total * 100, 1) if total else 0.0
    const_max_acc = max(ans_pct.values()) if ans_pct else 0.0
    contrast_text = CONTRAST_FILE.read_text(encoding="utf-8") if CONTRAST_FILE.is_file() else ""
    contrast_count = len(re.findall(r"^###\s+", contrast_text, flags=re.M))
    proactive_count = len(re.findall(r"\[主动破局\]", contrast_text))
    return {
        "total_questions": total,
        "by_type": dict(sorted(by_type.items())),
        "by_answer": dict(sorted(by_ans.items())),
        "answer_pct": ans_pct,
        "by_type_answer": by_type_ans,
        "by_genre": dict(sorted(by_genre.items())),
        "genre_count": len(by_genre),
        "option_counts": dict(sorted(by_opt_cnt.items())),
        "uniform_random_guess_pct": uniform_rand_acc,
        "max_constant_guess_pct": const_max_acc,
        "contrast_samples_headings": contrast_count,
        "proactive_counter_move_samples": proactive_count,
        "license_notice": data.get("license_notice", ""),
    }


def _shuffle_question(q: dict, rng: random.Random) -> dict:
    labels = ["A", "B", "C"][:len(q["options"])]
    parsed = []
    for opt in q["options"]:
        m = re.match(r"^([A-C])\.\s*(.*)$", opt)
        if m:
            parsed.append((m.group(1), m.group(2)))
        else:
            parsed.append(("", opt))
    rng.shuffle(parsed)
    new_opts = []
    new_ans = q["answer"]
    for lbl, (orig_lbl, body) in zip(labels, parsed):
        new_opts.append(f"{lbl}. {body}")
        if orig_lbl == q["answer"]:
            new_ans = lbl
    out = dict(q)
    out["options"] = new_opts
    out["answer"] = new_ans
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="ChapterFlow v0.2.7 logic-drills sampler & auditor")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--type", choices=["social_iqa", "story_cloze", "lot_causal"], default=None)
    parser.add_argument("--genre", default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--shuffle-options", action="store_true", help="Shuffle A/B/C option order to prevent position guessing")
    parser.add_argument("--hide-answer", action="store_true", help="Hide reference answers for self-testing")
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    data = load_questions()
    if args.stats:
        print(json.dumps(compute_stats(data), ensure_ascii=False, indent=2))
        return 0

    pool = data["questions"]
    if args.type:
        pool = [q for q in pool if q["type"] == args.type]
    if args.genre:
        pool = [q for q in pool if args.genre in q["genre"]]
    if not pool:
        print("No matching questions found.", file=sys.stderr)
        return 1

    rng = random.Random(args.seed)
    k = min(max(1, args.count), len(pool))
    picked = rng.sample(pool, k)
    if args.shuffle_options:
        picked = [_shuffle_question(q, rng) for q in picked]

    if args.json:
        out = []
        for q in picked:
            item = dict(q)
            if args.hide_answer:
                item.pop("answer", None)
                item.pop("rationale", None)
            out.append(item)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    for idx, q in enumerate(picked, 1):
        print(f"[{idx}] {q['id']} ({q['type']} / {q['genre']})")
        print(f"    情境：{q['context']}")
        print(f"    问题：{q['question']}")
        for opt in q["options"]:
            print(f"      {opt}")
        if args.hide_answer:
            print("    参考答案：[已隐藏，作答后复核]")
        else:
            print(f"    参考答案：{q['answer']} | 原理：{q['rationale']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
