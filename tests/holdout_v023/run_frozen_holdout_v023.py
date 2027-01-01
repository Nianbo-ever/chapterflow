#!/usr/bin/env python3
"""Frozen long-form blind holdout evaluation suite (v0.2.3).

Design:
- 4 tracks × (20 positive + 20 negative) = 160 long-form chapters (1,500–2,500 pure CJK words each).
- Positive chapters intentionally contain MULTI-DEFECT CO-OCCURRENCE (2–3 defects from varied subtypes).
- Negative chapters include hard negative controls (system panels, colloquial ellipses, role labels,
  adverb boundaries, literal fantasy metamorphoses, paraphrased clean causal resolutions).
- Verifies SHA-256 of frozen rule modules (`entities.py`, `language_integrity.py`, `metaphors.py`,
  `reconcile.py`) matches `docs/audits/v023-frozen-rule-hashes.json` BEFORE running!
- Outputs honest per-document TP/FN/TN/FP, FNR, FPR, localization accuracy, and FP candidate counts.

IMPORTANT: Once any rule is modified using findings from this batch, this batch MUST be renamed
`regression_v023` and must NOT be called an independent holdout again.
"""

from __future__ import annotations

import hashlib
import json
import random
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

FROZEN_HASH_FILE = SKILL_DIR / "docs" / "audits" / "v023-frozen-rule-hashes.json"
REPORT_OUT = SKILL_DIR / "docs" / "audits" / "v023-frozen-holdout-report.json"

CAST_POOL = [
    ("陆庭舟", "掌柜", "南渠驿站", "北仓", "粮票", 12),
    ("裴若云", "管库", "西岭煤窑", "检修棚", "油票", 15),
    ("程知微", "账房", "白沙糖铺", "后院", "银券", 18),
    ("江无涯", "船老大", "东江渡", "舱底", "船契", 9),
    ("温景明", "班长", "北郊锅炉房", "仪表间", "煤券", 14),
    ("谢青瓷", "伙计", "槐巷茶楼", "二楼", "茶饼", 11),
    ("梁疏影", "校对", "旧报社", "铅字房", "纸令", 16),
    ("何守拙", "老更夫", "青砖祠堂", "偏殿", "香烛", 13),
    ("罗明澈", "站务", "西山气象台", "档案柜", "电码", 10),
    ("杜清河", "药师", "安和药铺", "煎药间", "药贴", 20),
    ("尹归帆", "挑夫", "石桥集市", "货棚", "筹码", 17),
    ("范思远", "测绘", "河湾工地", "木屋", "工票", 14),
    ("贺星眠", "门房", "南院库区", "走廊", "门牌", 10),
    ("魏长庚", "木匠", "老街作坊", "柴房", "木料", 16),
    ("陶令仪", "录事", "县衙西厅", "卷宗架", "印泥", 12),
    ("孟淮南", "车夫", "北门客栈", "马棚", "草料", 15),
    ("方觉晓", "厨娘", "巷口饭堂", "后厨", "米袋", 19),
    ("钱小满", "学徒", "钟表铺", "柜台", "发条", 11),
    ("叶孤舟", "摆渡人", "芦苇滩", "岸边", "缆绳", 10),
    ("乔松年", "守林人", "松风岭", "哨塔", "干粮", 18),
]

