#!/usr/bin/env python3
"""ChapterFlow v0.6.0 — 跨章聚合、三重验证成卡、跨书合并/冲突保留与遗漏扫描工具（零外部依赖）。

三重验证成卡标准（validate-card）：
  1. 证据重：>=3 章 或 >=2 本书 重复出现；
  2. 预测力重：trigger_condition + expected_outcome 明确，action_sequence >=2 步可执行动作（禁纯形容词空卡）；
  3. 非显而易见重：increment_type in {推翻, 加深, 新增} 且 prior_ref 非空（对照先验清单产生增量）。
分流：3/3 过 -> active 进检索池；2/3 过 -> observe 进观察项；<=1/3 -> rejected 淘汰并记入 rejected.log。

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
from datetime import datetime
from pathlib import Path

from collect_context import read_text_strict
from distill_extract import VALID_INCREMENT_TYPES, VALID_POSITIONINGS, validate_jsonl_file

VALID_CONFIDENCES = ("high", "medium", "low")
ACTION_VERB_RE = re.compile(
    r"(?:先|再|用|借|抛|亮|逼|藏|切|设|揭|反|拿|锁|砸|退|引|控|压|破|留|给|问|试|探|打|拆|换|阻|封|放|推|拉|递|贴|查|算|抢|逃|守|攻|改|转|落|收|停|让|将|把|以|制造|触发|诱导|切断|打断|反转|叠加|特写|清点|处理|描写|示弱|迫使|砸碎|捕捉|顺着|摸清|埋下|埋设|点破|展开|写|报|立|掏|聚焦|呈现|允许|验证|确认|清理|检查|补强|翻到|扣合|押上|拿捏|扫清|迈入|承担|落实|权衡|卡住|动用|调转|暴露|撕开|当场|诱敌|顺手|连来|嘴上|各司其职|一举|双方|通过|利用|精准|故意|明确|在)"
)
CONFLICT_PAIRS = (
    ("立刻反击", "隐忍蓄压"),
    ("正面硬刚", "避战迂回"),
    ("公开亮牌", "隐藏底牌"),
    ("快速兑现", "延迟兑现"),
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
    return not bool(ACTION_VERB_RE.search(s))


def validate_pattern_card(card: dict) -> dict:
    """三重验证：证据 / 预测力 / 非显而易见。"""
    if not isinstance(card, dict):
        return {"passed": False, "tier": "rejected", "checks_passed": 0, "reasons": ["模式卡必须是 JSON 对象"]}

    reasons: list[str] = []

    # 1. 证据重
    ev_chapters = card.get("evidence_chapters") or []
    ev_books = card.get("evidence_books") or []
    freq = int(card.get("frequency", len(ev_chapters)))
    evidence_ok = (freq >= 3) or (len(set(ev_chapters)) >= 3) or (len(set(ev_books)) >= 2)
    if not evidence_ok:
        reasons.append(f"[证据不足] 须在 >=3 章或 >=2 本书出现（当前 freq={freq}, ch={len(set(ev_chapters))}, books={len(set(ev_books))}）")

    # 2. 预测力重（可执行动作 + 触发/预期 + 合法定位与置信度）
    pred_reasons: list[str] = []
    if not str(card.get("trigger_condition", "")).strip():
        pred_reasons.append("缺少 trigger_condition")
    if not str(card.get("expected_outcome", card.get("emotion_effect", ""))).strip():
        pred_reasons.append("缺少 expected_outcome")
    actions = card.get("action_sequence")
    if not isinstance(actions, list) or len(actions) < 2:
        pred_reasons.append("action_sequence 须包含至少 2 步可执行动作")
    else:
        bad = [st for st in actions if not isinstance(st, str) or _is_adjective_only_step(st)]
        if bad:
            pred_reasons.append(f"action_sequence 含纯形容词或不可执行步骤: {bad}")
    if card.get("positioning") not in VALID_POSITIONINGS:
        pred_reasons.append(f"positioning={card.get('positioning')!r} 非法")
    if card.get("confidence") not in VALID_CONFIDENCES:
        pred_reasons.append(f"confidence={card.get('confidence')!r} 非法")
    predict_ok = len(pred_reasons) == 0
    if not predict_ok:
        reasons.append("[预测力不足] " + "；".join(pred_reasons))

    # 3. 非显而易见重（增量标注）
    inc_type = str(card.get("increment_type", "")).strip()
    prior_ref = str(card.get("prior_ref", "")).strip()
    non_obvious_ok = (inc_type in VALID_INCREMENT_TYPES) and (len(prior_ref) >= 6)
    if not non_obvious_ok:
        reasons.append(f"[非显而易见未通过] 须标注 increment_type({VALID_INCREMENT_TYPES}) 与 >=6 字对照先验 prior_ref")

    passed_n = int(evidence_ok) + int(predict_ok) + int(non_obvious_ok)
    tier = "active" if passed_n == 3 else ("observe" if passed_n == 2 else "rejected")

    return {
        "passed": tier == "active",
        "tier": tier,
        "checks_passed": passed_n,
        "checks": {"evidence": evidence_ok, "predictive": predict_ok, "non_obvious": non_obvious_ok},
        "id": card.get("id"),
        "reasons": reasons,
    }


def _detect_conflict(card_a: dict, card_b: dict) -> bool:
    blob_a = " ".join(card_a.get("action_sequence", [])) + " " + str(card_a.get("emotion_effect", ""))
    blob_b = " ".join(card_b.get("action_sequence", [])) + " " + str(card_b.get("emotion_effect", ""))
    for left, right in CONFLICT_PAIRS:
        if (left in blob_a and right in blob_b) or (right in blob_a and left in blob_b):
            return True
    return False


def _merge_two_cards(base: dict, incoming: dict, total_books: int) -> dict:
    merged = dict(base)
    ev_books = sorted(set(base.get("evidence_books", [])) | set(incoming.get("evidence_books", [])))
    ev_ch_pairs = sorted(set(base.get("evidence_chapters", [])) | set(incoming.get("evidence_chapters", [])))
    freq = int(base.get("frequency", 0)) + int(incoming.get("frequency", 0))

    # 触发条件取交集片段（若无明显公共句则保留更精炼核心条件）
    t1 = str(base.get("trigger_condition", ""))
    t2 = str(incoming.get("trigger_condition", ""))
    common_terms = [seg for seg in re.split(r"[，、；\s]+", t1) if seg and seg in t2]
    merged["trigger_condition"] = "，".join(common_terms) if common_terms else t1

    # 动作序列取并集并标注分歧
    seq1 = list(base.get("action_sequence", []))
    seq2 = list(incoming.get("action_sequence", []))
    union_seq = list(seq1)
    divergences: list[str] = list(base.get("action_divergences", []))
    for st in seq2:
        if st not in union_seq:
            union_seq.append(st)
            divergences.append(f"分支动作({','.join(incoming.get('evidence_books', []))}): {st}")
    merged["action_sequence"] = union_seq
    if divergences:
        merged["action_divergences"] = divergences

    merged["evidence_books"] = ev_books
    merged["evidence_chapters"] = ev_ch_pairs
    merged["frequency"] = freq
    ratio = len(ev_books) / max(total_books, 1)
    merged["confidence_score"] = round(ratio, 3)
    merged["confidence"] = "high" if (ratio >= 0.4 or len(ev_books) >= 3) else ("medium" if len(ev_books) >= 2 else "low")
    merged["source_books"] = ev_books
    return merged


def _card_token_set(card: dict) -> set[str]:
    blob = str(card.get("trigger_condition", "")) + " " + " ".join(card.get("action_sequence", []))
    chars = re.findall(r"[\u4e00-\u9fff]", blob)
    return {chars[i] + chars[i + 1] for i in range(len(chars) - 1)}


def deduplicate_similar_cards(cards: list[dict], total_books: int, sim_threshold: float = 0.72) -> tuple[list[dict], list[dict]]:
    """多样性检查：同定位且触发+动作 Jaccard 相似度 >= 0.72 的高度同质化卡片自动合并。"""
    kept: list[dict] = []
    merged_log: list[dict] = []
    for card in cards:
        toks = _card_token_set(card)
        merged_into = None
        for idx, ex in enumerate(kept):
            if ex.get("positioning") != card.get("positioning") or _detect_conflict(ex, card):
                continue
            ex_toks = _card_token_set(ex)
            union = len(toks | ex_toks)
            sim = (len(toks & ex_toks) / union) if union else 0.0
            if sim >= sim_threshold:
                kept[idx] = _merge_two_cards(ex, card, total_books=total_books)
                merged_into = (ex.get("title"), round(sim, 3))
                break
        if merged_into:
            merged_log.append({"dropped_title": card.get("title"), "merged_into": merged_into[0], "similarity": merged_into[1]})
        else:
            kept.append(card)
    for i, c in enumerate(kept, start=1):
        c["id"] = f"P-{i:02d}"
    return kept, merged_log


def merge_cross_book_cards(cards: list[dict], total_books: int) -> dict:
    """跨书合并同机制卡；检测到动作/效果冲突时不强行合并，分别保留并标注适用条件。"""
    by_title: dict[str, list[dict]] = defaultdict(list)
    for c in cards:
        by_title[str(c.get("title", "")).strip()].append(c)

    final_cards: list[dict] = []
    conflicts: list[dict] = []
    idx = 1

    for title, group in sorted(by_title.items()):
        clusters: list[dict] = []
        for card in group:
            placed = False
            for i, existing in enumerate(clusters):
                if _detect_conflict(existing, card):
                    continue
                clusters[i] = _merge_two_cards(existing, card, total_books=total_books)
                placed = True
                break
            if not placed:
                clusters.append(dict(card))

        if len(clusters) > 1:
            # 存在真实冲突：分别保留并互标 conflict_with 与适用条件
            ids = [f"P-{idx + k:02d}" for k in range(len(clusters))]
            for k, cl in enumerate(clusters):
                cl["id"] = ids[k]
                cl["conflict_with"] = [cid for j, cid in enumerate(ids) if j != k]
                cl["applicable_condition"] = f"适用于：{cl.get('trigger_condition', '')}（偏好：{cl.get('emotion_effect', '')}）"
                final_cards.append(cl)
            conflicts.append({"title": title, "kept_ids": ids, "reason": "同触发下动作方向存在分歧，按适用条件分别保留"})
            idx += len(clusters)
        else:
            cl = clusters[0]
            cl["id"] = f"P-{idx:02d}"
            final_cards.append(cl)
            idx += 1

    dedup_cards, diversity_merges = deduplicate_similar_cards(final_cards, total_books=total_books)
    return {
        "merged_count": len(dedup_cards),
        "conflict_groups": conflicts,
        "diversity_merges": diversity_merges,
        "cards": dedup_cards,
    }


def aggregate_records(jsonl_paths: list[Path], out_dir: Path | None = None, batch_date: str | None = None) -> dict:
    records: list[dict] = []
    for jp in jsonl_paths:
        v_res = validate_jsonl_file(jp)
        if not v_res["valid"]:
            raise ValueError(f"输入 JSONL {jp.name} 校验未通过，共 {v_res['error_count']} 处错误")
        records.extend(json.loads(ln) for ln in read_text_strict(jp).splitlines() if ln.strip())

    n = len(records)
    if n == 0:
        raise ValueError("记录为空")

    all_books = sorted({str(r["book_id"]) for r in records})
    total_books = len(all_books)
    bdate = batch_date or datetime.now().strftime("%Y-%m-%d")

    pos_counts = Counter(r["positioning"] for r in records)
    open_hook_counts = Counter(r["opening_hook_type"] for r in records)
    cliff_hook_counts = Counter(r["cliffhanger_hook_type"] for r in records)
    intensities = [int(r["emotion_intensity"]) for r in records]
    payoff_rate = round(sum(1 for r in records if r["has_payoff"]) / n, 3)

    # 先按 (book_id, mechanism_name) 生成单书草案，再走跨书合并与冲突保留
    grouped: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in records:
        pm = r.get("pattern_mechanism") or {}
        name = str(pm.get("name", "")).strip()
        if name:
            grouped[(str(r["book_id"]), name)].append(r)

    raw_cards: list[dict] = []
    for (book_id, name), items in sorted(grouped.items()):
        ev_chapters = sorted({int(it["chapter"]) for it in items})
        pos_top = Counter(it["positioning"] for it in items).most_common(1)[0][0]
        hook_top = Counter(it["cliffhanger_hook_type"] for it in items).most_common(1)[0][0]
        first_pm = items[0]["pattern_mechanism"]
        freq = len(items)
        raw_cards.append({
            "id": "TMP",
            "title": name,
            "trigger_condition": first_pm.get("trigger_condition", ""),
            "action_sequence": first_pm.get("action_sequence", []),
            "expected_outcome": first_pm.get("expected_outcome", first_pm.get("emotion_effect", "")),
            "emotion_effect": first_pm.get("emotion_effect", ""),
            "increment_type": first_pm.get("increment_type", ""),
            "prior_ref": first_pm.get("prior_ref", ""),
            "positioning": pos_top,
            "target_hook_type": hook_top,
            "frequency": freq,
            "evidence_chapters": ev_chapters,
            "evidence_books": [book_id],
            "source_books": [book_id],
            "batch_date": bdate,
            "confidence": "high" if freq >= 5 else ("medium" if freq >= 3 else "low"),
            "lifecycle": {"used_count": 0, "review_cited_count": 0, "author_override_count": 0, "consecutive_pass_rounds": 0},
        })

    merged_res = merge_cross_book_cards(raw_cards, total_books=total_books)
    active_cards: list[dict] = []
    observe_cards: list[dict] = []
    rejected_cards: list[dict] = []
    omission_candidates: list[dict] = []

    for c in merged_res["cards"]:
        gate = validate_pattern_card(c)
        c["status"] = gate["tier"]
        c["triple_check"] = gate["checks"]
        if gate["reasons"]:
            c["gate_reasons"] = gate["reasons"]
        if gate["tier"] == "active":
            active_cards.append(c)
        elif gate["tier"] == "observe":
            observe_cards.append(c)
            if int(c.get("frequency", 0)) >= 3:
                omission_candidates.append({
                    "id": c["id"],
                    "title": c["title"],
                    "frequency": c["frequency"],
                    "missing_check": gate["reasons"],
                })
        else:
            rejected_cards.append(c)
            if int(c.get("frequency", 0)) >= 3:
                omission_candidates.append({
                    "id": c["id"],
                    "title": c["title"],
                    "frequency": c["frequency"],
                    "missing_check": gate["reasons"],
                })

    sorted_int = sorted(intensities)
    p25 = sorted_int[max(0, int((n - 1) * 0.25))]
    p75 = sorted_int[min(n - 1, int((n - 1) * 0.75))]
    rhythm_band = {
        "schema": "chapterflow.rhythm_band.v2",
        "book_count": total_books,
        "chapter_count": n,
        "batch_date": bdate,
        "emotion_intensity_band": [p25, p75],
        "emotion_intensity_mean": round(statistics.mean(intensities), 2),
        "payoff_chapter_ratio": payoff_rate,
        "positioning_distribution": dict(pos_counts),
        "opening_hook_distribution": dict(open_hook_counts),
        "cliffhanger_hook_distribution": dict(cliff_hook_counts),
    }

    written_files: list[str] = []
    if out_dir is not None:
        pat_dir = out_dir / "patterns"
        plat_dir = out_dir / "platform"
        pat_dir.mkdir(parents=True, exist_ok=True)
        plat_dir.mkdir(parents=True, exist_ok=True)
        for c in active_cards + observe_cards:
            fp = pat_dir / f"{c['id']}.json"
            fp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written_files.append(fp.as_posix())
        rb_fp = plat_dir / "rhythm-band.json"
        rb_fp.write_text(json.dumps(rhythm_band, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written_files.append(rb_fp.as_posix())
        if rejected_cards:
            rej_path = out_dir / "rejected.log"
            rej_lines = [
                f"[{bdate}] {rc['id']} {rc['title']} | freq={rc['frequency']} | reasons={'; '.join(rc.get('gate_reasons', []))}"
                for rc in rejected_cards
            ]
            rej_path.write_text("\n".join(rej_lines) + "\n", encoding="utf-8")
            written_files.append(rej_path.as_posix())
        if omission_candidates:
            om_path = out_dir / "omission_candidates.md"
            om_lines = ["# 遗漏扫描候选清单（高频出现但未成 active 卡，供作者裁定）", ""]
            for oc in omission_candidates:
                om_lines.append(f"- **{oc['title']}**（出现 {oc['frequency']} 次）｜未过原因：{'；'.join(oc['missing_check'])}")
            om_path.write_text("\n".join(om_lines) + "\n", encoding="utf-8")
            written_files.append(om_path.as_posix())

    inc_dist = Counter(c.get("increment_type", "未标注") for c in active_cards)
    return {
        "book_count": total_books,
        "chapter_count": n,
        "active_patterns": len(active_cards),
        "observe_patterns": len(observe_cards),
        "rejected_patterns": len(rejected_cards),
        "conflict_groups": merged_res["conflict_groups"],
        "omission_candidates": omission_candidates,
        "increment_distribution": dict(inc_dist),
        "rhythm_band": rhythm_band,
        "patterns": active_cards + observe_cards,
        "written_files": written_files,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.0 跨章/跨书聚合、三重验证与遗漏扫描")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_agg = sub.add_parser("aggregate", help="聚合一个或多个 JSONL 生成三重验证模式卡与遗漏扫描清单")
    p_agg.add_argument("jsonl_files", nargs="+", help="一个或多个经校验的章级抽取 JSONL 文件")
    p_agg.add_argument("--out-dir", help="输出 distill 目录")

    p_vc = sub.add_parser("validate-card", help="对单张模式卡执行三重验证")
    p_vc.add_argument("card_json", help="模式卡 JSON 文件路径")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "aggregate":
            res = aggregate_records([Path(p) for p in args.jsonl_files], Path(args.out_dir) if args.out_dir else None)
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
