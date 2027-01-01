"""Structural logic gate validator for scene causal graphs, briefs, and state deltas."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .encoding import read_text_strict

VALID_CAUSAL_EDGE_TYPES = frozenset({
    "because",
    "enables",
    "prevents",
    "reveals",
    "misleads",
    "pays_off",
    "creates_debt",
})


def check_causal_graph(graph: dict[str, Any], *, target_chapter: int | None = None) -> dict[str, Any]:
    """Validate a scene causal graph for structural logic defects (15-gate subset checkable deterministically)."""
    findings: list[dict[str, Any]] = []

    def _add(severity: str, gate: str, location: str, detail: str, fix_hint: str) -> None:
        findings.append({
            "severity": severity,
            "gate": gate,
            "location": location,
            "detail": detail,
            "minimal_fix": fix_hint,
        })

    scenes = graph.get("scenes", [])
    edges = graph.get("causal_edges", [])
    if not scenes:
        _add("BLOCKING", "empty_scenes", "$.scenes", "因果图没有任何场景节点", "至少添加 1 个完整场景合同")

    scene_ids: set[str] = set()
    scene_order: dict[str, int] = {}
    person_time_loc: dict[tuple[str, str], str] = {}
    prev_resources: dict[str, float] = {}
    known_info_by_char: dict[str, set[str]] = {}

    for idx, sc in enumerate(scenes):
        sid = str(sc.get("scene_id") or f"scene_{idx+1}")
        if sid in scene_ids:
            _add("BLOCKING", "duplicate_scene_id", f"scene:{sid}", f"重复的 scene_id: {sid}", "为每个场景分配唯一 ID")
        scene_ids.add(sid)
        scene_order[sid] = idx

        time_str = str(sc.get("time") or "").strip()
        loc_str = str(sc.get("location") or "").strip()
        if not time_str or not loc_str:
            _add("BLOCKING", "time_space_missing", f"scene:{sid}", "缺少显式时间或地点坐标", "补齐 time 与 location")

        # Action / outcome / cost completeness (orphan action / orphan outcome).
        if not str(sc.get("trigger_event") or "").strip():
            _add("BLOCKING", "orphan_outcome", f"scene:{sid}", "场景缺少 trigger_event（前置触发事件）", "补齐触发本场冲突的具体事件")
        if not str(sc.get("protagonist_action") or "").strip():
            _add("BLOCKING", "orphan_action", f"scene:{sid}", "场景缺少 protagonist_action（主角主动行动）", "写明主角本场主动做出的行动")
        if not str(sc.get("key_choice") or "").strip() or not str(sc.get("cost_paid") or "").strip():
            _add("REVIEW_REQUIRED", "missing_choice_or_cost", f"scene:{sid}", "缺少 key_choice 或 cost_paid", "补充主角的关键取舍及付出的真实代价")
        if not str(sc.get("direct_consequence") or "").strip():
            _add("BLOCKING", "orphan_outcome", f"scene:{sid}", "场景缺少 direct_consequence", "写明行动直接引发的可观测后果")

        # Precondition check for first/subsequent scenes.
        if not sc.get("preconditions"):
            _add("REVIEW_REQUIRED", "missing_preconditions", f"scene:{sid}", "未显式列出前置条件", "补充支撑本场发生的至少 1 条前置条件")

        # Participants: motivation, knowledge boundary, simultaneity conflict.
        participants = sc.get("participants", [])
        if not participants:
            _add("BLOCKING", "missing_participants", f"scene:{sid}", "场景参与者为空", "至少列出主角与阻力方")

        for p in participants:
            name = str(p.get("name") or "").strip()
            if not name:
                continue
            if not str(p.get("goal") or "").strip():
                _add("BLOCKING", "orphan_action", f"scene:{sid}/char:{name}", f"角色 {name} 缺少本场目标(goal)", "补齐人物行动目标与动机")
            if time_str:
                key = (name, time_str)
                if key in person_time_loc and person_time_loc[key] != loc_str:
                    _add(
                        "BLOCKING",
                        "time_conflict",
                        f"scene:{sid}/char:{name}",
                        f"角色 {name} 在同一时间 '{time_str}' 同时出现在 '{person_time_loc[key]}' 与 '{loc_str}'",
                        "调整时间戳或补足移动耗时与先后顺序",
                    )
                person_time_loc[key] = loc_str

            # Knowledge boundary check: required knowledge vs unknown blind spots.
            unknown = {str(x).strip() for x in p.get("does_not_know", []) if str(x).strip()}
            uses_info = {str(x).strip() for x in p.get("uses_knowledge", []) if str(x).strip()}
            overlap = unknown & uses_info
            if overlap:
                _add(
                    "BLOCKING",
                    "knowledge_boundary_violation",
                    f"scene:{sid}/char:{name}",
                    f"角色 {name} 使用了被标记为不知道的信息: {', '.join(sorted(overlap))}",
                    "移除越界信息使用，或先在前置场景补齐合理的获知途径",
                )
            # Track facts gained by character across scenes.
            known_info_by_char.setdefault(name, set()).update(
                str(x).strip() for x in p.get("knows", []) if str(x).strip()
            )
            # If future chapter info leaks via explicit tag.
            if target_chapter is not None:
                for fact in sc.get("reader_gains", []) + list(uses_info):
                    if isinstance(fact, dict):
                        fch = fact.get("revealed_chapter")
                        if isinstance(fch, int) and fch > target_chapter:
                            _add(
                                "BLOCKING",
                                "future_leakage",
                                f"scene:{sid}",
                                f"未来章节（第 {fch} 章）事实泄漏进当前第 {target_chapter} 章",
                                "移除未来信息，仅保留当前章节可见事实",
                            )

        # Resource delta consistency check (optional numeric map).
        res_before = sc.get("resources_before")
        res_delta = sc.get("resources_delta")
        res_after = sc.get("resources_after")
        if isinstance(res_before, dict):
            for rname, val in res_before.items():
                if not isinstance(val, (int, float)):
                    continue
                if rname in prev_resources and abs(float(val) - prev_resources[rname]) > 1e-6:
                    _add(
                        "BLOCKING",
                        "resource_conflict",
                        f"scene:{sid}/res:{rname}",
                        f"资源 '{rname}' 入场值 {val} 与上场离场值 {prev_resources[rname]} 不一致",
                        "核对并补交代中间消耗/获得来源",
                    )
                if val < 0:
                    _add(
                        "BLOCKING",
                        "resource_conflict",
                        f"scene:{sid}/res:{rname}",
                        f"资源 '{rname}' 入场值为负数 ({val})",
                        "修正资源数量或明确欠债口径",
                    )
        if isinstance(res_before, dict) and isinstance(res_delta, dict) and isinstance(res_after, dict):
            for rname, bval in res_before.items():
                if rname in res_delta and rname in res_after:
                    if all(isinstance(x, (int, float)) for x in (bval, res_delta[rname], res_after[rname])):
                        expected = float(bval) + float(res_delta[rname])
                        if abs(expected - float(res_after[rname])) > 1e-6:
                            _add(
                                "BLOCKING",
                                "resource_conflict",
                                f"scene:{sid}/res:{rname}",
                                f"资源账目不平: {bval} + ({res_delta[rname]}) = {expected} ≠ {res_after[rname]}",
                                "修正 resources_delta 或 resources_after 保证守恒",
                            )
                        if float(res_after[rname]) < 0:
                            _add(
                                "BLOCKING",
                                "resource_conflict",
                                f"scene:{sid}/res:{rname}",
                                f"资源 '{rname}' 结算后为负数 ({res_after[rname]})",
                                "避免超额消耗或明确记为欠款状态",
                            )
        if isinstance(res_after, dict):
            for rname, aval in res_after.items():
                if isinstance(aval, (int, float)):
                    prev_resources[rname] = float(aval)

        # Coincidence rescue & rule patch flags.
        if sc.get("relies_on_unseeded_coincidence"):
            _add("BLOCKING", "coincidence_rescue", f"scene:{sid}", "关键转折标记为依赖未铺垫巧合", "改为由前置条件与人物主动选择驱动")
        if sc.get("introduces_unseeded_rule_patch"):
            _add("BLOCKING", "rule_conflict", f"scene:{sid}", "存在临时新增/补丁规则", "前移规则铺垫并记录边界与代价")
        if not str(sc.get("counterfactual_check") or "").strip():
            _add(
                "REVIEW_REQUIRED",
                "counterfactual_unverified",
                f"scene:{sid}",
                "缺少反事实检验记录（删去铺垫结果是否仍成立 / 换更优解剧情是否崩塌）",
                "补充 counterfactual_check 说明为何人物不能采取更简单方案且铺垫不可删除",
            )

        # Evidence jump check.
        ev_items = sc.get("evidence_chain", [])
        if isinstance(ev_items, list):
            for ev in ev_items:
                if isinstance(ev, dict) and ev.get("supported") is False:
                    _add(
                        "BLOCKING",
                        "evidence_jump",
                        f"scene:{sid}",
                        f"结论 '{ev.get('conclusion', '')}' 的证据不足以支撑",
                        "补足必要证物/观察链，或降低人物结论确定度",
                    )

        # Opponent/protagonist stupidity flags.
        if sc.get("opponent_has_unexplained_better_move"):
            _add("BLOCKING", "opponent_stupidity", f"scene:{sid}", "对手存在明显更优且符合利益的行动但未采用", "补足对手的信息盲区/顾忌/成本，或让对手采取最优应对")
        if sc.get("protagonist_ignores_obvious_safer_move"):
            _add("BLOCKING", "protagonist_stupidity", f"scene:{sid}", "主角无理由放弃明显更简单安全的方法", "补齐性格/时间/代价限制，或让主角采用合理策略")

    # Validate causal edges.
    connected_targets: set[str] = set()
    for eidx, edge in enumerate(edges):
        etype = str(edge.get("type") or "")
        src = str(edge.get("from") or "")
        dst = str(edge.get("to") or "")
        if etype not in VALID_CAUSAL_EDGE_TYPES:
            _add("BLOCKING", "invalid_causal_edge", f"edge[{eidx}]", f"非法因果边类型: '{etype}'", f"使用合法类型之一: {', '.join(sorted(VALID_CAUSAL_EDGE_TYPES))}")
        if src not in scene_ids or dst not in scene_ids:
            _add("BLOCKING", "dangling_causal_edge", f"edge[{eidx}]", f"因果边端点不存在: {src} -> {dst}", "检查并修正 from/to 的 scene_id")
            continue
        if scene_order.get(src, 0) > scene_order.get(dst, 0) and etype in {"because", "enables", "prevents"}:
            _add("BLOCKING", "reverse_causality", f"edge[{eidx}]", f"因果时序倒置: '{src}' 在 '{dst}' 之后却 '{etype}' 它", "修正场景顺序或改为合理边类型")
        connected_targets.add(dst)

    if len(scenes) >= 2:
        for sc in scenes[1:]:
            sid = str(sc.get("scene_id") or "")
            if sid and sid not in connected_targets:
                _add("BLOCKING", "orphan_outcome", f"scene:{sid}", f"后续场景 '{sid}' 没有任何入向因果边连接", "为该场景补齐来自前序场景的因果边")

    blocking = sum(1 for f in findings if f["severity"] == "BLOCKING")
    review = sum(1 for f in findings if f["severity"] == "REVIEW_REQUIRED")
    status = "BLOCKED" if blocking > 0 else ("REVIEW_REQUIRED" if review > 0 else "PASS")
    return {
        "status": status,
        "scene_count": len(scenes),
        "edge_count": len(edges),
        "blocking_count": blocking,
        "review_required_count": review,
        "findings": findings,
    }


def check_causal_graph_file(path: Path, *, target_chapter: int | None = None) -> dict[str, Any]:
    data = json.loads(read_text_strict(path))
    if not isinstance(data, dict):
        raise ValueError("causal graph JSON root must be an object")
    return check_causal_graph(data, target_chapter=target_chapter)


def format_logic_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 因果图逻辑门禁 | 场景:{report['scene_count']} | 因果边:{report['edge_count']} "
        f"| 阻断:{report['blocking_count']} | 复核:{report['review_required_count']}",
    ]
    for f in report["findings"]:
        lines.append(f"  [{f['severity']}] {f['location']} ({f['gate']}): {f['detail']} | 修复: {f['minimal_fix']}")
    return lines
