"""Prose ↔ Causal Graph reconciliation checker (v0.2.4).

Upgraded event anchor matching:
- Extracts structured semantic roles per event: `entities`, `actions`, and `objects`.
- Applies paragraph-level document-frequency (DF) suppression so generic words
  appearing repeatedly across paragraphs NEVER trigger `event_order_mismatch` alone.
- Requires multi-term co-occurrence (entity + action + object, or >=2 disjoint unique
  non-background tokens in the same sentence/paragraph, or exact unique >=4-char phrase)
  before evaluating event order.
- Emits structured `event_anchors` evidence and `confidence` scores alongside
  `candidates_for_logic_auditor` (never fakes PASS on undecidable items).
"""

from __future__ import annotations

import re
from typing import Any

from .metrics import strip_frontmatter_preserve_lines

# Closed-class function/light words (NOT sample-specific stopwords).
GENERIC_CLOSED_CLASS = frozenset({
    "发现", "决定", "开始", "因为", "所以", "然后", "没有", "自己", "他们", "我们", "你们",
    "这个", "那个", "什么", "地方", "时间", "事情", "记录", "确认", "进行", "通过", "查看",
    "检查", "准备", "必须", "不会", "不能", "可以", "已经", "但是", "只是", "虽然", "不过",
    "如果", "而且", "之前", "之后", "里面", "外面", "上面", "下面", "手里", "面前", "身后",
    "成功", "失败", "问题", "办法", "状态", "信息", "变化", "章末", "本章", "场景", "使用",
    "显示", "出现", "变成", "导致", "直接", "继续", "要求", "说明", "认为", "表示", "完成",
    "处理", "执行", "离开", "来到", "回到", "现场", "出来", "进去", "过去", "过来", "起来",
    "下来", "于是", "同时", "最后", "立刻", "突然", "重新", "还是", "或者",
    "知道", "清楚", "明白", "觉得", "听到", "看到", "看见", "听见", "对方", "两人", "大家",
})
COMMON_LIGHT_VERBS = frozenset({
    "去", "来", "看", "听", "说", "问", "答", "做", "走", "拿", "放", "开", "关", "打", "动",
    "找", "用", "给", "带", "进", "出", "回", "到", "想", "要", "能", "会", "有", "是", "在",
})
ACTION_CUE_VERBS = (
    "揭穿", "出示", "亮出", "藏起", "毁掉", "销毁", "封锁", "锁死", "切断", "砸碎", "撕毁",
    "夺走", "抢走", "交出", "抵押", "典当", "签字", "画押", "篡改", "伪造", "拆开", "破解",
    "引爆", "触发", "激活", "关闭", "开启", "拦截", "追上", "甩开", "伏击", "偷走", "潜入",
    "核对", "对账", "盘点", "审问", "逼问", "威胁", "揭发", "举报", "拒绝", "答应", "交易",
    "交换", "付款", "扣除", "归还", "转让", "救出", "打断", "阻止", "刺伤", "击倒", "制服",
    "撤离", "逃离", "封存", "转移", "泄露", "曝光", "隐瞒", "承认", "否认", "反驳", "证伪",
)
QUOTED_PROP_OR_RULE_RE = re.compile(r"[“「《【]([^”」》】\n]{2,18})[”」》】]")
RULE_CUE_RE = re.compile(r"(?:铁律|规则|禁令|守则|条款|协议)[：:是]?\s*([^，。！？\n]{2,20})")
SPLIT_CLAUSE_RE = re.compile(r"[\s，。！？；：、（）()的了是在有和与将把被对从向到及或着过而并但就才也又]+")
SENT_SPLIT_RE = re.compile(r"[^。！？!?\n]+[。！？!?]?")


def _split_paragraphs_with_offsets(text: str) -> list[dict[str, Any]]:
    paras: list[dict[str, Any]] = []
    pos = 0
    for idx, raw_line in enumerate(text.splitlines(keepends=True)):
        stripped = raw_line.strip()
        if stripped:
            s_off = pos + (len(raw_line) - len(raw_line.lstrip()))
            sents: list[tuple[int, int, str]] = []
            for sm in SENT_SPLIT_RE.finditer(stripped):
                st = sm.group(0).strip()
                if st:
                    sents.append((len(sents), s_off + sm.start(), st))
            paras.append({
                "para_idx": len(paras),
                "line_no": idx + 1,
                "start": s_off,
                "text": stripped,
                "sentences": sents or [(0, s_off, stripped)],
            })
        pos += len(raw_line)
    return paras


