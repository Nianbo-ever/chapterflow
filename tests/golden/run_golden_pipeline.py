#!/usr/bin/env python3
"""De-isomorphic Golden & A/B Blind Evaluation Pipeline (v0.2.3).

Guarantees:
- Validates ALL 36 tasks against ALL 4 strict schemas + causal_graph_sha256 + full 64-hex packet_hash
  + full scene/edge-reason consistency + de-isomorphism check (distinct scene counts 1..4).
- Uses cryptographically unpredictable `secrets.SystemRandom()` for A/B blinding.
- Refuses to store `mapping_hidden.json` inside `--blind-out-dir` (requires separate `--mapping-out` dir!).
- Preflights ALL dual-version prose files BEFORE writing anything — missing files hard-fail and
  leave ZERO half-finished blind-pack artifacts!
- `--summarize-scores` validates completeness & 1..5 score ranges, computes inter-rater agreement
  and flags disagreements (`|diff| >= 1.5` or hard-defect/accept conflict) as `NEEDS_ARBITRATION`.
- Empty/unfilled scoring sheets stay `UNVERIFIED_PENDING_HUMAN_REVIEW`.
"""

from __future__ import annotations

import argparse
import csv
import json
import secrets
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.consistency import validate_gate_inputs  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.logic_check import check_causal_graph  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402
from lib.writer_packet import compute_canonical_sha256, verify_packet_hash  # noqa: E402

SCORE_COLS = ("logic_score_1_5", "clarity_score_1_5", "language_score_1_5", "naming_score_1_5", "metaphor_score_1_5", "hook_score_1_5")
COUNT_COLS = ("logic_errors_count", "omission_fragment_count", "metaphor_count", "excess_metaphor_count", "unregistered_entities_count")
REQUIRED_CSV_COLS = ("task_id", "blind_label", "rater_id") + COUNT_COLS + SCORE_COLS + ("accept_yes_no",)


