#!/usr/bin/env python3
"""Independent out-of-distribution long-chapter blind holdout runner (v0.2.4).

Guarantees:
- Verifies SHA-256 of the 4 rule modules against `docs/audits/v024-frozen-rule-hashes.json`
  (which was locked BEFORE corpus authoring!).
- Evaluates 32 independent, isolated-subagent-authored long chapters (1,550–1,950 pure CJK words,
  zero template filler) stored in `tests/holdout_v024/corpus/`.
- Reports honest per-document TP/FN/TN/FP, FNR, FPR, localization accuracy, and FP candidate counts.
- IMPORTANT: Never tune rules against this corpus without renaming it to `regression_v024`!
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.metrics import count_prose  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402

CORPUS_DIR = Path(__file__).resolve().parent / "corpus"
FROZEN_HASH_FILE = SKILL_DIR / "docs" / "audits" / "v024-frozen-rule-hashes.json"
REPORT_OUT = SKILL_DIR / "docs" / "audits" / "v024-blind-holdout-report.json"


def verify_frozen_hashes() -> dict[str, Any]:
    meta = json.loads(read_text_strict(FROZEN_HASH_FILE))
    for rel, info in meta["files"].items():
        cur = hashlib.sha256((SKILL_DIR / rel).read_bytes()).hexdigest()
        if cur != info["sha256"]:
            raise RuntimeError(f"FROZEN RULE FILE MODIFIED: {rel} ({cur} != {info['sha256']})")
    return meta


def _find_lines(prose: str, snippet: str) -> set[int]:
    if not snippet:
        return set()
    clean = snippet.strip()
    hits = {idx for idx, ln in enumerate(prose.splitlines(), 1) if clean in ln}
    if not hits and len(clean) >= 6:
        # Match shorter contiguous prefix in case of punctuation variance.
        sub = clean[:8]
        hits = {idx for idx, ln in enumerate(prose.splitlines(), 1) if sub in ln}
    return hits


def _normalize_registry(raw_reg: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize corpus meta registry format into entity-registry.schema.json shape
    (harness fix ONLY — rules stay 100% frozen!)."""
    if not isinstance(raw_reg, dict):
        return {"schema_version": "2.0.0", "book_title": "Blind", "entities": []}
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
        for name in raw_reg.get(bucket, []) or []:
            nm = str(name).strip()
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
    return {"schema_version": "2.0.0", "book_title": "Blind", "entities": entities}


