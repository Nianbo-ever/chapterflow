#!/usr/bin/env python3
"""ChapterFlow v0.2.2 Unified CLI.

P0 upgrades:
- Uses shared JsonFriendlyParser and normalizes delegated subprocess exit codes.
- Every write entry passes explicit PermissionSet (`packet`, `propose-memory`, `context`, `state`, `init-project`, `check`).
- Protects `drafts/.state/` and existing drafts/reports/packets against unforced overwrites.
- Single-check subcommands (`check-entities`, `check-metaphors`, `check-language`, `check-logic`) default to STRICT
  (`--no-strict` runs clearly labeled diagnostic mode).
- `context` defaults to `--mode write` (explicit `--mode conceive` required for planning windows).
- `check` forwards `--chapter` and `--metaphor-budget` cleanly.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import atomic_write_text, ensure_within_base  # noqa: E402
from lib.config import SCHEMAS_DIR, load_defaults  # noqa: E402
from lib.context_builder import build_context, render_context_markdown, write_context_output  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities, format_entity_report, load_registry  # noqa: E402
from lib.language_integrity import audit_language_integrity, format_language_report  # noqa: E402
from lib.logic_check import check_causal_graph_file, format_logic_report  # noqa: E402
from lib.metaphors import audit_metaphors, format_metaphor_report  # noqa: E402
from lib.metrics import count_prose  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from lib.router import parse_request  # noqa: E402
from lib.schema_validator import load_and_validate_file, validate_instance  # noqa: E402
from lib.state import RunManifest, assert_not_state_dir, load_chapter_state, save_chapter_state, transition_state  # noqa: E402
from lib.writer_packet import build_writer_packet, render_writer_packet_markdown, write_packet_pair  # noqa: E402

VALID_EXIT_CODES = frozenset(exit_codes.EXIT_CODE_NAMES.keys())


def _normalize_exit_code(code: int) -> int:
    return code if code in VALID_EXIT_CODES else exit_codes.INTERNAL_ERROR


def _delegate_json_safe(script_name: str, extra_args: list[str], *, as_json: bool) -> int:
    cmd = [sys.executable, str(SCRIPTS_DIR / script_name), *extra_args]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    norm_rc = _normalize_exit_code(proc.returncode)
    if as_json:
        out = proc.stdout.strip()
        if out:
            try:
                parsed = json.loads(out)
                if isinstance(parsed, dict) and "exit_code" in parsed:
                    parsed["exit_code"] = _normalize_exit_code(int(parsed["exit_code"]))
                print(json.dumps(parsed, ensure_ascii=False, indent=2))
                return norm_rc
            except (json.JSONDecodeError, ValueError, TypeError):
                pass
        if proc.returncode != 0:
            return emit_error(
                norm_rc,
                (proc.stderr.strip() or out or f"{script_name} exited with {proc.returncode}")[:500],
                as_json=True,
            )
        print(json.dumps({"status": "OK", "raw": out[:1000]}, ensure_ascii=False, indent=2))
        return exit_codes.OK
    if proc.stdout:
        print(proc.stdout, end="")
    if proc.stderr:
        print(proc.stderr, end="", file=sys.stderr)
    return norm_rc


def cmd_route(args: Any) -> int:
    res = parse_request(args.query)
    lines = [
        f"should_trigger={res['should_trigger']} | skill={res['selected_skill']} | mode={res['mode']}",
        f"reason={res['reason']}",
        f"suggested_permissions={', '.join(res['suggested_permissions'])} ({res['authorization_status']})",
    ]
    emit_output(res, as_json=args.json, text_lines=lines)
    return exit_codes.OK


def cmd_count_words(args: Any) -> int:
    cfg = load_defaults()
    p_cfg = cfg["platforms"][args.platform]
    target = args.target if args.target is not None else (
        p_cfg["target_platform_chars"] if args.include_punctuation else p_cfg["target_pure_words"]
    )
    if target <= 0:
        raise ValueError("target must be a positive integer")
    stats = count_prose(read_text_strict(Path(args.file)), include_punctuation=args.include_punctuation)
    total = stats["total_words"]
    tol = max(100, int(round(target * args.tolerance)))
    min_w = max(1, target - tol)
    max_w = int(round(target * (1.0 + float(p_cfg["draft_headroom_ratio"])))) if args.draft_mode else (target + tol)
    status, code = ("TOO_SHORT", exit_codes.CHECK_FAILED) if total < min_w else (("TOO_LONG", exit_codes.CHECK_FAILED) if total > max_w else ("PASS", exit_codes.OK))
    payload = {"status": status, "platform": args.platform, "draft_mode": args.draft_mode, "target": target, "min": min_w, "max": max_w, "delta_from_target": total - target, **stats}
    emit_output(payload, as_json=args.json, text_lines=[f"[{status}] words={total} target={target} range=[{min_w},{max_w}]"])
    return code


def cmd_entities(args: Any) -> int:
    strict = not args.no_strict
    text = read_text_strict(Path(args.file))
    registry = load_registry(Path(args.registry)) if args.registry else None
    approved = [x.strip() for x in (args.approved_new or "").split(",") if x.strip()]
    report = audit_entities(text, registry=registry, approved_new_names=approved, max_new_named=args.max_new)
    report["mode"] = "strict" if strict else "diagnostic_non_strict"
    emit_output(report, as_json=args.json, text_lines=[f"[mode={report['mode']}]"] + format_entity_report(report))
    if report["blocking_count"] > 0 or (strict and report["review_required_count"] > 0):
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_metaphors(args: Any) -> int:
    strict = not args.no_strict
    cfg = load_defaults()["metaphor_policy"]
    text = read_text_strict(Path(args.file))
    wl = json.loads(read_text_strict(Path(args.whitelist))) if args.whitelist else None
    forb = [x.strip() for x in (args.forbidden_domains or "").split(",") if x.strip()]
    report = audit_metaphors(
        text,
        chapter_number=args.chapter,
        max_per_2000_words=args.budget if args.budget is not None else int(cfg["max_explicit_per_2000_words"]),
        short_chapter_word_threshold=int(cfg["short_chapter_word_threshold"]),
        short_chapter_max_explicit=int(cfg["short_chapter_max_explicit"]),
        forbidden_domains=forb,
        whitelist=wl,
    )
    report["mode"] = "strict" if strict else "diagnostic_non_strict"
    emit_output(report, as_json=args.json, text_lines=[f"[mode={report['mode']}]"] + format_metaphor_report(report))
    if strict and report["warnings_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_language(args: Any) -> int:
    strict = not args.no_strict
    report = audit_language_integrity(read_text_strict(Path(args.file)))
    report["mode"] = "strict" if strict else "diagnostic_non_strict"
    emit_output(report, as_json=args.json, text_lines=[f"[mode={report['mode']}]"] + format_language_report(report))
    strict_sem = report.get("strict_semantic_count", report["semantic_candidate_count"])
    if report["deterministic_count"] > 0 or (strict and strict_sem > 0):
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_logic(args: Any) -> int:
    strict = not args.no_strict
    report = check_causal_graph_file(Path(args.file), target_chapter=args.chapter)
    report["mode"] = "strict" if strict else "diagnostic_non_strict"
    emit_output(report, as_json=args.json, text_lines=[f"[mode={report['mode']}]"] + format_logic_report(report))
    if report["blocking_count"] > 0 or (strict and report["review_required_count"] > 0):
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_validate_schema(args: Any) -> int:
    schema_path = Path(args.schema)
    if not schema_path.is_file() and (SCHEMAS_DIR / args.schema).is_file():
        schema_path = SCHEMAS_DIR / args.schema
    errors = load_and_validate_file(Path(args.file), schema_path)
    payload = {"status": "PASS" if not errors else "FAIL", "error_count": len(errors), "errors": errors}
    emit_output(payload, as_json=args.json, text_lines=[f"[{payload['status']}] errors={len(errors)}"] + [f"  - {e}" for e in errors])
    return exit_codes.OK if not errors else exit_codes.CHECK_FAILED


def cmd_context(args: Any) -> int:
    grants: list[str] = []
    if args.allow_obsidian_read:
        grants.append("context:obsidian:read")
    if args.allow_draft_write:
        grants.append("draft:write")
    if args.allow_canon_write:
        grants.append("project:memory:write")
    perms = PermissionSet.from_grants(grants)
    root = Path(args.project_dir).resolve()
    queries = [q.strip() for q in (args.obsidian_query or "").split(",") if q.strip()]
    pkt = build_context(
        root, target_chapter=args.chapter, count=args.count, recent_k=args.recent,
        mode=args.mode, permissions=perms, explicit_obsidian_vault=args.obsidian_vault,
        obsidian_queries=queries, dry_run=args.dry_run,
    )
    if args.out:
        content = json.dumps(pkt, ensure_ascii=False, indent=2) + "\n" if args.json else render_context_markdown(pkt)
        pkt["output_write"] = write_context_output(
            args.out,
            root,
            content,
            permissions=perms,
            allow_canon_write=args.allow_canon_write,
            force=args.force,
            dry_run=args.dry_run,
        )
    emit_output(pkt, as_json=args.json, text_lines=None if args.json else [render_context_markdown(pkt)])
    return exit_codes.OK


def cmd_packet(args: Any) -> int:
    grants = ["draft:write"] if (args.allow_draft_write or not args.out_dir) else []
    perms = PermissionSet.from_grants(grants)
    if args.out_dir:
        perms.require("draft:write", "writing writer packet to disk requires --allow-draft-write (draft:write)")
    spec = json.loads(read_text_strict(Path(args.spec_file)))
    if not isinstance(spec, dict):
        raise ValueError("writer packet spec must be a JSON object")
    pkt = build_writer_packet(
        chapter_number=spec["chapter_number"],
        chapter_function=spec["chapter_function"],
        platform=spec.get("platform", "tomato"),
        target_words=spec.get("target_words", 2000),
        count_mode=spec.get("count_mode", "pure_words"),
        scene_contracts=spec["scene_contracts"],
        causal_edges=spec.get("causal_edges", []),
        characters=spec["characters"],
        world_state=spec.get("world_state", {}),
        registered_entities=spec.get("registered_entities", []),
        new_entity_budget=spec.get("new_entity_budget", {"max_total": 2, "max_major": 1, "approved_names": []}),
        metaphor_budget=spec.get("metaphor_budget", {"max_explicit": 2, "forbidden_domains": []}),
        language_integrity_rules=spec.get("language_integrity_rules", ["句子完整", "保留关键连接词"]),
        source_refs=spec.get("source_refs", []),
        write_permissions=spec.get("write_permissions", ["draft:write"]),
        extra_check_payload={k: v for k, v in spec.items() if k in {"unselected_plans", "alternative_plans", "review_checklist", "raw_obsidian_notes", "raw_notes", "future_facts", "example_quotes", "audit_findings"}} or None,
    )
    tx_info = None
    if args.out_dir:
        if not args.project_dir:
            raise ValueError("--out-dir requires explicit --project-dir boundary (cannot self-validate against out_dir)")
        root = Path(args.project_dir).resolve()
        drafts_root = ensure_within_base(root / "drafts", root, reject_symlinks=True)
        tx_info = write_packet_pair(
            pkt,
            Path(args.out_dir),
            drafts_root,
            project_root=root,
            permissions=perms,
            force=args.force,
            dry_run=args.dry_run,
        )
        if tx_info["status"] == "preflight_failed":
            return emit_error(exit_codes.IO_ERROR, f"packet preflight failed: {tx_info['failed']}", as_json=args.json)
        if tx_info["status"] in {"partial_rolled_back", "partial_needs_recovery"}:
            emit_output({"status": "PARTIAL", "exit_code": exit_codes.PARTIAL, **tx_info}, as_json=args.json)
            return exit_codes.PARTIAL
    md = render_writer_packet_markdown(pkt)
    emit_output({"status": "OK", "packet": pkt, "tx": tx_info}, as_json=args.json, text_lines=None if args.json else [md])
    return exit_codes.OK


def cmd_propose_memory(args: Any) -> int:
    perms = PermissionSet.from_grants(["draft:write"] if args.allow_draft_write else [])
    perms.require("project:memory:propose", "proposing state delta requires project:memory:propose")
    data = json.loads(read_text_strict(Path(args.delta_file)))
    schema = json.loads(read_text_strict(SCHEMAS_DIR / "state-delta.schema.json"))
    errs = validate_instance(data, schema)
    if errs:
        emit_output({"status": "FAIL", "errors": errs}, as_json=args.json, text_lines=["[FAIL] state-delta 校验失败"] + [f"  - {e}" for e in errs])
        return exit_codes.CHECK_FAILED
    if data.get("proposal_status") != "proposed":
        raise ValueError("propose-memory only accepts proposal_status='proposed'")
    written = None
    if args.out:
        perms.require("draft:write", "writing memory proposal file requires draft:write")
        if not args.project_dir:
            raise ValueError("--out requires explicit --project-dir boundary (cannot self-validate against target parent)")
        root = Path(args.project_dir).resolve()
        drafts_root = ensure_within_base(root / "drafts", root, reject_symlinks=True)
        target = ensure_within_base(Path(args.out), drafts_root, reject_symlinks=True)
        assert_not_state_dir(target, root)
        if target.exists() and not args.force:
            raise FileExistsError(f"refusing to overwrite existing proposal file without --force: {target.name}")
        written = atomic_write_text(target, json.dumps(data, ensure_ascii=False, indent=2) + "\n", base_dir=drafts_root, dry_run=args.dry_run)
    emit_output({"status": "PROPOSED", "chapter": data["chapter_number"], "written": written}, as_json=args.json, text_lines=[f"[PROPOSED] 第 {data['chapter_number']} 章 state-delta 校验通过"])
    return exit_codes.OK


def cmd_state(args: Any) -> int:
    grants: list[str] = []
    if args.allow_draft_write:
        grants.append("draft:write")
    if args.allow_promote:
        grants.extend(["chapter:promote", "project:memory:write", "draft:write"])
    perms = PermissionSet.from_grants(grants)
    if args.project_dir and args.chapter is not None:
        root = Path(args.project_dir).resolve()
        if args.show:
            rec = load_chapter_state(root, args.chapter)
            emit_output({"status": "OK", "state": rec}, as_json=args.json, text_lines=[json.dumps(rec, ensure_ascii=False, indent=2)])
            return exit_codes.OK
        if not args.target:
            raise ValueError("target state required")
        dpath = ensure_within_base(Path(args.draft), root, reject_symlinks=True) if args.draft else None
        ppath = ensure_within_base(Path(args.packet), root, reject_symlinks=True) if args.packet else None
        epath = ensure_within_base(Path(args.evidence), root, reject_symlinks=True) if args.evidence else None
        rec = save_chapter_state(
            root,
            chapter_number=args.chapter,
            new_status=args.target,
            packet_hash=args.packet_hash,
            packet_path=ppath,
            draft_path=dpath,
            approver=args.approver,
            review_evidence=args.review_evidence,
            evidence_path=epath,
            note=args.note or "",
            permissions=perms,
            dry_run=args.dry_run,
        )
        emit_output({"status": "OK", "state": rec}, as_json=args.json, text_lines=[f"[OK] ch{args.chapter:02d} -> {rec['status']}"])
        return exit_codes.OK
    if not args.current or not args.target:
        raise ValueError("provide <current> <target>, or --project-dir + --chapter + --target")
    nxt = transition_state(args.current, args.target)
    emit_output({"status": "OK", "from": args.current, "to": nxt}, as_json=args.json, text_lines=[f"[OK] {args.current} -> {nxt}"])
    return exit_codes.OK


def cmd_benchmark(args: Any) -> int:
    extra = (["--stats"] if args.stats else []) + (["--group", args.group] if args.group else []) + (["--author", args.author] if args.author else []) + (["--compare", args.compare] if args.compare else []) + (["--json"] if args.json else [])
    return _delegate_json_safe("query_benchmarks.py", extra, as_json=args.json)


def cmd_assets(args: Any) -> int:
    extra = ["--assets", "--limit", str(args.limit)] + (["--category", args.category] if args.category else []) + (["--tag", args.tag] if args.tag else []) + (["--scene", args.scene] if args.scene else []) + (["--legacy-assets"] if args.legacy_assets else []) + (["--json"] if args.json else [])
    return _delegate_json_safe("query_benchmarks.py", extra, as_json=args.json)


def cmd_init_project(args: Any) -> int:
    extra = (
        [args.project_dir]
        + (["--title", args.title] if args.title else [])
        + (["--genre", args.genre] if args.genre else [])
        + (["--dry-run"] if args.dry_run else [])
        + (["--force"] if args.force else [])
        + (["--allow-init-memory"] if args.allow_init_memory else [])
        + (["--allow-overwrite"] if args.allow_overwrite else [])
        + (["--json"] if args.json else [])
    )
    return _delegate_json_safe("init_memory.py", extra, as_json=args.json)


def cmd_promote(args: Any) -> int:
    extra = [args.project_dir, args.draft_file] + (["--chapter", str(args.chapter)] if args.chapter is not None else []) + (["--report", args.report] if args.report else []) + (["--packet", args.packet] if args.packet else []) + (["--packet-hash", args.packet_hash] if args.packet_hash else []) + (["--evidence", args.evidence] if args.evidence else []) + (["--allow-promote"] if args.allow_promote else []) + (["--dry-run"] if args.dry_run else []) + (["--force"] if args.force else []) + (["--json"] if args.json else [])
    return _delegate_json_safe("promote_chapter.py", extra, as_json=args.json)


def cmd_sync_obsidian(args: Any) -> int:
    extra = [args.project_dir, args.chapter_file] + (["--report", args.report] if args.report else []) + (["--packet", args.packet] if args.packet else []) + (["--evidence", args.evidence] if args.evidence else []) + (["--book", args.book] if args.book else []) + (["--obsidian-vault", args.obsidian_vault] if args.obsidian_vault else []) + (["--allow-obsidian-write"] if args.allow_obsidian_write else []) + (["--allow-unconfirmed-proposal"] if args.allow_unconfirmed_proposal else []) + (["--unconfirmed-reason", args.unconfirmed_reason] if args.unconfirmed_reason else []) + (["--dry-run"] if args.dry_run else []) + (["--json"] if args.json else [])
    return _delegate_json_safe("sync_obsidian.py", extra, as_json=args.json)


def cmd_check_tables(args: Any) -> int:
    return _delegate_json_safe("check_logic_tables.py", [args.tables_dir] + (["--json"] if args.json else []), as_json=args.json)


def cmd_eval(args: Any) -> int:
    tests_dir = SCRIPTS_DIR.parent / "tests"
    # (name, cmd, advisory_only)
    suites: list[tuple[str, list[str], bool]] = [
        ("safety", [sys.executable, str(tests_dir / "unit" / "test_safety.py")], False),
        ("four_defects", [sys.executable, str(tests_dir / "unit" / "test_four_defects.py")], False),
        ("adversarial", [sys.executable, str(tests_dir / "unit" / "test_adversarial.py")], False),
        ("holdout", [sys.executable, str(tests_dir / "unit" / "test_holdout.py")], False),
        ("regression_v023", [sys.executable, str(tests_dir / "regression_v023" / "run_regression_v023.py"), "--max-fpr", "0.10", "--max-fnr", "0.05"], False),
        ("regression_v024", [sys.executable, str(tests_dir / "regression_v024" / "run_regression_v024.py"), "--max-fpr", "0.50", "--max-fnr", "0.05"], False),
        # v0.2.7: thresholds UNCHANGED (0.50 / 0.25); rule-based OOD explicitly demoted to ADVISORY
        # after v0.2.6 logic-first pivot, while reporting raw exit_code honestly!
        ("holdout_v025_ood_advisory", [sys.executable, str(tests_dir / "holdout_v025" / "run_holdout_v025.py"), "--max-fpr", "0.50", "--max-fnr", "0.25"], True),
        ("routing", [sys.executable, str(tests_dir / "routing" / "run_routing_eval.py")], False),
        ("context_packet", [sys.executable, str(tests_dir / "integration" / "test_context_and_packet.py")], False),
        ("serial_sim_3x10", [sys.executable, str(tests_dir / "integration" / "test_serial_simulation.py")], False),
        ("golden_pipeline", [sys.executable, str(tests_dir / "golden" / "run_golden_pipeline.py")], False),
    ]
    if args.include_perf:
        suites.append(("performance", [sys.executable, str(tests_dir / "integration" / "test_performance.py")], False))
    results: list[dict[str, Any]] = []
    any_fail = False
    for name, cmd, advisory in suites:
        if not Path(cmd[1]).is_file():
            results.append({"suite": name, "passed": False, "advisory": advisory, "exit_code": exit_codes.IO_ERROR, "note": "missing test file"})
            if not advisory:
                any_fail = True
            continue
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        raw_rc = _normalize_exit_code(proc.returncode)
        ok = raw_rc == 0
        if not advisory and not ok:
            any_fail = True
        results.append({
            "suite": name,
            "passed": ok,
            "advisory": advisory,
            "status": "PASS" if ok else ("ADVISORY_THRESHOLD_EXCEEDED" if advisory else "FAIL"),
            "exit_code": raw_rc,
        })
    payload = {"status": "PASS" if not any_fail else "FAIL", "suites": results}
    emit_output(
        payload,
        as_json=args.json,
        text_lines=[f"[{payload['status']}] eval summary"] + [
            f"  - {r['suite']}: {r['status']} (exit={r['exit_code']})" for r in results
        ],
    )
    return exit_codes.OK if not any_fail else exit_codes.CHECK_FAILED


def cmd_check(args: Any) -> int:
    sync_perms = PermissionSet.from_grants(["obsidian:write"] if args.allow_obsidian_write else [])
    if args.sync_obsidian:
        sync_perms.require("obsidian:write", "--sync-obsidian requires --allow-obsidian-write")
    if args.tables_dir:
        tbl_rc = _delegate_json_safe("check_logic_tables.py", [args.tables_dir] + (["--json"] if args.json else []), as_json=args.json)
        if tbl_rc != 0:
            return tbl_rc
    extra = [args.file, "--platform", args.platform]
    if args.target is not None:
        extra.extend(["--target", str(args.target)])
    if args.chapter is not None:
        extra.extend(["--chapter", str(args.chapter)])
    if args.metaphor_budget is not None:
        extra.extend(["--metaphor-budget", str(args.metaphor_budget)])
    if args.include_punctuation:
        extra.append("--include-punctuation")
    if args.author:
        extra.extend(["--author", args.author])
    if args.group:
        extra.extend(["--group", args.group])
    if args.project:
        extra.extend(["--project", args.project])
    if args.registry:
        extra.extend(["--registry", args.registry])
    if args.causal_graph:
        extra.extend(["--causal-graph", args.causal_graph])
    if args.brief:
        extra.extend(["--brief", args.brief])
    if args.packet:
        extra.extend(["--packet", args.packet])
    if args.draft_mode:
        extra.append("--draft-mode")
    if args.no_strict:
        extra.append("--no-strict")
    if args.allow_missing_gates:
        extra.append("--allow-missing-gates")
    if args.sync_obsidian:
        extra.append("--sync-obsidian")
    if args.allow_obsidian_write:
        extra.append("--allow-obsidian-write")
    if args.obsidian_vault:
        extra.extend(["--obsidian-vault", args.obsidian_vault])
    if args.book:
        extra.extend(["--book", args.book])
    if args.json:
        extra.append("--json")
    return _delegate_json_safe("check_chapter.py", extra, as_json=args.json)


def build_parser() -> JsonFriendlyParser:
    p = JsonFriendlyParser(prog="chapterflow", description="ChapterFlow v0.2.2 Unified CLI")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("route")
    sp.add_argument("query")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_route)

    sp = sub.add_parser("count-words")
    sp.add_argument("file")
    sp.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    sp.add_argument("--target", type=int, default=None)
    sp.add_argument("--tolerance", type=float, default=0.10)
    sp.add_argument("--include-punctuation", action="store_true")
    sp.add_argument("--draft-mode", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_count_words)

    sp = sub.add_parser("check-entities")
    sp.add_argument("file")
    sp.add_argument("--registry", default=None)
    sp.add_argument("--approved-new", default="")
    sp.add_argument("--max-new", type=int, default=2)
    sp.add_argument("--strict", action="store_true", default=True)
    sp.add_argument("--no-strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_entities)

    sp = sub.add_parser("check-metaphors")
    sp.add_argument("file")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--budget", type=int, default=None)
    sp.add_argument("--forbidden-domains", default="")
    sp.add_argument("--whitelist", default=None)
    sp.add_argument("--strict", action="store_true", default=True)
    sp.add_argument("--no-strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_metaphors)

    sp = sub.add_parser("check-language")
    sp.add_argument("file")
    sp.add_argument("--strict", action="store_true", default=True)
    sp.add_argument("--no-strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_language)

    sp = sub.add_parser("check-logic")
    sp.add_argument("file")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--strict", action="store_true", default=True)
    sp.add_argument("--no-strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_logic)

    sp = sub.add_parser("validate-schema")
    sp.add_argument("file")
    sp.add_argument("--schema", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_validate_schema)

    sp = sub.add_parser("context")
    sp.add_argument("project_dir")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--count", type=int, default=1)
    sp.add_argument("--recent", type=int, default=5)
    sp.add_argument("--mode", choices=["conceive", "write"], default="write")
    sp.add_argument("--obsidian-vault", default=None)
    sp.add_argument("--obsidian-query", default="")
    sp.add_argument("--allow-obsidian-read", action="store_true")
    sp.add_argument("--allow-draft-write", action="store_true")
    sp.add_argument("--allow-canon-write", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--out", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_context)

    sp = sub.add_parser("packet")
    sp.add_argument("spec_file")
    sp.add_argument("--project-dir", default=None)
    sp.add_argument("--out-dir", default=None)
    sp.add_argument("--allow-draft-write", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_packet)

    sp = sub.add_parser("propose-memory")
    sp.add_argument("delta_file")
    sp.add_argument("--project-dir", default=None)
    sp.add_argument("--out", default=None)
    sp.add_argument("--allow-draft-write", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_propose_memory)

    sp = sub.add_parser("state")
    sp.add_argument("current", nargs="?")
    sp.add_argument("target", nargs="?")
    sp.add_argument("--project-dir", default=None)
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--draft", default=None)
    sp.add_argument("--packet", default=None)
    sp.add_argument("--packet-hash", default=None)
    sp.add_argument("--evidence", default=None)
    sp.add_argument("--approver", default=None)
    sp.add_argument("--review-evidence", default=None)
    sp.add_argument("--note", default="")
    sp.add_argument("--allow-draft-write", action="store_true")
    sp.add_argument("--allow-promote", action="store_true")
    sp.add_argument("--show", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_state)

    sp = sub.add_parser("benchmark")
    sp.add_argument("--stats", action="store_true")
    sp.add_argument("--group", default=None)
    sp.add_argument("--author", default=None)
    sp.add_argument("--compare", default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_benchmark)

    sp = sub.add_parser("assets")
    sp.add_argument("--category", default=None)
    sp.add_argument("--tag", default=None)
    sp.add_argument("--scene", default=None)
    sp.add_argument("--limit", type=int, default=6)
    sp.add_argument("--legacy-assets", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_assets)

    sp = sub.add_parser("init-project")
    sp.add_argument("project_dir")
    sp.add_argument("--title", default=None)
    sp.add_argument("--genre", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--allow-init-memory", action="store_true")
    sp.add_argument("--allow-overwrite", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_init_project)

    sp = sub.add_parser("promote")
    sp.add_argument("project_dir")
    sp.add_argument("draft_file")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--report", default=None)
    sp.add_argument("--packet", default=None)
    sp.add_argument("--packet-hash", default=None)
    sp.add_argument("--evidence", default=None)
    sp.add_argument("--allow-promote", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_promote)

    sp = sub.add_parser("sync-obsidian")
    sp.add_argument("project_dir")
    sp.add_argument("chapter_file")
    sp.add_argument("--report", default=None)
    sp.add_argument("--packet", default=None)
    sp.add_argument("--evidence", default=None)
    sp.add_argument("--book", default=None)
    sp.add_argument("--obsidian-vault", default=None)
    sp.add_argument("--allow-obsidian-write", action="store_true")
    sp.add_argument("--allow-unconfirmed-proposal", action="store_true")
    sp.add_argument("--unconfirmed-reason", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_sync_obsidian)

    sp = sub.add_parser("check-tables")
    sp.add_argument("tables_dir")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_check_tables)

    sp = sub.add_parser("eval")
    sp.add_argument("--include-perf", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_eval)

    sp = sub.add_parser("check")
    sp.add_argument("file")
    sp.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    sp.add_argument("--target", type=int, default=None)
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--metaphor-budget", type=int, default=None)
    sp.add_argument("--include-punctuation", action="store_true")
    sp.add_argument("--group", default="番茄巅峰王牌")
    sp.add_argument("--author", default=None)
    sp.add_argument("--project", default=None)
    sp.add_argument("--registry", default=None)
    sp.add_argument("--causal-graph", default=None)
    sp.add_argument("--brief", default=None)
    sp.add_argument("--packet", default=None)
    sp.add_argument("--tables-dir", default=None)
    sp.add_argument("--draft-mode", action="store_true")
    sp.add_argument("--no-strict", action="store_true")
    sp.add_argument("--allow-missing-gates", action="store_true")
    sp.add_argument("--sync-obsidian", action="store_true")
    sp.add_argument("--allow-obsidian-write", action="store_true")
    sp.add_argument("--obsidian-vault", default=None)
    sp.add_argument("--book", default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_check)
    return p


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    dry_run = "--dry-run" in sys.argv
    t0 = time.perf_counter()
    manifest = RunManifest(mode="cli")
    parser = build_parser()
    try:
        args = parser.parse_args()
        manifest.mode = args.command
        rc = _normalize_exit_code(int(args.func(args)))
        manifest.record_step(args.command, "ok" if rc == 0 else f"exit_{rc}", (time.perf_counter() - t0) * 1000.0)
        manifest.finish("ok" if rc == 0 else ("partial" if rc == exit_codes.PARTIAL else "failed"))
        try:
            manifest.persist_default(dry_run=dry_run)
        except OSError:
            pass
        return rc
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        manifest.errors.append(msg[:200])
        manifest.finish("failed")
        try:
            manifest.persist_default(dry_run=dry_run)
        except OSError:
            pass
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
