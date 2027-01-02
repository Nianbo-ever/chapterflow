#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 蒸馏跨章聚合、节奏参数带生成与模式卡成卡门槛校验工具（零外部依赖）。

成卡硬门槛（validate-card）：
  1. 同一机制须在 >=3 章 或 >=2 本书 重复出现；
  2. action_sequence 须包含 >=2 步可执行结构动作，严禁纯形容词空卡；
  3. 必须标注有效 confidence 与合法 positioning。

Exit codes:
  0 OK | 1 GATE_FAIL | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

from collect_context import read_text_strict
from distill_extract import VALID_POSITIONINGS, validate_jsonl_file

VALID_CONFIDENCES = ("high", "medium", "low")
ACTION_VERB_RE = re.compile(
    r"(?:先|再|用|借|抛|亮|逼|藏|切|设|揭|反|拿|锁|砸|退|引|控|压|破|留|给|问|试|探|打|拆|换|阻|封|放|推|拉|递|贴|查|算|抢|逃|守|攻|改|转|落|收|停|给)"
)
ADJECTIVE_ONLY_PATTERNS = (
    "紧凑", "刺激", "震撼", "流畅", "深刻", "细腻", "饱满", "立体", "精彩", "张力", "带感", "爽快", "自然", "生动", "强烈", "到位",
)


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _is_adjective_only_step(step: str) -> bool:
    s = step.strip()
    if not s or len(s) < 4:
        return True
    if ACTION_VERB_RE.search(s):
        return False
    # 没有任何动作动词，且命中纯形容词词表或长度很短 -> 判为纯形容词空步
    if any(adj in s for adj in ADJECTIVE_ONLY_PATTERNS):
        return True
    return True


def validate_pattern_card(card: dict) -> dict:
    """校验单张模式卡是否满足成卡门槛。"""
    reasons: list[str] = []
    if not isinstance(card, dict):
        return {"passed": False, "reasons": ["模式卡必须是 JSON 对象"]}

    for field in ("id", "title", "trigger_condition", "action_sequence", "emotion_effect", "positioning", "confidence"):
        if field not in card or card[field] in (None, "", []):
            reasons.append(f"缺少必填字段: {field}")

    ev_chapters = card.get("evidence_chapters") or []
    ev_books = card.get("evidence_books") or []
    freq = int(card.get("frequency", len(ev_chapters)))
    if not (freq >= 3 or len(set(ev_chapters)) >= 3 or len(set(ev_books)) >= 2):
        reasons.append(
            f"复现次数不足：须在 >=3 章或 >=2 本书出现（当前 frequency={freq}, chapters={len(set(ev_chapters))}, books={len(set(ev_books))}）"
        )

    actions = card.get("action_sequence")
    if not isinstance(actions, list) or len(actions) < 2:
        reasons.append("action_sequence 须包含至少 2 步可执行结构动作")
    else:
        bad_steps = [st for st in actions if not isinstance(st, str) or _is_adjective_only_step(st)]
        if bad_steps:
            reasons.append(f"action_sequence 包含纯形容词或不可执行步骤: {bad_steps}")

    pos = card.get("positioning")
    if pos not in VALID_POSITIONINGS:
        reasons.append(f"positioning={pos!r} 不在允许列表 {VALID_POSITIONINGS}")

    conf = card.get("confidence")
    if conf not in VALID_CONFIDENCES:
        reasons.append(f"confidence={conf!r} 须为 {VALID_CONFIDENCES}")

    return {"passed": len(reasons) == 0, "id": card.get("id"), "reasons": reasons}


