"""Stateful Pipeline Simulation (3×10 有状态管道模拟 — NOT real LLM prose generation!).

Every chapter simulates structured pipeline handoffs with:
- 2 scenes linked by non-empty causal_edges (plus cross-chapter hook/foreshadow debt tracking)
- Foreshadowing plant (ch1, ch4) and payoff (ch3, ch8, ch10)
- Relationship state transitions
- Verified resource conservation (before + delta = after)
- Approved new entity additions respecting <= 2/chapter budget
- Strict persisted chapter state progression (`idea -> outlined -> brief_ready -> drafting ->
  draft_ready -> in_review -> approved -> promoted`) with non-empty packet_hash & review_evidence
- Write-mode future isolation (hides future windows AND latest chapter / count metadata!).
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.context_builder import build_context  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.logic_check import check_causal_graph  # noqa: E402
from lib.reconcile import reconcile_prose_with_graph  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.state import save_chapter_state, verify_approved_chapter  # noqa: E402
from lib.writer_packet import build_writer_packet, verify_packet_hash  # noqa: E402


class TestSerialSimulationReal(unittest.TestCase):
    def _run_arc(self, arc_name: str, resource_name: str, start_res: int, protag: str, loc: str, ally: str) -> None:
        registry = {
            "schema_version": "2.0.0",
            "book_title": arc_name,
            "entities": [
                {"entity_id": "char_001", "type": "character", "canonical_name": protag, "aliases": [], "forbidden_variants": [], "status": "approved"},
                {"entity_id": "char_002", "type": "character", "canonical_name": ally, "aliases": [], "forbidden_variants": [], "status": "approved"},
                {"entity_id": "loc_001", "type": "location", "canonical_name": loc, "aliases": [], "forbidden_variants": [], "status": "approved"},
                {"entity_id": "cur_001", "type": "currency", "canonical_name": resource_name, "aliases": [], "forbidden_variants": [], "status": "approved"},
            ],
        }
        new_entities_schedule = {2: "东区仓库", 5: "封条印章", 8: "副站长"}
        plant_map = {1: "F01_异常编号", 4: "F02_旧钥匙"}
        payoff_map = {3: "F01_异常编号", 8: "F02_旧钥匙", 10: "F03_总账闭环"}
        hook_debts: list[str] = []
        relationship = "警惕试探"
        foreshadow_ledger: dict[str, str] = {}
        cur_res = start_res

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / arc_name
            (proj / "chapters").mkdir(parents=True)
            (proj / "drafts").mkdir(parents=True)
            (proj / "memory").mkdir(parents=True)
            summaries: list[str] = []
            ledger_rows: list[str] = []

            for ch in range(1, 11):
                s1_delta = -1
                s2_delta = 3 if ch % 2 == 0 else -1
                mid_res = cur_res + s1_delta
                end_res = mid_res + s2_delta
                new_ent = new_entities_schedule.get(ch)
                approved_new = [new_ent] if new_ent else []
                prev_debt = hook_debts.pop(0) if hook_debts else "开书初始异常"
                new_debt = f"D{ch}_未解异动"
                hook_debts.append(new_debt)

                if ch == 3:
                    relationship = "有限互信"
                elif ch == 7:
                    relationship = "公开同盟"

                planted = plant_map.get(ch)
                if planted:
                    foreshadow_ledger[planted] = f"planted@ch{ch}"
                paid = payoff_map.get(ch)
                if paid:
                    foreshadow_ledger[paid] = f"paid_off@ch{ch}"

                s1_loc = loc
                s2_loc = new_ent if (new_ent and ch in {2}) else loc
                edge_type = "pays_off" if paid else ("creates_debt" if planted else "enables")
                graph = {
                    "schema_version": "2.0.0",
                    "chapter_number": ch,
                    "scenes": [
                        {
                            "scene_id": f"c{ch}_s1",
                            "time": f"D{ch}-09:00",
                            "location": s1_loc,
                            "participants": [
                                {"name": protag, "goal": f"回应{prev_debt}", "knows": [f"关系:{relationship}"], "does_not_know": [f"终局秘密{ch+5}"], "uses_knowledge": [f"关系:{relationship}"]},
                                {"name": ally, "goal": "核对风险", "knows": ["当前规章"], "does_not_know": [f"终局秘密{ch+5}"], "uses_knowledge": ["当前规章"]},
                            ],
                            "preconditions": [f"承接{prev_debt}"],
                            "trigger_event": f"{protag}核查{prev_debt}",
                            "protagonist_action": f"{protag}动用1份{resource_name}查证异常",
                            "resistance": f"{ally}担心暴露风险而劝阻",
                            "key_choice": "继续查证并留存记录",
                            "cost_paid": f"消耗1份{resource_name}",
                            "direct_consequence": f"获得推进线索，余量变为{mid_res}",
                            "state_changes": [f"{resource_name} {cur_res}->{mid_res}", f"关系:{relationship}"],
                            "reader_gains": [f"偿还{prev_debt}"],
                            "open_questions": [new_debt],
                            "resources_before": {resource_name: cur_res},
                            "resources_delta": {resource_name: s1_delta},
                            "resources_after": {resource_name: mid_res},
                            "counterfactual_check": "若不消耗资源核查则无法揭开下一场。",
                        },
                        {
                            "scene_id": f"c{ch}_s2",
                            "time": f"D{ch}-10:30",
                            "location": s2_loc,
                            "participants": [
                                {"name": protag, "goal": f"处理{new_debt}", "knows": [f"线索{ch}"], "does_not_know": [f"终局秘密{ch+5}"], "uses_knowledge": [f"线索{ch}"]},
                                {"name": ally, "goal": "协同善后", "knows": ["当前规章"], "does_not_know": [f"终局秘密{ch+5}"], "uses_knowledge": ["当前规章"]},
                            ],
                            "preconditions": [f"第一场确认{resource_name}余量{mid_res}"],
                            "trigger_event": f"{protag}在{s2_loc}遇见新线索{('('+new_ent+')') if new_ent else ''}",
                            "protagonist_action": f"{protag}与{ally}结算变动，{resource_name}变动{s2_delta}",
                            "resistance": "外部盘查倒计时逼近",
                            "key_choice": f"记下{new_debt}并撤离",
                            "cost_paid": f"承担{new_debt}",
                            "direct_consequence": f"最终{resource_name}余量为{end_res}",
                            "state_changes": [f"{resource_name} {mid_res}->{end_res}", f"伏笔:{paid or planted or '推进'}"],
                            "reader_gains": [f"新钩子:{new_debt}"],
                            "open_questions": [new_debt],
                            "resources_before": {resource_name: mid_res},
                            "resources_delta": {resource_name: s2_delta},
                            "resources_after": {resource_name: end_res},
                            "counterfactual_check": "若跳过第二场则钩子债务无法建立。",
                        },
                    ],
                    "causal_edges": [
                        {"from": f"c{ch}_s1", "to": f"c{ch}_s2", "type": edge_type, "reason": f"第一场查证结果直接触发第二场{edge_type}"},
                    ],
                }
                self.assertGreater(len(graph["causal_edges"]), 0)
                lrep = check_causal_graph(graph, target_chapter=ch)
                self.assertEqual(lrep["blocking_count"], 0, f"{arc_name} ch{ch}: {lrep}")

                new_ent_line = f"{protag}在{new_ent}核验了一遍。" if new_ent else ""
                prose = (
                    f"# 第{ch}章 推进\n\n"
                    f"{protag}与{ally}核查{prev_debt}，{protag}动用1份{resource_name}查证异常，确认余量变为{mid_res}。\n\n"
                    f"{new_ent_line}{protag}和{ally}继续结算，最终{resource_name}余量为{end_res}，留下{new_debt}。\n"
                )
                draft_file = proj / "drafts" / f"ch{ch:02d}.md"
                draft_file.write_text(prose, encoding="utf-8")

                erep = audit_entities(prose, registry=registry, approved_new_names=approved_new, max_new_named=2)
                self.assertEqual(erep["blocking_count"], 0, f"{arc_name} ch{ch}: {erep}")
                self.assertFalse(erep["budget_exceeded"])

                reg_names = {e["canonical_name"] for e in registry["entities"]} | set(approved_new)
                rrep = reconcile_prose_with_graph(prose, graph, registry_names=reg_names)
                self.assertEqual(rrep["blocking_count"], 0, f"{arc_name} ch{ch}: {rrep}")

                pkt = build_writer_packet(
                    chapter_number=ch, chapter_function="推进", platform="tomato",
                    target_words=2000, count_mode="pure_words",
                    scene_contracts=[
                        {"scene_id": f"c{ch}_s1", "time": f"D{ch}-09:00", "location": s1_loc, "goal": "核查", "obstacle": "劝阻", "choice": "查证", "cost": "-1", "state_change": f"{cur_res}->{mid_res}"},
                        {"scene_id": f"c{ch}_s2", "time": f"D{ch}-10:30", "location": s2_loc, "goal": "结算", "obstacle": "倒计时", "choice": "记账", "cost": new_debt, "state_change": f"{mid_res}->{end_res}"},
                    ],
                    causal_edges=graph["causal_edges"],
                    characters=[{"name": protag, "desire": "查证", "does_not_know": [f"终局秘密{ch+5}"], "voice": "克制"}],
                    world_state={"time": f"D{ch}-09:00", "location": loc, "resources": {resource_name: cur_res}, "promises": list(hook_debts)},
                    registered_entities=sorted(reg_names),
                    new_entity_budget={"max_total": 2, "max_major": 1, "approved_names": approved_new},
                    metaphor_budget={"max_explicit": 2, "forbidden_domains": ["abyss"]},
                    language_integrity_rules=["句子完整"],
                    source_refs=[{"id": f"src_{ch}", "chapter_range": [max(1, ch - 1), ch], "hash": "0000aaaa"}],
                    write_permissions=["draft:write"],
                )
                self.assertTrue(verify_packet_hash(pkt))

                # Persist packet & review evidence files for v0.2.3 HMAC-signed state lock!
                pkt_file = proj / "drafts" / f"ch{ch:02d}_packet.json"
                pkt_file.write_text(json.dumps(pkt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                ev_file = proj / "drafts" / f"ch{ch:02d}_review.json"
                ev_file.write_text(json.dumps({"chapter": ch, "status": "PASS", "sim": True}, ensure_ascii=False) + "\n", encoding="utf-8")
                sim_key = "sim_host_approval_secret_v027_32!"
                old_req = os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE") if "os" in globals() else None
                import os as _os
                old_req = _os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE")
                _os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = "0"
                try:
                    # Strict HMAC-signed state machine: MUST start at `idea`!
                    promo_perms = PermissionSet.from_grants(["draft:write", "chapter:promote", "project:memory:write"])
                    save_chapter_state(proj, chapter_number=ch, new_status="idea", permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="outlined", permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="brief_ready", packet_path=pkt_file, permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="drafting", permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="draft_ready", draft_path=draft_file, permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="in_review", draft_path=draft_file, permissions=promo_perms, approval_key=sim_key)
                    save_chapter_state(
                        proj,
                        chapter_number=ch,
                        new_status="approved",
                        draft_path=draft_file,
                        packet_path=pkt_file,
                        evidence_path=ev_file,
                        approver="test_author",
                        review_evidence=f"pipeline_sim_gate_pass_ch{ch:02d}",
                        permissions=promo_perms,
                        approval_key=sim_key,
                    )
                    verify_approved_chapter(proj, ch, draft_file, packet_path=pkt_file, evidence_path=ev_file, approval_key=sim_key)
                    save_chapter_state(proj, chapter_number=ch, new_status="promoted", draft_path=draft_file, packet_path=pkt_file, permissions=promo_perms, approval_key=sim_key)
                finally:
                    if old_req is None:
                        _os.environ.pop("CHAPTERFLOW_REQUIRE_KEY_FILE", None)
                    else:
                        _os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = old_req

                # Promote approved new entity into registry for subsequent chapters.
                if new_ent:
                    registry["entities"].append({
                        "entity_id": f"ent_{ch:03d}", "type": "location" if ch == 2 else "term",
                        "canonical_name": new_ent, "aliases": [], "forbidden_variants": [], "status": "approved",
                    })

                (proj / "chapters" / f"ch{ch:02d}.md").write_text(prose, encoding="utf-8")
                summaries.append(f"### 第 {ch} 章\n关系：{relationship}；{resource_name}：{cur_res}->{end_res}；偿还：{prev_debt}；新债：{new_debt}。")
                (proj / "memory" / "summaries.md").write_text("\n".join(summaries) + "\n", encoding="utf-8")
                if planted:
                    ledger_rows.append(f"| F{ch:02d} | 第{ch}章 | {planted} | 跨章阳谋 | 未回收 | 第{ch+3}–{ch+5}章 |")
                (proj / "memory" / "ledger.md").write_text(
                    "## 2. 伏笔台账\n| 编号 | 埋设章节 | 内容 | 层次 | 状态 | 预期回收窗口 |\n|---|---|---|---|---|---|\n"
                    + "\n".join(ledger_rows) + "\n",
                    encoding="utf-8",
                )
                cur_res = end_res

            # Verify foreshadowing payoff progression & relationship evolution occurred.
            self.assertEqual(relationship, "公开同盟")
            self.assertTrue(any("paid_off" in v for v in foreshadow_ledger.values()))
            self.assertEqual(len(registry["entities"]), 7)

            # Verify strict write-mode future isolation hides ch >= 3 foreshadowing, future windows, AND latest/count metadata!
            ctx_w3 = build_context(proj, target_chapter=3, mode="write", permissions=PermissionSet.default(), dry_run=True)
            self.assertEqual([e["chapter"] for e in ctx_w3["recent_summaries"]], [1, 2])
            self.assertEqual(ctx_w3["ledger"]["foreshadowing_alerts"], [])
            self.assertNotIn("latest_detected_chapter", ctx_w3)
            self.assertNotIn("chapter_files_count", ctx_w3)
            ctx_c3 = build_context(proj, target_chapter=3, mode="conceive", permissions=PermissionSet.default(), dry_run=True)
            self.assertEqual([a["id"] for a in ctx_c3["ledger"]["foreshadowing_alerts"]], ["F01"])
            self.assertIn("latest_detected_chapter", ctx_c3)

    def test_group_a_cyber(self) -> None:
        self._run_arc("cyber_real", "配额券", 20, "宋明远", "七号水站", "值班员")

    def test_group_b_apocalypse(self) -> None:
        self._run_arc("apoc_real", "滤芯", 15, "许文川", "东墙维修棚", "巡检员")

    def test_group_c_rules(self) -> None:
        self._run_arc("rules_real", "通行证", 12, "林致远", "旧档案室", "记录员")


if __name__ == "__main__":
    unittest.main(verbosity=2)
