"""Long-running serial simulation: 3 independent arcs × 10 chapters = 30 chapters.

Verifies causal continuity, resource arithmetic conservation, entity budgets,
knowledge boundaries, future-fact isolation, and writer-packet budgets across 10 chapters.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.context_builder import build_context  # noqa: E402
from lib.entities import audit_entities  # noqa: E402
from lib.logic_check import check_causal_graph  # noqa: E402
from lib.writer_packet import build_writer_packet  # noqa: E402


class TestSerialSimulation(unittest.TestCase):
    def _simulate_10_chapters(self, arc_name: str, resource_name: str, start_res: int, reg_names: list[str]) -> None:
        registry = {"entities": [{"canonical_name": n, "aliases": [], "forbidden_variants": []} for n in reg_names]}
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / arc_name
            (proj / "chapters").mkdir(parents=True)
            (proj / "memory").mkdir(parents=True)
            summaries = []
            cur_res = start_res
            for ch in range(1, 11):
                delta = -2 if ch % 2 == 1 else 5
                nxt_res = cur_res + delta
                graph = {
                    "schema_version": "2.0.0",
                    "chapter_number": ch,
                    "scenes": [{
                        "scene_id": f"c{ch}_s1",
                        "time": f"Day{ch}-09:00",
                        "location": reg_names[1],
                        "participants": [
                            {"name": reg_names[0], "goal": f"推进第{ch}章任务", "knows": [f"线索{ch-1}"], "does_not_know": [f"真相{ch+3}"], "uses_knowledge": [f"线索{ch-1}"]},
                            {"name": "值班员", "goal": "执行规则阻力", "knows": ["当前规章"], "does_not_know": ["隐藏证据"], "uses_knowledge": ["当前规章"]},
                        ],
                        "preconditions": [f"承接第{ch-1}章结果" if ch > 1 else "开书初始处境"],
                        "trigger_event": f"第{ch}章触发事件",
                        "protagonist_action": f"核验并消耗/回收{resource_name}",
                        "resistance": "值班员按规章阻挠",
                        "key_choice": "优先保存可验证证据",
                        "cost_paid": f"{resource_name}变动{delta}",
                        "direct_consequence": f"获得线索{ch}",
                        "state_changes": [f"{resource_name} {cur_res}->{nxt_res}"],
                        "reader_gains": [f"线索{ch}"],
                        "open_questions": [f"线索{ch}指向何处"],
                        "resources_before": {resource_name: cur_res},
                        "resources_delta": {resource_name: delta},
                        "resources_after": {resource_name: nxt_res},
                        "counterfactual_check": "删除前置证据则本场推演不成立。",
                    }],
                    "causal_edges": [],
                }
                lrep = check_causal_graph(graph, target_chapter=ch)
                self.assertEqual(lrep["blocking_count"], 0, f"{arc_name} ch{ch}: {lrep}")

                prose = f"# 第{ch}章 推进\n\n{reg_names[0]}来到{reg_names[1]}核对{resource_name}，确认余量为{nxt_res}。\n\n值班员记录下这次变动，没有再阻拦。\n"
                erep = audit_entities(prose, registry=registry, max_new_named=2)
                self.assertEqual(erep["blocking_count"], 0)
                self.assertFalse(erep["budget_exceeded"])

                pkt = build_writer_packet(
                    chapter_number=ch, chapter_function="推进", platform="tomato",
                    target_words=2000, count_mode="pure_words",
                    scene_contracts=[{
                        "scene_id": f"c{ch}_s1", "time": f"Day{ch}-09:00", "location": reg_names[1],
                        "goal": "核验", "obstacle": "阻挠", "choice": "留证",
                        "cost": f"{delta}", "state_change": f"{cur_res}->{nxt_res}",
                    }],
                    causal_edges=[],
                    characters=[{"name": reg_names[0], "desire": "查明", "does_not_know": [f"真相{ch+3}"], "voice": "克制"}],
                    world_state={"time": f"Day{ch}-09:00", "location": reg_names[1], "resources": {resource_name: cur_res}},
                    registered_entities=reg_names,
                    new_entity_budget={"max_total": 2, "max_major": 1, "approved_names": []},
                    metaphor_budget={"max_explicit": 2, "forbidden_domains": ["abyss"]},
                    language_integrity_rules=["句子完整"],
                    source_refs=[{"id": f"src_{ch}", "chapter_range": [max(1, ch - 1), ch], "hash": "0000aaaa"}],
                    write_permissions=["draft:write"],
                )
                self.assertLessEqual(pkt["rendered_markdown_chars"], 6500)

                (proj / "chapters" / f"ch{ch:02d}.md").write_text(prose, encoding="utf-8")
                summaries.append(f"### 第 {ch} 章\n确认{resource_name}余量{nxt_res}。")
                (proj / "memory" / "summaries.md").write_text("\n".join(summaries) + "\n", encoding="utf-8")
                cur_res = nxt_res

            # Verify retrospective context isolation at chapter 4 never sees chapters >= 4!
            ctx_ch4 = build_context(proj, target_chapter=4, dry_run=True)
            self.assertEqual([e["chapter"] for e in ctx_ch4["recent_summaries"]], [1, 2, 3])

    def test_group_a_cyber_mystery_10_chapters(self) -> None:
        self._simulate_10_chapters("cyber_arc", "配额券", 20, ["宋明远", "七号水站", "配额券"])

    def test_group_b_apocalypse_ledger_10_chapters(self) -> None:
        self._simulate_10_chapters("apoc_arc", "滤芯", 15, ["许文川", "东墙维修棚", "滤芯"])

    def test_group_c_rules_investigation_10_chapters(self) -> None:
        self._simulate_10_chapters("rules_arc", "通行证", 12, ["林致远", "旧档案室", "通行证"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