def _anchor_keywords(text: str, limit: int = 6) -> list[str]:
    if not text:
        return []
    out: list[str] = []
    for chunk in SPLIT_CLAUSE_RE.split(text):
        c = chunk.strip()
        if 2 <= len(c) <= 6 and c not in GENERIC_CLOSED_CLASS and c not in out:
            out.append(c)
        elif len(c) > 6:
            # Prefer full distinctive segments instead of tiny 2-char tails.
            for sub in (c[:4], c[-4:], c[:3], c[-3:]):
                if len(sub) >= 3 and sub not in GENERIC_CLOSED_CLASS and sub not in out:
                    out.append(sub)
        if len(out) >= limit:
            break
    return out


def _extract_event_signature(
    ev_text: str,
    known_entities: set[str],
    other_ev_texts: list[str],
) -> dict[str, Any]:
    """Extract structured (entities, actions, objects, exact_phrases) role signature."""
    if not ev_text.strip():
        return {"entities": [], "actions": [], "objects": [], "exact_phrases": []}

    other_joined = "\n".join(other_ev_texts)
    entities = sorted(
        {en for en in known_entities if len(en) >= 2 and en in ev_text},
        key=len,
        reverse=True,
    )
    # Strip entity names before extracting non-entity actions/objects so names don't double-count.
    residual = ev_text
    for en in entities:
        residual = residual.replace(en, " ")

    actions: list[str] = []
    for av in ACTION_CUE_VERBS:
        if av in residual and av not in actions:
            actions.append(av)

    # Also capture 2-char action chunks directly after 把/将/被/向/对 or clause starts when not generic.
    objects: list[str] = []
    exact_phrases: list[str] = []
    # Also preserve numeric+unit anchors (e.g. '7份' / '12枚') for quantity-bearing events.
    num_tokens = re.findall(r"\d+(?:\.\d+)?", residual)
    for nt in num_tokens:
        if nt not in objects:
            objects.append(nt)

    for chunk in SPLIT_CLAUSE_RE.split(residual):
        c = chunk.strip()
        if len(c) < 2 or c in GENERIC_CLOSED_CLASS or c in COMMON_LIGHT_VERBS:
            continue
        if len(c) >= 4 and c not in other_joined and c not in exact_phrases:
            exact_phrases.append(c)
        if any(c == a for a in actions):
            continue
        # If chunk starts with a known action cue verb, split verb and object cleanly.
        split_done = False
        for av in ACTION_CUE_VERBS:
            if c.startswith(av) and len(c) > len(av):
                obj = c[len(av):].strip()
                if len(obj) >= 2 and obj not in GENERIC_CLOSED_CLASS and obj not in objects:
                    objects.append(obj)
                split_done = True
                break
        if split_done:
            continue
        # Keep distinctive tokens; decompose long unpunctuated compounds (>=5 chars) into 2-4 char sub-anchors.
        if 2 <= len(c) <= 4:
            if c not in objects:
                objects.append(c)
        elif len(c) >= 5:
            # Strip trailing numeric+unit into sub-tokens so '最终核验剩下7份' yields '最终','剩下','7份','7' cleanly.
            sub_chunks = re.findall(r"\d+(?:\.\d+)?[^\d]{0,1}|[\u4e00-\u9fff]{2}", c)
            for sc_tok in sub_chunks:
                if sc_tok not in GENERIC_CLOSED_CLASS and sc_tok not in objects:
                    objects.append(sc_tok)
            for edge in (c[:2], c[-2:], c[:3], c[-3:]):
                if not re.search(r"\d", edge) and edge not in GENERIC_CLOSED_CLASS and edge not in objects:
                    objects.append(edge)

    return {
        "entities": entities[:6],
        "actions": actions[:6],
        "objects": objects[:8],
        "exact_phrases": exact_phrases[:4],
    }


def _compute_paragraph_df(tokens: set[str], paras: list[dict[str, Any]]) -> dict[str, int]:
    df: dict[str, int] = {}
    for tok in tokens:
        df[tok] = sum(1 for p in paras if tok in p["text"])
    return df