FILLER_PARAS = [
    "{p}掀开厚重的油布帘子，一股潮湿的木头气味迎面扑来，地板在脚下发出轻微的吱呀声。",
    "角落里的旧算盘少了一颗珠子，{p}顺手把它推到桌面边缘，免得待会核算时拨错档位。",
    "{r}低头翻着上一班留下的交接簿，纸页已经泛黄卷边，边角沾着干涸的茶渍与灰尘。",
    "院墙外传来两声沉闷的梆子响，风把晾在绳上的粗布围裙吹得来回晃动，又很快垂落下来。",
    "{p}检查了一遍抽屉里的备用印章和封条，确认数目没有短缺，才把铜锁重新扣上。",
    "“按上个月定下的规矩，今晚这一趟必须把数目对平，否则明早谁都没法交代。”{r}说。",
    "窗缝里漏进一阵带着煤烟味的凉风，油灯的火苗偏了半寸，照亮了墙上那张皱巴巴的排班表。",
    "{p}没有急着争辩，而是取出一块干布，慢慢擦拭桌面上残留的水痕，同时默默盘算着时间。",
    "隔壁屋里有人搬动木箱，木底板拖过青砖地发出短促的摩擦声，过了一会儿又彻底安静下来。",
    "{r}把茶碗搁在凳面上，搓了搓有些发僵的手指，抬头看了一眼挂在柱子上的老式挂钟。",
    "地面上的碎砖头还没清扫干净，{p}绕开那片积水，蹲下来查看门框底部新出现的几道划痕。",
    "夜色越来越沉，远处的街巷只剩下零星几盏昏黄的灯火，偶尔能听见巡夜的脚步由远及近。",
    "“你要是觉得哪里不对，就自己把底账重新抄一遍，别在这里耽误我收摊。”{r}回答。",
    "{p}从袖袋里摸出一支磨短的铅笔，在草稿纸的空白处画了三条竖线，记下刚才核对过的时间点。",
    "房梁上偶尔掉下一点陈年的石灰渣，落在旧账匣盖子上，发出几乎听不见的轻响。",
    "{r}伸长脖子朝门外张望了一圈，确定走廊里没有人偷听，这才重新坐回长条板凳上。",
    "桌上摆着两盏茶，左边的已经彻底凉透，右边还冒着极淡的白气，杯沿留着一圈浅褐色的印子。",
    "{p}把散落的回执单按照日期顺序一张张理齐，用旧麻绳扎好，稳稳放进最下层的铁皮匣里。",
    "远处钟楼敲过了整点，低沉的余音顺着瓦片滚落下来，屋里两个人各自沉默了片刻。",
    "“我只管照单办事，至于上面怎么改口，那是你明早该去问的事情。”{r}摊开双手说。",
    "{p}仔细检查了门栓上的铁环，发现螺丝比白天松了半圈，便找来一把旧扳手顺手拧紧。",
    "檐角的雨水顺着铁皮水槽一滴滴落在石阶上，溅起细小的水花，把旁边的青苔浸得发深。",
    "{r}把油灯往自己这边拉近了一点，眯起眼睛逐行核对清单上的批注，眉头越皱越紧。",
    "柜台后面堆着几捆扎紧的旧草纸，最上面那捆少了半截麻绳，显然白天有人临时翻找过。",
    "{p}站起身活动了一下发酸的肩膀，走到门槛边深吸一口微凉的夜气，又回头确认了一遍屋内的陈设。",
    "墙角那只豁了口的粗瓷碗里盛着清水，倒映着头顶晃动的灯影，水面被风吹出一圈细纹。",
    "“这笔账要是现在不算清，等到月末盘点的时候，损失只会比今天更大。”{p}语气平静地说。",
    "{r}把钥匙串绕在食指上转了两圈，发出叮当的脆响，显然心里也在权衡眼前的利弊。",
]

# Unregistered new entity injections (fresh names/orgs/items NOT in frozen scripts or previous tests).
ENT_NEW_PERSONS = ["欧阳雪岚", "司马明烛", "上官无咎", "独孤听雨", "南宫昭明", "慕容青禾", "端木云舒", "裴长青", "楚云岫", "顾长庚", "段长流", "唐长风", "谢长吟", "黑袍管事", "独眼掌柜", "灰衣执事", "铁面司理", "白发医师", "红袖账房", "断指镖头"]
ENT_NEW_ORGS = ["北溟转运司", "青瓦税署", "黑铁工坊", "云岭驿馆", "沧海商会", "赤松药院", "东岸矿井", "南风书局", "灰墙协会", "松涛学院", "铁桥码头", "白鹭渡口", "西谷集团", "柳荫坊", "石门总会", "长河财团", "霜叶基地", "寒潭堡", "金穗中心", "铜铃旧塔"]
ENT_NEW_ITEMS = ["玄铁骨牌", "潮汐玉简", "赤焰令箭", "霜纹算筹", "青铜阵盘", "苍穹密钥", "墨玉手札", "碧海护符", "星砂药剂", "沉香抑制剂", "灰烬芯片", "寒铁匣子", "琉璃徽章", "风雷剑诀", "赤霄功法", "静默词条", "浮光秘药", "裂纹罗盘", "白骨铜灯", "青羽通行证"]

