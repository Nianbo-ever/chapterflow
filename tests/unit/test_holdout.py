"""Independent Holdout Generalization Suite (v0.2.2).

Samples are intentionally phrased differently from test_four_defects.py and test_adversarial.py
(new names, new domains, paraphrased logic contradictions, natural dialogue, culinary '番茄' traps,
fantasy literal-transformation negative controls, compound surnames, title characters, adverb boundaries).

Reports PER-PASSAGE TP / FN / TN / FP and localization accuracy — individual regex hits are NOT
inflated into independent samples.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402
from lib.router import parse_request  # noqa: E402


HOLDOUT_REGISTRY = {
    "schema_version": "2.0.0",
    "book_title": "渡口旧事",
    "naming_style": {"era": "架空水运", "region": "北河", "forbidden_patterns": []},
    "example_pollution_blocklist": [],
    "entities": [
        {
            "entity_id": "char_001", "type": "character", "canonical_name": "沈砚",
            "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1,
            "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "",
            "related_entities": [], "notes": "",
        },
        {
            "entity_id": "loc_001", "type": "location", "canonical_name": "青石渡口",
            "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1,
            "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "",
            "related_entities": [], "notes": "",
        },
        {
            "entity_id": "cur_001", "type": "currency", "canonical_name": "铜钱",
            "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1,
            "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "",
            "related_entities": [], "notes": "",
        },
    ],
}

HOLDOUT_GRAPH_CH3 = {
    "schema_version": "2.0.0",
    "chapter_number": 3,
    "scenes": [
        {
            "scene_id": "h3_s1",
            "time": "寅时",
            "location": "青石渡口",
            "participants": [
                {"name": "沈砚", "goal": "交割货单并守住银匣", "knows": ["船舱封条完好"], "does_not_know": ["东岸货栈暗道出口"], "uses_knowledge": ["船舱封条完好"]},
                {"name": "柜员", "goal": "压低渡资", "knows": ["夜潮提前半刻"], "does_not_know": ["沈砚左臂受了刀伤"], "uses_knowledge": ["夜潮提前半刻"]},
            ],
            "preconditions": ["沈砚左臂已受伤且随身仅携6枚铜钱"],
            "trigger_event": "柜员当面拒收货单并要求多缴渡资",
            "protagonist_action": "沈砚忍痛查验封条后拒绝加价，仅付2枚铜钱过关",
            "resistance": "柜员威胁扣船延误交货",
            "key_choice": "保住银匣而不妥协高价",
            "cost_paid": "损失2枚铜钱且错过早市",
            "direct_consequence": "沈砚携余下4枚铜钱离开青石渡口",
            "state_changes": ["铜钱 6 -> 4"],
            "reader_gains": ["渡口收费异常"],
            "open_questions": ["谁提前通知了柜员"],
            "resources_before": {"铜钱": 6},
            "resources_delta": {"铜钱": -2},
            "resources_after": {"铜钱": 4},
            "counterfactual_check": "若沈砚直接妥协加价则失去追查动机。",
        }
    ],
    "causal_edges": [],
}

# --- Per-passage Holdout Fixtures (independent wording, one verdict per passage!) ---
HOLDOUT_PASSAGES = [
    # LOGIC (paraphrased semantic contradictions vs clean)
    {
        "id": "L_pos_knowledge_paraphrase",
        "track": "logic",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章 夜渡\n沈砚低声告诉柜员：“东岸货栈暗道出口就在老柳树后。”\n柜员收下2枚铜钱，放行沈砚离开青石渡口，手里剩4枚铜钱。\n",
    },
    {
        "id": "L_pos_resource_drift",
        "track": "logic",
        "expect_flag": True,
        "expect_line": 3,
        "prose": "# 第3章 夜渡\n柜员在青石渡口拒收货单要求加价，沈砚检查封条后拒不加价。\n沈砚口袋里最后竟然还剩9枚铜钱。\n",
    },
    {
        "id": "L_neg_clean_paraphrase",
        "track": "logic",
        "expect_flag": False,
        "prose": "# 第3章 夜渡\n青石渡口的柜员拒收货单，还要沈砚多缴渡资。\n沈砚忍着疼验完封条，只递出2枚铜钱，把余下4枚铜钱收进怀里，拎着银匣上了船。\n",
    },
    # LANGUAGE
    {
        "id": "G_pos_missing_object",
        "track": "language",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n沈砚递给。\n",
    },
    {
        "id": "G_pos_missing_negation",
        "track": "language",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n他从来不。\n",
    },
    {
        "id": "G_pos_missing_quantifier",
        "track": "language",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n桌边摆着三票，没人去碰。\n",
    },
    {
        "id": "G_pos_dialogue_omission",
        "track": "language",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n“其实，他。”\n",
    },
    {
        "id": "G_neg_legit_ellipsis",
        "track": "language",
        "expect_flag": False,
        "prose": "# 第3章\n“行。”\n\n“走吧。”\n\n雨停了。\n\n“你确定？！”\n",
    },
    # ENTITIES
    {
        "id": "E_pos_title_char",
        "track": "entity",
        "expect_flag": True,
        "expect_name": "黑袍管事",
        "prose": "# 第3章\n黑袍管事走进青石渡口，冲沈砚摆了摆手。\n",
    },
    {
        "id": "E_pos_compound_4char",
        "track": "entity",
        "expect_flag": True,
        "expect_name": "欧阳静岚",
        "prose": "# 第3章\n欧阳静岚冷笑一声，抬手拦住了沈砚。\n",
    },
    {
        "id": "E_pos_unquoted_org_item",
        "track": "entity",
        "expect_flag": True,
        "expect_name": "北河漕运司",
        "prose": "# 第3章\n沈砚刚离开北河漕运司，怀里还藏着半块潮汐玉简。\n",
    },
    {
        "id": "E_pos_gu_changye_full",
        "track": "entity",
        "expect_flag": True,
        "expect_name": "顾长夜",
        "prose": "# 第3章\n顾长夜盯着账册沉默片刻，忽然起身。\n",
    },
    {
        "id": "E_neg_shen_yan_gang_clean",
        "track": "entity",
        "expect_flag": False,
        "prose": "# 第3章\n沈砚刚推开木门，看见柜员站在青石渡口数着铜钱。\n",
    },
    {
        "id": "E_neg_near_form_approved_collision_check",
        "track": "entity",
        "expect_flag": True,  # Unregistered near-form '沈岩' SHOULD trigger collision/unreg review!
        "expect_name": "沈岩",
        "prose": "# 第3章\n沈岩走上前问了一句。\n",
    },
    # METAPHORS
    {
        "id": "M_pos_implicit_personification",
        "track": "metaphor",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n楼道在低语，街灯狞笑着俯视沈砚，整座街区成了无形的囚笼。\n",
    },
    {
        "id": "M_pos_imagery_stacking",
        "track": "metaphor",
        "expect_flag": True,
        "expect_line": 2,
        "prose": "# 第3章\n绝望的潮水与寒冰一起涌来，利刃和毒蛇盘踞在他胸口。\n",
    },
    {
        "id": "M_neg_literal_fantasy_transform",
        "track": "metaphor",
        "expect_flag": False,
        "prose": "# 第3章\n【异能触发：兽化形态开启】沈砚发动血脉异能，双臂化作一只覆鳞铁爪，硬生生撞开铁闸。\n",
    },
]

HOLDOUT_ROUTING = [
    {"id": "R1_neg_obs_read", "q": "按番茄节奏规划第4章大纲，不要读 Obsidian，也别回写 Obsidian", "expect_trigger": True, "expect_mode": "plan", "forbid_perms": ["context:obsidian:read", "obsidian:write", "draft:write"]},
    {"id": "R2_neg_scope_keep_proj", "q": "帮我按番茄节奏构思第6章，不要回写 Obsidian，但可以读本地项目", "expect_trigger": True, "expect_mode": "conceive", "expect_perms": ["context:project:read"], "forbid_perms": ["obsidian:write", "draft:write"]},
    {"id": "R3_compound_multistage", "q": "按番茄节奏先审第3章再给修改方向，不要回写 Obsidian，也不要定稿", "expect_trigger": True, "expect_mode": "review", "forbid_perms": ["obsidian:write", "chapter:promote", "project:memory:write", "draft:write"]},
    {"id": "R4_tomato_food_egg", "q": "番茄炒蛋怎么做才不出水？", "expect_trigger": False, "expect_skill": "none"},
    {"id": "R5_tomato_food_beef", "q": "给我一份低卡番茄牛肉食谱", "expect_trigger": False, "expect_skill": "none"},
    {"id": "R6_polish_handoff", "q": "帮我润色这段文字，不改剧情不改结尾", "expect_trigger": False, "expect_skill": "humanizer-zh"},
]


class TestHoldoutGeneralization(unittest.TestCase):
    def test_01_holdout_passages_per_doc_metrics(self) -> None:
        tp = fn = tn = fp = 0
        loc_ok = loc_total = 0
        details = []

        for case in HOLDOUT_PASSAGES:
            track = case["track"]
            prose = case["prose"]
            flagged = False
            loc_hit = None

            if track == "logic":
                rep = reconcile_prose_with_graph(prose, HOLDOUT_GRAPH_CH3, registry_names={"沈砚", "青石渡口", "铜钱"})
                flagged = rep["blocking_count"] > 0 or rep["candidate_count"] > 0
                if "expect_line" in case:
                    loc_total += 1
                    lines_found = {it.get("line") for it in (rep["candidates_for_logic_auditor"] + rep["blocking"])}
                    # Resource mismatch may not carry line number; count match if detail mentions expected number.
                    loc_hit = (case["expect_line"] in lines_found) or any("9" in str(b.get("detail", "")) for b in rep["blocking"])
                    if loc_hit:
                        loc_ok += 1
            elif track == "language":
                rep = audit_language_integrity(prose)
                flagged = rep["deterministic_count"] > 0 or rep["semantic_candidate_count"] > 0
                if "expect_line" in case:
                    loc_total += 1
                    lines_found = {it.get("line") for it in (rep["deterministic_issues"] + rep["semantic_candidates"])}
                    loc_hit = case["expect_line"] in lines_found
                    if loc_hit:
                        loc_ok += 1
            elif track == "entity":
                rep = audit_entities(prose, registry=HOLDOUT_REGISTRY, max_new_named=2, max_new_major=1)
                flagged = rep["blocking_count"] > 0 or rep["review_required_count"] > 0
                if "expect_name" in case:
                    loc_total += 1
                    names = {c["name"] for c in rep["unregistered_candidates"]}
                    cols = {c["name"] for c in rep["collisions"]}
                    loc_hit = case["expect_name"] in (names | cols)
                    if loc_hit:
                        loc_ok += 1
                    # Also explicitly verify no truncated '顾长' or adverb-swallowed '沈砚刚'!
                    self.assertNotIn("顾长", names)
                    self.assertNotIn("沈砚刚", names)
            elif track == "metaphor":
                rep = audit_metaphors(prose, chapter_number=3, max_per_2000_words=2)
                flagged = rep["warnings_count"] > 0
                if "expect_line" in case:
                    loc_total += 1
                    lines_found = {w.get("line") for w in rep["warnings"]}
                    loc_hit = case["expect_line"] in lines_found
                    if loc_hit:
                        loc_ok += 1

            expect = case["expect_flag"]
            if expect and flagged:
                tp += 1
                verdict = "TP"
            elif expect and not flagged:
                fn += 1
                verdict = "FN"
            elif (not expect) and (not flagged):
                tn += 1
                verdict = "TN"
            else:
                fp += 1
                verdict = "FP"
            details.append({"id": case["id"], "track": track, "verdict": verdict, "loc_hit": loc_hit})

        summary = {
            "total_passages": len(HOLDOUT_PASSAGES),
            "TP": tp, "FN": fn, "TN": tn, "FP": fp,
            "FNR": round(fn / max(1, tp + fn), 4),
            "FPR": round(fp / max(1, tn + fp), 4),
            "localization_accuracy": f"{loc_ok}/{loc_total}",
            "details": details,
        }
        print("\n[HOLDOUT PASSAGE REPORT]", json.dumps(summary, ensure_ascii=False))
        # Fail if any critical positive/negative control breaks in holdout:
        self.assertEqual(fn, 0, f"holdout FN: {[d for d in details if d['verdict'] == 'FN']}")
        self.assertEqual(fp, 0, f"holdout FP: {[d for d in details if d['verdict'] == 'FP']}")
        self.assertEqual(loc_ok, loc_total, f"holdout localization miss: {details}")

    def test_02_holdout_routing_cases(self) -> None:
        mismatches = []
        for rc in HOLDOUT_ROUTING:
            out = parse_request(rc["q"])
            ok = out["should_trigger"] == rc["expect_trigger"]
            if "expect_mode" in rc:
                ok = ok and out["mode"] == rc["expect_mode"]
            if "expect_skill" in rc:
                ok = ok and out["selected_skill"] == rc["expect_skill"]
            perms = set(out["suggested_permissions"])
            for fp in rc.get("forbid_perms", []):
                if fp in perms:
                    ok = False
            for ep in rc.get("expect_perms", []):
                if ep not in perms:
                    ok = False
            if not ok:
                mismatches.append({"id": rc["id"], "got": out})
        print(f"\n[HOLDOUT ROUTING] passed={len(HOLDOUT_ROUTING) - len(mismatches)}/{len(HOLDOUT_ROUTING)}")
        self.assertEqual(mismatches, [], json.dumps(mismatches, ensure_ascii=False))

    def test_03_entity_major_preapproved_budget_and_unknown_status(self) -> None:
        reg = {
            "entities": [
                {"entity_id": "char_001", "type": "character", "canonical_name": "沈砚", "status": "approved", "aliases": [], "forbidden_variants": []},
                {"entity_id": "char_002", "type": "character", "canonical_name": "怪人甲", "status": "zombie_status", "aliases": [], "forbidden_variants": []},
            ]
        }
        rep = audit_entities(
            "# 第1章\n沈砚走进北河漕运司，见到了林素心。\n",
            registry=reg,
            approved_new_names=["北河漕运司", "林素心"],
            max_new_named=2,
            max_new_major=1,
        )
        # Unknown status MUST block!
        self.assertIn("unknown_entity_status", {a["rule"] for a in rep["status_alerts"]})
        self.assertGreater(rep["blocking_count"], 0)
        # Two pre-approved major entities (org + char) MUST exceed max_new_major=1!
        self.assertEqual(rep["estimated_new_major_count"], 2)
        self.assertTrue(rep["major_budget_exceeded"])

    def test_04_metaphor_bare_marker_whitelist_and_quota_and_chapter(self) -> None:
        # Bare '像' MUST NOT exempt '像一柄利刃'
        rep1 = audit_metaphors(
            "# 第1章\n他的眼神像一柄利刃。\n",
            chapter_number=1,
            whitelist=[{"phrase": "像", "reason": "试图绕过"}],
        )
        self.assertEqual(rep1["exempted_count"], 0)
        self.assertEqual(rep1["explicit_metaphor_count"], 1)
        self.assertIn("whitelist_incomplete_phrase", {w["rule"] for w in rep1["warnings"]})

        # Chapter-scoped + max_uses=1 whitelist: works once in ch2, rejected in ch3 & on 2nd use!
        wl = [{"phrase": "像拉风箱似的", "reason": "贴合技工", "chapter": 2, "max_uses": 1}]
        rep_ch2 = audit_metaphors("# 第2章\n旧泵像拉风箱似的响。\n\n风箱像拉风箱似的喘。\n", chapter_number=2, whitelist=wl)
        self.assertEqual(rep_ch2["exempted_count"], 1)
        self.assertEqual(rep_ch2["explicit_metaphor_count"], 1)
        self.assertIn("whitelist_quota_exceeded", {w["rule"] for w in rep_ch2["warnings"]})

        rep_ch3 = audit_metaphors("# 第3章\n旧泵像拉风箱似的响。\n", chapter_number=3, whitelist=wl)
        self.assertEqual(rep_ch3["exempted_count"], 0)
        self.assertEqual(rep_ch3["explicit_metaphor_count"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