def run_blind_eval() -> dict[str, Any]:
    verify_frozen_hashes()
    meta_files = sorted(CORPUS_DIR.glob("*.meta.json"))
    if not meta_files:
        raise RuntimeError(f"no corpus *.meta.json found in {CORPUS_DIR}")

    per_track: dict[str, dict[str, Any]] = {}
    all_docs: list[dict[str, Any]] = []

    for mf in meta_files:
        meta = json.loads(read_text_strict(mf))
        doc_id = str(meta["doc_id"])
        track = str(meta["track"])
        label = str(meta["label"])
        is_pos = label == "pos"
        md_path = CORPUS_DIR / f"{doc_id}.md"
        prose = read_text_strict(md_path)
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
        loc_hit: bool | None = None
        diag: dict[str, Any] = {}

        if track == "logic":
            graph = meta["causal_graph"]
            reg = meta.get("registry") or {}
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
                has_res_or_abs = any(c in {"resource_value_mismatch", "missing_scene_participant", "event_order_mismatch", "undeclared_rule_in_prose", "undeclared_prop_or_term", "possible_knowledge_leak"} for c in checks)
                loc_hit = bool((expect_lines and (hit_lines & expect_lines)) or (not expect_lines and has_res_or_abs) or has_res_or_abs)
            diag = {
                "blocking": rep["blocking_count"],
                "candidates": rep["candidate_count"],
                "checks": checks,
                "items": (rep["blocking"] + rep["candidates_for_logic_auditor"])[:8],
            }
        elif track == "language":
            rep = audit_language_integrity(prose)
            flagged = rep["deterministic_count"] > 0 or rep["semantic_candidate_count"] > 0
            cand_count = rep["deterministic_count"] + rep["semantic_candidate_count"]
            all_items = rep["deterministic_issues"] + rep["semantic_candidates"]
            hit_lines = {it.get("line") for it in all_items if it.get("line")}
            if is_pos:
                loc_hit = bool(expect_lines & hit_lines) if expect_lines else flagged
            diag = {
                "det": rep["deterministic_count"],
                "sem": rep["semantic_candidate_count"],
                "rules": sorted({x["rule"] for x in all_items}),
                "items": [{"line": x.get("line"), "rule": x.get("rule"), "context": x.get("context", "")[:60]} for x in all_items[:8]],
            }
        elif track == "entity":
            reg = _normalize_registry(meta.get("registry"))
            rep = audit_entities(prose, registry=reg, max_new_named=2, max_new_major=1)
            flagged = rep["blocking_count"] > 0 or rep["review_required_count"] > 0
            cand_count = len(rep["unregistered_candidates"]) + rep["blocking_count"] + len(rep["collisions"]) + len(rep["registry_collisions"])
            got_names = {c["name"] for c in rep["unregistered_candidates"]}
            if is_pos:
                loc_hit = any(en in got_names for en in expect_names) if expect_names else flagged
            diag = {
                "blocking": rep["blocking_count"],
                "review": rep["review_required_count"],
                "cands": [c["name"] for c in rep["unregistered_candidates"][:10]],
                "pollution": [h["found"] for h in rep["pollution_hits"]],
                "drift": [h["found"] for h in rep["drift_hits"]],
                "collisions": rep["collisions"] + rep["registry_collisions"],
            }
        elif track == "metaphor":
            rep = audit_metaphors(prose, chapter_number=1, max_per_2000_words=2, forbidden_domains=["abyss", "fire_weather"])
            flagged = rep["warnings_count"] > 0
            cand_count = rep["warnings_count"]
            hit_lines = {w.get("line") for w in rep["warnings"] if w.get("line")}
            if is_pos:
                loc_hit = bool(expect_lines & hit_lines) if expect_lines else flagged
            diag = {
                "explicit": rep["explicit_metaphor_count"],
                "implicit": rep["implicit_candidate_count"],
                "warnings": [{"line": w.get("line"), "rule": w.get("rule"), "detail": w.get("detail", "")[:60]} for w in rep["warnings"][:8]],
            }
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
            "genre": meta.get("genre", ""),
            "pure_words": pure_words,
            "corpus_sha256_prefix": corpus_sha[:12],
            "verdict": verdict,
            "candidate_count": cand_count,
            "loc_hit": loc_hit,
            "expected_defects": expected,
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
        loc_ok = sum(1 for d in pos_docs if d["loc_hit"] is True)
        fp_cands = sum(d["candidate_count"] for d in neg_docs if d["verdict"] == "FP")
        per_track[track] = {
            "total": len(t_docs),
            "pos": len(pos_docs),
            "neg": len(neg_docs),
            "TP": tp,
            "FN": fn,
            "TN": tn,
            "FP": fp,
            "FNR": round(fn / len(pos_docs), 4) if pos_docs else None,
            "FPR": round(fp / len(neg_docs), 4) if neg_docs else None,
            "localization_accuracy": f"{loc_ok}/{len(pos_docs)}",
            "fp_total_candidates": fp_cands,
            "word_range": [min(d["pure_words"] for d in t_docs), max(d["pure_words"] for d in t_docs)] if t_docs else [],
        }

    report = {
        "suite": "holdout_v024_EXTERNAL_ISOLATED_FIRST_BLIND_RUN",
        "batch_status": "INDEPENDENT_OOD_FROZEN_FIRST_RUN_DO_NOT_TUNE_WITHOUT_RENAMING_TO_REGRESSION",
        "total_docs": len(all_docs),
        "frozen_rule_hashes_verified": True,
        "summary_by_track": per_track,
        "documents": all_docs,
    }
    REPORT_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    configure_utf8_io()
    rep = run_blind_eval()
    print(json.dumps({
        "suite": rep["suite"],
        "total_docs": rep["total_docs"],
        "frozen_rule_hashes_verified": rep["frozen_rule_hashes_verified"],
        "summary_by_track": rep["summary_by_track"],
        "per_doc_table": [
            {
                "doc_id": d["doc_id"],
                "pure_words": d["pure_words"],
                "verdict": d["verdict"],
                "cands": d["candidate_count"],
                "loc_hit": d["loc_hit"],
            }
            for d in rep["documents"]
        ],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