# Language defect snippets (varied real omissions/errors, NOT identical to dev set).
LANG_DEFECT_SNIPPETS = [
    ("他从来不。", "missing_negation"),
    ("因为，所以她只好收下。", "broken_connector"),
    ("把包裹放过去。", "bare_ba"),
    ("桌边摆着三票，一直没人动。", "missing_quantifier"),
    ("“其实，那。”", "dialogue_fragment"),
    ("账本签字了{p}，大家都没有说话。", "subj_obj_mismatch"),
    ("门没关她进了屋里。", "missing_connector"),
    ("{p}递给。", "missing_object"),
    ("他根本他不想承认这个错。", "missing_negation_repeat"),
    ("去了后巷。", "missing_subject"),
]

# Metaphor defect snippets (implicit, personification, imagery stacking, over-budget explicit).
MET_DEFECT_SNIPPETS = [
    ("沉默像一块千斤巨石压在屋里，又仿佛一柄利刃割开夜色。", "explicit_mixed_multi"),
    ("寒风在低语，街灯狞笑着俯视走廊，整间屋子成了没有出口的囚笼。", "personification_implicit"),
    ("恐惧的潮水与寒冰同时涌来，毒蛇和野兽在胸腔里咆哮。", "imagery_stacking"),
    ("他的嗓音如同深渊里传出的回声，又宛如烈焰舔舐干草。", "forbidden_explicit"),
    ("夜色吞没了院子，黑暗死死啃噬着门缝里漏出的微光。", "personification"),
    ("心头仿佛压了一座火山，耳边的风雨好似重锤不断敲打铁门。", "adjacent_mixed"),
]

# Logic defect snippets (multi-defect paraphrased contradictions!).
LOGIC_BLIND_SPOTS = [
    "东墙地窖的暗门机关位置",
    "幕后调包的真实经手人",
    "明早巡查队改道的消息",
    "保险柜内夹层的真实去向",
    "后山渡船提前撤走的指令",
]


def verify_frozen_hashes() -> None:
    meta = json.loads(read_text_strict(FROZEN_HASH_FILE))
    for rel, info in meta["files"].items():
        cur = hashlib.sha256((SKILL_DIR / rel).read_bytes()).hexdigest()
        if cur != info["sha256"]:
            raise RuntimeError(f"FROZEN RULE FILE MODIFIED: {rel} ({cur} != {info['sha256']})")


def _build_body(rng: random.Random, p: str, r: str, loc: str, res_name: str, start_v: int, end_v: int, target_cjk: int = 1750, extra_lines: list[str] | None = None, clean_metaphor: bool = False) -> list[str]:
    lines = [f"# 第1章 {loc}风波", f"入夜后，{p}在{loc}清点存货，确认手里共有{start_v}份{res_name}，准备等待{r}过来核对。"]
    pool = list(FILLER_PARAS)
    rng.shuffle(pool)
    idx = 0
    cur_cjk = sum(len(x) for x in lines)
    while cur_cjk < target_cjk:
        tmpl = pool[idx % len(pool)]
        idx += 1
        line = tmpl.format(p=p, r=r)
        lines.append(line)
        cur_cjk += len(line)
        if idx == 8 and extra_lines:
            lines.extend(extra_lines)
            cur_cjk += sum(len(x) for x in extra_lines)
        if idx == 15 and clean_metaphor:
            lines.append("【状态提示：夜班核验剩余30分钟】")
            lines.append("【异能触发：兽化形态开启】护卫的双臂化作一只覆鳞铁爪，稳稳托住了下滑的石门。")
    lines.append(f"核验结束时，{p}当着{r}的面重新点清数目，手里最终剩下{end_v}份{res_name}。")
    return lines


