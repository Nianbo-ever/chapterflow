"""Adversarial buried-mine vs clean-control evaluation suite (v0.2.1).

Measures explicit TP / FN / FP / TN, False Negative Rate (漏报率), and False Positive Rate (误报率)
across:
  - Logic ↔ Prose reconciliation
  - Entity governance ('顾长夜', status candidate/retired, org/loc/ability/item/term recall, contamination)
  - Language integrity ('因为，所以他只能点头。', '把东西递过去。', dialogue fragments, missing negation/quantifier/connector, subj-obj mismatch, ambiguous pronoun + legitimate negative controls)
  - Metaphor governance (span-only whitelist, missing reason, short-chapter cap, forbidden domains, implicit/personification/imagery stacking + negative controls)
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


BURIED_MINES_PROSE = """# 第1章 埋雷样章

晚上十点，宋明远走到青灰管理局门口，手里握着校准棱晶，顾长夜冷笑一声盯着他。

“那件事，他。”

旧档案员早已退场，可他忽然又推门走了进来。

周衍在旁边递过一块锈币，低声说：“这是候补新员刚送来的。”

因为，所以他只能点头。把东西递过去。他根本他不知道谁干的，手里还抓着两枪。门没关他进了屋。

账本签字了宋明远，宋明远又看向顾长夜，他把水票放上桌，最后剩下9张水票。

“我早知道幕后主使是东楼主管！”宋明远忽然脱口而出。

其实他心里明白，铁律：夜里不准吹哨。他还掏出一张“幽影通行符”。

记忆像拉风箱似的响了一声，又仿佛一柄利刃切开夜色，宛如深渊在脚下张开。

黑暗吞没了走廊，空气喘息着，这座房间成了没有窗户的囚笼。
"""

CLEAN_CONTROL_PROSE = """# 第1章 干净样章

晚上十点，宋明远在七号水站核对交接表，发现系统里多出了一条凌晨一点的记录。

【警告：水压异常，剩余时间180秒】

“按规矩，延误归档要扣1张水票。”值班员把签字板推到他面前。

“真的？！”

宋明远没有接笔。他先确认旧机械表没有变化，然后拉开旧铁柜取出纸质底单。

“嗯。”

“行。”

灯灭了。

“纸质底单是空的——”

他看着空表，心里明白现在必须留证。他接受处罚，把水票从5张减到了4张。

旧水泵像拉风箱似的响了两声。

最后宋明远把底单放进复印机，机器响了一下，吐出一张带着湿印的纸。

