#!/usr/bin/env python3
"""Runnable dual-version golden evaluation & A/B blind-eval pipeline (v0.2.2).

Strictness guarantees:
- Validates ALL 36 tasks against ALL 4 schemas (scene-causal-graph, entity-registry, chapter-brief,
  writer-packet) + `verify_packet_hash` + `check_causal_graph` + multi-scene non-empty `causal_edges`.
- When `--v01-dir`/`--v02-dir` are supplied, missing ANY task prose file FAILS (exit 1) — NEVER silently skips!
- When `--require-dual-prose` is set without both dirs, FAILS loudly (exit 1).
- Emits randomized A/B blind pack (`A/`, `B/`, `mapping_hidden.json`, `scoring_sheet.csv`) via `--blind-out-dir`.
- Summarizes filled human scoring CSV via `--summarize-scores` (keeps `UNVERIFIED_PENDING_HUMAN_REVIEW` if empty).
"""

from __future__ import annotations

import argparse
import csv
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
from lib.writer_packet import verify_packet_hash  # noqa: E402


def _summarize_human_scores(csv_path: Path, mapping_path: Path | None) -> dict:
    rows = list(csv.DictReader(read_text_strict(csv_path).splitlines()))
    filled = [r for r in rows if (r.get("logic_score_1_5") or "").strip()]
    if not filled:
        return {
            "status": "UNVERIFIED_PENDING_HUMAN_REVIEW",
            "total_rows": len(rows),
            "filled_rows": 0,
            "note": "人工评分表为空，禁止宣称写作质量或四类错误率已提升。",
        }
    hidden = json.loads(read_text_strict(mapping_path)) if (mapping_path and mapping_path.is_file()) else {}
    by_version: dict[str, list[dict]] = {"v01": [], "v02": [], "unmapped": []}
    score_cols = ("logic_score_1_5", "clarity_score_1_5", "language_score_1_5", "naming_score_1_5", "metaphor_score_1_5", "hook_score_1_5")
    for r in filled:
        tid = r.get("task_id", "")
        lbl = r.get("blind_label", "")
        ver = hidden.get(tid, {}).get(lbl, "unmapped")
        avg_s = sum(float(r[c]) for c in score_cols) / len(score_cols)
        deduct = (
            float(r.get("logic_errors_count") or 0) * 1.0
            + float(r.get("omission_fragment_count") or 0) * 0.5
            + float(r.get("unregistered_entities_count") or 0) * 0.5
            + float(r.get("excess_metaphor_count") or 0) * 0.5
        )
        net = avg_s - deduct
        passed = net >= 3.8 and float(r.get("logic_errors_count") or 0) == 0 and float(r.get("unregistered_entities_count") or 0) == 0
        by_version.setdefault(ver, []).append({
            "task_id": tid, "avg": avg_s, "net": net, "passed": passed,
            "logic_err": float(r.get("logic_errors_count") or 0),
            "omit_err": float(r.get("omission_fragment_count") or 0),
            "unreg_ent": float(r.get("unregistered_entities_count") or 0),
            "metaphor": float(r.get("metaphor_count") or 0),
            "accept": (r.get("accept_yes_no") or "").strip().lower() == "yes",
        })
    agg = {}
    for ver, items in by_version.items():
        if not items:
            continue
        n = len(items)
        agg[ver] = {
            "count": n,
            "mean_avg_score": round(sum(x["avg"] for x in items) / n, 3),
            "mean_net_score": round(sum(x["net"] for x in items) / n, 3),
            "pass_rate": f"{sum(1 for x in items if x['passed'])}/{n}",
            "accept_rate": f"{sum(1 for x in items if x['accept'])}/{n}",
            "mean_logic_errors": round(sum(x["logic_err"] for x in items) / n, 3),
            "mean_omissions": round(sum(x["omit_err"] for x in items) / n, 3),
            "mean_unreg_entities": round(sum(x["unreg_ent"] for x in items) / n, 3),
            "mean_metaphors": round(sum(x["metaphor"] for x in items) / n, 3),
        }
    return {"status": "HUMAN_SCORES_SUMMARIZED", "filled_rows": len(filled), "total_rows": len(rows), "by_version": agg}


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser()
    parser.add_argument("--v01-dir", default=None)
    parser.add_argument("--v02-dir", default=None)
    parser.add_argument("--blind-out-dir", default=None)
    parser.add_argument("--require-dual-prose", action="store_true")
    parser.add_argument("--summarize-scores", default=None)
    parser.add_argument("--mapping", default=None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.summarize_scores:
        summary = _summarize_human_scores(Path(args.summarize_scores), Path(args.mapping) if args.mapping else None)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["status"] == "HUMAN_SCORES_SUMMARIZED" else 1

    tasks = json.loads(read_text_strict(Path(__file__).with_name("golden_tasks_36.json")))
    schemas = {
        "causal_graph": json.loads(read_text_strict(SKILL_DIR / "schemas" / "scene-causal-graph.schema.json")),
        "entity_registry": json.loads(read_text_strict(SKILL_DIR / "schemas" / "entity-registry.schema.json")),
        "brief": json.loads(read_text_strict(SKILL_DIR / "schemas" / "chapter-brief.schema.json")),
        "writer_packet": json.loads(read_text_strict(SKILL_DIR / "schemas" / "writer-packet.schema.json")),
    }

    fixture_errors = []
    for t in tasks:
        tid = t.get("task_id", "?")
        for key, sch in schemas.items():
            if key not in t:
                fixture_errors.append({"task": tid, "error": f"missing {key}"})
                continue
            errs = validate_instance(t[key], sch, key)
            if errs:
                fixture_errors.append({"task": tid, "schema_errors": errs[:6]})
        if "writer_packet" in t and not verify_packet_hash(t["writer_packet"]):
            fixture_errors.append({"task": tid, "error": "invalid writer_packet.packet_hash"})
        cg = t.get("causal_graph", {})
        if len(cg.get("scenes", [])) < 2:
            fixture_errors.append({"task": tid, "error": "golden task must have >= 2 scenes"})
        if not cg.get("causal_edges"):
            fixture_errors.append({"task": tid, "error": "golden task causal_edges must be non-empty"})
        lrep = check_causal_graph(cg, target_chapter=t["chapter_number"])
        if lrep["blocking_count"] > 0:
            fixture_errors.append({"task": tid, "logic_blocking": lrep["findings"]})

    report: dict = {
        "total_tasks": len(tasks),
        "fixture_valid_count": len(tasks) - len({e["task"] for e in fixture_errors}),
        "fixture_errors": fixture_errors,
        "dual_version_prose_eval": "NOT_EXECUTED_REQUIRES_LLM_OUTPUT_DIRS",
        "human_blind_eval_status": "UNVERIFIED_PENDING_HUMAN_REVIEW",
    }

    if bool(args.v01_dir) ^ bool(args.v02_dir):
        report["error"] = "both --v01-dir and --v02-dir are required together"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    if args.require_dual_prose and not (args.v01_dir and args.v02_dir):
        report["error"] = "--require-dual-prose set, but dual-version prose dirs were not supplied"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    missing_pairs = []
    if args.v01_dir and args.v02_dir:
        rng = random.Random(args.seed)
        comparisons = []
        mapping_hidden: dict[str, dict[str, str]] = {}
        csv_rows = []

        for t in tasks:
            tid = t["task_id"]
            f1 = Path(args.v01_dir) / f"{tid}.md"
            f2 = Path(args.v02_dir) / f"{tid}.md"
            if not (f1.is_file() and f2.is_file()):
                missing_pairs.append({"task_id": tid, "v01_exists": f1.is_file(), "v02_exists": f2.is_file()})
                continue
            pair = [("v01", read_text_strict(f1)), ("v02", read_text_strict(f2))]
            rng.shuffle(pair)
            mapping_hidden[tid] = {"A": pair[0][0], "B": pair[1][0]}
            stats = {}
            for ver, text in pair:
                reg = t["entity_registry"]
                br = t["brief"]
                er = audit_entities(
                    text,
                    registry=reg,
                    approved_new_names=br["allowed_new_entities"]["approved_names"],
                    max_new_named=br["allowed_new_entities"]["max_total"],
                    max_new_major=br["allowed_new_entities"]["max_major"],
                )
                lr = audit_language_integrity(text)
                mr = audit_metaphors(
                    text,
                    chapter_number=t["chapter_number"],
                    max_per_2000_words=br["metaphor_budget"]["max_explicit"],
                    forbidden_domains=br["metaphor_budget"]["forbidden_domains"],
                )
                rr = reconcile_prose_with_graph(
                    text,
                    t["causal_graph"],
                    registry_names={e["canonical_name"] for e in reg["entities"]},
                )
                stats[ver] = {
                    "entity_blocking": er["blocking_count"],
                    "entity_candidates": len(er["unregistered_candidates"]),
                    "lang_det": lr["deterministic_count"],
                    "lang_sem": lr["semantic_candidate_count"],
                    "metaphor_count": mr["explicit_metaphor_count"],
                    "reconcile_blocking": rr["blocking_count"],
                }
            comparisons.append({"task_id": tid, "stats": stats})
            if args.blind_out_dir:
                out_root = Path(args.blind_out_dir)
                (out_root / "A").mkdir(parents=True, exist_ok=True)
                (out_root / "B").mkdir(parents=True, exist_ok=True)
                (out_root / "A" / f"{tid}.md").write_text(pair[0][1], encoding="utf-8")
                (out_root / "B" / f"{tid}.md").write_text(pair[1][1], encoding="utf-8")
                for lbl in ("A", "B"):
                    csv_rows.append([tid, lbl, "", "", "", "", "", "", "", "", "", "", "", "", ""])

        if missing_pairs:
            report["dual_version_prose_eval"] = "FAILED_MISSING_PROSE_FILES"
            report["missing_pairs"] = missing_pairs
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1

        if args.blind_out_dir:
            out_root = Path(args.blind_out_dir)
            (out_root / "mapping_hidden.json").write_text(json.dumps(mapping_hidden, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with (out_root / "scoring_sheet.csv").open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["task_id", "blind_label", "logic_errors_count", "omission_fragment_count", "metaphor_count", "excess_metaphor_count", "unregistered_entities_count", "logic_score_1_5", "clarity_score_1_5", "language_score_1_5", "naming_score_1_5", "metaphor_score_1_5", "hook_score_1_5", "accept_yes_no", "notes"])
                w.writerows(csv_rows)
            report["blind_pack_dir"] = str(out_root.name)

        report["dual_version_prose_eval"] = f"COMPARED_{len(comparisons)}_PAIRS_OBJECTIVE_GATES_ONLY"
        report["comparisons_count"] = len(comparisons)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not fixture_errors else 1


if __name__ == "__main__":
    sys.exit(main())
