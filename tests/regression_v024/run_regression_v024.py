#!/usr/bin/env python3
"""Regression suite v0.2.4 (renamed from holdout_v024 after v0.2.5 rule fixes!).

IMPORTANT:
- This 32-document external-author batch was exposed during v0.2.4 blind evaluation.
  It is now strictly classified as `regression_v024`, NEVER an independent holdout.
- Wired into `chapterflow.py eval` with explicit FPR/FNR threshold gates; exits non-zero
  (exit 1) whenever any track exceeds `--max-fpr` or `--max-fnr`.
- Advisory pronoun risks (`blocking_in_strict=False`) are reported separately as
  `advisory_candidates` and do NOT count as strict false positives.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib import exit_codes  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.metrics import count_prose  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402

CORPUS_DIR = Path(__file__).resolve().parent / "corpus"
if not CORPUS_DIR.is_dir():
    # Fallback to original location without duplicating 64 files.
    CORPUS_DIR = SKILL_DIR / "tests" / "holdout_v024" / "corpus"
REPORT_OUT = SKILL_DIR / "docs" / "audits" / "v025-regression-v024-report.json"


def _find_lines(prose: str, snippet: str) -> set[int]:
    if not snippet:
        return set()
    clean = snippet.strip()
    hits = {idx for idx, ln in enumerate(prose.splitlines(), 1) if clean in ln}
    if not hits and len(clean) >= 6:
        sub = clean[:8]
        hits = {idx for idx, ln in enumerate(prose.splitlines(), 1) if sub in ln}
    return hits


def _normalize_causal_graph(raw_cg: dict[str, Any], raw_reg: dict[str, Any] | None = None) -> dict[str, Any]:
    """Normalize alternate single-scene causal graph shapes into scene-causal-graph.schema.json format
    (harness adapter ONLY — rules remain 100% frozen!)."""
    if isinstance(raw_cg.get("scenes"), list) and raw_cg["scenes"]:
        return raw_cg
    participants: list[dict[str, Any]] = []
    ks = raw_cg.get("knowledge_state") or {}
    if isinstance(raw_cg.get("participants"), list):
        for p in raw_cg["participants"]:
            pname = str(p.get("name") if isinstance(p, dict) else p).split("(")[0].strip()
            if not pname:
                continue
            pk = ks.get(pname) or {}
            participants.append({
                "name": pname,
                "goal": "",
                "knows": list(pk.get("knows") or []),
                "does_not_know": list(pk.get("does_not_know") or []),
                "uses_knowledge": list(pk.get("knows") or []),
            })
    rl = raw_cg.get("resource_ledger") or {}
    rb, rd, ra = {}, {}, {}
    if isinstance(rl, dict) and rl.get("item") is not None:
        item = str(rl["item"])
        if isinstance(rl.get("start"), (int, float)):
            rb[item] = rl["start"]
        if isinstance(rl.get("end"), (int, float)):
            ra[item] = rl["end"]
        if isinstance(rl.get("start"), (int, float)) and isinstance(rl.get("end"), (int, float)):
            rd[item] = rl["end"] - rl["start"]
    events = raw_cg.get("events") or []
    trig = str(events[0].get("description") or "") if len(events) >= 1 else ""
    act = str(events[1].get("description") or "") if len(events) >= 2 else ""
    cons = str(events[-1].get("description") or "") if len(events) >= 3 else ""
    return {
        "schema_version": "2.0.0",
        "chapter_number": 1,
        "scenes": [{
            "scene_id": str(raw_cg.get("scene_id") or "s1"),
            "time": "",
            "location": "",
            "participants": participants,
            "preconditions": [],
            "trigger_event": trig,
            "protagonist_action": act,
            "resistance": "",
            "key_choice": "",
            "cost_paid": "",
            "direct_consequence": cons,
            "state_changes": [],
            "reader_gains": [],
            "open_questions": [],
            "resources_before": rb,
            "resources_delta": rd,
            "resources_after": ra,
            "counterfactual_check": "",
        }],
        "causal_edges": [],
    }


def _normalize_registry(raw_reg: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(raw_reg, dict):
        return {"schema_version": "2.0.0", "book_title": "Reg24", "entities": []}
    if "entities" in raw_reg and isinstance(raw_reg["entities"], list):
        return raw_reg
    entities: list[dict[str, Any]] = []
    type_map = {
        "characters": "character",
        "locations": "location",
        "organizations": "organization",
        "currencies": "currency",
        "items": "item",
        "abilities": "ability",
        "terms": "term",
    }
    seq = 1
    for bucket, etype in type_map.items():
        for entry in raw_reg.get(bucket, []) or []:
            nm = str(entry.get("canonical_name") or entry.get("name") or "").strip() if isinstance(entry, dict) else str(entry).strip()
            if not nm:
                continue
            entities.append({
                "entity_id": f"{etype}_{seq:03d}",
                "type": etype,
                "canonical_name": nm,
                "aliases": [],
                "forbidden_variants": [],
                "first_seen_chapter": 1,
                "status": "approved",
                "source": "author",
                "naming_rationale": "",
                "reader_explanation": "",
                "related_entities": [],
                "notes": "",
            })
            seq += 1
    return {"schema_version": "2.0.0", "book_title": "Reg24", "entities": entities}


def run_regression(*, max_fpr: float = 0.50, max_fnr: float = 0.05, write_report: bool = False) -> dict[str, Any]:
    meta_files = sorted(CORPUS_DIR.glob("*.meta.json"))
    if not meta_files:
        raise RuntimeError(f"no corpus *.meta.json found in {CORPUS_DIR}")

    per_track: dict[str, dict[str, Any]] = {}
    all_docs: list[dict[str, Any]] = []
    threshold_failures: list[str] = []

    for mf in meta_files:
        meta = json.loads(read_text_strict(mf))
        doc_id = str(meta["doc_id"])
        track = str(meta["track"])
        label = str(meta["label"])
        is_pos = label == "pos"
        prose = read_text_strict(CORPUS_DIR / f"{doc_id}.md")
        pure_words = count_prose(prose)["pure_words"]
        corpus_sha = hashlib.sha256(prose.encode("utf-8")).hexdigest()
        expected = meta.get("expected_defects", [])

        expect_lines: set[int] = set()
        expect_names: list[str] = []
        for ed in expected:
            if isinstance(ed, dict):
                if ed.get("line_snippet"):
                    expect_lines |= _find_lines(prose, str(ed["line_snippet"]))
                if ed.get("expected_name"):
                    expect_names.append(str(ed["expected_name"]).strip())

        flagged = False
        cand_count = 0
        advisory_count = 0
        loc_hit: bool | None = None
        diag: dict[str, Any] = {}

        if track == "logic":
            reg = _normalize_registry(meta.get("registry"))
            graph = _normalize_causal_graph(meta["causal_graph"], meta.get("registry"))
            reg_names = {
                str(e.get("canonical_name") or "").strip()
                for e in reg.get("entities", [])
                if e.get("status") == "approved" and e.get("canonical_name")
            }
            rep = reconcile_prose_with_graph(prose, graph, registry_names=reg_names)
            flagged = rep["blocking_count"] > 0 or rep["candidate_count"] > 0
            cand_count = rep["blocking_count"] + rep["candidate_count"]
            hit_lines = {it.get("line") for it in (rep["blocking"] + rep["candidates_for_logic_auditor"]) if it.get("line")}
            checks = [x["check"] for x in rep["blocking"] + rep["candidates_for_logic_auditor"]]
            if is_pos:
                has_core = any(c in {"resource_value_mismatch", "missing_scene_participant", "event_order_mismatch", "undeclared_rule_in_prose", "undeclared_prop_or_term", "possible_knowledge_leak"} for c in checks)
                loc_hit = bool((expect_lines and (hit_lines & expect_lines)) or has_core)
            diag = {"blocking": rep["blocking_count"], "candidates": rep["candidate_count"], "checks": checks}
        elif track == "language":
            rep = audit_language_integrity(prose)
            strict_sem = rep.get("strict_semantic_count", rep["semantic_candidate_count"])
            advisory_count = rep.get("advisory_count", 0)
            flagged = rep["deterministic_count"] > 0 or strict_sem > 0
            cand_count = rep["deterministic_count"] + strict_sem
            strict_items = rep["deterministic_issues"] + [c for c in rep["semantic_candidates"] if c.get("blocking_in_strict") is not False]
            hit_lines = {it.get("line") for it in strict_items if it.get("line")}
            if is_pos:
                loc_hit = bool(expect_lines & hit_lines) if expect_lines else flagged
            diag = {"det": rep["deterministic_count"], "strict_sem": strict_sem, "advisory": advisory_count, "rules": sorted({x["rule"] for x in strict_items})}
        elif track == "entity":
            reg = _normalize_registry(meta.get("registry"))
            rep = audit_entities(prose, registry=reg, max_new_named=2, max_new_major=1)
            flagged = rep["blocking_count"] > 0 or rep["review_required_count"] > 0
            cand_count = len(rep["unregistered_candidates"]) + rep["blocking_count"] + len(rep["collisions"]) + len(rep["registry_collisions"])
            got_names = {c["name"] for c in rep["unregistered_candidates"]}
            if is_pos:
                loc_hit = any(en in got_names for en in expect_names) if expect_names else flagged
            diag = {"blocking": rep["blocking_count"], "review": rep["review_required_count"], "cands": [c["name"] for c in rep["unregistered_candidates"][:8]]}
        elif track == "metaphor":
            rep = audit_metaphors(prose, chapter_number=1, max_per_2000_words=2, forbidden_domains=["abyss", "fire_weather"])
            flagged = rep["warnings_count"] > 0
            cand_count = rep["warnings_count"]
            hit_lines = {w.get("line") for w in rep["warnings"] if w.get("line")}
            if is_pos:
                loc_hit = bool(expect_lines & hit_lines) if expect_lines else flagged
            diag = {"explicit": rep["explicit_metaphor_count"], "budget": rep["budget_allowed"], "warnings": [w["rule"] for w in rep["warnings"]]}
        else:
            raise ValueError(f"unknown track: {track}")

        if is_pos and flagged:
            verdict = "TP"
        elif is_pos and not flagged:
            verdict = "FN"
        elif (not is_pos) and (not flagged):
            verdict = "TN"
        else:
            verdict = "FP"

        all_docs.append({
            "doc_id": doc_id,
            "track": track,
            "label": label,
            "pure_words": pure_words,
            "corpus_sha256_prefix": corpus_sha[:12],
            "verdict": verdict,
            "candidate_count": cand_count,
            "advisory_count": advisory_count,
            "loc_hit": loc_hit,
            "diag": diag,
        })

    for track in ("logic", "language", "entity", "metaphor"):
        t_docs = [d for d in all_docs if d["track"] == track]
        pos_docs = [d for d in t_docs if d["label"] == "pos"]
        neg_docs = [d for d in t_docs if d["label"] == "neg"]
        tp = sum(1 for d in pos_docs if d["verdict"] == "TP")
        fn = sum(1 for d in pos_docs if d["verdict"] == "FN")
        tn = sum(1 for d in neg_docs if d["verdict"] == "TN")
        fp = sum(1 for d in neg_docs if d["verdict"] == "FP")
        fpr = round(fp / len(neg_docs), 4) if neg_docs else 0.0
        fnr = round(fn / len(pos_docs), 4) if pos_docs else 0.0
        if fpr > max_fpr:
            threshold_failures.append(f"{track}: FPR={fpr} > max_fpr={max_fpr}")
        if fnr > max_fnr:
            threshold_failures.append(f"{track}: FNR={fnr} > max_fnr={max_fnr}")
        per_track[track] = {
            "total": len(t_docs),
            "TP": tp, "FN": fn, "TN": tn, "FP": fp,
            "FNR": fnr, "FPR": fpr,
            "localization_accuracy": f"{sum(1 for d in pos_docs if d['loc_hit'] is True)}/{len(pos_docs)}",
            "fp_total_candidates": sum(d["candidate_count"] for d in neg_docs if d["verdict"] == "FP"),
            "neg_advisory_total": sum(d["advisory_count"] for d in neg_docs),
        }

    report = {
        "suite": "regression_v024",
        "batch_status": "REGRESSION_SUITE_NOT_INDEPENDENT_HOLDOUT",
        "total_docs": len(all_docs),
        "thresholds": {"max_fpr": max_fpr, "max_fnr": max_fnr},
        "threshold_failures": threshold_failures,
        "status": "PASS" if not threshold_failures else "FAIL",
        "summary_by_track": per_track,
        "documents": all_docs,
    }
    if write_report:
        REPORT_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow regression_v024 gate runner (non-zero if FPR/FNR exceeds threshold)")
    parser.add_argument("--max-fpr", type=float, default=0.50)
    parser.add_argument("--max-fnr", type=float, default=0.05)
    parser.add_argument("--write-report", action="store_true")
    args = parser.parse_args()
    rep = run_regression(max_fpr=args.max_fpr, max_fnr=args.max_fnr, write_report=args.write_report)
    print(json.dumps({
        "suite": rep["suite"],
        "status": rep["status"],
        "batch_status": rep["batch_status"],
        "total_docs": rep["total_docs"],
        "thresholds": rep["thresholds"],
        "threshold_failures": rep["threshold_failures"],
        "summary_by_track": rep["summary_by_track"],
        "non_clean_docs": [d for d in rep["documents"] if d["verdict"] in {"FP", "FN"} or d["loc_hit"] is False],
    }, ensure_ascii=False, indent=2))
    return exit_codes.OK if rep["status"] == "PASS" else exit_codes.CHECK_FAILED


if __name__ == "__main__":
    sys.exit(main())
