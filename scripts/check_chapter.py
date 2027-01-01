#!/usr/bin/env python3
"""ChapterFlow v0.2 ordered chapter gate runner.

Gate order (fixed by v0.2 policy):
  1. Logic (causal graph JSON, if provided via --causal-graph)
  2. Entity governance & naming drift
  3. Language integrity (omissions, fragments, punctuation pairing/mix, typos)
  4. Metaphor budget & mixed source domains
  5. Prose purity & AI-slop lint (incl. imagery repeat advisory)
  6. Style fingerprint benchmark (non-blocking unless --strict)
  7. Word count (runs AFTER logic & language integrity; supports --draft-mode +15% headroom)
"""

from __future__ import annotations

import argparse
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
from lib.atomic_io import reject_symlink_path  # noqa: E402
from lib.config import load_defaults  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities, format_entity_report, load_registry  # noqa: E402
from lib.language_integrity import audit_language_integrity, format_language_report  # noqa: E402
from lib.logic_check import check_causal_graph_file, format_logic_report  # noqa: E402
from lib.metaphors import audit_metaphors, format_metaphor_report  # noqa: E402
from lib.reporting import emit_error, map_exception_to_exit_code  # noqa: E402


def _run_subprocess(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def main() -> int:
    configure_utf8_io()
    t0 = time.perf_counter()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.2 有序综合质检门禁")
    parser.add_argument("file")
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    parser.add_argument("--target", type=int, default=None)
    parser.add_argument("--tolerance", type=float, default=0.10)
    parser.add_argument("--include-punctuation", action="store_true")
    parser.add_argument("--draft-mode", action="store_true", help="初稿模式允许 +15% 字数缓冲")
    parser.add_argument("--group", default="番茄巅峰王牌")
    parser.add_argument("--author", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--registry", default=None)
    parser.add_argument("--causal-graph", default=None)
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--metaphor-budget", type=int, default=2)
    parser.add_argument("--no-memory", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--sync-obsidian", action="store_true")
    parser.add_argument("--allow-obsidian-write", action="store_true")
    parser.add_argument("--book", default=None)
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    try:
        target_file = Path(args.file)
        reject_symlink_path(target_file)
        prose_text = read_text_strict(target_file)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=args.json)

    cfg = load_defaults()
    p_cfg = cfg["platforms"][args.platform]
    target_words = args.target if args.target is not None else (
        p_cfg["target_platform_chars"] if args.include_punctuation else p_cfg["target_pure_words"]
    )
    py = sys.executable

    stages: list[dict[str, Any]] = []
    any_failed = False

    # 1. Logic gate (causal graph JSON if provided)
    logic_res = None
    if args.causal_graph:
        try:
            logic_res = check_causal_graph_file(Path(args.causal_graph), target_chapter=args.chapter)
            logic_failed = logic_res["blocking_count"] > 0 or (args.strict and logic_res["review_required_count"] > 0)
            stages.append({"stage": "1_logic", "status": logic_res["status"], "failed": logic_failed, "report": logic_res})
            any_failed = any_failed or logic_failed
        except Exception as exc:
            code, msg = map_exception_to_exit_code(exc)
            return emit_error(code, msg, as_json=args.json)

    # 2. Entity governance
    reg_data = None
    if args.registry:
        reg_data = load_registry(Path(args.registry))
    elif args.project and (Path(args.project) / "memory" / "entity_registry.json").is_file():
        reg_data = load_registry(Path(args.project) / "memory" / "entity_registry.json")
    ent_res = audit_entities(prose_text, registry=reg_data)
    ent_failed = ent_res["blocking_count"] > 0 or (args.strict and ent_res["review_required_count"] > 0)
    stages.append({"stage": "2_entities", "status": ent_res["status"], "failed": ent_failed, "report": ent_res})
    any_failed = any_failed or ent_failed

    # 3. Language integrity
    lang_res = audit_language_integrity(prose_text)
    lang_failed = lang_res["deterministic_count"] > 0 or (args.strict and lang_res["semantic_candidate_count"] > 0)
    stages.append({"stage": "3_language", "status": lang_res["status"], "failed": lang_failed, "report": lang_res})
    any_failed = any_failed or lang_failed

    # 4. Metaphor budget
    meta_res = audit_metaphors(prose_text, max_per_2000_words=args.metaphor_budget)
    meta_failed = args.strict and meta_res["warnings_count"] > 0
    stages.append({"stage": "4_metaphors", "status": meta_res["status"], "failed": meta_failed, "report": meta_res})
    any_failed = any_failed or meta_failed

    # 5. Purity & AI-slop lint (skip duplicate quality gates since stages 2-4 ran explicitly)
    lint_cmd = [py, str(SCRIPTS_DIR / "lint_prose.py"), str(target_file), "--platform", args.platform, "--no-quality-gates", "--json"]
    if args.author:
        lint_cmd.extend(["--author", args.author])
    if args.project:
        lint_cmd.extend(["--project", args.project])
    if args.no_memory:
        lint_cmd.append("--no-memory")
    if args.strict:
        lint_cmd.append("--strict")
    rc_lint, out_lint, err_lint = _run_subprocess(lint_cmd)
    lint_failed = rc_lint != 0
    stages.append({"stage": "5_lint", "exit_code": rc_lint, "failed": lint_failed, "stdout": out_lint[:1500], "stderr": err_lint[:500]})
    any_failed = any_failed or lint_failed

    # 6. Style fingerprint benchmark
    bench_cmd = [py, str(SCRIPTS_DIR / "query_benchmarks.py"), "--compare", str(target_file), "--platform", args.platform]
    bench_cmd.extend(["--author", args.author] if args.author else ["--group", args.group])
    if args.strict:
        bench_cmd.append("--strict")
    rc_bench, out_bench, err_bench = _run_subprocess(bench_cmd)
    bench_failed = rc_bench != 0
    stages.append({"stage": "6_benchmark", "exit_code": rc_bench, "failed": bench_failed, "stdout": out_bench[:1500], "stderr": err_bench[:500]})
    any_failed = any_failed or bench_failed

    # 7. Word count (deliberately runs LAST after logic & language integrity!)
    words_cmd = [py, str(SCRIPTS_DIR / "count_words.py"), str(target_file), "--target", str(target_words), "--json"]
    if args.include_punctuation:
        words_cmd.append("--include-punctuation")
    if args.draft_mode:
        words_cmd.append("--draft-mode")
    if abs(args.tolerance - 0.10) > 1e-9 and not args.draft_mode:
        words_cmd.extend([
            "--min", str(max(1, int(round(target_words * (1.0 - args.tolerance))))),
            "--max", str(int(round(target_words * (1.0 + args.tolerance)))),
        ])
    rc_words, out_words, err_words = _run_subprocess(words_cmd)
    words_failed = rc_words != 0
    stages.append({"stage": "7_words", "exit_code": rc_words, "failed": words_failed, "stdout": out_words[:1000], "stderr": err_words[:500]})
    any_failed = any_failed or words_failed

    sync_info = None
    overall_code = exit_codes.CHECK_FAILED if any_failed else exit_codes.OK

    # Only sync Obsidian when ALL gates pass AND explicit permission + vault were supplied; propagate failure exit code!
    if args.sync_obsidian and not any_failed:
        proj_root = Path(args.project).resolve() if args.project else (
            target_file.resolve().parent.parent if target_file.resolve().parent.name in {"drafts", "chapters"} else target_file.resolve().parent
        )
        sync_cmd = [py, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj_root), str(target_file.resolve()), "--json"]
        if args.book:
            sync_cmd.extend(["--book", args.book])
        if args.obsidian_vault:
            sync_cmd.extend(["--obsidian-vault", args.obsidian_vault])
        if args.allow_obsidian_write:
            sync_cmd.append("--allow-obsidian-write")
        rc_sync, out_sync, err_sync = _run_subprocess(sync_cmd)
        sync_info = {"exit_code": rc_sync, "stdout": out_sync[:1000], "stderr": err_sync[:500]}
        if rc_sync != 0:
            overall_code = rc_sync

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload = {
        "status": "PASS" if overall_code == 0 else "NEEDS_FIX",
        "exit_code": overall_code,
        "elapsed_ms": elapsed_ms,
        "gate_order": [s["stage"] for s in stages],
        "stages": stages,
        "sync_obsidian": sync_info,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"=== ChapterFlow v0.2 有序综合门禁 ({elapsed_ms}ms) ===")
        if logic_res is not None:
            for ln in format_logic_report(logic_res):
                print(ln)
        for ln in format_entity_report(ent_res):
            print(ln)
        for ln in format_language_report(lang_res):
            print(ln)
        for ln in format_metaphor_report(meta_res):
            print(ln)
        print(f"[5_lint] exit={rc_lint}")
        if out_lint:
            try:
                ldata = json.loads(out_lint)
                print(f"  status={ldata.get('status')} blocking={ldata.get('blocking_count')} review={ldata.get('review_required_count')} hints={ldata.get('advisory_count')}")
            except json.JSONDecodeError:
                print(out_lint)
        print(f"[6_benchmark] exit={rc_bench}")
        if out_bench:
            print(out_bench)
        print(f"[7_words] exit={rc_words}")
        if out_words:
            print(out_words)
        if sync_info is not None:
            print(f"[sync_obsidian] exit={sync_info['exit_code']}")
        print(f"=== 结论: {payload['status']} (exit={overall_code}) ===")
    return overall_code


if __name__ == "__main__":
    sys.exit(main())
