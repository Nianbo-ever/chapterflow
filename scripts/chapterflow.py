#!/usr/bin/env python3
"""ChapterFlow v0.2 Unified CLI.

All subcommands support text and --json output and return standardized exit codes:
  0 OK | 1 CHECK_FAILED | 2 BAD_ARGS | 3 IO_ERROR | 4 PERMISSION_DENIED | 5 PARTIAL | 10 INTERNAL_ERROR
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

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
from lib.reporting import emit_error, emit_output, map_exception_to_exit_code  # noqa: E402
from lib.router import parse_request  # noqa: E402
from lib.schema_validator import load_and_validate_file, validate_instance  # noqa: E402
from lib.state import transition_state  # noqa: E402
from lib.writer_packet import build_writer_packet, render_writer_packet_markdown  # noqa: E402


def cmd_route(args: argparse.Namespace) -> int:
    res = parse_request(args.query)
    lines = [
        f"should_trigger={res['should_trigger']} | skill={res['selected_skill']} | mode={res['mode']}",
        f"reason={res['reason']}",
    ]
    if res["permissions"]:
        lines.append(f"permissions={', '.join(res['permissions'])}")
    emit_output(res, as_json=args.json, text_lines=lines)
    return exit_codes.OK


def cmd_count_words(args: argparse.Namespace) -> int:
    cfg = load_defaults()
    p_cfg = cfg["platforms"][args.platform]
    target = args.target if args.target is not None else (
        p_cfg["target_platform_chars"] if args.include_punctuation else p_cfg["target_pure_words"]
    )
    if target <= 0:
        raise ValueError("target must be a positive integer")
    text = read_text_strict(Path(args.file))
    stats = count_prose(text, include_punctuation=args.include_punctuation)
    total = stats["total_words"]
    tol = max(100, int(round(target * args.tolerance)))
    headroom_max = int(round(target * (1.0 + p_cfg.get("draft_headroom_ratio", 0.15))))
    min_w = max(1, target - tol)
    max_w = headroom_max if args.draft_mode else (target + tol)
    status = "PASS"
    code = exit_codes.OK
    if total < min_w:
        status, code = "TOO_SHORT", exit_codes.CHECK_FAILED
    elif total > max_w:
        status, code = "TOO_LONG", exit_codes.CHECK_FAILED
    payload = {
        "status": status,
        "platform": args.platform,
        "draft_mode": args.draft_mode,
        "target": target,
        "min": min_w,
        "max": max_w,
        "delta_from_target": total - target,
        **stats,
    }
    emit_output(
        payload,
        as_json=args.json,
        text_lines=[f"[{status}] words={total} (pure={stats['pure_words']}, platform={stats['platform_chars_with_punct']}) target={target} range=[{min_w},{max_w}] paras={stats['paragraph_count']} >200w={stats['long_paragraphs_over_200']}"],
    )
    return code


def cmd_entities(args: argparse.Namespace) -> int:
    text = read_text_strict(Path(args.file))
    registry = load_registry(Path(args.registry)) if args.registry else None
    approved = [x.strip() for x in (args.approved_new or "").split(",") if x.strip()]
    report = audit_entities(
        text,
        registry=registry,
        approved_new_names=approved,
        max_new_named=args.max_new,
    )
    emit_output(report, as_json=args.json, text_lines=format_entity_report(report))
    if report["blocking_count"] > 0:
        return exit_codes.CHECK_FAILED
    if args.strict and report["review_required_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_metaphors(args: argparse.Namespace) -> int:
    text = read_text_strict(Path(args.file))
    wl = None
    if args.whitelist:
        wl = json.loads(read_text_strict(Path(args.whitelist)))
    report = audit_metaphors(
        text,
        max_per_2000_words=args.budget,
        whitelist=wl,
    )
    emit_output(report, as_json=args.json, text_lines=format_metaphor_report(report))
    if args.strict and report["warnings_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_language(args: argparse.Namespace) -> int:
    text = read_text_strict(Path(args.file))
    report = audit_language_integrity(text)
    emit_output(report, as_json=args.json, text_lines=format_language_report(report))
    if report["deterministic_count"] > 0:
        return exit_codes.CHECK_FAILED
    if args.strict and report["semantic_candidate_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_logic(args: argparse.Namespace) -> int:
    report = check_causal_graph_file(Path(args.file), target_chapter=args.chapter)
    emit_output(report, as_json=args.json, text_lines=format_logic_report(report))
    if report["blocking_count"] > 0:
        return exit_codes.CHECK_FAILED
    if args.strict and report["review_required_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


def cmd_validate_schema(args: argparse.Namespace) -> int:
    schema_path = Path(args.schema)
    if not schema_path.is_file() and (SCHEMAS_DIR / args.schema).is_file():
        schema_path = SCHEMAS_DIR / args.schema
    errors = load_and_validate_file(Path(args.file), schema_path)
    payload = {"status": "PASS" if not errors else "FAIL", "error_count": len(errors), "errors": errors}
    emit_output(
        payload,
        as_json=args.json,
        text_lines=[f"[{payload['status']}] errors={len(errors)}"] + [f"  - {e}" for e in errors],
    )
    return exit_codes.OK if not errors else exit_codes.CHECK_FAILED


def cmd_context(args: argparse.Namespace) -> int:
    extra_scopes = ["context:obsidian:read"] if args.allow_obsidian_read else []
    perms = PermissionSet.from_grants(extra_scopes)
    root = Path(args.project_dir).resolve()
    queries = [q.strip() for q in (args.obsidian_query or "").split(",") if q.strip()]
    pkt = build_context(
        root,
        target_chapter=args.chapter,
        count=args.count,
        recent_k=args.recent,
        permissions=perms,
        explicit_obsidian_vault=args.obsidian_vault,
        obsidian_queries=queries,
        dry_run=args.dry_run,
    )
    if args.out:
        content = json.dumps(pkt, ensure_ascii=False, indent=2) + "\n" if args.json else render_context_markdown(pkt)
        wres = write_context_output(args.out, root, content, dry_run=args.dry_run)
        pkt["output_write"] = wres
    if args.json:
        emit_output(pkt, as_json=True)
    else:
        print(render_context_markdown(pkt))
    return exit_codes.OK


def cmd_state(args: argparse.Namespace) -> int:
    nxt = transition_state(args.current, args.target)
    payload = {"status": "OK", "from": args.current, "to": nxt}
    emit_output(payload, as_json=args.json, text_lines=[f"[OK] {args.current} -> {nxt}"])
    return exit_codes.OK


def cmd_packet(args: argparse.Namespace) -> int:
    """Build canonical Writer Packet JSON + Markdown from a single JSON spec file."""
    spec = json.loads(read_text_strict(Path(args.spec_file)))
    if not isinstance(spec, dict):
        raise ValueError("writer packet spec must be a JSON object")
    extra_keys = {k: spec[k] for k in spec if k in {
        "unselected_plans", "alternative_plans", "review_checklist",
        "raw_obsidian_notes", "raw_notes", "future_facts", "example_quotes", "audit_findings",
    }}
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
        extra_check_payload=extra_keys or None,
    )
    md = render_writer_packet_markdown(pkt)
    written = []
    if args.out_dir:
        base_dir = Path(args.base_dir).resolve() if args.base_dir else Path(args.out_dir).resolve()
        out_dir = ensure_within_base(Path(args.out_dir), base_dir, reject_symlinks=True)
        j_path = ensure_within_base(out_dir / f"ch{pkt['chapter_number']:02d}_writer_packet.json", base_dir, reject_symlinks=True)
        m_path = ensure_within_base(out_dir / f"ch{pkt['chapter_number']:02d}_writer_packet.md", base_dir, reject_symlinks=True)
        written.append(atomic_write_text(j_path, json.dumps(pkt, ensure_ascii=False, indent=2) + "\n", base_dir=base_dir, dry_run=args.dry_run))
        written.append(atomic_write_text(m_path, md, base_dir=base_dir, dry_run=args.dry_run))
    if args.json:
        emit_output({"status": "OK", "packet": pkt, "written": written}, as_json=True)
    else:
        print(md, end="")
    return exit_codes.OK


def cmd_delegate_script(script_name: str, extra_args: list[str]) -> int:
    import subprocess
    cmd = [sys.executable, str(SCRIPTS_DIR / script_name), *extra_args]
    proc = subprocess.run(cmd, encoding="utf-8", errors="replace")
    return proc.returncode


def cmd_benchmark(args: argparse.Namespace) -> int:
    extra = []
    if args.stats:
        extra.append("--stats")
    if args.group:
        extra.extend(["--group", args.group])
    if args.author:
        extra.extend(["--author", args.author])
    if args.compare:
        extra.extend(["--compare", args.compare])
    if args.json:
        extra.append("--json")
    return cmd_delegate_script("query_benchmarks.py", extra)


def cmd_assets(args: argparse.Namespace) -> int:
    extra = ["--assets", "--limit", str(args.limit)]
    if args.category:
        extra.extend(["--category", args.category])
    if args.tag:
        extra.extend(["--tag", args.tag])
    if args.scene:
        extra.extend(["--scene", args.scene])
    if args.legacy_assets:
        extra.append("--legacy-assets")
    if args.json:
        extra.append("--json")
    return cmd_delegate_script("query_benchmarks.py", extra)


def cmd_init_project(args: argparse.Namespace) -> int:
    extra = [args.project_dir]
    if args.title:
        extra.extend(["--title", args.title])
    if args.genre:
        extra.extend(["--genre", args.genre])
    if args.dry_run:
        extra.append("--dry-run")
    if args.force:
        extra.append("--force")
    if args.json:
        extra.append("--json")
    return cmd_delegate_script("init_memory.py", extra)


def cmd_propose_memory(args: argparse.Namespace) -> int:
    """Validate and optionally write an UNCONFIRMED state-delta proposal JSON into drafts/."""
    data = json.loads(read_text_strict(Path(args.delta_file)))
    schema = json.loads(read_text_strict(SCHEMAS_DIR / "state-delta.schema.json"))
    errs = validate_instance(data, schema)
    if errs:
        emit_output({"status": "FAIL", "errors": errs}, as_json=args.json, text_lines=["[FAIL] state-delta 校验失败"] + [f"  - {e}" for e in errs])
        return exit_codes.CHECK_FAILED
    if data.get("proposal_status") != "proposed":
        raise ValueError("propose-memory only accepts proposal_status='proposed' (drafts cannot enter Canon directly)")
    written = None
    if args.out:
        root = Path(args.project_dir).resolve() if args.project_dir else Path(args.delta_file).resolve().parent
        target = ensure_within_base(Path(args.out), root, reject_symlinks=True)
        written = atomic_write_text(target, json.dumps(data, ensure_ascii=False, indent=2) + "\n", base_dir=root, dry_run=args.dry_run)
    emit_output(
        {"status": "PROPOSED", "chapter": data["chapter_number"], "written": written},
        as_json=args.json,
        text_lines=[f"[PROPOSED] 第 {data['chapter_number']} 章 state-delta 校验通过（未写入 Canon）"],
    )
    return exit_codes.OK


def cmd_promote(args: argparse.Namespace) -> int:
    extra = [args.project_dir, args.draft_file]
    if args.chapter is not None:
        extra.extend(["--chapter", str(args.chapter)])
    if args.allow_promote:
        extra.append("--allow-promote")
    if args.dry_run:
        extra.append("--dry-run")
    if args.force:
        extra.append("--force")
    if args.json:
        extra.append("--json")
    return cmd_delegate_script("promote_chapter.py", extra)


def cmd_sync_obsidian(args: argparse.Namespace) -> int:
    extra = [args.project_dir, args.chapter_file]
    if args.book:
        extra.extend(["--book", args.book])
    if args.obsidian_vault:
        extra.extend(["--obsidian-vault", args.obsidian_vault])
    if args.allow_obsidian_write:
        extra.append("--allow-obsidian-write")
    if args.is_approved:
        extra.append("--is-approved")
    if args.dry_run:
        extra.append("--dry-run")
    if args.json:
        extra.append("--json")
    return cmd_delegate_script("sync_obsidian.py", extra)


def cmd_eval(args: argparse.Namespace) -> int:
    """Run all automated evaluation suites and emit a summary report."""
    import subprocess
    tests_dir = SCRIPTS_DIR.parent / "tests"
    suites = [
        ("safety", [sys.executable, str(tests_dir / "unit" / "test_safety.py")]),
        ("four_defects", [sys.executable, str(tests_dir / "unit" / "test_four_defects.py")]),
        ("routing_120", [sys.executable, str(tests_dir / "routing" / "run_routing_eval.py")]),
        ("context_packet", [sys.executable, str(tests_dir / "integration" / "test_context_and_packet.py")]),
        ("serial_sim_3x10", [sys.executable, str(tests_dir / "integration" / "test_serial_simulation.py")]),
    ]
    if args.include_perf:
        suites.append(("performance", [sys.executable, str(tests_dir / "integration" / "test_performance.py")]))
    results = []
    any_fail = False
    for name, cmd in suites:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = proc.returncode == 0
        any_fail = any_fail or not ok
        results.append({"suite": name, "passed": ok, "exit_code": proc.returncode})
    payload = {"status": "PASS" if not any_fail else "FAIL", "suites": results}
    emit_output(
        payload,
        as_json=args.json,
        text_lines=[f"[{payload['status']}] eval summary"] + [f"  - {r['suite']}: {'PASS' if r['passed'] else 'FAIL'} (exit={r['exit_code']})" for r in results],
    )
    return exit_codes.OK if not any_fail else exit_codes.CHECK_FAILED


def cmd_check(args: argparse.Namespace) -> int:
    """Unified ordered gate: logic/entity -> language integrity -> metaphors -> lint -> word count."""
    import subprocess
    cmd = [sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), args.file, "--platform", args.platform]
    if args.target is not None:
        cmd.extend(["--target", str(args.target)])
    if args.include_punctuation:
        cmd.append("--include-punctuation")
    if args.author:
        cmd.extend(["--author", args.author])
    if args.group:
        cmd.extend(["--group", args.group])
    if args.registry:
        cmd.extend(["--registry", args.registry])
    if args.causal_graph:
        cmd.extend(["--causal-graph", args.causal_graph])
    if args.draft_mode:
        cmd.append("--draft-mode")
    if args.strict:
        cmd.append("--strict")
    if args.json:
        cmd.append("--json")
    proc = subprocess.run(cmd, encoding="utf-8", errors="replace")
    return proc.returncode


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="chapterflow", description="ChapterFlow v0.2 Unified CLI")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("route", help="Route request and emit structured task + permissions")
    sp.add_argument("query")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_route)

    sp = sub.add_parser("count-words", help="Count prose words with draft headroom option")
    sp.add_argument("file")
    sp.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    sp.add_argument("--target", type=int, default=None)
    sp.add_argument("--tolerance", type=float, default=0.10)
    sp.add_argument("--include-punctuation", action="store_true")
    sp.add_argument("--draft-mode", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_count_words)

    sp = sub.add_parser("check-entities", help="Run entity registry governance check")
    sp.add_argument("file")
    sp.add_argument("--registry", default=None)
    sp.add_argument("--approved-new", default="")
    sp.add_argument("--max-new", type=int, default=2)
    sp.add_argument("--strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_entities)

    sp = sub.add_parser("check-metaphors", help="Run metaphor budget and mixed-domain check")
    sp.add_argument("file")
    sp.add_argument("--budget", type=int, default=2)
    sp.add_argument("--whitelist", default=None)
    sp.add_argument("--strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_metaphors)

    sp = sub.add_parser("check-language", help="Run language integrity check")
    sp.add_argument("file")
    sp.add_argument("--strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_language)

    sp = sub.add_parser("check-logic", help="Validate scene causal graph JSON")
    sp.add_argument("file")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_logic)

    sp = sub.add_parser("validate-schema", help="Validate JSON instance against schema")
    sp.add_argument("file")
    sp.add_argument("--schema", required=True)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_validate_schema)

    sp = sub.add_parser("context", help="Build bounded, future-safe context packet")
    sp.add_argument("project_dir")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--count", type=int, default=1)
    sp.add_argument("--recent", type=int, default=5)
    sp.add_argument("--obsidian-vault", default=None)
    sp.add_argument("--obsidian-query", default="")
    sp.add_argument("--allow-obsidian-read", action="store_true")
    sp.add_argument("--out", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_context)

    sp = sub.add_parser("state", help="Validate chapter state machine transition")
    sp.add_argument("current")
    sp.add_argument("target")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_state)

    sp = sub.add_parser("packet", help="Build same-source Writer Packet JSON + Markdown")
    sp.add_argument("spec_file")
    sp.add_argument("--out-dir", default=None)
    sp.add_argument("--base-dir", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_packet)

    sp = sub.add_parser("benchmark", help="Query reconciled benchmark statistics")
    sp.add_argument("--stats", action="store_true")
    sp.add_argument("--group", default=None)
    sp.add_argument("--author", default=None)
    sp.add_argument("--compare", default=None)
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_benchmark)

    sp = sub.add_parser("assets", help="Query desensitized mechanism asset slices")
    sp.add_argument("--category", default=None)
    sp.add_argument("--tag", default=None)
    sp.add_argument("--scene", default=None)
    sp.add_argument("--limit", type=int, default=6)
    sp.add_argument("--legacy-assets", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_assets)

    sp = sub.add_parser("init-project", help="Initialize project directories and v0.2 templates")
    sp.add_argument("project_dir")
    sp.add_argument("--title", default=None)
    sp.add_argument("--genre", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_init_project)

    sp = sub.add_parser("propose-memory", help="Validate/write UNCONFIRMED state-delta proposal")
    sp.add_argument("delta_file")
    sp.add_argument("--project-dir", default=None)
    sp.add_argument("--out", default=None)
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_propose_memory)

    sp = sub.add_parser("promote", help="Promote approved draft (requires --allow-promote)")
    sp.add_argument("project_dir")
    sp.add_argument("draft_file")
    sp.add_argument("--chapter", type=int, default=None)
    sp.add_argument("--allow-promote", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--force", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_promote)

    sp = sub.add_parser("sync-obsidian", help="Sync verified block to Obsidian auto-asset zone")
    sp.add_argument("project_dir")
    sp.add_argument("chapter_file")
    sp.add_argument("--book", default=None)
    sp.add_argument("--obsidian-vault", default=None)
    sp.add_argument("--allow-obsidian-write", action="store_true")
    sp.add_argument("--is-approved", action="store_true")
    sp.add_argument("--dry-run", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_sync_obsidian)

    sp = sub.add_parser("eval", help="Run automated ChapterFlow evaluation suites")
    sp.add_argument("--include-perf", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_eval)

    sp = sub.add_parser("check", help="Run unified ordered chapter gates")
    sp.add_argument("file")
    sp.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    sp.add_argument("--target", type=int, default=None)
    sp.add_argument("--include-punctuation", action="store_true")
    sp.add_argument("--group", default="番茄巅峰王牌")
    sp.add_argument("--author", default=None)
    sp.add_argument("--registry", default=None)
    sp.add_argument("--causal-graph", default=None)
    sp.add_argument("--draft-mode", action="store_true")
    sp.add_argument("--strict", action="store_true")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_check)

    return p


def main() -> int:
    configure_utf8_io()
    parser = build_parser()
    try:
        args = parser.parse_args()
        return int(args.func(args))
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else exit_codes.BAD_ARGS
        return exit_codes.OK if code == 0 else exit_codes.BAD_ARGS
    except Exception as exc:
        as_json = "--json" in sys.argv
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
