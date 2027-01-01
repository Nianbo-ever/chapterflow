#!/usr/bin/env python3
"""Run 120-case deterministic routing evaluation and validate task schema."""

from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.router import parse_request  # noqa: E402
from lib.schema_validator import validate_instance  # noqa: E402


def main() -> int:
    configure_utf8_io()
    cases = json.loads(read_text_strict(Path(__file__).with_name("routing_cases_120.json")))
    task_schema = json.loads(read_text_strict(SKILL_DIR / "schemas" / "task-request.schema.json"))

    total = len(cases)
    skill_ok = 0
    mode_ok = 0
    schema_ok = 0
    mismatches: list[dict] = []

    for c in cases:
        res = parse_request(c["query"])
        s_match = (res["should_trigger"] == c["expected_should_trigger"]) and (res["selected_skill"] == c["expected_skill"])
        m_match = res["mode"] == c["expected_mode"]
        if s_match:
            skill_ok += 1
        if m_match:
            mode_ok += 1
        if res["task"] is not None:
            errs = validate_instance(res["task"], task_schema)
            if not errs:
                schema_ok += 1
            else:
                mismatches.append({"id": c["id"], "query": c["query"], "schema_errors": errs})
        else:
            schema_ok += 1
        if not (s_match and m_match):
            mismatches.append({
                "id": c["id"],
                "category": c["category"],
                "query": c["query"],
                "expected": {"trigger": c["expected_should_trigger"], "skill": c["expected_skill"], "mode": c["expected_mode"]},
                "actual": {"trigger": res["should_trigger"], "skill": res["selected_skill"], "mode": res["mode"]},
                "reason": res["reason"],
            })

    report = {
        "total_cases": total,
        "skill_accuracy": round(skill_ok / total * 100, 2),
        "mode_accuracy": round(mode_ok / total * 100, 2),
        "task_schema_pass_rate": round(schema_ok / total * 100, 2),
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:20],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not mismatches else 1


if __name__ == "__main__":
    sys.exit(main())
