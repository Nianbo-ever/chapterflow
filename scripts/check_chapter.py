#!/usr/bin/env python3
"""ChapterFlow v0.2.2 ordered strict chapter gate runner.

Key P0 upgrades:
- Default is STRICT (`--no-strict` disables strictness on REVIEW_REQUIRED items only).
- Validates ALL provided inputs (`causal_graph`, `entity_registry`, `brief`, `writer_packet`)
  against their JSON Schemas AND cross-file invariants (chapter numbers, causal_graph_ref,
  packet entities/scenes/edges, packet_hash). Empty objects, missing fields, unknown status,
  and schema_version drift FAIL loudly!
- Merges Brief and Packet entity/metaphor budgets by STRICT INTERSECTION (CLI --metaphor-budget
  can only tighten, NEVER relax Brief/Packet budgets).
- `--allow-missing-gates` returns PARTIAL (exit 5), NEVER exit 0 — status, exit_code, and JSON agree.
- Enforces PermissionSet on `--sync-obsidian`.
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
from lib.atomic_io import reject_symlink_path  # noqa: E402
from lib.config import load_defaults  # noqa: E402
from lib.consistency import merge_entity_budgets, merge_metaphor_budgets, validate_gate_inputs  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities, format_entity_report, load_registry  # noqa: E402
from lib.language_integrity import audit_language_integrity, format_language_report  # noqa: E402
from lib.logic_check import check_causal_graph, format_logic_report  # noqa: E402
from lib.metaphors import audit_metaphors, format_metaphor_report  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.reconcile import format_reconcile_report, reconcile_prose_with_graph  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, map_exception_to_exit_code  # noqa: E402


def _run_subprocess(cmd: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _load_json_object(path: Path, label: str) -> dict[str, Any]:
    reject_symlink_path(path)
    raw = read_text_strict(path)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"corrupt JSON in {label} ({path.name}): {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{label} root must be a JSON object: {path.name}")
    return data


def main() -> int:
    configure_utf8_io()
    t0 = time.perf_counter()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.2 默认严格有序综合质检门禁")
    parser.add_argument("file")
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    parser.add_argument("--target", type=int, default=None)
    parser.add_argument("--tolerance", type=float, default=0.10)
    parser.add_argument("--include-punctuation", action="store_true")
    parser.add_argument("--draft-mode", action="store_true")
    parser.add_argument("--group", default="番茄巅峰王牌")
    parser.add_argument("--author", default=None)
    parser.add_argument("--project", default=None)
    parser.add_argument("--registry", default=None)
    parser.add_argument("--causal-graph", default=None)
    parser.add_argument("--brief", default=None)
    parser.add_argument("--packet", default=None)
    parser.add_argument("--chapter", type=int, default=None)
    parser.add_argument("--metaphor-budget", type=int, default=None)
    parser.add_argument("--no-memory", action="store_true")
    parser.add_argument("--strict", action="store_true", default=True)
    parser.add_argument("--no-strict", action="store_true")
    parser.add_argument("--allow-missing-gates", action="store_true")
    parser.add_argument("--sync-obsidian", action="store_true")
    parser.add_argument("--allow-obsidian-write", action="store_true")
    parser.add_argument("--book", default=None)
    parser.add_argument("--obsidian-vault", default=None)
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        strict = not args.no_strict
        cfg = load_defaults()

        target_file = Path(args.file)
        reject_symlink_path(target_file)
        prose_text = read_text_strict(target_file)

        reg_path: Path | None = Path(args.registry) if args.registry else None
        if reg_path is None and args.project:
            cand = Path(args.project) / "memory" / "entity_registry.json"
            if cand.is_file():
                reg_path = cand
        cg_path: Path | None = Path(args.causal_graph) if args.causal_graph else None
        brief_path: Path | None = Path(args.brief) if args.brief else None
        packet_path: Path | None = Path(args.packet) if args.packet else None

        missing_gates: list[str] = []
        if cg_path is None:
            missing_gates.append("causal_graph (--causal-graph)")
        if reg_path is None:
            missing_gates.append("entity_registry (--registry)")
        if brief_path is None and packet_path is None:
            missing_gates.append("brief_or_packet (--brief or --packet)")

        if missing_gates and not args.allow_missing_gates:
            payload = {
                "status": "FAIL",
                "exit_code": exit_codes.CHECK_FAILED,
                "reason": "missing required gate inputs (strict default prohibits silently skipping logic/entity/brief gates)",
                "missing_gates": missing_gates,
                "incomplete_gates": missing_gates,
                "hint": "提供缺失的 --causal-graph / --registry / --brief（或诊断用 --allow-missing-gates，返回 PARTIAL=5）。",
            }
            if as_json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"[FAIL] 缺少必需门禁输入: {', '.join(missing_gates)}", file=sys.stderr)
            return exit_codes.CHECK_FAILED

        # Load & strictly validate ALL supplied JSON inputs against schemas + cross-file consistency!
        graph_data = _load_json_object(cg_path, "causal_graph") if cg_path else None
        reg_data = load_registry(reg_path) if reg_path else None
        brief_data = _load_json_object(brief_path, "brief") if brief_path else None
        packet_data = _load_json_object(packet_path, "writer_packet") if packet_path else None

        input_errors = validate_gate_inputs(
            prose_text=prose_text,
            cli_chapter=args.chapter,
            cg_path=cg_path,
            graph_data=graph_data,
            reg_data=reg_data,
            brief_data=brief_data,
            packet_data=packet_data,
        )
        if input_errors:
            payload = {
                "status": "FAIL",
                "exit_code": exit_codes.CHECK_FAILED,
                "reason": "input schema or cross-file consistency validation failed",
                "input_errors": input_errors,
                "incomplete_gates": missing_gates,
            }
            if as_json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("[FAIL] 输入 Schema / 跨文件一致性校验失败:", file=sys.stderr)
                for e in input_errors:
                    print(f"  - {e}", file=sys.stderr)
            return exit_codes.CHECK_FAILED

        # Strict intersection merge of Brief and Packet constraints (CLI can only tighten, NEVER relax!).
        ent_budget = merge_entity_budgets(
            brief_data,
            packet_data,
            int(cfg["entity_budget"]["max_new_named_per_chapter"]),
            int(cfg["entity_budget"]["max_new_major_per_chapter"]),
        )
        approved_new_names = ent_budget["approved_names"]
        max_new_total = ent_budget["max_total"]
        max_new_major = ent_budget["max_major"]

        mp = cfg["metaphor_policy"]
        met_budget = merge_metaphor_budgets(
            brief_data,
            packet_data,
            int(mp["max_explicit_per_2000_words"]),
            cli_override=args.metaphor_budget,
        )
        resolved_chapter = (
            args.chapter
            if args.chapter is not None
            else (
                (brief_data or {}).get("chapter_number")
                or (graph_data or {}).get("chapter_number")
                or (packet_data or {}).get("chapter_number")
            )
        )

        # Pre-check Obsidian sync permission via PermissionSet BEFORE executing stages.
        sync_perms = PermissionSet.from_grants(["obsidian:write"] if args.allow_obsidian_write else [])
        if args.sync_obsidian:
            sync_perms.require("obsidian:write", "--sync-obsidian requires --allow-obsidian-write")

        p_cfg = cfg["platforms"][args.platform]
        target_words = args.target if args.target is not None else (
            p_cfg["target_platform_chars"] if args.include_punctuation else p_cfg["target_pure_words"]
        )
        py = sys.executable
        stages: list[dict[str, Any]] = []
        any_failed = False

        # 1a. Logic gate.
        logic_res = None
        if graph_data is not None:
            logic_res = check_causal_graph(graph_data, target_chapter=resolved_chapter)
            logic_failed = logic_res["blocking_count"] > 0 or (strict and logic_res["review_required_count"] > 0)
            stages.append({"stage": "1_logic", "status": logic_res["status"], "failed": logic_failed, "report": logic_res})
            any_failed = any_failed or logic_failed
        else:
            stages.append({"stage": "1_logic", "status": "SKIPPED_DIAGNOSTIC", "failed": False})

        # 2. Entity governance.
        reg_names: set[str] = set()
        ent_res = None
        if reg_data is not None:
            for ent in reg_data.get("entities", []):
                if ent.get("status") == "approved" and ent.get("canonical_name"):
                    reg_names.add(str(ent["canonical_name"]))
            reg_names.update(approved_new_names)
            ent_res = audit_entities(
                prose_text,
                registry=reg_data,
                approved_new_names=approved_new_names,
                max_new_named=max_new_total,
                max_new_major=max_new_major,
                near_dup_distance=int(cfg["entity_budget"]["near_duplicate_edit_distance"]),
            )
            ent_failed = ent_res["blocking_count"] > 0 or (strict and ent_res["review_required_count"] > 0)
            stages.append({"stage": "2_entities", "status": ent_res["status"], "failed": ent_failed, "report": ent_res})
            any_failed = any_failed or ent_failed
        else:
            stages.append({"stage": "2_entities", "status": "SKIPPED_DIAGNOSTIC", "failed": False})

        # 1b. Prose ↔ Causal Graph reconciliation.
        reconcile_res = None
        if graph_data is not None:
            unreg_names = [c["name"] for c in (ent_res or {}).get("unregistered_candidates", []) if c["confidence"] >= 0.72]
            reconcile_res = reconcile_prose_with_graph(
                prose_text,
                graph_data,
                registry_names=reg_names,
                unregistered_entity_names=unreg_names,
            )
            rec_failed = reconcile_res["blocking_count"] > 0 or (strict and reconcile_res["candidate_count"] > 0)
            stages.append({"stage": "1b_reconcile", "status": reconcile_res["status"], "failed": rec_failed, "report": reconcile_res})
            any_failed = any_failed or rec_failed
        else:
            stages.append({"stage": "1b_reconcile", "status": "SKIPPED_DIAGNOSTIC", "failed": False})

        # 3. Language integrity (advisory pronoun risks do NOT block strict mode!).
        lang_res = audit_language_integrity(prose_text)
        lang_strict_sem = lang_res.get("strict_semantic_count", lang_res["semantic_candidate_count"])
        lang_failed = lang_res["deterministic_count"] > 0 or (strict and lang_strict_sem > 0)
        stages.append({"stage": "3_language", "status": lang_res["status"], "failed": lang_failed, "report": lang_res})
        any_failed = any_failed or lang_failed

        # 4. Metaphor budget (strict intersection + chapter-scoped whitelist).
        meta_res = audit_metaphors(
            prose_text,
            chapter_number=resolved_chapter,
            max_per_2000_words=met_budget["max_explicit"],
            max_per_1000_words=float(mp["max_per_1000_words"]),
            short_chapter_word_threshold=int(mp["short_chapter_word_threshold"]),
            short_chapter_max_explicit=int(mp["short_chapter_max_explicit"]),
            forbid_adjacent_paragraphs=bool(mp["forbid_adjacent_paragraphs"]),
            max_per_paragraph=int(mp["max_per_paragraph"]),
            forbidden_domains=met_budget["forbidden_domains"],
            whitelist=met_budget["whitelist"],
        )
        meta_failed = strict and meta_res["warnings_count"] > 0
        stages.append({"stage": "4_metaphors", "status": meta_res["status"], "failed": meta_failed, "report": meta_res})
        any_failed = any_failed or meta_failed

        # 5. Purity & AI-slop lint.
        lint_cmd = [py, str(SCRIPTS_DIR / "lint_prose.py"), str(target_file), "--platform", args.platform, "--no-quality-gates", "--json"]
        if args.author:
            lint_cmd.extend(["--author", args.author])
        if args.project:
            lint_cmd.extend(["--project", args.project])
        if args.no_memory:
            lint_cmd.append("--no-memory")
        if strict:
            lint_cmd.append("--strict")
        rc_lint, out_lint, err_lint = _run_subprocess(lint_cmd)
        lint_failed = rc_lint != 0
        stages.append({"stage": "5_lint", "exit_code": rc_lint, "failed": lint_failed, "stdout": out_lint[:1500], "stderr": err_lint[:500]})
        any_failed = any_failed or lint_failed

        # 6. Style fingerprint benchmark.
        bench_cmd = [py, str(SCRIPTS_DIR / "query_benchmarks.py"), "--compare", str(target_file), "--platform", args.platform, "--json"]
        bench_cmd.extend(["--author", args.author] if args.author else ["--group", args.group])
        if strict:
            bench_cmd.append("--strict")
        rc_bench, out_bench, err_bench = _run_subprocess(bench_cmd)
        bench_failed = rc_bench != 0
        stages.append({"stage": "6_benchmark", "exit_code": rc_bench, "failed": bench_failed, "stdout": out_bench[:1500], "stderr": err_bench[:500]})
        any_failed = any_failed or bench_failed

        # 7. Word count (LAST).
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
        if any_failed:
            overall_status = "NEEDS_FIX_INCOMPLETE" if missing_gates else "NEEDS_FIX"
            overall_code = exit_codes.CHECK_FAILED
        elif missing_gates:
            # P0.3: diagnostic missing gates MUST return PARTIAL (exit 5), NEVER exit 0!
            overall_status = "INCOMPLETE_DIAGNOSTIC"
            overall_code = exit_codes.PARTIAL
        else:
            overall_status = "PASS"
            overall_code = exit_codes.OK

        if args.sync_obsidian and not any_failed and not missing_gates:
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
                overall_status = "SYNC_FAILED"

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        payload = {
            "status": overall_status,
            "strict": strict,
            "chapter_number": resolved_chapter,
            "exit_code": overall_code,
            "exit_name": exit_codes.EXIT_CODE_NAMES.get(overall_code, "ERROR"),
            "elapsed_ms": elapsed_ms,
            "incomplete_gates": missing_gates,
            "merged_entity_budget": ent_budget,
            "merged_metaphor_budget": {"max_explicit": met_budget["max_explicit"], "forbidden_domains": met_budget["forbidden_domains"], "whitelist_count": len(met_budget["whitelist"])},
            "gate_order": [s["stage"] for s in stages],
            "stages": stages,
            "sync_obsidian": sync_info,
        }
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"=== ChapterFlow v0.2.2 门禁 ({elapsed_ms}ms | strict={strict} | ch={resolved_chapter}) ===")
            if missing_gates:
                print(f"[INCOMPLETE_DIAGNOSTIC / PARTIAL=5] 跳过门禁: {', '.join(missing_gates)}")
            if logic_res is not None:
                for ln in format_logic_report(logic_res):
                    print(ln)
            if reconcile_res is not None:
                for ln in format_reconcile_report(reconcile_res):
                    print(ln)
            if ent_res is not None:
                for ln in format_entity_report(ent_res):
                    print(ln)
            for ln in format_language_report(lang_res):
                print(ln)
            for ln in format_metaphor_report(meta_res):
                print(ln)
            print(f"[5_lint] exit={rc_lint} | [6_benchmark] exit={rc_bench} | [7_words] exit={rc_words}")
            print(f"=== 结论: {overall_status} (exit={overall_code}) ===")
        return overall_code
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
