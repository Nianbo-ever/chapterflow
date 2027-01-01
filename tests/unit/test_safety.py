"""Milestone 1 safety & engineering gate tests (all 16 security requirements)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import MultiFileTransaction, atomic_write_text, ensure_within_base  # noqa: E402
from lib.chapter_utils import extract_chapter_num, filter_future_lines, validate_chapter_num  # noqa: E402
from lib.config import get_local_cache_dir  # noqa: E402
from lib.context_builder import build_context  # noqa: E402
from lib.encoding import ChapterFlowIOError, read_text_strict  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.md_blocks import BlockConflictError, upsert_verified_block  # noqa: E402
from lib.obsidian import resolve_vault_for_operation  # noqa: E402
from lib.permissions import PermissionSet, ScopeDeniedError  # noqa: E402


class TestSafetyFoundation(unittest.TestCase):
    def test_01_strict_read_never_returns_empty_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            missing = Path(td) / "no_such_file.md"
            with self.assertRaises(ChapterFlowIOError) as ctx:
                read_text_strict(missing)
            self.assertEqual(ctx.exception.category, "NOT_FOUND")

            bad_bytes = Path(td) / "corrupt.md"
            bad_bytes.write_bytes(b"\xff\xfe\x80\x81\x99\xaa\xbb")
            with self.assertRaises(ChapterFlowIOError) as ctx2:
                read_text_strict(bad_bytes, fallback_encoding="")
            self.assertEqual(ctx2.exception.category, "DECODE_ERROR")

            d = Path(td) / "adir"
            d.mkdir()
            with self.assertRaises(ChapterFlowIOError) as ctx3:
                read_text_strict(d)
            self.assertEqual(ctx3.exception.category, "IS_DIRECTORY")

    def test_02_atomic_write_and_dry_run_zero_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            target = root / "drafts" / "ch01.md"
            res_dry = atomic_write_text(target, "hello", base_dir=root, dry_run=True)
            self.assertTrue(res_dry["dry_run"])
            self.assertFalse(target.exists())
            self.assertFalse((root / "drafts").exists())

            res = atomic_write_text(target, "v1", base_dir=root, backup=True, dry_run=False)
            self.assertEqual(res["action"], "created")
            self.assertEqual(target.read_text(encoding="utf-8"), "v1")

            res2 = atomic_write_text(target, "v2", base_dir=root, backup=True, dry_run=False)
            self.assertEqual(res2["action"], "updated")
            self.assertEqual(target.read_text(encoding="utf-8"), "v2")
            self.assertIsNotNone(res2["backup"])
            self.assertTrue(Path(res2["backup"]).is_file())

    def test_03_multi_file_tx_preflight_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "a.txt"
            f1.write_text("orig-a", encoding="utf-8")
            bad_target = root / "existing_dir"
            bad_target.mkdir()

            tx = MultiFileTransaction(dry_run=False)
            tx.add_text(f1, "new-a", base_dir=root)
            tx.add_text(bad_target, "oops", base_dir=root)
            res = tx.commit()
            self.assertEqual(res.status, "preflight_failed")
            self.assertEqual(f1.read_text(encoding="utf-8"), "orig-a")

    def test_04_build_context_out_boundary_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            proj.mkdir()
            escaped = Path(td) / "escaped.md"
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--out", str(escaped)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, exit_codes.IO_ERROR)
            self.assertFalse(escaped.exists())

    def test_05_obsidian_default_off_and_invalid_explicit_hard_fails(self) -> None:
        perms = PermissionSet.default()
        self.assertIsNone(resolve_vault_for_operation(explicit_vault=None, permissions=perms, required_scope="context:obsidian:read"))

        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "nonexistent_vault"
            with self.assertRaises(ScopeDeniedError):
                resolve_vault_for_operation(explicit_vault=str(bad), permissions=perms, required_scope="context:obsidian:read")

            perms_r = PermissionSet.from_grants(["context:obsidian:read"])
            with self.assertRaises(ChapterFlowIOError):
                resolve_vault_for_operation(explicit_vault=str(bad), permissions=perms_r, required_scope="context:obsidian:read")

            # Missing .obsidian dir also hard fails.
            not_vault = Path(td) / "plain_dir"
            not_vault.mkdir()
            with self.assertRaises(ChapterFlowIOError) as ctx:
                resolve_vault_for_operation(explicit_vault=str(not_vault), permissions=perms_r, required_scope="context:obsidian:read")
            self.assertEqual(ctx.exception.category, "INVALID_VAULT")

    def test_06_sync_obsidian_nonzero_on_denial_and_failure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"
            ch.write_text("# 第1章\n正文内容。\n", encoding="utf-8")

            # Missing write permission -> PERMISSION_DENIED (4).
            p1 = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p1.returncode, exit_codes.PERMISSION_DENIED)

            # Invalid vault with permission -> IO_ERROR (3), NOT 0!
            p2 = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch),
                    "--allow-obsidian-write", "--obsidian-vault", str(Path(td) / "no_vault"),
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p2.returncode, exit_codes.IO_ERROR)

    def test_07_chapter_number_validation(self) -> None:
        self.assertIsNone(extract_chapter_num("ch00"))
        self.assertIsNone(extract_chapter_num("ch-3"))
        self.assertIsNone(extract_chapter_num("第-2章"))
        self.assertIsNone(extract_chapter_num("ch99999"))
        self.assertEqual(extract_chapter_num("ch05"), 5)
        self.assertEqual(extract_chapter_num("第十二章"), 12)
        for bad in (0, -1, -99, 25000):
            with self.assertRaises(ValueError):
                validate_chapter_num(bad)

    def test_08_tamper_evident_md_blocks_refuse_forged_and_edited(self) -> None:
        # Forged unsigned legacy marker with user text MUST be refused.
        forged = "# 用户笔记\n%% cf-sync:start:书:第1章 %%\n用户手写重要内容\n%% cf-sync:end:书:第1章 %%\n"
        with self.assertRaises(BlockConflictError):
            upsert_verified_block(forged, "# H", "书:第1章", "新自动内容")

        # Valid initial append -> allowed.
        r1 = upsert_verified_block("", "# H", "书:第1章", "初版自动内容")
        self.assertEqual(r1.action, "appended")
        # Updating unmodified signed block -> allowed.
        r2 = upsert_verified_block(r1.content, "# H", "书:第1章", "二版自动内容")
        self.assertEqual(r2.action, "updated")
        # Manually editing signed block -> MUST be refused!
        tampered = r2.content.replace("二版自动内容", "用户私下改了一句话")
        with self.assertRaises(BlockConflictError):
            upsert_verified_block(tampered, "# H", "书:第1章", "三版自动内容")

    def test_09_future_fact_filtering_all_sources(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "memory").mkdir(parents=True)
            (proj / "memory" / "setting.md").write_text("# 设定\n基础世界观。\n未来机密：第15章幕后黑手是周主管。\n", encoding="utf-8")
            (proj / "memory" / "ledger.md").write_text(
                "## 1. 角色实时状态\n| 角色 | 最新章 | 伤势 |\n|---|---|---|\n| 主角 | 第2章 | 正常 |\n| 主角 | 第10章 | 断左臂 |\n"
                "## 2. 伏笔台账\n| 编号 | 埋设章节 | 伏笔内容 | 层次 | 状态 | 预期回收窗口 |\n|---|---|---|---|---|---|\n"
                "| F01 | 第1章 | 旧钥匙 | 跨章 | 未回收 | 第4章 |\n"
                "| F09 | 第9章 | 未来秘密 | 跨章 | 未回收 | 第12章 |\n"
                "## 3. 冷却表\n- 第 2 章已用：铁锈\n- 第 10 章已用：酸雨\n",
                encoding="utf-8",
            )
            pkt_w = build_context(proj, target_chapter=3, mode="write", dry_run=True)
            self.assertNotIn("第15章", pkt_w["setting_excerpt"])
            self.assertNotIn("第10章", pkt_w["ledger"]["character_status"])
            self.assertNotIn("断左臂", pkt_w["ledger"]["character_status"])
            self.assertNotIn("第 10 章", str(pkt_w["ledger"]["cooldown_lines"]))
            self.assertEqual(pkt_w["ledger"]["foreshadowing_alerts"], [])  # ch4 window hidden in write mode
            pkt_c = build_context(proj, target_chapter=3, mode="conceive", dry_run=True)
            self.assertEqual([a["id"] for a in pkt_c["ledger"]["foreshadowing_alerts"]], ["F01"])  # visible in conceive mode

    def test_10_unpaired_brackets_do_not_crash_and_report_lines(self) -> None:
        sample = "# 第1章\n他打开（门却关了。\n“你好\n他】说。\n"
        rep = audit_language_integrity(sample)
        self.assertGreater(rep["deterministic_count"], 0)
        rules = {x["rule"] for x in rep["deterministic_issues"]}
        self.assertIn("unpaired_bracket", rules)
        self.assertIn("unpaired_quote", rules)
        self.assertTrue(all(isinstance(x["line"], int) and x["line"] >= 1 for x in rep["deterministic_issues"]))

    def test_11_cache_dir_outside_skill_dir_and_dry_run_no_cache_write(self) -> None:
        cdir = get_local_cache_dir().resolve()
        self.assertNotEqual(cdir, SKILL_DIR.resolve())
        self.assertNotIn(SKILL_DIR.resolve(), cdir.parents)

        with tempfile.TemporaryDirectory() as td:
            cache_tmp = Path(td) / "cache"
            vault = Path(td) / "vault"
            (vault / ".obsidian").mkdir(parents=True)
            env = dict(os.environ)
            env["CHAPTERFLOW_CACHE_DIR"] = str(cache_tmp)
            proj = Path(td) / "proj"
            proj.mkdir()
            proc = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj),
                    "--allow-obsidian-read", "--obsidian-vault", str(vault), "--dry-run",
                ],
                env=env, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, exit_codes.OK, proc.stderr)
            self.assertFalse(cache_tmp.exists())

    def test_12_external_publish_always_denied(self) -> None:
        with self.assertRaises(ScopeDeniedError):
            PermissionSet.from_grants(["external:publish"])
        perms = PermissionSet.default()
        with self.assertRaises(ScopeDeniedError):
            perms.require("external:publish")

    def test_13_symlink_escape_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "base"
            outside = Path(td) / "outside"
            base.mkdir()
            outside.mkdir()
            secret = outside / "secret.txt"
            secret.write_text("top-secret", encoding="utf-8")
            link = base / "escape_link.txt"
            try:
                os.symlink(secret, link)
            except (OSError, NotImplementedError):
                # Windows without Developer Mode/admin cannot create symlinks; test boundary check instead.
                with self.assertRaises(ChapterFlowIOError):
                    ensure_within_base(outside / "secret.txt", base)
                return
            with self.assertRaises(ChapterFlowIOError) as ctx:
                ensure_within_base(link, base)
            self.assertIn(ctx.exception.category, {"SYMLINK_REJECTED", "PATH_ESCAPE"})

    def test_14_obsidian_read_grant_cannot_write(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vault = Path(td) / "vault"
            (vault / ".obsidian").mkdir(parents=True)
            perms_read_only = PermissionSet.from_grants(["context:obsidian:read"])
            with self.assertRaises(ScopeDeniedError):
                resolve_vault_for_operation(
                    explicit_vault=str(vault),
                    permissions=perms_read_only,
                    required_scope="obsidian:write",
                )

    def test_15_multi_file_tx_mid_commit_rollback(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "first.txt"
            f2 = root / "second.txt"
            f1.write_text("orig-1", encoding="utf-8")
            f2.write_text("orig-2", encoding="utf-8")

            real_atomic = atomic_write_text
            calls = {"n": 0}

            def fail_second(path, content, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise ChapterFlowIOError("OS_WRITE_ERROR", "simulated disk full on file 2")
                return real_atomic(path, content, **kwargs)

            tx = MultiFileTransaction(dry_run=False)
            tx.add_text(f1, "new-1", base_dir=root)
            tx.add_text(f2, "new-2", base_dir=root)
            with mock.patch("lib.atomic_io.atomic_write_text", side_effect=fail_second):
                res = tx.commit()
            self.assertEqual(res.status, "partial_rolled_back")
            self.assertEqual(len(res.failed), 1)
            self.assertEqual(res.rollback_errors, [])
            self.assertEqual(f1.read_text(encoding="utf-8"), "orig-1")
            self.assertEqual(f2.read_text(encoding="utf-8"), "orig-2")

    def test_16_check_chapter_propagates_sync_failure_and_catches_flawed_sample(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            # Clean short draft passes gates -> sync fails (missing --allow-obsidian-write) -> MUST propagate nonzero!
            # Provide full strict-required inputs (--causal-graph, --registry, --brief) with --no-strict on benchmark variance.
            cg = proj / "drafts" / "cg.json"
            reg = proj / "drafts" / "reg.json"
            br = proj / "drafts" / "br.json"
            cg.write_text(json.dumps({
                "schema_version": "2.0.0", "chapter_number": 1,
                "scenes": [{
                    "scene_id": "s1", "time": "20:00", "location": "家",
                    "participants": [{"name": "宋明远", "goal": "锁门", "knows": ["门锁"], "does_not_know": ["秘密"], "uses_knowledge": ["门锁"]}],
                    "preconditions": ["已到家"], "trigger_event": "宋明远锁好大门", "protagonist_action": "回家休息",
                    "resistance": "无", "key_choice": "锁门", "cost_paid": "疲惫", "direct_consequence": "休息",
                    "state_changes": ["已休息"], "reader_gains": ["安稳"], "open_questions": ["次日"],
                    "counterfactual_check": "必须锁门。",
                }], "causal_edges": [],
            }, ensure_ascii=False), encoding="utf-8")
            reg.write_text(json.dumps({
                "schema_version": "2.0.0", "book_title": "测试书",
                "entities": [{
                    "entity_id": "char_001", "type": "character", "canonical_name": "宋明远",
                    "status": "approved", "aliases": [], "forbidden_variants": [],
                    "first_seen_chapter": 1, "source": "author", "naming_rationale": "",
                    "reader_explanation": "", "related_entities": [], "notes": "",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            br.write_text(json.dumps({
                "schema_version": "2.0.0", "chapter_number": 1, "chapter_function": "线索",
                "emotional_debt": "测试", "payoff_plan": "锁门", "causal_graph_ref": "cg.json",
                "knowledge_boundaries": {}, "state_changes": ["已休息"],
                "allowed_new_entities": {"max_total": 0, "max_major": 0, "approved_names": []},
                "metaphor_budget": {"max_explicit": 1, "forbidden_domains": []},
                "immutable_facts": [],
                "end_hook": {
                    "type": "quiet", "specificity": "门已锁", "stake": "安全",
                    "info_gap": "明日", "fairness": True, "payoff_difficulty": "low",
                    "next_chapter_payoff_300": "次日检查门锁",
                },
            }, ensure_ascii=False), encoding="utf-8")

            clean = proj / "drafts" / "ch01.md"
            clean.write_text("# 第1章\n宋明远锁好大门，然后回家休息。\n", encoding="utf-8")
            p_sync = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), str(clean),
                    "--causal-graph", str(cg), "--registry", str(reg), "--brief", str(br),
                    "--no-strict", "--target", "15", "--tolerance", "0.50",
                    "--sync-obsidian", "--obsidian-vault", str(Path(td) / "no_vault"),
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_sync.returncode, exit_codes.PERMISSION_DENIED)

            # Same flawed synthetic sample that got PASS/0/0 in v0.1 MUST be caught in v0.2!
            flawed = proj / "drafts" / "ch02_flawed.md"
            flawed.write_text(
                "# 第2章 暗门\n\n"
                "他睁眼。门开了。手里多出那把铜钥匙。\n\n"
                "记忆像生锈的潮水一样漫过来，又仿佛一柄冰冷的利刃切开黑夜，宛如深渊在脚底张开。\n\n"
                "林知夏早知道陈野藏了账本，可她昨晚明明在南区修车，根本没见过账本。\n\n"
                "“你来了。”赵老三说。\n"
                "“嗯。”王麻子说。\n"
                "“给。”李二狗递过一张名叫“星穹熔核证”的纸条，上面写着三百灵晶，可他口袋里刚才只剩两块铜钱。\n\n"
                "因为，所以。去了地下室。拿了。没说话。\n\n"
                "周衍盯了他一眼，心里像压着一座火山，仿佛风暴正在酝酿，如同溺水者抓住浮木，好似千斤重锤砸在胸口。\n",
                encoding="utf-8",
            )
            p_flawed = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "lint_prose.py"), str(flawed), "--strict", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_flawed.returncode, exit_codes.CHECK_FAILED)
            data = json.loads(p_flawed.stdout)
            self.assertGreater(data["blocking_count"], 0)
            self.assertGreater(data["quality_gates"]["metaphors"]["explicit_metaphor_count"], 4)
            self.assertGreater(data["quality_gates"]["language"]["semantic_candidate_count"], 2)
            self.assertTrue(data["quality_gates"]["entities"]["budget_exceeded"])

    def test_17_strict_default_fails_on_missing_gates_and_diagnostic_flag(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            draft = Path(td) / "ch01.md"
            draft.write_text("# 第1章\n宋明远锁好大门回家休息。\n", encoding="utf-8")
            p_fail = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), str(draft), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_fail.returncode, exit_codes.CHECK_FAILED)
            payload = json.loads(p_fail.stdout)
            self.assertEqual(payload["status"], "FAIL")
            self.assertEqual(len(payload["missing_gates"]), 3)

            p_diag = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), str(draft),
                    "--allow-missing-gates", "--no-strict", "--target", "12", "--tolerance", "0.50", "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_diag.returncode, exit_codes.PARTIAL)
            diag_data = json.loads(p_diag.stdout)
            self.assertEqual(diag_data["status"], "INCOMPLETE_DIAGNOSTIC")
            self.assertEqual(diag_data["exit_code"], exit_codes.PARTIAL)
            self.assertEqual(len(diag_data["incomplete_gates"]), 3)

    def test_18_config_ssot_corrupt_hard_fails(self) -> None:
        from lib.config import ConfigError, load_defaults

        with tempfile.TemporaryDirectory() as td:
            bad_cfg = Path(td) / "defaults.json"
            bad_cfg.write_text("{corrupt json", encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_defaults(bad_cfg)
            incomplete_cfg = Path(td) / "defaults2.json"
            incomplete_cfg.write_text('{"schema_version": "2.1.0"}', encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_defaults(incomplete_cfg)

    def test_19_write_boundaries_forbid_self_validation_and_protect_canon(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            spec = Path(td) / "spec.json"
            spec.write_text(json.dumps({
                "chapter_number": 1, "chapter_function": "线索",
                "scene_contracts": [{"scene_id": "s1", "time": "20:00", "location": "水站", "goal": "核", "obstacle": "催", "choice": "留", "cost": "1", "state_change": "x"}],
                "characters": [{"name": "宋明远", "desire": "查", "does_not_know": [], "voice": "简"}],
                "registered_entities": ["宋明远"],
            }, ensure_ascii=False), encoding="utf-8")
            # packet --out-dir WITHOUT --project-dir MUST fail (no self-validation!)
            p_pkt = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "packet", str(spec), "--out-dir", str(proj / "drafts"), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_pkt.returncode, exit_codes.BAD_ARGS)
            self.assertEqual(json.loads(p_pkt.stdout)["status"], "error")

            # context --out into memory/ (outside drafts/) MUST fail without --allow-canon-write!
            p_ctx = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--out", "memory/setting.md", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ctx.returncode, exit_codes.IO_ERROR)
            self.assertFalse((proj / "memory" / "setting.md").exists())

    def test_20_init_force_and_first_memory_require_permission(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p_first = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "init_memory.py"), str(Path(td) / "proj_first"), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_first.returncode, exit_codes.PERMISSION_DENIED)
            p_force = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "init_memory.py"), str(Path(td) / "proj"), "--force", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_force.returncode, exit_codes.PERMISSION_DENIED)
            p_ok = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "init_memory.py"), str(Path(td) / "proj_ok"), "--allow-init-memory", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ok.returncode, exit_codes.OK)

    def test_21_promote_and_sync_enforce_persisted_approval_and_hash(self) -> None:
        from lib.state import InvalidStateTransitionError, save_chapter_state

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            (proj / "chapters").mkdir(parents=True)
            vault = Path(td) / "vault"
            (vault / ".obsidian").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"
            ch.write_text("# 第1章\n宋明远锁好大门。\n", encoding="utf-8")

            # Cannot initialize straight to approved!
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, approver="author", review_evidence="ev1", packet_hash="abcd1234")

            # Unapproved draft -> promote MUST reject!
            p_unapp = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_unapp.returncode, exit_codes.CHECK_FAILED)

            # Strict lifecycle idea -> ... -> in_review -> approved (missing review_evidence or packet_hash MUST fail!)
            save_chapter_state(proj, chapter_number=1, new_status="idea")
            save_chapter_state(proj, chapter_number=1, new_status="outlined")
            save_chapter_state(proj, chapter_number=1, new_status="brief_ready", packet_hash="pkt00001")
            save_chapter_state(proj, chapter_number=1, new_status="drafting")
            save_chapter_state(proj, chapter_number=1, new_status="draft_ready", draft_path=ch)
            save_chapter_state(proj, chapter_number=1, new_status="in_review", draft_path=ch)
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, approver="author")
            save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_hash="pkt00001", approver="author", review_evidence="gate_run_001")

            # Empty packet_hash bypass MUST fail!
            p_empty_h = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "", "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_empty_h.returncode, exit_codes.BAD_ARGS)

            # First promote succeeds and records promote_kind == "first"
            p_first = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "pkt00001", "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_first.returncode, exit_codes.OK, p_first.stdout)
            self.assertEqual(json.loads(p_first.stdout)["promote_kind"], "first")

            # Repeat promote without --force fails; with --force returns promote_kind == "repeat"
            p_rep_fail = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "pkt00001", "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_rep_fail.returncode, exit_codes.CHECK_FAILED)
            p_rep_ok = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "pkt00001", "--allow-promote", "--force", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_rep_ok.returncode, exit_codes.OK, p_rep_ok.stdout)
            self.assertEqual(json.loads(p_rep_ok.stdout)["promote_kind"], "repeat")

            # Tamper draft -> promote AND sync MUST reject hash mismatch!
            ch.write_text("# 第1章\n宋明远被篡改后的正文。\n", encoding="utf-8")
            p_tamper = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "pkt00001", "--allow-promote", "--force", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_tamper.returncode, exit_codes.CHECK_FAILED)
            self.assertIn("hash changed", p_tamper.stdout)

            p_sync = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch),
                    "--allow-obsidian-write", "--obsidian-vault", str(vault), "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_sync.returncode, exit_codes.CHECK_FAILED)

    def test_22_tx_partial_needs_recovery_when_rollback_fails(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            f1 = root / "f1.txt"
            f2 = root / "f2.txt"
            f1.write_text("orig-1", encoding="utf-8")
            f2.write_text("orig-2", encoding="utf-8")
            real_atomic = atomic_write_text
            real_replace = os.replace
            calls = {"n": 0}

            def fail_second(path, content, **kwargs):
                calls["n"] += 1
                if calls["n"] == 2:
                    raise ChapterFlowIOError("OS_WRITE_ERROR", "simulated disk full")
                return real_atomic(path, content, **kwargs)

            def fail_rollback_only(src, dst):
                if ".bak-" in str(src):
                    raise OSError("rollback blocked")
                return real_replace(src, dst)

            tx = MultiFileTransaction(dry_run=False)
            tx.add_text(f1, "new-1", base_dir=root)
            tx.add_text(f2, "new-2", base_dir=root)
            with mock.patch("lib.atomic_io.atomic_write_text", side_effect=fail_second), mock.patch(
                "lib.atomic_io.os.replace", side_effect=fail_rollback_only
            ):
                res = tx.commit()
            self.assertEqual(res.status, "partial_needs_recovery")
            self.assertEqual(res.written_files, ["f1.txt"])
            self.assertEqual(res.unwritten_files, ["f2.txt"])
            self.assertTrue(len(res.rollback_errors) >= 1)
            self.assertTrue(len(res.recovery_paths) >= 1)

    def test_23_obsidian_filename_path_future_filter_and_write_vs_conceive(self) -> None:
        from lib.obsidian import index_and_query_notes

        with tempfile.TemporaryDirectory() as td:
            vault = Path(td) / "vault"
            (vault / ".obsidian").mkdir(parents=True)
            (vault / "第12章大纲.md").write_text("未来钩子内容", encoding="utf-8")
            (vault / "大结局").mkdir()
            (vault / "大结局" / "ch20_真相.md").write_text("终局钩子", encoding="utf-8")
            (vault / "钩子_ch01_可用.md").write_text("第1章钩子正常内容", encoding="utf-8")

            res = index_and_query_notes(vault, queries=["钩子"], target_chapter=3, mode="write")
            rels = [n["file"] for n in res["notes"]]
            self.assertEqual(res["redacted_future_paths"], 2)
            self.assertEqual(rels, ["钩子_ch01_可用.md"])

    def test_24_argparse_errors_emit_stable_json(self) -> None:
        p = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "check", "--unknown-flag-xyz", "--json"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(p.returncode, exit_codes.BAD_ARGS)
        payload = json.loads(p.stdout)
        self.assertEqual(payload["status"], "error")
        self.assertEqual(payload["exit_code"], exit_codes.BAD_ARGS)

    def test_25_empty_brief_schema_drift_and_unknown_status_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            draft = d / "ch01.md"
            draft.write_text("# 第1章\n宋明远锁好大门。\n", encoding="utf-8")
            cg = d / "cg.json"
            reg = d / "reg.json"
            empty_br = d / "empty_br.json"
            drift_br = d / "drift_br.json"
            cg.write_text(json.dumps({
                "schema_version": "2.0.0", "chapter_number": 1,
                "scenes": [{
                    "scene_id": "s1", "time": "20:00", "location": "家",
                    "participants": [{"name": "宋明远", "goal": "锁门", "knows": [], "does_not_know": []}],
                    "preconditions": ["已到家"], "trigger_event": "天黑", "protagonist_action": "锁门",
                    "resistance": "风大", "key_choice": "锁好", "cost_paid": "累", "direct_consequence": "关好",
                    "state_changes": [], "reader_gains": [], "open_questions": [], "counterfactual_check": "x",
                }], "causal_edges": [],
            }, ensure_ascii=False), encoding="utf-8")
            reg.write_text(json.dumps({
                "schema_version": "2.0.0", "book_title": "测试",
                "entities": [{
                    "entity_id": "char_001", "type": "character", "canonical_name": "宋明远",
                    "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1,
                    "status": "unknown_bogus", "source": "author", "naming_rationale": "",
                    "reader_explanation": "", "related_entities": [], "notes": "",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            empty_br.write_text("{}", encoding="utf-8")
            drift_br.write_text(json.dumps({
                "schema_version": "2.1.0", "chapter_number": 1, "chapter_function": "线索",
                "emotional_debt": "x", "payoff_plan": "y", "causal_graph_ref": "cg.json",
                "knowledge_boundaries": {}, "state_changes": [],
                "allowed_new_entities": {"max_total": 0, "max_major": 0, "approved_names": []},
                "metaphor_budget": {"max_explicit": 1, "forbidden_domains": []},
                "immutable_facts": [],
                "end_hook": {"type": "a", "specificity": "b", "stake": "c", "info_gap": "d", "fairness": True, "payoff_difficulty": "low", "next_chapter_payoff_300": "e"},
            }, ensure_ascii=False), encoding="utf-8")

            p1 = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), str(draft), "--causal-graph", str(cg), "--registry", str(reg), "--brief", str(empty_br), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p1.returncode, exit_codes.CHECK_FAILED)
            errs1 = "\n".join(json.loads(p1.stdout)["input_errors"])
            self.assertIn("unknown_bogus", errs1)
            self.assertIn("brief: missing required property", errs1)

            p2 = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "check_chapter.py"), str(draft), "--causal-graph", str(cg), "--registry", str(reg), "--brief", str(drift_br), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p2.returncode, exit_codes.CHECK_FAILED)
            self.assertIn("expected const '2.0.0'", "\n".join(json.loads(p2.stdout)["input_errors"]))

    def test_26_cross_file_mismatch_and_strict_intersection_merge(self) -> None:
        from lib.consistency import merge_entity_budgets, merge_metaphor_budgets

        # Brief & Packet intersection + CLI cannot relax!
        eb = merge_entity_budgets(
            {"allowed_new_entities": {"max_total": 2, "max_major": 1, "approved_names": ["甲", "乙"]}},
            {"new_entity_budget": {"max_total": 1, "max_major": 1, "approved_names": ["乙", "丙"]}},
            default_max_total=5, default_max_major=5,
        )
        self.assertEqual(eb, {"max_total": 1, "max_major": 1, "approved_names": ["乙"]})
        mb = merge_metaphor_budgets(
            {"metaphor_budget": {"max_explicit": 1, "forbidden_domains": ["abyss"], "whitelist": [{"phrase": "像拉风箱似的", "reason": "ok", "chapter": 1, "max_uses": 1}]}},
            {"metaphor_budget": {"max_explicit": 2, "forbidden_domains": ["beast"], "whitelist": [{"phrase": "像拉风箱似的", "reason": "ok", "chapter": 1, "max_uses": 2}]}},
            default_max_explicit=2, cli_override=9,
        )
        self.assertEqual(mb["max_explicit"], 1)  # CLI 9 did NOT relax Brief 1!
        self.assertEqual(mb["forbidden_domains"], ["abyss", "beast"])
        self.assertEqual(mb["whitelist"][0]["max_uses"], 1)

        # Wrong --chapter forwarded via unified CLI chapterflow.py check MUST fail!
        demo = SKILL_DIR / "examples" / "synthetic-demo"
        p_ch = subprocess.run(
            [
                sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "check", str(demo / "ch01_draft.md"),
                "--causal-graph", str(demo / "ch01_causal_graph.json"),
                "--registry", str(demo / "entity_registry.json"),
                "--brief", str(demo / "ch01_brief.json"),
                "--chapter", "2", "--json",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(p_ch.returncode, exit_codes.CHECK_FAILED)
        self.assertIn("cross_file_chapter_mismatch", p_ch.stdout)

    def test_27_context_default_write_hides_meta_and_enhanced_future_filter(self) -> None:
        txt = (
            "第1章已知事实。\n"
            "隐藏线索 ch99 将揭晓。\n"
            "后面99章有大反转。\n"
            "跨目标范围 第3-12章 联合剧透。\n"
            "## 第10章 多行剧透块\n"
            "第一行秘密内容。\n"
            "第二行秘密内容。\n"
            "## 第2章 正常回顾\n"
            "这里应该保留。\n"
        )
        cleaned, redacted = filter_future_lines(txt, target_chapter=5, mode="write")
        self.assertNotIn("ch99", cleaned)
        self.assertNotIn("99章", cleaned)
        self.assertNotIn("联合剧透", cleaned)
        self.assertNotIn("第一行秘密内容", cleaned)
        self.assertNotIn("第二行秘密内容", cleaned)
        self.assertIn("这里应该保留", cleaned)
        self.assertGreaterEqual(redacted, 6)

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "chapters").mkdir(parents=True)
            (proj / "chapters" / "ch01.md").write_text("# 第1章\n开篇内容。\n", encoding="utf-8")
            (proj / "chapters" / "ch02.md").write_text("# 第2章\n第二章内容。\n", encoding="utf-8")
            (proj / "chapters" / "ch09.md").write_text("# 第9章\n未来章节。\n", encoding="utf-8")
            p_ctx = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--chapter", "2", "--dry-run", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_ctx.returncode, exit_codes.OK, p_ctx.stderr)
            data = json.loads(p_ctx.stdout)
            self.assertEqual(data["context_mode"], "write")
            self.assertNotIn("latest_detected_chapter", data)
            self.assertNotIn("chapter_files_count", data)

    def test_28_protected_state_dir_and_no_overwrite_guards(self) -> None:
        from lib.context_builder import write_context_output

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts" / ".state").mkdir(parents=True)
            existing = proj / "drafts" / "ch01.md"
            existing.write_text("orig", encoding="utf-8")
            with self.assertRaises(PermissionError):
                write_context_output("drafts/.state/ch01_state.json", proj, "{}", dry_run=False)
            with self.assertRaises(FileExistsError):
                write_context_output("drafts/ch01.md", proj, "overwrite", dry_run=False)
            self.assertEqual(existing.read_text(encoding="utf-8"), "orig")

    def test_29_permissions_import_independent_of_config_and_legacy_json_errors(self) -> None:
        # Import permissions cleanly without triggering load_defaults at import time.
        probe = subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path.insert(0, r'{SCRIPTS_DIR}'); import lib.permissions; print('IMPORT_OK')"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(probe.returncode, 0)
        self.assertIn("IMPORT_OK", probe.stdout)

        # Legacy scripts emit clean JSON on bad args!
        for sc in ("count_words.py", "lint_prose.py", "query_benchmarks.py", "init_memory.py"):
            p = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / sc), "--bogus-arg-v022", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p.returncode, exit_codes.BAD_ARGS, f"{sc}: {p.stdout} {p.stderr}")
            self.assertEqual(json.loads(p.stdout)["status"], "error", f"{sc}: {p.stdout}")

    def test_30_single_check_subcommands_default_strict_and_golden_fails_on_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td) / "draft.md"
            d.write_text("# 第1章\n去了地下室。\n", encoding="utf-8")
            p_lang = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "check-language", str(d), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_lang.returncode, exit_codes.CHECK_FAILED)
            self.assertEqual(json.loads(p_lang.stdout)["mode"], "strict")

            p_diag = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "check-language", str(d), "--no-strict", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_diag.returncode, exit_codes.OK)
            self.assertEqual(json.loads(p_diag.stdout)["mode"], "diagnostic_non_strict")

            # Golden pipeline MUST fail when dual prose dir is missing files!
            v1 = Path(td) / "v1"
            v2 = Path(td) / "v2"
            v1.mkdir()
            v2.mkdir()
            (v1 / "G01.md").write_text("# G01\n宋明远锁门。\n", encoding="utf-8")
            (v2 / "G01.md").write_text("# G01\n宋明远锁门。\n", encoding="utf-8")
            p_g = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--v01-dir", str(v1), "--v02-dir", str(v2)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_g.returncode, 1)
            self.assertEqual(json.loads(p_g.stdout)["dual_version_prose_eval"], "FAILED_MISSING_PROSE_FILES")


if __name__ == "__main__":
    unittest.main(verbosity=2)
