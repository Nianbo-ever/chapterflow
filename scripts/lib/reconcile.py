"""Prose ↔ Causal Graph reconciliation checker (P0.2).

Compares actual draft prose against the scene causal graph, checking:
1. Scene participants presence (missing declared participants + unexpected actors);
2. Key event order (trigger_event -> protagonist_action -> direct_consequence);
3. Knowledge boundary usage (does_not_know terms referenced by that participant);
4. Resource before/after quantities mentioned in prose vs graph numbers;
5. Unregistered entities cross-check (summary from entity report);
6. Undeclared key props / rules quoted or highlighted in prose absent from graph & registry.

Items that cannot be decided deterministically are emitted as structured
`candidates_for_logic_auditor` so the gate NEVER falsely reports PASS.
"""

from __future__ import annotations

import re
from typing import Any

from .metrics import strip_frontmatter_preserve_lines

CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]{2,6}")
STOP_TOKENS = frozenset({
    "发现", "决定", "开始", "因为", "所以", "然后", "没有", "自己", "他们", "我们",
    "这个", "那个", "什么", "地方", "时间", "事情", "记录", "确认", "进行", "通过",
    "现场", "使用", "显示", "出现", "变成", "导致", "直接", "继续", "准备", "必须",
    "不会", "不能", "可以", "已经", "但是", "只是", "虽然", "不过", "如果", "而且",
    "之前", "之后", "里面", "外面", "上面", "下面", "手里", "面前", "身后", "成功",
    "失败", "问题", "办法", "状态", "信息", "变化", "章末", "本章", "场景",
})
QUOTED_PROP_OR_RULE_RE = re.compile(r"[“「《【]([^”」》】\n]{2,18})[”」》】]")
RULE_CUE_RE = re.compile(r"(?:铁律|规则|禁令|守则|条款|协议)[：:是]?\s*([^，。！？\n]{2,20})")


def _anchor_keywords(text: str, limit: int = 6) -> list[str]:
    if not text:
        return []
    out: list[str] = []
    # Prefer 2-4 char chunks (sliding or split on punctuation/function chars).
    for chunk in re.split(r"[\s，。！？；：、（）()的了是在有和与将把被对从向到及或着过]+", text):
        c = chunk.strip()
        if 2 <= len(c) <= 6 and c not in STOP_TOKENS and c not in out:
            out.append(c)
        elif len(c) > 6:
            # Extract leading/trailing 2-3 char anchors from longer compounds.
            for sub in (c[:2], c[:3], c[-2:], c[-3:]):
                if sub not in STOP_TOKENS and sub not in out:
                    out.append(sub)
        if len(out) >= limit:
            break
    return out


def _first_pos(prose: str, anchors: list[str]) -> tuple[int | None, str]:
    best: tuple[int, str] | None = None
    for kw in anchors:
        idx = prose.find(kw)
        if idx >= 0 and (best is None or idx < best[0]):
            best = (idx, kw)
    return (best[0], best[1]) if best else (None, "")


def _extract_resource_numbers_in_prose(prose: str, resource_name: str) -> list[float]:
    pat = re.compile(
        rf"{re.escape(resource_name)}[^\d\n]{{0,6}}(\d+(?:\.\d+)?)|"
        rf"(\d+(?:\.\d+)?)\s*(?:张|枚|颗|发|块|份|个|点|单位)?\s*{re.escape(resource_name)}"
    )
    vals: list[float] = []
    for m in pat.finditer(prose):
        num_str = m.group(1) or m.group(2)
        if num_str:
            try:
                vals.append(float(num_str))
            except ValueError:
                pass
    return vals