def aggregate_records(jsonl_path: Path, out_dir: Path | None = None) -> dict:
    v_res = validate_jsonl_file(jsonl_path)
    if not v_res["valid"]:
        raise ValueError(f"输入 JSONL 校验未通过，共 {v_res['error_count']} 处错误")

    records = [json.loads(ln) for ln in read_text_strict(jsonl_path).splitlines() if ln.strip()]
    n = len(records)

    pos_counts = Counter(r["positioning"] for r in records)
    open_hook_counts = Counter(r["opening_hook_type"] for r in records)
    cliff_hook_counts = Counter(r["cliffhanger_hook_type"] for r in records)
    intensities = [int(r["emotion_intensity"]) for r in records]
    payoff_rate = round(sum(1 for r in records if r["has_payoff"]) / n, 3)

    # 按机制名聚合模式卡草案
    grouped: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        pm = r.get("pattern_mechanism") or {}
        name = str(pm.get("name", "")).strip()
        if name:
            grouped[name].append(r)

    cards: list[dict] = []
    for idx, (name, items) in enumerate(sorted(grouped.items(), key=lambda kv: (-len(kv[1]), kv[0])), start=1):
        ev_chapters = sorted({int(it["chapter"]) for it in items})
        ev_books = sorted({str(it["book_id"]) for it in items})
        pos_top = Counter(it["positioning"] for it in items).most_common(1)[0][0]
        hook_top = Counter(it["cliffhanger_hook_type"] for it in items).most_common(1)[0][0]
        first_pm = items[0]["pattern_mechanism"]
        freq = len(items)
        confidence = "high" if (freq >= 5 or len(ev_books) >= 2) else ("medium" if freq >= 3 else "low")
        card = {
            "id": f"P-{idx:02d}",
            "title": name,
            "trigger_condition": first_pm.get("trigger_condition", ""),
            "action_sequence": first_pm.get("action_sequence", []),
            "emotion_effect": first_pm.get("emotion_effect", ""),
            "positioning": pos_top,
            "target_hook_type": hook_top,
            "frequency": freq,
            "evidence_chapters": ev_chapters,
            "evidence_books": ev_books,
            "confidence": confidence,
            "status": "active",
        }
        gate = validate_pattern_card(card)
        if not gate["passed"]:
            card["status"] = "observe"
            card["gate_reasons"] = gate["reasons"]
        cards.append(card)

    sorted_int = sorted(intensities)
    p25 = sorted_int[max(0, int((n - 1) * 0.25))]
    p75 = sorted_int[min(n - 1, int((n - 1) * 0.75))]
    rhythm_band = {
        "schema": "chapterflow.rhythm_band.v1",
        "chapter_count": n,
        "emotion_intensity_band": [p25, p75],
        "emotion_intensity_mean": round(statistics.mean(intensities), 2),
        "payoff_chapter_ratio": payoff_rate,
        "positioning_distribution": dict(pos_counts),
        "opening_hook_distribution": dict(open_hook_counts),
        "cliffhanger_hook_distribution": dict(cliff_hook_counts),
        "emotion_curve": [{"chapter": r["chapter"], "intensity": r["emotion_intensity"], "positioning": r["positioning"]} for r in records],
    }

    written_files: list[str] = []
    if out_dir is not None:
        pat_dir = out_dir / "patterns"
        plat_dir = out_dir / "platform"
        pat_dir.mkdir(parents=True, exist_ok=True)
        plat_dir.mkdir(parents=True, exist_ok=True)
        for c in cards:
            fp = pat_dir / f"{c['id']}.json"
            fp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written_files.append(fp.as_posix())
        rb_fp = plat_dir / "rhythm-band.json"
        rb_fp.write_text(json.dumps(rhythm_band, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written_files.append(rb_fp.as_posix())

    return {
        "chapter_count": n,
        "pattern_count": len(cards),
        "active_patterns": sum(1 for c in cards if c["status"] == "active"),
        "observe_patterns": sum(1 for c in cards if c["status"] == "observe"),
        "rhythm_band": rhythm_band,
        "patterns": cards,
        "written_files": written_files,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 跨章聚合与模式卡门槛校验")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_agg = sub.add_parser("aggregate", help="跨章聚合 JSONL 生成模式卡草案与节奏参数带")
    p_agg.add_argument("jsonl_file", help="经校验的章级抽取 JSONL 文件")
    p_agg.add_argument("--out-dir", help="输出 distill 目录（自动写入 patterns/ 与 platform/）")

    p_vc = sub.add_parser("validate-card", help="校验单张模式卡是否通过成卡硬门槛")
    p_vc.add_argument("card_json", help="模式卡 JSON 文件路径")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "aggregate":
            res = aggregate_records(Path(args.jsonl_file), Path(args.out_dir) if args.out_dir else None)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        else:
            card = json.loads(read_text_strict(Path(args.card_json)))
            res = validate_pattern_card(card)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res["passed"] else 1
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