晚安。
"""

ADV_REGISTRY = {
    "schema_version": "2.0.0",
    "book_title": "对抗评测样本",
    "entities": [
        {"entity_id": "char_001", "type": "character", "canonical_name": "宋明远", "status": "approved", "aliases": [], "forbidden_variants": []},
        {"entity_id": "char_002", "type": "character", "canonical_name": "候补新员", "status": "candidate", "aliases": [], "forbidden_variants": []},
        {"entity_id": "char_003", "type": "character", "canonical_name": "旧档案员", "status": "retired", "aliases": [], "forbidden_variants": []},
        {"entity_id": "loc_001", "type": "location", "canonical_name": "七号水站", "status": "approved", "aliases": [], "forbidden_variants": []},
        {"entity_id": "cur_001", "type": "currency", "canonical_name": "水票", "status": "approved", "aliases": [], "forbidden_variants": []},
    ],
}

ADV_GRAPH = {
    "schema_version": "2.0.0",
    "chapter_number": 1,
    "scenes": [
        {
            "scene_id": "s1",
            "time": "22:00",
            "location": "七号水站",
            "participants": [
                {"name": "宋明远", "goal": "核对水票", "knows": ["常规流程"], "does_not_know": ["幕后主使是东楼主管"], "uses_knowledge": ["常规流程"]},
                {"name": "值班员", "goal": "催促签字", "knows": ["系统记录"], "does_not_know": ["底单未丢"], "uses_knowledge": ["系统记录"]},
            ],
            "preconditions": ["七号水站有纸质底单"],
            "trigger_event": "系统多出凌晨一点的记录",
            "protagonist_action": "宋明远核对旧机械表和纸质底单",
            "resistance": "值班员催促签字并扣水票",
            "key_choice": "宁可被扣1张水票也要留证",
            "cost_paid": "水票从5张减为4张",
            "direct_consequence": "确认纸质底单为空且水票剩余4张",
            "state_changes": ["水票 5->4"],
            "reader_gains": ["存在异常记录"],
            "open_questions": ["谁留下的湿印"],
            "resources_before": {"水票": 5},
            "resources_delta": {"水票": -1},
            "resources_after": {"水票": 4},
            "counterfactual_check": "若删除底单则无法证伪。",
        }
    ],
    "causal_edges": [],
}


class TestAdversarialSuite(unittest.TestCase):
    def test_01_buried_mines_vs_clean_control_matrix(self) -> None:
        # Run all 4 checkers on BOTH buried-mine prose and clean-control prose.
        reg_names = {"宋明远", "七号水站", "水票"}

        # --- Buried mines (expected positive detections) ---
        ent_m = audit_entities(BURIED_MINES_PROSE, registry=ADV_REGISTRY, max_new_named=2)
        lang_m = audit_language_integrity(BURIED_MINES_PROSE)
        met_m = audit_metaphors(
            BURIED_MINES_PROSE,
            max_per_2000_words=2,
            forbidden_domains=["abyss"],
            # Whitelist ONLY '像拉风箱似的' -> MUST NOT exempt '利刃' or '深渊' on the SAME LINE!
            whitelist=[{"phrase": "像拉风箱似的", "reason": "贴合机械检修员经验"}, {"phrase": "无理由词", "reason": ""}],
        )
        unreg_names_m = [c["name"] for c in ent_m["unregistered_candidates"] if c["confidence"] >= 0.72]
        rec_m = reconcile_prose_with_graph(BURIED_MINES_PROSE, ADV_GRAPH, registry_names=reg_names, unregistered_entity_names=unreg_names_m)

        # Verify "顾长夜" is captured WHOLE (never truncated to "顾长"!).
        ent_cand_names = {c["name"] for c in ent_m["unregistered_candidates"]}
        self.assertIn("顾长夜", ent_cand_names, f"missing 顾长夜 in {ent_cand_names}")
        self.assertNotIn("顾长", ent_cand_names)

        # Expected positive mines checklist (exact ground truth).
        mine_checks = {
            # Logic / reconciliation
            "logic_missing_participant": any(b["check"] == "missing_scene_participant" for b in rec_m["blocking"]),
            "logic_resource_mismatch": any(b["check"] == "resource_value_mismatch" for b in rec_m["blocking"]),
            "logic_knowledge_leak_candidate": any(c["check"] == "possible_knowledge_leak" for c in rec_m["candidates_for_logic_auditor"]),
            "logic_undeclared_prop": any(c["check"] == "undeclared_prop_or_term" and "幽影通行符" in c["detail"] for c in rec_m["candidates_for_logic_auditor"]),
            "logic_undeclared_rule": any(c["check"] == "undeclared_rule_in_prose" for c in rec_m["candidates_for_logic_auditor"]),
            # Entity governance
            "ent_gu_changye_full": "顾长夜" in ent_cand_names,
            "ent_org_detected": any("青灰管理局" in n for n in ent_cand_names),
            "ent_ability_item_detected": any("校准棱晶" in n for n in ent_cand_names),
            "ent_term_detected": "幽影通行符" in ent_cand_names,
            "ent_candidate_status_alert": any(a["rule"] == "entity_status_candidate_unapproved" for a in ent_m["status_alerts"]),
            "ent_retired_status_blocked": any(a["rule"] == "entity_status_retired_used" for a in ent_m["status_alerts"]),
            "ent_pollution_blocked": any(h["found"] in {"周衍", "锈币"} for h in ent_m["pollution_hits"]),
            # Language integrity
            "lang_yinwei_suoyi": any(c["rule"] == "connector_only_fragment" for c in lang_m["semantic_candidates"]),
            "lang_ba_dongxi": any(c["rule"] == "missing_subject_or_referent_ba" for c in lang_m["semantic_candidates"]),
            "lang_dialogue_fragment": any(c["rule"] == "dialogue_fragment_candidate" for c in lang_m["semantic_candidates"]),
            "lang_missing_quantifier": any(c["rule"] == "missing_quantifier_candidate" for c in lang_m["semantic_candidates"]),
            "lang_missing_connector": any(c["rule"] == "missing_connector_candidate" for c in lang_m["semantic_candidates"]),
            "lang_subj_obj_mismatch": any(c["rule"] == "subject_object_mismatch_candidate" for c in lang_m["semantic_candidates"]),
            "lang_ambiguous_pronoun": any(c["rule"] in {"ambiguous_pronoun_multi_actor", "pronoun_distance_risk"} for c in lang_m["semantic_candidates"]),
            # Metaphors
            "met_span_only_whitelist": met_m["exempted_count"] == 1 and met_m["explicit_metaphor_count"] >= 2,
            "met_whitelist_missing_reason": any(w["rule"] == "whitelist_missing_reason" for w in met_m["warnings"]),
            "met_forbidden_domain": any(w["rule"] == "forbidden_metaphor_domain" for w in met_m["warnings"]),
            "met_implicit_or_personification": met_m["implicit_candidate_count"] >= 2,
        }

        tp = sum(1 for v in mine_checks.values() if v)
        fn = sum(1 for v in mine_checks.values() if not v)
        fnr = fn / len(mine_checks)

        # --- Clean control (negative controls MUST NOT false-positive!) ---
        ent_c = audit_entities(CLEAN_CONTROL_PROSE, registry=ADV_REGISTRY, max_new_named=2)
        lang_c = audit_language_integrity(CLEAN_CONTROL_PROSE)
        met_c = audit_metaphors(
            CLEAN_CONTROL_PROSE,
            max_per_2000_words=2,
            forbidden_domains=["abyss"],
            whitelist=[{"phrase": "像拉风箱似的", "reason": "贴合机械检修员经验"}],
        )
        rec_c = reconcile_prose_with_graph(CLEAN_CONTROL_PROSE, ADV_GRAPH, registry_names=reg_names)

        clean_checks = {
            "clean_ent_no_blocking": ent_c["blocking_count"] == 0,
            "clean_ent_no_false_high_conf": len([c for c in ent_c["unregistered_candidates"] if c["confidence"] >= 0.72]) == 0,
            "clean_lang_allows_mixed_q_bang": lang_c["deterministic_count"] == 0,
            "clean_lang_allows_panel_ellipsis_freeze": lang_c["semantic_candidate_count"] == 0,
            "clean_met_whitelisted_passes": met_c["explicit_metaphor_count"] == 0 and met_c["warnings_count"] == 0,
            "clean_reconcile_no_blocking": rec_c["blocking_count"] == 0,
            "clean_reconcile_no_false_auditor": rec_c["candidate_count"] == 0,
        }

        tn = sum(1 for v in clean_checks.values() if v)
        fp = sum(1 for v in clean_checks.values() if not v)
        fpr = fp / len(clean_checks)

        summary = {
            "TP": tp, "FN": fn, "false_negative_rate": round(fnr, 4),
            "TN": tn, "FP": fp, "false_positive_rate": round(fpr, 4),
            "missed_mines": [k for k, v in mine_checks.items() if not v],
            "false_positives": [k for k, v in clean_checks.items() if not v],
        }
        print("\n[ADVERSARIAL MATRIX]", json.dumps(summary, ensure_ascii=False))
        self.assertEqual(fn, 0, f"missed buried mines: {summary['missed_mines']}")
        self.assertEqual(fp, 0, f"false positives on clean control: {summary['false_positives']}")

    def test_02_short_chapter_metaphor_budget_tightened(self) -> None:
        text = "# 第1章\n门框像一道铁门。\n\n脚步如同落在棉花上。\n"
        rep = audit_metaphors(text, max_per_2000_words=2, short_chapter_word_threshold=1000, short_chapter_max_explicit=1)
        self.assertEqual(rep["budget_allowed"], 1)
        self.assertIn("metaphor_budget_exceeded", {w["rule"] for w in rep["warnings"]})

    def test_03_missing_negation_candidate_caught(self) -> None:
        rep = audit_language_integrity("# 第1章\n他从来他不肯答应这件事。\n")
        # Note: verify missing negation regex catches dangling/broken negative pattern.
        rep2 = audit_language_integrity("# 第1章\n他不是不想帮，是。\n")
        self.assertIn("missing_negation_candidate", {c["rule"] for c in rep2["semantic_candidates"]})
        _ = rep


if __name__ == "__main__":
    unittest.main(verbosity=2)