def _summarize_human_scores(csv_path: Path, mapping_path: Path | None, *, expected_task_ids: set[str] | None = None) -> dict[str, Any]:
    rows = list(csv.DictReader(read_text_strict(csv_path).splitlines()))
    if not rows:
        return {"status": "UNVERIFIED_PENDING_HUMAN_REVIEW", "error": "empty CSV", "filled_rows": 0}
    missing_cols = [c for c in REQUIRED_CSV_COLS if c not in rows[0]]
    if missing_cols:
        return {"status": "INVALID_SCORE_SHEET", "missing_columns": missing_cols}

    filled = [r for r in rows if any((r.get(c) or "").strip() for c in SCORE_COLS)]
    if not filled:
        return {
            "status": "UNVERIFIED_PENDING_HUMAN_REVIEW",
            "total_rows": len(rows),
            "filled_rows": 0,
            "note": "人工评分表为空，禁止宣称写作质量或四类错误率已提升。",
        }

    # HARD FAIL when --mapping is missing, unreadable, malformed, or lacks any scored (task_id, blind_label)!
    if mapping_path is None or not mapping_path.is_file():
        return {
            "status": "INVALID_MAPPING",
            "error": "mapping file is REQUIRED for human score summarization (cannot fall back to 'unmapped')",
        }
    try:
        hidden = json.loads(read_text_strict(mapping_path))
    except Exception as exc:
        return {"status": "INVALID_MAPPING", "error": f"failed to parse mapping JSON: {exc}"}
    if not isinstance(hidden, dict) or not hidden:
        return {"status": "INVALID_MAPPING", "error": "mapping JSON must be a non-empty object"}

    if expected_task_ids is None:
        tasks_data = json.loads(read_text_strict(Path(__file__).with_name("golden_tasks_36.json")))
        expected_task_ids = {t["task_id"] for t in tasks_data}

    # Validate completeness, duplicates, mapping coverage, score ranges [1,5], AND strict non-negative integer counts!
    validation_errors: list[str] = []
    seen_rater_items: dict[str, set[tuple[str, str]]] = {}
    for idx, r in enumerate(filled, 1):
        tid = (r.get("task_id") or "").strip()
        lbl = (r.get("blind_label") or "").strip()
        rid = (r.get("rater_id") or "").strip()
        if not tid or tid not in expected_task_ids:
            validation_errors.append(f"row {idx}: unknown or missing task_id {tid!r}")
        if lbl not in {"A", "B"}:
            validation_errors.append(f"row {idx} ({tid}): blind_label must be 'A' or 'B', got {lbl!r}")
        if not rid:
            validation_errors.append(f"row {idx}: missing rater_id")
        else:
            rset = seen_rater_items.setdefault(rid, set())
            if (tid, lbl) in rset:
                validation_errors.append(f"row {idx}: duplicate rating for rater={rid} ({tid}/{lbl})")
            rset.add((tid, lbl))

        if tid in hidden and isinstance(hidden[tid], dict):
            if lbl not in hidden[tid] or hidden[tid][lbl] not in {"v01", "v02"}:
                validation_errors.append(f"row {idx}: mapping missing valid version for {tid}/{lbl}")
        else:
            validation_errors.append(f"row {idx}: mapping missing task_id {tid!r}")

        for c in SCORE_COLS:
            raw = (r.get(c) or "").strip()
            if not raw:
                validation_errors.append(f"row {idx} ({tid}/{lbl}): missing {c}")
                continue
            try:
                v = float(raw)
                if not (1.0 <= v <= 5.0) or (v != v):
                    validation_errors.append(f"row {idx}: {c}={v} out of [1,5]")
            except ValueError:
                validation_errors.append(f"row {idx}: invalid numeric {c}={raw!r}")

        parsed_counts: dict[str, int] = {}
        for c in COUNT_COLS:
            raw = (r.get(c) or "").strip()
            if raw == "":
                validation_errors.append(f"row {idx}: missing count {c}")
                continue
            if not raw.isdigit():
                validation_errors.append(f"row {idx}: count {c}={raw!r} must be a non-negative integer")
                continue
            parsed_counts[c] = int(raw)
        if "excess_metaphor_count" in parsed_counts and "metaphor_count" in parsed_counts:
            if parsed_counts["excess_metaphor_count"] > parsed_counts["metaphor_count"]:
                validation_errors.append(
                    f"row {idx} ({tid}/{lbl}): excess_metaphor_count ({parsed_counts['excess_metaphor_count']}) "
                    f"> metaphor_count ({parsed_counts['metaphor_count']})"
                )

        acc = (r.get("accept_yes_no") or "").strip().lower()
        if acc not in {"yes", "no"}:
            validation_errors.append(f"row {idx}: accept_yes_no must be 'yes' or 'no', got {acc!r}")

    # Full-table completeness check: every active rater must have ALL expected (task_id, A/B) pairs!
    expected_pairs = {(tid, lbl) for tid in expected_task_ids for lbl in ("A", "B")}
    for rid, rset in sorted(seen_rater_items.items()):
        missing_pairs = sorted(expected_pairs - rset)
        if missing_pairs:
            validation_errors.append(
                f"rater '{rid}' incomplete score table: missing {len(missing_pairs)}/{len(expected_pairs)} pairs "
                f"(first 5: {missing_pairs[:5]})"
            )

    if any(r_id.lower().startswith(("ai_", "bot_", "llm_", "agent_")) for r_id in seen_rater_items):
        return {
            "status": "REJECTED_NON_HUMAN_RATER",
            "error": "AI/bot/LLM rater IDs cannot be submitted as human blind evaluation scores.",
        }

    if validation_errors:
        if any("mapping missing" in e for e in validation_errors):
            return {"status": "INVALID_MAPPING", "errors": validation_errors[:30], "error_count": len(validation_errors)}
        return {"status": "INCOMPLETE_SCORE_SHEET", "errors": validation_errors[:30], "error_count": len(validation_errors)}

    by_version: dict[str, list[dict[str, Any]]] = {}
    by_item: dict[tuple[str, str], list[dict[str, Any]]] = {}

    for r in filled:
        tid = r["task_id"].strip()
        lbl = r["blind_label"].strip()
        ver = hidden[tid][lbl]
        avg_s = sum(float(r[c]) for c in SCORE_COLS) / len(SCORE_COLS)
        deduct = (
            int(r["logic_errors_count"]) * 1.0
            + int(r["omission_fragment_count"]) * 0.5
            + int(r["unregistered_entities_count"]) * 0.5
            + int(r["excess_metaphor_count"]) * 0.5
        )
        net = avg_s - deduct
        passed = net >= 3.8 and int(r["logic_errors_count"]) == 0 and int(r["unregistered_entities_count"]) == 0
        rec = {
            "task_id": tid, "blind_label": lbl, "rater_id": r["rater_id"].strip(),
            "avg": avg_s, "net": net, "passed": passed,
            "logic_err": int(r["logic_errors_count"]),
            "accept": r["accept_yes_no"].strip().lower() == "yes",
        }
        by_version.setdefault(ver, []).append(rec)
        by_item.setdefault((tid, lbl), []).append(rec)

    # Inter-rater agreement & arbitration check.
    multi_items = {k: v for k, v in by_item.items() if len(v) >= 2}
    arbitration_needed = []
    agree_accept = 0
    for (tid, lbl), ratings in sorted(multi_items.items()):
        nets = [x["net"] for x in ratings]
        accepts = {x["accept"] for x in ratings}
        logic_errs = {x["logic_err"] > 0 for x in ratings}
        diff = max(nets) - min(nets)
        if len(accepts) == 1:
            agree_accept += 1
        if diff >= 1.5 or len(accepts) > 1 or len(logic_errs) > 1:
            arbitration_needed.append({
                "task_id": tid, "blind_label": lbl, "net_spread": round(diff, 3),
                "accept_disagreement": len(accepts) > 1,
                "hard_defect_disagreement": len(logic_errs) > 1,
            })

    agg = {}
    for ver, items in by_version.items():
        n = len(items)
        agg[ver] = {
            "count": n,
            "mean_avg_score": round(sum(x["avg"] for x in items) / n, 3),
            "mean_net_score": round(sum(x["net"] for x in items) / n, 3),
            "pass_rate": f"{sum(1 for x in items if x['passed'])}/{n}",
            "accept_rate": f"{sum(1 for x in items if x['accept'])}/{n}",
        }
    return {
        "status": "NEEDS_ARBITRATION" if arbitration_needed else "HUMAN_SCORES_SUMMARIZED",
        "filled_rows": len(filled),
        "by_version": agg,
        "inter_rater": {
            "paired_items": len(multi_items),
            "accept_agreement": f"{agree_accept}/{len(multi_items)}" if multi_items else "N/A_SINGLE_RATER",
            "arbitration_needed": arbitration_needed,
        },
    }


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser()
    parser.add_argument("--v01-dir", default=None)
    parser.add_argument("--v02-dir", default=None)
    parser.add_argument("--blind-out-dir", default=None)
    parser.add_argument("--mapping-out", default=None, help="必须独立于 --blind-out-dir 之外保管！")
    parser.add_argument("--require-dual-prose", action="store_true")
    parser.add_argument("--summarize-scores", default=None)
    parser.add_argument("--mapping", default=None)
    parser.add_argument("--verify-pack", default=None, help="校验已生成盲评包（72 篇文件 + scoring_sheet + 独立 mapping SHA-256 完整性）")
    args = parser.parse_args()

    if args.verify_pack:
        vp = Path(args.verify_pack).resolve()
        mp = Path(args.mapping).resolve() if args.mapping else None
        tasks_data = json.loads(read_text_strict(Path(__file__).with_name("golden_tasks_36.json")))
        expected_ids = [t["task_id"] for t in tasks_data]
        missing_files: list[str] = []
        file_hashes: dict[str, str] = {}
        import hashlib as _hl
        for tid in expected_ids:
            for lbl in ("A", "B"):
                fp = vp / lbl / f"{tid}.md"
                if not fp.is_file() or fp.stat().st_size == 0:
                    missing_files.append(f"{lbl}/{tid}.md")
                else:
                    file_hashes[f"{lbl}/{tid}.md"] = _hl.sha256(fp.read_bytes()).hexdigest()[:16]
        csv_p = vp / "scoring_sheet.csv"
        csv_ok = csv_p.is_file()
        map_ok = False
        map_sep = False
        map_sha = ""
        if mp is not None and mp.is_file():
            map_sep = (mp != vp and vp not in mp.parents)
            mdata = json.loads(read_text_strict(mp))
            map_sha = _hl.sha256(mp.read_bytes()).hexdigest()
            map_ok = (
                isinstance(mdata, dict)
                and all(tid in mdata and set(mdata[tid].get(k) for k in ("A", "B")) == {"v01", "v02"} for tid in expected_ids)
            )
        summary = _summarize_human_scores(csv_p, mp) if (csv_ok and map_ok) else {"status": "INVALID_PACK"}
        out = {
            "status": "PACK_VERIFIED_PENDING_HUMAN_SCORES" if (not missing_files and csv_ok and map_ok and map_sep and summary["status"] == "UNVERIFIED_PENDING_HUMAN_REVIEW") else (
                "PACK_AND_HUMAN_SCORES_VERIFIED" if (not missing_files and csv_ok and map_ok and map_sep and summary["status"] == "HUMAN_SCORES_SUMMARIZED") else "PACK_INVALID_OR_INCOMPLETE"
            ),
            "expected_blind_files": len(expected_ids) * 2,
            "present_blind_files": len(file_hashes),
            "missing_files": missing_files,
            "scoring_sheet_exists": csv_ok,
            "mapping_valid": map_ok,
            "mapping_stored_outside_pack": map_sep,
            "mapping_sha256_prefix": map_sha[:16],
            "blind_pack_digest_sha256": _hl.sha256(json.dumps(file_hashes, sort_keys=True).encode("utf-8")).hexdigest(),
            "score_summary": summary,
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out["status"] == "PACK_AND_HUMAN_SCORES_VERIFIED" else 1

    if args.summarize_scores:
        summary = _summarize_human_scores(Path(args.summarize_scores), Path(args.mapping) if args.mapping else None)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["status"] == "HUMAN_SCORES_SUMMARIZED" else 1

    tasks = json.loads(read_text_strict(Path(__file__).with_name("golden_tasks_36.json")))
    fixture_errors = []
    scene_counts = set()
    for t in tasks:
        tid = t.get("task_id", "?")
        cg = t.get("causal_graph", {})
        scene_counts.add(len(cg.get("scenes", [])))
        cg_path = Path(f"{tid.lower()}_causal_graph.json")
        errs = validate_gate_inputs(
            prose_text="",
            cli_chapter=t["chapter_number"],
            cg_path=cg_path,
            graph_data=cg,
            reg_data=t.get("entity_registry"),
            brief_data=t.get("brief"),
            packet_data=t.get("writer_packet"),
        )
        if errs:
            fixture_errors.append({"task": tid, "errors": errs[:6]})
        if len(cg.get("scenes", [])) >= 2 and not cg.get("causal_edges"):
            fixture_errors.append({"task": tid, "errors": ["multi-scene task missing causal_edges"]})
        if "writer_packet" in t and not verify_packet_hash(t["writer_packet"]):
            fixture_errors.append({"task": tid, "errors": ["invalid 64-hex packet_hash"]})
        if t.get("brief", {}).get("causal_graph_sha256") != compute_canonical_sha256(cg):
            fixture_errors.append({"task": tid, "errors": ["brief causal_graph_sha256 mismatch"]})
        lrep = check_causal_graph(cg, target_chapter=t["chapter_number"])
        if lrep["blocking_count"] > 0:
            fixture_errors.append({"task": tid, "errors": [f["detail"] for f in lrep["findings"][:3]]})

    if len(scene_counts) < 3:
        fixture_errors.append({"task": "SUITE", "errors": [f"golden tasks too isomorphic; scene_counts={sorted(scene_counts)}"]})

    report: dict[str, Any] = {
        "total_tasks": len(tasks),
        "distinct_scene_counts": sorted(scene_counts),
        "fixture_valid_count": len(tasks) - len({e["task"] for e in fixture_errors if e["task"] != "SUITE"}),
        "fixture_errors": fixture_errors,
        "dual_version_prose_eval": "NOT_EXECUTED_REQUIRES_LLM_OUTPUT_DIRS",
        "human_blind_eval_status": "UNVERIFIED_PENDING_HUMAN_REVIEW",
    }

    if bool(args.v01_dir) ^ bool(args.v02_dir):
        report["error"] = "both --v01-dir and --v02-dir are required together"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    if args.require_dual_prose and not (args.v01_dir and args.v02_dir):
        report["error"] = "--require-dual-prose set without dual prose dirs"
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    if args.v01_dir and args.v02_dir:
        # Validate mapping separation BEFORE writing ANY file!
        if args.blind_out_dir:
            if not args.mapping_out:
                report["error"] = "--blind-out-dir requires a SEPARATE --mapping-out path (mapping must not live inside blind pack)"
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 1
            bo = Path(args.blind_out_dir).resolve()
            mo = Path(args.mapping_out).resolve()
            if mo == bo or bo in mo.parents:
                report["error"] = "--mapping-out MUST be strictly outside --blind-out-dir"
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 1

        # PREFLIGHT ALL 36 pairs BEFORE creating any output directory/file (zero half-finished artifacts!).
        missing_pairs = []
        loaded_pairs: list[tuple[dict[str, Any], str, str]] = []
        for t in tasks:
            tid = t["task_id"]
            f1 = Path(args.v01_dir) / f"{tid}.md"
            f2 = Path(args.v02_dir) / f"{tid}.md"
            if not (f1.is_file() and f2.is_file()):
                missing_pairs.append({"task_id": tid, "v01_exists": f1.is_file(), "v02_exists": f2.is_file()})
            else:
                loaded_pairs.append((t, read_text_strict(f1), read_text_strict(f2)))
        if missing_pairs:
            report["dual_version_prose_eval"] = "FAILED_MISSING_PROSE_FILES"
            report["missing_pairs"] = missing_pairs
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1

        # Cryptographically unpredictable shuffle (NO fixed seed!).
        rng = secrets.SystemRandom()
        mapping_hidden: dict[str, dict[str, str]] = {}
        csv_rows: list[list[str]] = []
        out_root = Path(args.blind_out_dir) if args.blind_out_dir else None
        if out_root:
            (out_root / "A").mkdir(parents=True, exist_ok=True)
            (out_root / "B").mkdir(parents=True, exist_ok=True)

        for t, t1, t2 in loaded_pairs:
            tid = t["task_id"]
            pair = [("v01", t1), ("v02", t2)]
            rng.shuffle(pair)
            mapping_hidden[tid] = {"A": pair[0][0], "B": pair[1][0]}
            if out_root:
                (out_root / "A" / f"{tid}.md").write_text(pair[0][1], encoding="utf-8")
                (out_root / "B" / f"{tid}.md").write_text(pair[1][1], encoding="utf-8")
                for lbl in ("A", "B"):
                    csv_rows.append([tid, lbl, ""] + [""] * (len(REQUIRED_CSV_COLS) - 3) + [""])

        if out_root:
            mo_path = Path(args.mapping_out)
            mo_path.parent.mkdir(parents=True, exist_ok=True)
            mo_path.write_text(json.dumps(mapping_hidden, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            with (out_root / "scoring_sheet.csv").open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(list(REQUIRED_CSV_COLS) + ["notes"])
                w.writerows(csv_rows)
            report["blind_pack_written"] = True
            report["mapping_stored_separately"] = True

        report["dual_version_prose_eval"] = f"BLIND_PACK_READY_{len(loaded_pairs)}_PAIRS_UNPREDICTABLE_SHUFFLE"

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not fixture_errors else 1


if __name__ == "__main__":
    sys.exit(main())
