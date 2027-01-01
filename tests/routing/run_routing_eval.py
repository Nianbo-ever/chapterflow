#!/usr/bin/env python3
"""Routing evaluation runner (v0.2.1): checks skill, mode, permission negations,
and calculates Task Schema pass rate strictly over cases where `task is not None`!
"""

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
    base_cases = json.loads(read_text_strict(Path(__file__).with_name("routing_cases_120.json")))
    adv_cases_path = Path(__file__).with_name("routing_cases_adversarial.json")
    adv_cases = json.loads(read_text_strict(adv_cases_path)) if adv_cases_path.is_file() else []
    cases = base_cases + adv_cases
    task_schema = json.loads(read_text_strict(SKILL_DIR / "schemas" / "task-request.schema.json"))

    total = len(cases)
    skill_ok = 0
    mode_ok = 0
    perm_ok = 0
    perm_checked = 0
    task_generated = 0
    task_schema_ok = 0
    mismatches: list[dict] = []

    for c in cases:
        res = parse_request(c["query"])
        s_match = (res["should_trigger"] == c["expected_should_trigger"]) and (res["selected_skill"] == c["expected_skill"])
        m_match = res["mode"] == c["expected_mode"]
        if s_match:
            skill_ok += 1
        if m_match:
            mode_ok += 1

        # Verify router NEVER claims granted permissions.
        auth_ok = res.get("authorization_status") == "NOT_GRANTED_ADVISORY_ONLY"
        forbidden_perms = set(c.get("forbidden_suggested_permissions", []))
        actual_perms = set(res.get("suggested_permissions", []))
        p_match = auth_ok and not (forbidden_perms & actual_perms)
        if forbidden_perms or not auth_ok:
            perm_checked += 1
            if p_match:
                perm_ok += 1

        if res["task"] is not None:
            task_generated += 1
            errs = validate_instance(res["task"], task_schema)
            if not errs:
                task_schema_ok += 1
            else:
                mismatches.append({"id": c["id"], "query": c["query"], "schema_errors": errs})

        if not (s_match and m_match and p_match):
            mismatches.append({
                "id": c["id"],
                "category": c.get("category"),
                "query": c["query"],
                "expected": {
                    "trigger": c["expected_should_trigger"],
                    "skill": c["expected_skill"],
                    "mode": c["expected_mode"],
                    "forbidden_perms": sorted(forbidden_perms),
                },
                "actual": {
                    "trigger": res["should_trigger"],
                    "skill": res["selected_skill"],
                    "mode": res["mode"],
                    "suggested_permissions": sorted(actual_perms),
                    "authorization_status": res.get("authorization_status"),
                },
            })

    report = {
        "total_cases": total,
        "base_cases": len(base_cases),
        "adversarial_cases": len(adv_cases),
        "skill_accuracy": {"passed": skill_ok, "total": total, "pct": round(skill_ok / total * 100, 2)},
        "mode_accuracy": {"passed": mode_ok, "total": total, "pct": round(mode_ok / total * 100, 2)},
        "task_schema_pass_rate": {
            "passed": task_schema_ok,
            "denominator_tasks_generated": task_generated,
            "pct": round(task_schema_ok / max(1, task_generated) * 100, 2),
        },
        "permission_negation_checks": {"passed": perm_ok, "total": perm_checked},
        "mismatch_count": len(mismatches),
        "mismatches": mismatches[:20],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not mismatches else 1


if __name__ == "__main__":
    sys.exit(main())