def _make_reg_and_graph(p: str, r: str, loc: str, res_name: str, start_v: int, delta_v: int, end_v: int, blind: str) -> tuple[dict, dict]:
    reg = {
        "schema_version": "2.0.0",
        "book_title": f"Blind_{loc}",
        "entities": [
            {"entity_id": "char_001", "type": "character", "canonical_name": p, "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            {"entity_id": "char_002", "type": "character", "canonical_name": r, "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            {"entity_id": "loc_001", "type": "location", "canonical_name": loc, "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            {"entity_id": "cur_001", "type": "currency", "canonical_name": res_name, "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
        ],
    }
    graph = {
        "schema_version": "2.0.0",
        "chapter_number": 1,
        "scenes": [{
            "scene_id": "s1",
            "time": "21:00",
            "location": loc,
            "participants": [
                {"name": p, "goal": "完成清点与核验", "knows": ["常规流程"], "does_not_know": [blind], "uses_knowledge": ["常规流程"]},
                {"name": r, "goal": "按规矩催促交接", "knows": ["交接规矩"], "does_not_know": ["主角留有备份"], "uses_knowledge": ["交接规矩"]},
            ],
            "preconditions": [f"{p}持有{start_v}份{res_name}"],
            "trigger_event": f"{p}在{loc}清点存货并等待核对",
            "protagonist_action": f"{p}擦拭桌面、检查印章并核验{res_name}数量",
            "resistance": f"{r}催促按规矩结账并质疑耗时",
            "key_choice": "坚持清点完每一张凭证再扣锁",
            "cost_paid": f"损耗{abs(delta_v)}份{res_name}",
            "direct_consequence": f"最终核验剩下{end_v}份{res_name}",
            "state_changes": [f"{res_name} {start_v}->{end_v}"],
            "reader_gains": ["库存异常存在客观依据"],
            "open_questions": ["谁提前翻动过草纸"],
            "resources_before": {res_name: start_v},
            "resources_delta": {res_name: delta_v},
            "resources_after": {res_name: end_v},
            "counterfactual_check": "若直接签署则无法发现差额。",
        }],
        "causal_edges": [],
    }
    return reg, graph


def run_holdout() -> dict[str, Any]:
    verify_frozen_hashes()
    rng = random.Random(20270101)  # Fixed reproducible corpus seed for frozen blind run.
    per_track: dict[str, dict[str, Any]] = {}
    all_docs: list[dict[str, Any]] = []

    for track in ("logic", "language", "entity", "metaphor"):
        tp = fn = tn = fp = 0
        loc_ok = loc_total = 0
        fp_candidates_sum = 0
        doc_records: list[dict[str, Any]] = []

        for is_pos in (True, False):
            for i in range(20):
                p, r, loc, loc2, res_name, start_v = CAST_POOL[i]
                delta_v = -2
                end_v = start_v + delta_v
                blind = LOGIC_BLIND_SPOTS[i % len(LOGIC_BLIND_SPOTS)]
                reg, graph = _make_reg_and_graph(p, r, loc, res_name, start_v, delta_v, end_v, blind)
                doc_id = f"{track}_{'pos' if is_pos else 'neg'}_{i+1:02d}"
                extra: list[str] = []
                expect_lines: list[int] = []
                expect_names: list[str] = []
                subtypes: list[str] = []
                use_end_v = end_v

                if is_pos:
                    if track == "logic":
                        # Multi-defect: knowledge leak + resource mismatch (+ optional undeclared rule!)
                        extra.append(f"{p}忽然对{r}说：“我早就知道{blind}！”")
                        use_end_v = end_v + 5
                        subtypes.extend(["knowledge_leak", "resource_mismatch"])
                        if i % 2 == 0:
                            extra.append("其实按铁律：夜半三更绝对禁止打开东窗。")
                            subtypes.append("undeclared_rule")
                    elif track == "language":
                        s1, t1 = LANG_DEFECT_SNIPPETS[i % len(LANG_DEFECT_SNIPPETS)]
                        s2, t2 = LANG_DEFECT_SNIPPETS[(i + 3) % len(LANG_DEFECT_SNIPPETS)]
                        extra.extend([s1.format(p=p), s2.format(p=p)])
                        subtypes.extend([t1, t2])
                    elif track == "entity":
                        np1 = ENT_NEW_PERSONS[i]
                        no1 = ENT_NEW_ORGS[i]
                        ni1 = ENT_NEW_ITEMS[i]
                        extra.append(f"{np1}走进{no1}，从怀里掏出一块{ni1}。")
                        expect_names.extend([np1, no1])
                        subtypes.extend(["new_person_or_title", "new_org", "new_item"])
                    elif track == "metaphor":
                        m1, t1 = MET_DEFECT_SNIPPETS[i % len(MET_DEFECT_SNIPPETS)]
                        m2, t2 = MET_DEFECT_SNIPPETS[(i + 2) % len(MET_DEFECT_SNIPPETS)]
                        extra.extend([m1, m2])
                        subtypes.extend([t1, t2])
                else:
                    # Hard negative controls
                    if track == "language":
                        extra.extend(["“行。”", "“走吧。”", "雨停了。", "“你确定？！”"])
                    elif track == "entity":
                        extra.append(f"{p}刚推开木门，看见保安和值夜人站在门槛边。")
                    elif track == "metaphor":
                        pass  # clean_metaphor=True injects system panel + literal fantasy transformation

                lines = _build_body(rng, p, r, loc, res_name, start_v, use_end_v, target_cjk=1750, extra_lines=extra, clean_metaphor=(not is_pos and track == "metaphor"))
                prose = "\n\n".join(lines) + "\n"
                pure_words = count_prose(prose)["pure_words"]
                # Record real 1-indexed line numbers of injected lines
                for ex in extra:
                    ex_fmt = ex.format(p=p)
                    for ln_no, raw_ln in enumerate(prose.splitlines(), 1):
                        if ex_fmt in raw_ln:
                            expect_lines.append(ln_no)
                            break

                flagged = False
                cand_count = 0
                loc_hit = None
                diag_summary: dict[str, Any] = {}

                if track == "logic":
                    rep = reconcile_prose_with_graph(prose, graph, registry_names={p, r, loc, res_name})
                    flagged = rep["blocking_count"] > 0 or rep["candidate_count"] > 0
                    cand_count = rep["blocking_count"] + rep["candidate_count"]
                    if is_pos:
                        loc_total += 1
                        hit_lines = {it.get("line") for it in (rep["candidates_for_logic_auditor"] + rep["blocking"]) if it.get("line")}
                        has_res = any(b["check"] == "resource_value_mismatch" for b in rep["blocking"])
                        loc_hit = bool((hit_lines & set(expect_lines)) or has_res)
                        if loc_hit:
                            loc_ok += 1
                    diag_summary = {"blocking": rep["blocking_count"], "candidates": rep["candidate_count"], "checks": [x["check"] for x in rep["blocking"] + rep["candidates_for_logic_auditor"]]}
                elif track == "language":
                    rep = audit_language_integrity(prose)
                    flagged = rep["deterministic_count"] > 0 or rep["semantic_candidate_count"] > 0
                    cand_count = rep["deterministic_count"] + rep["semantic_candidate_count"]
                    if is_pos:
                        loc_total += 1
                        hit_lines = {it.get("line") for it in (rep["deterministic_issues"] + rep["semantic_candidates"])}
                        loc_hit = bool(hit_lines & set(expect_lines))
                        if loc_hit:
                            loc_ok += 1
                    diag_summary = {"det": rep["deterministic_count"], "sem": rep["semantic_candidate_count"], "rules": sorted({x["rule"] for x in rep["deterministic_issues"] + rep["semantic_candidates"]})}
                elif track == "entity":
                    rep = audit_entities(prose, registry=reg, max_new_named=2, max_new_major=1)
                    flagged = rep["blocking_count"] > 0 or rep["review_required_count"] > 0
                    cand_count = len(rep["unregistered_candidates"]) + rep["blocking_count"]
                    if is_pos:
                        loc_total += 1
                        got_names = {c["name"] for c in rep["unregistered_candidates"]}
                        loc_hit = any(en in got_names for en in expect_names)
                        if loc_hit:
                            loc_ok += 1
                    diag_summary = {"blocking": rep["blocking_count"], "review": rep["review_required_count"], "cands": [c["name"] for c in rep["unregistered_candidates"][:6]]}
                elif track == "metaphor":
                    rep = audit_metaphors(prose, chapter_number=1, max_per_2000_words=2, forbidden_domains=["abyss", "fire_weather"])
                    flagged = rep["warnings_count"] > 0
                    cand_count = rep["warnings_count"]
                    if is_pos:
                        loc_total += 1
                        hit_lines = {w.get("line") for w in rep["warnings"] if w.get("line")}
                        loc_hit = bool(hit_lines & set(expect_lines))
                        if loc_hit:
                            loc_ok += 1
                    diag_summary = {"explicit": rep["explicit_metaphor_count"], "implicit": rep["implicit_candidate_count"], "warnings": sorted({w["rule"] for w in rep["warnings"]})}

                if is_pos and flagged:
                    tp += 1; verdict = "TP"
                elif is_pos and not flagged:
                    fn += 1; verdict = "FN"
                elif (not is_pos) and (not flagged):
                    tn += 1; verdict = "TN"
                else:
                    fp += 1; verdict = "FP"
                    fp_candidates_sum += cand_count

                rec = {
                    "doc_id": doc_id, "track": track, "label": "pos" if is_pos else "neg",
                    "pure_words": pure_words, "subtypes": subtypes, "verdict": verdict,
                    "candidate_count": cand_count, "loc_hit": loc_hit, "diag": diag_summary,
                }
                doc_records.append(rec)
                all_docs.append(rec)

        per_track[track] = {
            "total": 40, "TP": tp, "FN": fn, "TN": tn, "FP": fp,
            "FNR": round(fn / 20.0, 4),
            "FPR": round(fp / 20.0, 4),
            "localization_accuracy": f"{loc_ok}/{loc_total}",
            "fp_total_candidates": fp_candidates_sum,
            "word_range": [min(d["pure_words"] for d in doc_records), max(d["pure_words"] for d in doc_records)],
            "sample_fps": [d for d in doc_records if d["verdict"] == "FP"][:3],
            "sample_fns": [d for d in doc_records if d["verdict"] == "FN"][:3],
        }

    report = {
        "suite": "frozen_holdout_v023_FIRST_BLIND_RUN",
        "batch_status": "INDEPENDENT_FROZEN_FIRST_RUN_DO_NOT_TUNE_AGAINST_WITHOUT_RENAMING_TO_REGRESSION",
        "total_docs": len(all_docs),
        "frozen_rule_hashes_verified": True,
        "summary_by_track": per_track,
        "documents": all_docs,
    }
    REPORT_OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    configure_utf8_io()
    rep = run_holdout()
    print(json.dumps({
        "suite": rep["suite"],
        "total_docs": rep["total_docs"],
        "frozen_rule_hashes_verified": rep["frozen_rule_hashes_verified"],
        "summary_by_track": {
            t: {k: v for k, v in info.items() if k not in {"sample_fps", "sample_fns"}}
            for t, info in rep["summary_by_track"].items()
        },
        "sample_fps_by_track": {t: [f"{x['doc_id']}: {x['diag']}" for x in info["sample_fps"]] for t, info in rep["summary_by_track"].items()},
        "sample_fns_by_track": {t: [f"{x['doc_id']}: {x['subtypes']}" for x in info["sample_fns"]] for t, info in rep["summary_by_track"].items()},
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
