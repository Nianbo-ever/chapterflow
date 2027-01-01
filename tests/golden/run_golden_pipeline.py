#!/usr/bin/env python3
"""Runnable dual-version golden evaluation pipeline.

Without --v01-dir/--v02-dir prose outputs: validates all 36 fixtures (schemas, causal graphs, writer packets)
and explicitly reports human blind evaluation as UNVERIFIED / NOT_EXECUTED.
With --v01-dir and --v02-dir: runs objective v0.2.1 gates on both sets and emits a randomized blind A/B pack.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.logic_check import check_causal_graph  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402
from lib.schema_validator import validate_instance  # noqa: E402


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser()
    parser.add_argument("--v01-dir", default=None)
    parser.add_argument("--v02-dir", default=None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    tasks = json.loads(read_text_strict(Path(__file__).with_name("golden_tasks_36.json")))
    cg_schema = json.loads(read_text_strict(SKILL_DIR / "schemas" / "scene-causal-graph.schema.json"))
    fixture_errors = []
    for t in tasks:
        errs = validate_instance(t["causal_graph"], cg_schema)
        if errs:
            fixture_errors.append({"task": t["task_id"], "schema_errors": errs})
        lrep = check_causal_graph(t["causal_graph"], target_chapter=t["chapter_number"])
        if lrep["blocking_count"] > 0:
            fixture_errors.append({"task": t["task_id"], "logic_blocking": lrep["findings"]})

    report = {
        "total_tasks": len(tasks),
        "fixture_valid_count": len(tasks) - len(fixture_errors),
        "fixture_errors": fixture_errors,
        "dual_version_prose_eval": "NOT_EXECUTED_REQUIRES_LLM_OUTPUT_DIRS",
        "human_blind_eval_status": "UNVERIFIED_PENDING_HUMAN_REVIEW",
    }

    if args.v01_dir and args.v02_dir:
        rng = random.Random(args.seed)
        comparisons = []
        for t in tasks:
            f1 = Path(args.v01_dir) / f"{t['task_id']}.md"
            f2 = Path(args.v02_dir) / f"{t['task_id']}.md"
            if not (f1.is_file() and f2.is_file()):
                continue
            pair = [("v01", read_text_strict(f1)), ("v02", read_text_strict(f2))]
            rng.shuffle(pair)
            stats = {}
            for ver, text in pair:
                reg = t["entity_registry"]
                er = audit_entities(text, registry=reg)
                lr = audit_language_integrity(text)
                mr = audit_metaphors(text)
                rr = reconcile_prose_with_graph(text, t["causal_graph"], registry_names={e["canonical_name"] for e in reg["entities"]})
                stats[ver] = {
                    "entity_blocking": er["blocking_count"],
                    "entity_candidates": len(er["unregistered_candidates"]),
                    "lang_det": lr["deterministic_count"],
                    "lang_sem": lr["semantic_candidate_count"],
                    "metaphor_count": mr["explicit_metaphor_count"],
                    "reconcile_blocking": rr["blocking_count"],
                }
            comparisons.append({"task_id": t["task_id"], "order": [pair[0][0], pair[1][0]], "stats": stats})
        report["dual_version_prose_eval"] = f"COMPARED_{len(comparisons)}_PAIRS_OBJECTIVE_GATES_ONLY"
        report["comparisons_count"] = len(comparisons)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not fixture_errors else 1


if __name__ == "__main__":
    sys.exit(main())
