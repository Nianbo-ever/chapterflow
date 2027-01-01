"""Specialized regression tests for the four core quality failure modes:
Logic, Omission/Language Integrity, Metaphor Budget, and Entity/Naming Governance.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.entities import audit_entities  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.logic_check import check_causal_graph  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402


def _base_scene(**overrides):
    sc = {
        "scene_id": "s1",
        "time": "20:00",
        "location": "仓库",
        "participants": [
            {"name": "甲", "goal": "取货", "knows": ["密码"], "does_not_know": ["伏击"], "uses_knowledge": ["密码"]},
            {"name": "乙", "goal": "拦人", "knows": ["伏击"], "does_not_know": ["假账本"], "uses_knowledge": ["伏击"]},
        ],
        "preconditions": ["甲已获知仓库地址"],
        "trigger_event": "甲推开仓库门发现门锁被换",
        "protagonist_action": "甲检查锁孔划痕并撤到柱后",
        "resistance": "乙带人封住前门",
        "key_choice": "交出半数货款换侧门通道",
        "cost_paid": "损失50单位货款",
        "direct_consequence": "成功从侧门脱身但账本暴露",
        "state_changes": ["货款100->50"],
        "reader_gains": ["门锁早已被换"],
        "open_questions": ["谁泄密"],
        "resources_before": {"货款": 100},
        "resources_delta": {"货款": -50},
        "resources_after": {"货款": 50},
        "counterfactual_check": "若删除门锁划痕铺垫，甲无从预警；若直接硬闯必被围堵。",
    }
    sc.update(overrides)
    return sc


class TestFourDefects(unittest.TestCase):
    # --- A. Logic (8 defect types) ---
    def test_logic_01_knowledge_boundary_violation(self) -> None:
        sc = _base_scene(participants=[
            {"name": "甲", "goal": "躲避", "knows": [], "does_not_know": ["埋伏位置"], "uses_knowledge": ["埋伏位置"]}
        ])
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("knowledge_boundary_violation", {f["gate"] for f in rep["findings"]})

    def test_logic_02_resource_conflict(self) -> None:
        sc = _base_scene(resources_before={"货款": 100}, resources_delta={"货款": -50}, resources_after={"货款": 80})
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("resource_conflict", {f["gate"] for f in rep["findings"]})

    def test_logic_03_time_space_conflict(self) -> None:
        s1 = _base_scene(scene_id="s1", time="20:00", location="东城")
        s2 = _base_scene(scene_id="s2", time="20:00", location="西城")
        rep = check_causal_graph({"scenes": [s1, s2], "causal_edges": [{"from": "s1", "to": "s2", "type": "enables", "reason": "连续"}]})
        self.assertIn("time_conflict", {f["gate"] for f in rep["findings"]})

    def test_logic_04_opponent_stupidity(self) -> None:
        sc = _base_scene(opponent_has_unexplained_better_move=True)
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("opponent_stupidity", {f["gate"] for f in rep["findings"]})

    def test_logic_05_protagonist_stupidity(self) -> None:
        sc = _base_scene(protagonist_ignores_obvious_safer_move=True)
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("protagonist_stupidity", {f["gate"] for f in rep["findings"]})

    def test_logic_06_coincidence_rescue(self) -> None:
        sc = _base_scene(relies_on_unseeded_coincidence=True)
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("coincidence_rescue", {f["gate"] for f in rep["findings"]})

    def test_logic_07_evidence_jump(self) -> None:
        sc = _base_scene(evidence_chain=[{"conclusion": "乙是内鬼", "evidence": ["他咳嗽了"], "supported": False}])
        rep = check_causal_graph({"scenes": [sc], "causal_edges": []})
        self.assertIn("evidence_jump", {f["gate"] for f in rep["findings"]})

    def test_logic_08_rule_patch_and_orphan_outcome(self) -> None:
        s1 = _base_scene(scene_id="s1", introduces_unseeded_rule_patch=True)
        s2 = _base_scene(scene_id="s2", time="21:00", location="码头")
        rep = check_causal_graph({"scenes": [s1, s2], "causal_edges": []})
        gates = {f["gate"] for f in rep["findings"]}
        self.assertIn("rule_conflict", gates)
        self.assertIn("orphan_outcome", gates)

    # --- B. Language integrity & omissions (8 defect types) ---
    def test_lang_01_missing_subject(self) -> None:
        rep = audit_language_integrity("# 第1章\n去了地下室。\n")
        self.assertIn("missing_subject_candidate", {c["rule"] for c in rep["semantic_candidates"]})

    def test_lang_02_missing_object(self) -> None:
        rep = audit_language_integrity("# 第1章\n他拿了。\n")
        self.assertIn("missing_object_candidate", {c["rule"] for c in rep["semantic_candidates"]})

    def test_lang_03_connector_only_fragment(self) -> None:
        rep = audit_language_integrity("# 第1章\n因为，所以。\n")
        self.assertIn("connector_only_fragment", {c["rule"] for c in rep["semantic_candidates"]})

    def test_lang_04_pronoun_distance_risk(self) -> None:
        lines = ["# 第1章"] + ["墙上时钟嘀嗒走着，雨水不停敲打窗玻璃。"] * 8 + ["他把门关上了。"]
        rep = audit_language_integrity("\n".join(lines))
        self.assertIn("pronoun_distance_risk", {c["rule"] for c in rep["semantic_candidates"]})

    def test_lang_05_repeated_char_and_word(self) -> None:
        rep = audit_language_integrity("# 第1章\n他走走走走了出去，手里手里拿着纸条。\n")
        self.assertIn("repeated_char", {d["rule"] for d in rep["deterministic_issues"]})
        self.assertIn("repeated_word_candidate", {c["rule"] for c in rep["semantic_candidates"]})

    def test_lang_06_punctuation_missing_dup_unpaired(self) -> None:
        rep = audit_language_integrity("# 第1章\n他推开大门走了进去\n门锁坏了。。\n他拿着（旧钥匙。\n")
        rules = {d["rule"] for d in rep["deterministic_issues"]}
        self.assertIn("missing_terminal_punctuation", rules)
        self.assertIn("duplicate_terminal_punctuation", rules)
        self.assertIn("unpaired_bracket", rules)

    def test_lang_07_cn_ascii_punctuation_mix(self) -> None:
        rep = audit_language_integrity("# 第1章\n他停住脚步,回头看了一眼。\n")
        self.assertIn("cn_ascii_punctuation_mix", {d["rule"] for d in rep["deterministic_issues"]})

    def test_lang_08_dialogue_ambiguity_and_mixed_currency(self) -> None:
        text = "# 第1章\n“真的？”\n“假的。”\n“怎么会？”\n“你自己看。”\n“别碰。”\n他摸出三百灵晶，又付了两块铜钱。\n"
        rep = audit_language_integrity(text)
        rules = {c["rule"] for c in rep["semantic_candidates"]}
        self.assertIn("dialogue_speaker_ambiguity", rules)
        self.assertIn("mixed_currency_units_candidate", rules)

    # --- C. Metaphor governance (6 cases) ---
    def test_metaphor_01_budget_and_density(self) -> None:
        text = "# 第1章\n他觉得空气像一堵铁墙。\n\n脚步仿佛落在棉花上。\n\n心里如同压着一块石头。\n"
        rep = audit_metaphors(text, max_per_2000_words=2)
        self.assertIn("metaphor_budget_exceeded", {w["rule"] for w in rep["warnings"]})

    def test_metaphor_02_adjacent_paragraphs(self) -> None:
        text = "# 第1章\n门缝像一条裂口。\n心跳仿佛敲在铁桶上。\n"
        rep = audit_metaphors(text, max_per_2000_words=5)
        self.assertIn("adjacent_paragraph_metaphors", {w["rule"] for w in rep["warnings"]})

    def test_metaphor_03_same_para_multi_and_mixed_domains(self) -> None:
        text = "# 第1章\n记忆像潮水一样漫过来，又仿佛一柄利刃切开黑夜，宛如深渊张开。\n"
        rep = audit_metaphors(text, max_per_2000_words=5)
        rules = {w["rule"] for w in rep["warnings"]}
        self.assertIn("multi_metaphor_same_paragraph", rules)
        self.assertIn("mixed_source_domains", rules)

    def test_metaphor_04_whitelist_allows_justified(self) -> None:
        text = "# 第1章\n旧泵机像拉风箱似的响了两声。\n"
        rep = audit_metaphors(text, whitelist=[{"phrase": "像拉风箱似的", "reason": "贴合工匠经验"}])
        self.assertEqual(rep["explicit_metaphor_count"], 0)

    def test_metaphor_05_colloquial_haoxiang_not_flagged(self) -> None:
        text = "# 第1章\n天阴下来，好像要下雨了。\n"
        rep = audit_metaphors(text)
        self.assertEqual(rep["explicit_metaphor_count"], 0)

    def test_metaphor_06_clean_chapter_passes(self) -> None:
        text = "# 第1章\n他打开表盖，看见指针停在零点，于是关上电闸离开房间。\n"
        rep = audit_metaphors(text)
        self.assertEqual(rep["status"], "PASS")

    # --- D. Naming & entity governance (7 cases) ---
    def test_entity_01_unregistered_and_budget_exceeded(self) -> None:
        text = "# 第1章\n“你来了。”赵老三说。\n“嗯。”王麻子说。\n“给。”李二狗递过一张“星穹熔核证”。\n"
        rep = audit_entities(text, registry={"entities": []}, max_new_named=2)
        names = {c["name"] for c in rep["unregistered_candidates"]}
        self.assertTrue({"赵老三", "王麻子", "李二狗", "星穹熔核证"} <= names)
        self.assertTrue(rep["budget_exceeded"])

    def test_entity_02_variant_drift_blocked(self) -> None:
        reg = {"entities": [{"canonical_name": "宋明远", "aliases": [], "forbidden_variants": ["宋明元"]}]}
        rep = audit_entities("# 第1章\n宋明元推开门。\n", registry=reg)
        self.assertEqual(rep["status"], "BLOCKED")
        self.assertEqual(len(rep["drift_hits"]), 1)

    def test_entity_03_example_pollution_blocked(self) -> None:
        rep = audit_entities("# 第1章\n周衍走到14号排污井边。\n", registry={"entities": []})
        self.assertEqual(rep["status"], "BLOCKED")
        found = {h["found"] for h in rep["pollution_hits"]}
        self.assertIn("周衍", found)
        self.assertIn("14号排污井", found)

    def test_entity_04_homophone_and_edit_distance_collision(self) -> None:
        reg = {"entities": [{"canonical_name": "宋明远"}, {"canonical_name": "宋明原"}]}
        rep = audit_entities("# 第1章\n宋明远坐在桌边。\n", registry=reg)
        self.assertGreaterEqual(len(rep["registry_collisions"]), 1)

    def test_entity_05_approved_new_within_budget(self) -> None:
        reg = {"entities": [{"canonical_name": "宋明远", "status": "approved"}]}
        rep = audit_entities("# 第1章\n“站住。”周巡检说。\n", registry=reg, approved_new_names=["周巡检"], max_new_named=2)
        self.assertEqual(rep["status"], "PASS")

    def test_entity_06_role_labels_do_not_trigger_character_noise(self) -> None:
        reg = {"entities": [{"canonical_name": "宋明远", "status": "approved"}]}
        rep = audit_entities("# 第1章\n值班员递过表格，卖饼老太收起竹筐，巡检员转身离开。\n", registry=reg)
        self.assertEqual(rep["blocking_count"], 0)
        self.assertEqual(len([c for c in rep["unregistered_candidates"] if c["confidence"] >= 0.72]), 0)

    def test_entity_07_new_org_term_detected_with_confidence(self) -> None:
        rep = audit_entities("# 第1章\n他走进青灰管理局，拿起一块“校准棱晶”。\n", registry={"entities": []})
        names = {c["name"] for c in rep["unregistered_candidates"]}
        self.assertIn("校准棱晶", names)
        self.assertTrue(any("管理局" in n for n in names))


if __name__ == "__main__":
    unittest.main(verbosity=2)
