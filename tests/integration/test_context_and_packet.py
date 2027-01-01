"""Context recall, forbidden-leak prevention, budget, and Writer Packet schema tests."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from lib.context_builder import build_context  # noqa: E402
from lib.encoding import read_text_strict  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402
from lib.schema_validator import validate_instance  # noqa: E402
from lib.state import RunManifest  # noqa: E402
from lib.writer_packet import build_writer_packet, render_writer_packet_markdown  # noqa: E402


class TestContextAndWriterPacket(unittest.TestCase):
    def _sample_packet_kwargs(self, **overrides):
        kw = dict(
            chapter_number=3,
            chapter_function="反扑",
            platform="tomato",
            target_words=2000,
            count_mode="pure_words",
            scene_contracts=[{
                "scene_id": "s1", "time": "09:00", "location": "旧码头",
                "goal": "收回底单", "obstacle": "对手封锁", "choice": "公开账目",
                "cost": "暴露来源", "state_change": "对手退让", "end_hook": "新印章现身",
            }],
            causal_edges=[],
            characters=[{"name": "宋明远", "desire": "查清印章", "does_not_know": ["幕后主使"], "voice": "克制"}],
            world_state={"time": "09:00", "location": "旧码头", "resources": {"水票": 4}},
            registered_entities=["宋明远", "旧码头", "水票"],
            new_entity_budget={"max_total": 1, "max_major": 0, "approved_names": []},
            metaphor_budget={"max_explicit": 2, "forbidden_domains": ["abyss"]},
            language_integrity_rules=["句子完整", "保留因果连接词"],
            source_refs=[{"id": "ref_ch2", "chapter_range": [1, 2], "hash": "abcd1234"}],
            write_permissions=["draft:write"],
        )
        kw.update(overrides)
        return kw

    def test_writer_packet_validates_schema_and_same_source(self) -> None:
        pkt = build_writer_packet(**self._sample_packet_kwargs())
        schema = json.loads(read_text_strict(SKILL_DIR / "schemas" / "writer-packet.schema.json"))
        self.assertEqual(validate_instance(pkt, schema), [])
        md = render_writer_packet_markdown(pkt)
        self.assertIn(pkt["packet_hash"], md)
        self.assertIn("宋明远", md)
        self.assertLessEqual(pkt["rendered_markdown_chars"], 6500)

    def test_writer_packet_blocks_forbidden_leaks(self) -> None:
        for bad_key in ("unselected_plans", "review_checklist", "raw_obsidian_notes", "future_facts", "example_quotes"):
            with self.assertRaises(ValueError):
                build_writer_packet(**self._sample_packet_kwargs(extra_check_payload={bad_key: ["leak"]}))

        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                source_refs=[{"id": "future", "chapter_range": [5, 6], "hash": "deadbeef"}]
            ))

        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                language_integrity_rules=["禁止 [[双链]] 出现在正文"]
            ))

    def test_writer_packet_enforces_budget(self) -> None:
        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                language_integrity_rules=["极长规则内容" * 1200]
            ))
        # Full JSON budget enforced independently of markdown budget!
        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                json_budget_chars=500,
                markdown_budget_chars=20000,
            ))

    def test_writer_packet_nested_pollution_and_final_hash(self) -> None:
        from lib.writer_packet import verify_packet_hash

        pkt = build_writer_packet(**self._sample_packet_kwargs())
        self.assertTrue(verify_packet_hash(pkt))
        tampered = dict(pkt)
        tampered["rendered_markdown_chars"] = pkt["rendered_markdown_chars"] + 1
        self.assertFalse(verify_packet_hash(tampered))

        # Nested forbidden key & nested legacy contamination term & self-approval in registered_entities MUST raise!
        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                scene_contracts=[{"scene_id": "s1", "nested": {"review_checklist": ["leak"]}}]
            ))
        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                characters=[{"name": "宋明远", "desire": "偷拿尿素袋", "does_not_know": [], "voice": "简"}]
            ))
        with self.assertRaises(ValueError):
            build_writer_packet(**self._sample_packet_kwargs(
                registered_entities=["宋明远", "周衍"]
            ))

    def test_context_recalls_prior_and_blocks_wna_future(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "chapters").mkdir(parents=True)
            (proj / "memory").mkdir(parents=True)
            (proj / "chapters" / "ch01.md").write_text("# 第1章\n宋明远锁好阀门离开。\n", encoding="utf-8")
            (proj / "chapters" / "ch02.md").write_text("# 第2章\n底单背面出现湿手印。\n", encoding="utf-8")
            (proj / "chapters" / "ch05.md").write_text("# 第5章\n未来大反转真相。\n", encoding="utf-8")
            (proj / "memory" / "summaries.md").write_text("### 第 1 章\n锁定阀门。\n### 第 2 章\n发现湿手印。\n### 第 5 章\n未来剧透。\n", encoding="utf-8")

            vault = Path(td) / "vault"
            wna_dir = vault / ".obsidian" / "plugins" / "web-novel-assistant"
            wna_dir.mkdir(parents=True)
            (wna_dir / "data.json").write_text(json.dumps({
                "foreshadowing": [
                    {"title": "旧湿手印", "plantedChapter": 2, "status": "pending", "expectedRecovery": {"kind": "chapter", "startChapter": 4}},
                    {"title": "跨窗伏笔", "plantedChapter": 1, "status": "pending", "expectedRecovery": {"kind": "chapter", "startChapter": 2, "endChapter": 8}},
                    {"title": "第12章大揭秘", "status": "pending", "expectedRecovery": {"kind": "chapter", "startChapter": 12}},
                ],
                "timeline": [
                    {"nodeId": "t1", "time": "第1天", "title": "停水检修", "items": [{"chapter": "第1章"}]},
                    {"nodeId": "t9", "time": "第9天", "title": "全塔失控", "items": [{"chapter": "第9章"}]},
                ],
            }, ensure_ascii=False), encoding="utf-8")

            perms = PermissionSet.from_grants(["context:obsidian:read"])
            pkt_w = build_context(proj, target_chapter=3, mode="write", permissions=perms, explicit_obsidian_vault=str(vault), dry_run=True)
            self.assertEqual([e["chapter"] for e in pkt_w["recent_summaries"]], [1, 2])
            self.assertIn("湿手印", pkt_w["prev_anchor"]["tail_text"])
            self.assertNotIn("未来", json.dumps(pkt_w, ensure_ascii=False))
            self.assertEqual(pkt_w["obsidian_references"]["webnovel_assistant"]["foreshadowing_alerts"], [])
            pkt = build_context(proj, target_chapter=3, mode="conceive", permissions=perms, explicit_obsidian_vault=str(vault), dry_run=True)
            self.assertEqual([f["title"] for f in pkt["obsidian_references"]["webnovel_assistant"]["foreshadowing_alerts"]], ["旧湿手印", "跨窗伏笔"])
            self.assertEqual([t["title"] for t in pkt["obsidian_references"]["webnovel_assistant"]["timeline_nodes"]], ["停水检修"])

    def test_run_manifest_schema_and_redaction(self) -> None:
        m = RunManifest(mode="review", chapter_range=[3, 3], permissions=["context:project:read"])
        m.record_context_file("/secret/user/path/私人小说第3章.md", 2000, "a1b2c3d4")
        m.record_step("logic_check", "ok", 12.3)
        m.finish("ok")
        d = m.to_dict()
        schema = json.loads(read_text_strict(SKILL_DIR / "schemas" / "run-manifest.schema.json"))
        self.assertEqual(validate_instance(d, schema), [])
        serialized = json.dumps(d, ensure_ascii=False)
        self.assertNotIn("私人小说", serialized)
        self.assertNotIn("/secret/", serialized)


if __name__ == "__main__":
    unittest.main(verbosity=2)