def reconcile_prose_with_graph(
    prose_raw: str,
    graph: dict[str, Any],
    *,
    registry_names: set[str] | None = None,
    unregistered_entity_names: list[str] | None = None,
) -> dict[str, Any]:
    body, _ = strip_frontmatter_preserve_lines(prose_raw)
    # Remove heading line for content matching.
    lines = body.splitlines()
    if lines and lines[0].lstrip().startswith("#"):
        body_no_title = "\n".join(lines[1:])
    else:
        body_no_title = body

    blocking: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []

    scenes = graph.get("scenes", [])
    graph_corpus = " ".join(
        str(sc.get(k, ""))
        for sc in scenes
        for k in ("location", "preconditions", "trigger_event", "protagonist_action", "resistance", "key_choice", "cost_paid", "direct_consequence", "state_changes", "evidence_chain")
    )
    known_names = set(registry_names or set())
    for sc in scenes:
        for p in sc.get("participants", []):
            if p.get("name"):
                known_names.add(str(p["name"]))
        for k in ("resources_before", "resources_after"):
            if isinstance(sc.get(k), dict):
                known_names.update(str(rn) for rn in sc[k].keys())

    for sc in scenes:
        sid = str(sc.get("scene_id") or "scene")

        # 1. Scene participants presence.
        for p in sc.get("participants", []):
            pname = str(p.get("name") or "").strip()
            if not pname:
                continue
            if pname not in body_no_title:
                blocking.append({
                    "check": "missing_scene_participant",
                    "severity": "BLOCKING",
                    "scene_id": sid,
                    "detail": f"因果图场景 '{sid}' 声明的参与者 '{pname}' 未在正文中出现",
                    "minimal_fix": f"在正文中补入 '{pname}' 的对应行动/对话，或更新因果图",
                })
            else:
                # 3. Knowledge boundary check: flag if participant line references does_not_know anchor.
                for blind_spot in p.get("does_not_know", []):
                    bs_str = str(blind_spot).strip()
                    bs_anchors = _anchor_keywords(bs_str, limit=4)
                    if not bs_anchors:
                        continue
                    for idx_ln, ln in enumerate(lines, 1):
                        if pname in ln and any(a in ln for a in bs_anchors):
                            # Check if sentence is explicitly asserting ignorance ("不知道/猜不到") -> negative control.
                            if re.search(r"不知道|不知|没听说|猜不到|并不清楚|未察觉|毫不知情|无从得知|忘了|记不清", ln):
                                continue
                            # Only flag as candidate for Logic Auditor (cannot prove speaker vs narrator deterministically).
                            candidates.append({
                                "check": "possible_knowledge_leak",
                                "severity": "REVIEW_REQUIRED",
                                "scene_id": sid,
                                "line": idx_ln,
                                "detail": f"行 L{idx_ln} 同时出现 '{pname}' 与其不知情事项 '{bs_str}' 的关键词（须核查是否未卜先知）",
                                "evidence": ln.strip()[:80],
                                "auditor": "Logic Auditor",
                            })

        # 2. Key event order (trigger_event -> protagonist_action -> direct_consequence).
        # Use full anchors for existence check; exclude anchors appearing in earlier specs only for order check.
        ev_specs = [
            ("trigger_event", str(sc.get("trigger_event") or "")),
            ("protagonist_action", str(sc.get("protagonist_action") or "")),
            ("direct_consequence", str(sc.get("direct_consequence") or "")),
        ]
        found_positions: list[tuple[str, int, str]] = []
        prior_texts: list[str] = [str(sc.get("location") or "")] + [str(p.get("name") or "") for p in sc.get("participants", [])]
        for label, ev_text in ev_specs:
            all_anchors = _anchor_keywords(ev_text, limit=8)
            if not all_anchors:
                prior_texts.append(ev_text)
                continue
            any_pos, any_matched = _first_pos(body_no_title, all_anchors)
            if any_pos is None:
                candidates.append({
                    "check": "event_anchor_not_found",
                    "severity": "REVIEW_REQUIRED",
                    "scene_id": sid,
                    "detail": f"未在正文中命中 '{label}'（{ev_text[:40]}）的关键词锚点，请核查关键事件是否写漏或改写过度",
                    "auditor": "Logic Auditor",
                })
            else:
                dist_anchors = [a for a in all_anchors if not any(a in pt for pt in prior_texts)]
                pos, matched = _first_pos(body_no_title, dist_anchors)
                if pos is not None:
                    found_positions.append((label, pos, matched))
            prior_texts.append(ev_text)
        for a, b in zip(found_positions, found_positions[1:]):
            if b[1] < a[1]:
                candidates.append({
                    "check": "event_order_mismatch",
                    "severity": "REVIEW_REQUIRED",
                    "scene_id": sid,
                    "detail": f"关键事件先后疑似倒置：'{b[0]}'(锚点'{b[2]}'@{b[1]}) 出现在 '{a[0]}'(锚点'{a[2]}'@{a[1]}) 之前",
                    "auditor": "Logic Auditor",
                })

    # 4. Chapter-level resource reconciliation against final scene settlement (supports multi-scene chapters!).
    if scenes:
        valid_by_res: dict[str, set[float]] = {}
        final_after_by_res: dict[str, float] = {}
        for sc in scenes:
            for k in ("resources_before", "resources_after"):
                rmap = sc.get(k) or {}
                if isinstance(rmap, dict):
                    for rn, rv in rmap.items():
                        if isinstance(rv, (int, float)):
                            valid_by_res.setdefault(str(rn), set()).add(float(rv))
                            if k == "resources_after":
                                final_after_by_res[str(rn)] = float(rv)
            dmap = sc.get("resources_delta") or {}
            if isinstance(dmap, dict):
                for rn, dv in dmap.items():
                    if isinstance(dv, (int, float)):
                        valid_by_res.setdefault(str(rn), set()).add(abs(float(dv)))
        for rname, expected_final in final_after_by_res.items():
            prose_vals = _extract_resource_numbers_in_prose(body_no_title, rname)
            if not prose_vals:
                continue
            if prose_vals[-1] != expected_final and prose_vals[-1] not in valid_by_res.get(rname, set()):
                blocking.append({
                    "check": "resource_value_mismatch",
                    "severity": "BLOCKING",
                    "scene_id": str(scenes[-1].get("scene_id") or "final"),
                    "detail": f"正文末次提到的 '{rname}' 数量 {prose_vals[-1]:g} 与因果图终局结算值 {expected_final:g} 不符",
                    "minimal_fix": f"核对正文中 '{rname}' 的变化过程并使前中后与因果图一致",
                })

    # 5. Unregistered entities cross-reference.
    if unregistered_entity_names:
        candidates.append({
            "check": "unregistered_entities_in_prose",
            "severity": "REVIEW_REQUIRED",
            "detail": f"正文出现 {len(unregistered_entity_names)} 个未登记候选实体未在因果图/注册表锁定: {', '.join(unregistered_entity_names[:8])}",
            "auditor": "Logic Auditor / Continuity Auditor",
        })

    # 6. Undeclared key props/rules quoted or flagged in prose.
    for idx_ln, ln in enumerate(lines, 1):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        for m in QUOTED_PROP_OR_RULE_RE.finditer(s):
            term = m.group(1).strip()
            # Skip full spoken dialogue sentences.
            if any(p in term for p in ("，", "。", "？", "！", "“", "”", " ")):
                continue
            if s.startswith(("“", "「")) and m.start() == 0:
                continue
            if term in known_names or term in graph_corpus:
                continue
            if any(kn in term for kn in known_names if len(kn) >= 2):
                continue
            candidates.append({
                "check": "undeclared_prop_or_term",
                "severity": "REVIEW_REQUIRED",
                "line": idx_ln,
                "detail": f"正文出现未在因果图/实体表登记的强调道具/术语：'{term}'",
                "evidence": s[:80],
                "auditor": "Logic Auditor",
            })
        for rm in RULE_CUE_RE.finditer(s):
            rule_txt = rm.group(1).strip()
            r_anchors = _anchor_keywords(rule_txt, limit=3)
            if r_anchors and not any(a in graph_corpus for a in r_anchors):
                candidates.append({
                    "check": "undeclared_rule_in_prose",
                    "severity": "REVIEW_REQUIRED",
                    "line": idx_ln,
                    "detail": f"正文出现未在因果图登记的规则陈述：'{rule_txt}'",
                    "evidence": s[:80],
                    "auditor": "Logic Auditor",
                })

    if blocking:
        status = "BLOCKED"
    elif candidates:
        status = "REVIEW_REQUIRED"
    else:
        status = "PASS"

    return {
        "status": status,
        "note": "对账检查无法确定性裁决的项目已输出为 candidates_for_logic_auditor（REVIEW_REQUIRED），不会伪装为 PASS。",
        "blocking_count": len(blocking),
        "candidate_count": len(candidates),
        "blocking": blocking,
        "candidates_for_logic_auditor": candidates,
    }


def format_reconcile_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 正文↔因果图对账 | 阻断:{report['blocking_count']} | 待 Logic Auditor 复核:{report['candidate_count']}",
    ]
    for b in report["blocking"]:
        lines.append(f"  [BLOCKING] ({b['check']}) {b['detail']} | 修复: {b.get('minimal_fix', '')}")
    for c in report["candidates_for_logic_auditor"][:12]:
        loc = f"L{c['line']} " if "line" in c else ""
        lines.append(f"  [AUDITOR] {loc}({c['check']}) {c['detail']}")
    return lines