def _is_generic_background(tok: str, df_map: dict[str, int], total_paras: int) -> bool:
    if tok in GENERIC_CLOSED_CLASS or tok in COMMON_LIGHT_VERBS:
        return True
    if total_paras >= 8:
        threshold = max(3, int(total_paras * 0.25))
        if df_map.get(tok, 0) >= threshold:
            return True
    return False


def _match_event_in_prose(
    sig: dict[str, Any],
    paras: list[dict[str, Any]],
    df_map: dict[str, int],
    *,
    other_sig_tokens: set[str],
) -> dict[str, Any] | None:
    """Match an event signature via sentence/paragraph multi-term co-occurrence."""
    total_paras = len(paras)
    ent_list = sig["entities"]
    act_list = [a for a in sig["actions"] if not _is_generic_background(a, df_map, total_paras)]
    obj_list = [o for o in sig["objects"] if not _is_generic_background(o, df_map, total_paras)]
    phr_list = [ph for ph in sig["exact_phrases"] if not _is_generic_background(ph, df_map, total_paras)]

    # Tokens unique to THIS event (not echoed across sibling events).
    uniq_acts = [a for a in act_list if a not in other_sig_tokens]
    uniq_objs = [o for o in obj_list if o not in other_sig_tokens]
    uniq_phrs = [ph for ph in phr_list if ph not in other_sig_tokens]

    best: dict[str, Any] | None = None

    for p in paras:
        for s_idx, s_pos, s_text in p["sentences"]:
            hit_e = [e for e in ent_list if e in s_text]
            hit_a = [a for a in uniq_acts if a in s_text]
            hit_o = [o for o in uniq_objs if o in s_text]
            hit_ph = [ph for ph in uniq_phrs if ph in s_text]

            # Fall back to paragraph-level co-occurrence only for entity+action/object in tight window.
            p_hit_e = [e for e in ent_list if e in p["text"]]
            p_hit_a = [a for a in uniq_acts if a in p["text"]]
            p_hit_o = [o for o in uniq_objs if o in p["text"]]

            conf = 0.0
            tier = "none"
            used_e, used_a, used_o = hit_e, hit_a, hit_o
            if hit_e and hit_a and hit_o:
                conf, tier = 0.94, "high"
            elif p_hit_e and p_hit_a and p_hit_o:
                conf, tier = 0.88, "high"
                used_e, used_a, used_o = p_hit_e, p_hit_a, p_hit_o
            elif hit_ph:
                conf, tier = 0.84, "high"
            elif hit_a and hit_o and len(set(hit_a) | set(hit_o)) >= 2:
                # Action + unique object in the SAME sentence.
                conf, tier = 0.78, "medium"
            elif hit_e and len(set(hit_o)) >= 2:
                # Entity + >=2 disjoint unique objects (incl. entity+quantity) in same sentence.
                conf, tier = 0.78, "medium"
            elif hit_e and any(re.fullmatch(r"\d+(?:\.\d+)?", o) for o in hit_o):
                # Entity/resource + exact numeric settlement in same sentence (general rule for state changes).
                conf, tier = 0.75, "medium"
            elif hit_e and hit_o and any(len(o) >= 3 and df_map.get(o, 0) <= 2 for o in hit_o):
                # Entity + rare >=3-char object in same sentence.
                conf, tier = 0.74, "medium"
            elif hit_e and hit_a and any(df_map.get(a, 0) <= 2 for a in hit_a):
                # Entity + rare action in same sentence.
                conf, tier = 0.72, "medium"
            elif len(set(hit_o)) >= 2 and all(df_map.get(o, 0) <= 2 for o in hit_o):
                conf, tier = 0.70, "medium"
            elif hit_o and any(len(o) >= 4 and df_map.get(o, 0) <= 2 for o in hit_o):
                conf, tier = 0.65, "low"
            elif hit_e and (hit_a or hit_o):
                conf, tier = 0.45, "weak"
            else:
                continue

            # Pick highest confidence first; on tie, earliest position in prose.
            cand = {
                "para_idx": p["para_idx"],
                "line_no": p["line_no"],
                "sent_idx": s_idx,
                "pos": s_pos,
                "confidence": round(conf, 2),
                "tier": tier,
                "entities": used_e,
                "actions": used_a,
                "objects": used_o,
                "phrases": hit_ph,
                "evidence": s_text[:90],
            }
            if best is None or cand["confidence"] > best["confidence"] or (
                cand["confidence"] == best["confidence"] and cand["pos"] < best["pos"]
            ):
                best = cand
    return best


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
    lines = body.splitlines()
    if lines and lines[0].lstrip().startswith("#"):
        body_no_title = "\n".join(lines[1:])
        title_line_offset = 1
    else:
        body_no_title = body
        title_line_offset = 0

    paras = _split_paragraphs_with_offsets(body_no_title)
    for p in paras:
        p["line_no"] += title_line_offset

    blocking: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    event_anchors_out: list[dict[str, Any]] = []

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
        if sc.get("location"):
            known_names.add(str(sc["location"]))
        for k in ("resources_before", "resources_after"):
            if isinstance(sc.get(k), dict):
                known_names.update(str(rn) for rn in sc[k].keys())

    # Pre-extract DF over all event & blind-spot candidate tokens.
    all_scene_sigs: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
    token_pool: set[str] = set()
    for sc in scenes:
        sid = str(sc.get("scene_id") or "scene")
        ev_specs = [
            ("trigger_event", str(sc.get("trigger_event") or "")),
            ("protagonist_action", str(sc.get("protagonist_action") or "")),
            ("direct_consequence", str(sc.get("direct_consequence") or "")),
        ]
        built: list[tuple[str, str, dict[str, Any]]] = []
        for idx_ev, (lbl, txt) in enumerate(ev_specs):
            others = [t for j, (_, t) in enumerate(ev_specs) if j != idx_ev]
            sig = _extract_event_signature(txt, known_names, others)
            token_pool.update(sig["actions"] + sig["objects"] + sig["exact_phrases"])
            built.append((lbl, txt, sig))
        all_scene_sigs[sid] = built
        for p in sc.get("participants", []):
            for bs in p.get("does_not_know", []):
                token_pool.update(_anchor_keywords(str(bs).strip(), limit=4))

    df_map = _compute_paragraph_df(token_pool, paras)

    for sc in scenes:
        sid = str(sc.get("scene_id") or "scene")

        # 1. Scene participants presence & 3. Knowledge boundary check.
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
                for blind_spot in p.get("does_not_know", []):
                    bs_str = str(blind_spot).strip()
                    bs_anchors = [
                        a for a in _anchor_keywords(bs_str, limit=4)
                        if not _is_generic_background(a, df_map, len(paras))
                    ]
                    if not bs_anchors:
                        continue
                    for idx_ln, ln in enumerate(lines, 1):
                        if pname in ln and any(a in ln for a in bs_anchors):
                            if re.search(r"不知道|不知|没听说|猜不到|并不清楚|未察觉|毫不知情|无从得知|忘了|记不清", ln):
                                continue
                            matched_bs = [a for a in bs_anchors if a in ln]
                            candidates.append({
                                "check": "possible_knowledge_leak",
                                "severity": "REVIEW_REQUIRED",
                                "scene_id": sid,
                                "line": idx_ln,
                                "confidence": 0.72 if len(matched_bs) >= 2 else 0.55,
                                "anchor_evidence": {"participant": pname, "matched_terms": matched_bs},
                                "detail": f"行 L{idx_ln} 同时出现 '{pname}' 与其不知情事项 '{bs_str}' 的非通用锚点（须核查是否未卜先知）",
                                "evidence": ln.strip()[:80],
                                "auditor": "Logic Auditor",
                            })

        # 2. Key event order via multi-term co-occurrence + DF background suppression.
        built_evs = all_scene_sigs.get(sid, [])
        order_candidates: list[tuple[str, dict[str, Any]]] = []
        for idx_ev, (label, ev_text, sig) in enumerate(built_evs):
            if not ev_text.strip():
                continue
            other_tokens: set[str] = set()
            for j, (_, _, osig) in enumerate(built_evs):
                if j != idx_ev:
                    other_tokens.update(osig["actions"] + osig["objects"] + osig["exact_phrases"])
            match = _match_event_in_prose(sig, paras, df_map, other_sig_tokens=other_tokens)
            event_anchors_out.append({
                "scene_id": sid,
                "event": label,
                "matched": match is not None,
                "confidence": match["confidence"] if match else 0.0,
                "tier": match["tier"] if match else "none",
                "para_idx": match["para_idx"] if match else None,
                "line": match["line_no"] if match else None,
                "anchor_evidence": {
                    "entities": match["entities"],
                    "actions": match["actions"],
                    "objects": match["objects"],
                    "phrases": match["phrases"],
                } if match else {"entities": [], "actions": [], "objects": [], "phrases": []},
                "evidence_snippet": match["evidence"] if match else "",
            })
            if match is None:
                candidates.append({
                    "check": "event_anchor_not_found",
                    "severity": "REVIEW_REQUIRED",
                    "scene_id": sid,
                    "confidence": 0.50,
                    "anchor_evidence": {"expected_entities": sig["entities"], "expected_actions": sig["actions"], "expected_objects": sig["objects"]},
                    "detail": f"未在正文中命中 '{label}'（{ev_text[:40]}）的多词共现锚点，请核查关键事件是否写漏或改写过度",
                    "auditor": "Logic Auditor",
                })
            elif match["confidence"] >= 0.70:
                # ONLY medium/high multi-term co-occurrence matches may participate in event order checks!
                order_candidates.append((label, match))

        for (lbl_a, ma), (lbl_b, mb) in zip(order_candidates, order_candidates[1:]):
            # Disjoint non-entity anchor check prevents self-echo inversion.
            non_ent_a = set(ma["actions"] + ma["objects"] + ma["phrases"])
            non_ent_b = set(mb["actions"] + mb["objects"] + mb["phrases"])
            if non_ent_a and non_ent_b and non_ent_a.isdisjoint(non_ent_b):
                inverted = (mb["para_idx"] < ma["para_idx"]) or (
                    mb["para_idx"] == ma["para_idx"] and mb["sent_idx"] < ma["sent_idx"]
                )
                if inverted:
                    conf = round(min(ma["confidence"], mb["confidence"]), 2)
                    candidates.append({
                        "check": "event_order_mismatch",
                        "severity": "REVIEW_REQUIRED",
                        "scene_id": sid,
                        "confidence": conf,
                        "anchor_evidence": {
                            "earlier_expected": {"event": lbl_a, "line": ma["line_no"], "para": ma["para_idx"], "anchors": sorted(non_ent_a), "entities": ma["entities"], "confidence": ma["confidence"]},
                            "later_expected": {"event": lbl_b, "line": mb["line_no"], "para": mb["para_idx"], "anchors": sorted(non_ent_b), "entities": mb["entities"], "confidence": mb["confidence"]},
                        },
                        "detail": (
                            f"关键事件先后疑似倒置（置信度 {conf:.2f}）：'{lbl_b}'(L{mb['line_no']}, 共现={sorted(non_ent_b)[:3]}) "
                            f"出现在 '{lbl_a}'(L{ma['line_no']}, 共现={sorted(non_ent_a)[:3]}) 之前"
                        ),
                        "evidence": f"{mb['evidence'][:45]} || {ma['evidence'][:45]}",
                        "auditor": "Logic Auditor",
                    })

    # 4. Chapter-level resource reconciliation against final scene settlement.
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
            "confidence": 0.70,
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
                "confidence": 0.68,
                "detail": f"正文出现未在因果图/实体表登记的强调道具/术语：'{term}'",
                "evidence": s[:80],
                "auditor": "Logic Auditor",
            })
        for rm in RULE_CUE_RE.finditer(s):
            rule_txt = rm.group(1).strip()
            r_anchors = [a for a in _anchor_keywords(rule_txt, limit=3) if not _is_generic_background(a, df_map, len(paras))]
            if r_anchors and not any(a in graph_corpus for a in r_anchors):
                candidates.append({
                    "check": "undeclared_rule_in_prose",
                    "severity": "REVIEW_REQUIRED",
                    "line": idx_ln,
                    "confidence": 0.72,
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
        "note": "事件顺序仅在唯一实体+动作+对象多词共现（置信度>=0.70）且经段落词频过滤后触发；无法确定性裁决项输出至 candidates_for_logic_auditor。",
        "blocking_count": len(blocking),
        "candidate_count": len(candidates),
        "blocking": blocking,
        "event_anchors": event_anchors_out,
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
        conf = f" conf={c['confidence']}" if "confidence" in c else ""
        lines.append(f"  [AUDITOR]{conf} {loc}({c['check']}) {c['detail']}")
    return lines
