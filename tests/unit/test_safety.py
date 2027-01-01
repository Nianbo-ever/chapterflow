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
            # Minimal default: no --allow-draft-write -> PERMISSION_DENIED (4).
            p_perm = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--out", str(escaped)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_perm.returncode, exit_codes.PERMISSION_DENIED)
            self.assertFalse(escaped.exists())

            # With --allow-draft-write: boundary escape still rejected -> IO_ERROR (3).
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--allow-draft-write", "--out", str(escaped)],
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
            pkt_w = build_context(proj, target_chapter=3, mode="write", permissions=PermissionSet.default(), dry_run=True)
            self.assertNotIn("第15章", pkt_w["setting_excerpt"])
            self.assertNotIn("第10章", pkt_w["ledger"]["character_status"])
            self.assertNotIn("断左臂", pkt_w["ledger"]["character_status"])
            self.assertNotIn("第 10 章", str(pkt_w["ledger"]["cooldown_lines"]))
            self.assertEqual(pkt_w["ledger"]["foreshadowing_alerts"], [])  # ch4 window hidden in write mode
            pkt_c = build_context(proj, target_chapter=3, mode="conceive", permissions=PermissionSet.default(), dry_run=True)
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
            cg_obj = {
                "schema_version": "2.0.0", "chapter_number": 1,
                "scenes": [{
                    "scene_id": "s1", "time": "20:00", "location": "家",
                    "participants": [{"name": "宋明远", "goal": "锁门", "knows": ["门锁"], "does_not_know": ["秘密"], "uses_knowledge": ["门锁"]}],
                    "preconditions": ["已到家"], "trigger_event": "宋明远锁好大门", "protagonist_action": "回家休息",
                    "resistance": "无", "key_choice": "锁门", "cost_paid": "疲惫", "direct_consequence": "休息",
                    "state_changes": ["已休息"], "reader_gains": ["安稳"], "open_questions": ["次日"],
                    "counterfactual_check": "必须锁门。",
                }], "causal_edges": [],
            }
            cg.write_text(json.dumps(cg_obj, ensure_ascii=False), encoding="utf-8")
            reg.write_text(json.dumps({
                "schema_version": "2.0.0", "book_title": "测试书",
                "entities": [{
                    "entity_id": "char_001", "type": "character", "canonical_name": "宋明远",
                    "status": "approved", "aliases": [], "forbidden_variants": [],
                    "first_seen_chapter": 1, "source": "author", "naming_rationale": "",
                    "reader_explanation": "", "related_entities": [], "notes": "",
                }],
            }, ensure_ascii=False), encoding="utf-8")
            from lib.writer_packet import compute_canonical_sha256
            br.write_text(json.dumps({
                "schema_version": "2.2.0", "chapter_number": 1, "chapter_function": "线索",
                "emotional_debt": "测试", "payoff_plan": "锁门", "causal_graph_ref": "cg.json",
                "causal_graph_sha256": compute_canonical_sha256(cg_obj),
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
            # packet --out-dir WITHOUT --allow-draft-write -> PERMISSION_DENIED (minimal defaults!)
            p_pkt_perm = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "packet", str(spec), "--project-dir", str(proj), "--out-dir", str(proj / "drafts"), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_pkt_perm.returncode, exit_codes.PERMISSION_DENIED)

            # packet --out-dir WITH --allow-draft-write but WITHOUT --project-dir MUST fail (no self-validation!)
            p_pkt = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "packet", str(spec), "--allow-draft-write", "--out-dir", str(proj / "drafts"), "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_pkt.returncode, exit_codes.BAD_ARGS)
            self.assertEqual(json.loads(p_pkt.stdout)["status"], "error")

            # context --out into memory/ (outside drafts/) MUST fail even with --allow-draft-write!
            p_ctx = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "build_context.py"), str(proj), "--allow-draft-write", "--out", "memory/setting.md", "--json"],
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
        from lib.writer_packet import build_writer_packet

        host_secret = "unit_test_host_secret_v027_key_32!"
        env = dict(os.environ, CHAPTERFLOW_APPROVAL_SECRET=host_secret, CHAPTERFLOW_REQUIRE_KEY_FILE="0")
        old_req_21 = os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE")
        os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = "0"
        perms_full = PermissionSet.from_grants(["draft:write", "chapter:promote", "project:memory:write"])
        self.addCleanup(lambda: os.environ.pop("CHAPTERFLOW_REQUIRE_KEY_FILE", None) if old_req_21 is None else os.environ.__setitem__("CHAPTERFLOW_REQUIRE_KEY_FILE", old_req_21))

        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            (proj / "chapters").mkdir(parents=True)
            vault = Path(td) / "vault"
            (vault / ".obsidian").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"
            ch.write_text("# 第1章\n宋明远锁好大门。\n", encoding="utf-8")
            ev = proj / "drafts" / "ch01_review.json"
            ev.write_text('{"status":"PASS"}\n', encoding="utf-8")
            pkt = build_writer_packet(
                chapter_number=1, chapter_function="线索", platform="tomato",
                target_words=400, count_mode="pure_words",
                scene_contracts=[{"scene_id": "s1", "time": "20:00", "location": "家", "goal": "锁门", "obstacle": "风", "choice": "锁好", "cost": "累", "state_change": "安全"}],
                causal_edges=[], characters=[{"name": "宋明远", "desire": "安全", "does_not_know": [], "voice": "简"}],
                world_state={"time": "20:00", "location": "家", "resources": {}},
                registered_entities=["宋明远"],
                new_entity_budget={"max_total": 0, "max_major": 0, "approved_names": []},
                metaphor_budget={"max_explicit": 1, "forbidden_domains": []},
                language_integrity_rules=["完整"], source_refs=[], write_permissions=["draft:write"],
            )
            pkt_path = proj / "drafts" / "ch01_writer_packet.json"
            pkt_path.write_text(json.dumps(pkt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            real_ph = pkt["packet_hash"]

            # Cannot initialize straight to approved!
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt_path, evidence_path=ev, approver="author", review_evidence="ev1", permissions=perms_full, approval_key=host_secret)

            # Unapproved draft -> promote MUST reject!
            p_unapp = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_unapp.returncode, exit_codes.CHECK_FAILED)

            # Strict lifecycle idea -> ... -> in_review -> approved (missing evidence_path or secret MUST fail!)
            save_chapter_state(proj, chapter_number=1, new_status="idea", permissions=perms_full, approval_key=host_secret)
            save_chapter_state(proj, chapter_number=1, new_status="outlined", permissions=perms_full, approval_key=host_secret)
            save_chapter_state(proj, chapter_number=1, new_status="brief_ready", packet_path=pkt_path, permissions=perms_full, approval_key=host_secret)
            save_chapter_state(proj, chapter_number=1, new_status="drafting", permissions=perms_full, approval_key=host_secret)
            save_chapter_state(proj, chapter_number=1, new_status="draft_ready", draft_path=ch, permissions=perms_full, approval_key=host_secret)
            save_chapter_state(proj, chapter_number=1, new_status="in_review", draft_path=ch, permissions=perms_full, approval_key=host_secret)
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt_path, approver="author", review_evidence="no_file", permissions=perms_full, approval_key=host_secret)
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt_path, evidence_path=ev, approver="author", review_evidence="no_secret", permissions=perms_full, approval_key="")
            save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt_path, evidence_path=ev, approver="author", review_evidence="gate_run_001", permissions=perms_full, approval_key=host_secret)

            # Empty packet_hash bypass MUST fail!
            p_empty_h = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet-hash", "", "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_empty_h.returncode, exit_codes.BAD_ARGS)

            # First promote succeeds and records promote_kind == "first"
            p_first = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet", str(pkt_path), "--evidence", str(ev), "--packet-hash", real_ph, "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_first.returncode, exit_codes.OK, p_first.stdout)
            self.assertEqual(json.loads(p_first.stdout)["promote_kind"], "first")

            # Repeat promote without --force fails; with --force returns promote_kind == "repeat"
            p_rep_fail = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet", str(pkt_path), "--evidence", str(ev), "--packet-hash", real_ph, "--allow-promote", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_rep_fail.returncode, exit_codes.CHECK_FAILED)
            p_rep_ok = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet", str(pkt_path), "--evidence", str(ev), "--packet-hash", real_ph, "--allow-promote", "--force", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_rep_ok.returncode, exit_codes.OK, p_rep_ok.stdout)
            self.assertEqual(json.loads(p_rep_ok.stdout)["promote_kind"], "repeat")

            # Tamper draft -> promote AND sync MUST reject hash mismatch!
            ch.write_text("# 第1章\n宋明远被篡改后的正文。\n", encoding="utf-8")
            p_tamper = subprocess.run(
                [sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--packet", str(pkt_path), "--evidence", str(ev), "--packet-hash", real_ph, "--allow-promote", "--force", "--json"],
                capture_output=True, text=True, encoding="utf-8", env=env,
            )
            self.assertEqual(p_tamper.returncode, exit_codes.CHECK_FAILED)
            self.assertIn("hash changed", p_tamper.stdout)

            p_sync = subprocess.run(
                [
                    sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch),
                    "--allow-obsidian-write", "--obsidian-vault", str(vault), "--json",
                ],
                capture_output=True, text=True, encoding="utf-8", env=env,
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
            self.assertIn("expected const '2.2.0'", "\n".join(json.loads(p2.stdout)["input_errors"]))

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
            perms_w = PermissionSet.from_grants(["draft:write"])
            with self.assertRaises(ScopeDeniedError):
                write_context_output("drafts/new.md", proj, "x", permissions=None, dry_run=False)
            with self.assertRaises(PermissionError):
                write_context_output("drafts/.state/ch01_state.json", proj, "{}", permissions=perms_w, dry_run=False)
            with self.assertRaises(FileExistsError):
                write_context_output("drafts/ch01.md", proj, "overwrite", permissions=perms_w, dry_run=False)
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

    def test_31_packet_and_brief_v023_anti_self_approval_and_full_reconcile(self) -> None:
        from lib.consistency import validate_gate_inputs
        from lib.writer_packet import build_writer_packet, compute_canonical_sha256

        # Empty budget dict rejected at build time.
        with self.assertRaises(ValueError):
            build_writer_packet(
                chapter_number=1, chapter_function="线索", platform="tomato",
                target_words=400, count_mode="pure_words",
                scene_contracts=[{"scene_id": "s1", "time": "20:00", "location": "家", "goal": "核", "obstacle": "催", "choice": "留", "cost": "1", "state_change": "x"}],
                causal_edges=[], characters=[{"name": "宋明远", "desire": "查", "does_not_know": [], "voice": "简"}],
                world_state={"time": "20:00", "location": "家", "resources": {}},
                registered_entities=["宋明远"], new_entity_budget={}, metaphor_budget={},
                language_integrity_rules=["完整"], source_refs=[], write_permissions=["draft:write"],
            )

        cg = {
            "schema_version": "2.0.0", "chapter_number": 1,
            "scenes": [
                {"scene_id": "s1", "time": "20:00", "location": "七号水站", "participants": [{"name": "宋明远", "goal": "查账", "knows": [], "does_not_know": []}], "preconditions": ["p"], "trigger_event": "t", "protagonist_action": "a", "resistance": "r1", "key_choice": "c1", "cost_paid": "k1", "direct_consequence": "d1", "state_changes": [], "reader_gains": [], "open_questions": []},
                {"scene_id": "s2", "time": "21:00", "location": "东仓", "participants": [{"name": "宋明远", "goal": "验货", "knows": [], "does_not_know": []}], "preconditions": ["p2"], "trigger_event": "t2", "protagonist_action": "a2", "resistance": "r2", "key_choice": "c2", "cost_paid": "k2", "direct_consequence": "d2", "state_changes": [], "reader_gains": [], "open_questions": []},
            ],
            "causal_edges": [{"from": "s1", "to": "s2", "type": "enables", "reason": "真实原因A"}],
        }
        reg = {
            "schema_version": "2.0.0", "book_title": "T",
            "entities": [
                {"entity_id": "char_001", "type": "character", "canonical_name": "宋明远", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
                {"entity_id": "char_002", "type": "character", "canonical_name": "候补甲", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "candidate", "source": "outline", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            ],
        }
        bad_pkt = build_writer_packet(
            chapter_number=1, chapter_function="线索", platform="tomato",
            target_words=400, count_mode="pure_words",
            scene_contracts=[
                {"scene_id": "s1", "time": "20:00", "location": "七号水站", "goal": "查账", "obstacle": "r1", "choice": "c1", "cost": "k1", "state_change": "x"},
                {"scene_id": "s2", "time": "21:00", "location": "错地点", "goal": "验货", "obstacle": "r2", "choice": "c2", "cost": "k2", "state_change": "y"},
            ],
            causal_edges=[{"from": "s1", "to": "s2", "type": "enables", "reason": "篡改原因B"}],
            characters=[{"name": "宋明远", "desire": "查", "does_not_know": [], "voice": "简"}],
            world_state={"time": "20:00", "location": "七号水站", "resources": {}},
            registered_entities=["宋明远", "候补甲"],
            new_entity_budget={"max_total": 1, "max_major": 1, "approved_names": ["候补甲"]},
            metaphor_budget={"max_explicit": 1, "forbidden_domains": []},
            language_integrity_rules=["完整"], source_refs=[], write_permissions=["draft:write"],
        )
        bad_brief = {
            "schema_version": "2.2.0", "chapter_number": 1, "chapter_function": "线索",
            "emotional_debt": "x", "payoff_plan": "y", "causal_graph_ref": "cg.json",
            "causal_graph_sha256": "0" * 64,
            "knowledge_boundaries": {}, "state_changes": [],
            "allowed_new_entities": {"max_total": 0, "max_major": 0, "approved_names": []},
            "metaphor_budget": {"max_explicit": 1, "forbidden_domains": []},
            "immutable_facts": [],
            "end_hook": {"type": "a", "specificity": "b", "stake": "c", "info_gap": "d", "fairness": True, "payoff_difficulty": "low", "next_chapter_payoff_300": "e"},
        }
        errs = "\n".join(validate_gate_inputs(
            prose_text="# 第1章\n", cli_chapter=1, cg_path=Path("cg.json"),
            graph_data=cg, reg_data=reg, brief_data=bad_brief, packet_data=bad_pkt,
        ))
        self.assertIn("cross_file_causal_graph_hash_mismatch", errs)
        self.assertIn("packet_self_approves_non_approved_entity", errs)
        self.assertIn("cross_file_scene_field_mismatch(s2.location)", errs)
        self.assertIn("cross_file_causal_edges_mismatch", errs)
        self.assertEqual(len(compute_canonical_sha256(cg)), 64)

    def test_32_hmac_signed_state_history_promote_count_and_evidence_locks(self) -> None:
        from lib.state import InvalidStateTransitionError, save_chapter_state, state_file_path, verify_approved_chapter
        from lib.writer_packet import build_writer_packet

        key = "secret_host_v023_test_key"
        perms = PermissionSet.from_grants(["draft:write", "chapter:promote", "project:memory:write"])
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "proj"
            (proj / "drafts").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"
            ch.write_text("# 第1章\n正文。\n", encoding="utf-8")
            ev = proj / "drafts" / "ev.json"
            ev.write_text('{"ok":true}\n', encoding="utf-8")
            pkt = build_writer_packet(
                chapter_number=1, chapter_function="线索", platform="tomato",
                target_words=400, count_mode="pure_words",
                scene_contracts=[{"scene_id": "s1", "time": "20:00", "location": "家", "goal": "查", "obstacle": "阻", "choice": "留", "cost": "1", "state_change": "x"}],
                causal_edges=[], characters=[{"name": "宋明远", "desire": "查", "does_not_know": [], "voice": "简"}],
                world_state={"time": "20:00", "location": "家", "resources": {}},
                registered_entities=["宋明远"],
                new_entity_budget={"max_total": 0, "max_major": 0, "approved_names": []},
                metaphor_budget={"max_explicit": 1, "forbidden_domains": []},
                language_integrity_rules=["完整"], source_refs=[], write_permissions=["draft:write"],
            )
            pkt_f = proj / "drafts" / "pkt.json"
            pkt_f.write_text(json.dumps(pkt, ensure_ascii=False) + "\n", encoding="utf-8")
            old_req = os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE")
            os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = "0"
            try:
                for st in ("idea", "outlined", "brief_ready", "drafting", "draft_ready", "in_review"):
                    save_chapter_state(proj, chapter_number=1, new_status=st, draft_path=ch if "draft" in st or st == "in_review" else None, packet_path=pkt_f if st == "brief_ready" else None, permissions=perms, approval_key=key)
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt_f, evidence_path=ev, approver="author", review_evidence="ev_ok", permissions=perms, approval_key=key)

                # Wrong secret MUST fail HMAC check!
                with self.assertRaises(InvalidStateTransitionError):
                    verify_approved_chapter(proj, 1, ch, packet_path=pkt_f, evidence_path=ev, approval_key="wrong_secret_99999_extra_long!")

                # Tamper evidence file -> MUST fail!
                ev.write_text('{"ok":false}\n', encoding="utf-8")
                with self.assertRaises(InvalidStateTransitionError):
                    verify_approved_chapter(proj, 1, ch, packet_path=pkt_f, evidence_path=ev, approval_key=key)
                ev.write_text('{"ok":true}\n', encoding="utf-8")

                # Tamper promote_count / history -> MUST fail!
                sp = state_file_path(proj, 1)
                raw_st = json.loads(sp.read_text(encoding="utf-8"))
                raw_st["promote_count"] = 9
                sp.write_text(json.dumps(raw_st, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(InvalidStateTransitionError):
                    verify_approved_chapter(proj, 1, ch, packet_path=pkt_f, evidence_path=ev, approval_key=key)
            finally:
                if old_req is None:
                    os.environ.pop("CHAPTERFLOW_REQUIRE_KEY_FILE", None)
                else:
                    os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = old_req

    def test_33_permission_deny_wins_minimal_defaults_and_no_none_autogrant(self) -> None:
        from lib.obsidian import prepare_auto_asset_upsert
        from lib.state import save_chapter_state
        from lib.writer_packet import write_packet_pair

        # Minimal defaults: draft:write is NOT granted by default!
        self.assertFalse(PermissionSet.default().has("draft:write"))
        # Deny wins over grant!
        with self.assertRaises(ScopeDeniedError):
            PermissionSet.from_grants(["obsidian:write"], denied_scopes=["obsidian:write"])
        p_deny = PermissionSet(granted={"draft:write"}, denied={"draft:write"})
        self.assertFalse(p_deny.has("draft:write"))
        with self.assertRaises(ScopeDeniedError):
            p_deny.require("draft:write")

        # Library entrypoints reject permissions=None!
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            with self.assertRaises(ScopeDeniedError):
                build_context(d, target_chapter=1, permissions=None, dry_run=True)
            with self.assertRaises(ScopeDeniedError):
                write_packet_pair({}, d, d, permissions=None, dry_run=True)
            with self.assertRaises(ScopeDeniedError):
                save_chapter_state(d, chapter_number=1, new_status="idea", permissions=None, dry_run=True)
            with self.assertRaises(ScopeDeniedError):
                resolve_vault_for_operation(explicit_vault=str(d), permissions=None, required_scope="context:obsidian:read")
            with self.assertRaises(ScopeDeniedError):
                prepare_auto_asset_upsert(d, "a.md", "# H", "k", "b", permissions=None)

    def test_34_router_v023_double_neg_override_multistage_and_humanizer_handoff(self) -> None:
        from lib.router import parse_request

        # Explicit ChapterFlow + polish-only -> STILL hands off to humanizer-zh!
        r_hum = parse_request("用 ChapterFlow 只润色这段文字，不改剧情不改结尾")
        self.assertFalse(r_hum["should_trigger"])
        self.assertEqual(r_hum["selected_skill"], "humanizer-zh")

        # Double negation -> affirmative!
        r_dn = parse_request("用 ChapterFlow 不是不写第5章，直接出草稿")
        self.assertTrue(r_dn["double_negation_resolved"])
        self.assertEqual(r_dn["mode"], "write")
        self.assertIn("draft:write", r_dn["suggested_permissions"])

        # Affirmative clause override!
        r_ov = parse_request("按番茄节奏构思第4章，不要读 Obsidian，改为读本地项目，但允许写草稿")
        self.assertNotIn("context:obsidian:read", r_ov["suggested_permissions"])
        self.assertIn("context:project:read", r_ov["suggested_permissions"])
        self.assertIn("draft:write", r_ov["suggested_permissions"])

        # Compound multi-stage pipeline_stages!
        r_ms = parse_request("用 ChapterFlow 先审第3章，再做L2精修，最后构思第4章")
        self.assertEqual(r_ms["pipeline_stages"], ["review", "deslop", "conceive"])

        # Minimal default permissions: plan/review do NOT suggest draft:write!
        r_rev = parse_request("用 ChapterFlow 只审第2章")
        self.assertNotIn("draft:write", r_rev["suggested_permissions"])

    def test_35_future_isolation_v023_unlabeled_endchapter_bullet_and_risk_hints(self) -> None:
        from lib.chapter_utils import is_structured_future, parse_chapter_range, scan_unstructured_future_risks

        self.assertEqual(parse_chapter_range("3-12", allow_unlabeled=True), (3, 12))
        self.assertTrue(is_structured_future({"endChapter": 9}, target_chapter=5))
        self.assertTrue(is_structured_future({"chapter_range": "3-12"}, target_chapter=5))

        # Non-heading indented bullet block stripped atomically.
        txt = "- 第10章 隐藏秘密\n  缩进详情一\n  缩进详情二\n正常回溯第2章内容。\n"
        cleaned, red = filter_future_lines(txt, target_chapter=5, mode="write")
        self.assertNotIn("缩进详情一", cleaned)
        self.assertNotIn("缩进详情二", cleaned)
        self.assertIn("正常回溯第2章内容", cleaned)
        self.assertEqual(red, 3)

        # Unstructured spoiler cue surfaces REVIEW_REQUIRED risk hints in write context!
        risks = scan_unstructured_future_risks("此处埋线，幕后真凶后来才知道。", "memory/setting.md")
        self.assertGreaterEqual(len(risks), 1)
        self.assertEqual(risks[0]["severity"], "REVIEW_REQUIRED")

    def test_36_golden_blind_pack_separation_zero_half_artifacts_and_arbitration(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            v1, v2, bo = d / "v1", d / "v2", d / "blind_out"
            v1.mkdir(); v2.mkdir()
            (v1 / "G01.md").write_text("# G01\n短样。\n", encoding="utf-8")
            (v2 / "G01.md").write_text("# G01\n短样。\n", encoding="utf-8")
            # Missing prose files MUST NOT create blind_out directory!
            p_miss = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"),
                 "--v01-dir", str(v1), "--v02-dir", str(v2), "--blind-out-dir", str(bo), "--mapping-out", str(d / "map.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_miss.returncode, 1)
            self.assertFalse(bo.exists())

            # Mapping inside blind_out MUST be rejected!
            p_bad_map = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"),
                 "--v01-dir", str(v1), "--v02-dir", str(v2), "--blind-out-dir", str(bo), "--mapping-out", str(bo / "mapping_hidden.json")],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_bad_map.returncode, 1)
            self.assertIn("strictly outside", p_bad_map.stdout)

            # Missing mapping MUST hard-fail with INVALID_MAPPING!
            arb_csv = d / "arb.csv"
            arb_header = "task_id,blind_label,rater_id,logic_errors_count,omission_fragment_count,metaphor_count,excess_metaphor_count,unregistered_entities_count,logic_score_1_5,clarity_score_1_5,language_score_1_5,naming_score_1_5,metaphor_score_1_5,hook_score_1_5,accept_yes_no,notes\n"
            arb_csv.write_text(arb_header + "G01,A,R1,0,0,1,0,0,5,5,5,5,5,5,yes,\n", encoding="utf-8")
            p_nomap = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--summarize-scores", str(arb_csv)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_nomap.returncode, 1)
            self.assertEqual(json.loads(p_nomap.stdout)["status"], "INVALID_MAPPING")

            # Build complete 36x2 mapping file and verify partial sheet, invalid counts, AND full arbitration!
            tasks_36 = json.loads((SKILL_DIR / "tests" / "golden" / "golden_tasks_36.json").read_text(encoding="utf-8"))
            full_map = {t["task_id"]: {"A": "v01", "B": "v02"} for t in tasks_36}
            map_path = d / "full_map.json"
            map_path.write_text(json.dumps(full_map), encoding="utf-8")

            # Partial sheet MUST fail INCOMPLETE_SCORE_SHEET!
            p_part = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--summarize-scores", str(arb_csv), "--mapping", str(map_path)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_part.returncode, 1)
            self.assertEqual(json.loads(p_part.stdout)["status"], "INCOMPLETE_SCORE_SHEET")

            # Invalid count (excess_metaphor > metaphor and non-integer count) MUST fail!
            bad_cnt_rows = [arb_header]
            for t in tasks_36:
                for lbl in ("A", "B"):
                    if t["task_id"] == "G01" and lbl == "A":
                        bad_cnt_rows.append(f"{t['task_id']},{lbl},R1,0,0,1,2,0,5,5,5,5,5,5,yes,\n")
                    elif t["task_id"] == "G01" and lbl == "B":
                        bad_cnt_rows.append(f"{t['task_id']},{lbl},R1,0.5,0,1,0,0,5,5,5,5,5,5,yes,\n")
                    else:
                        bad_cnt_rows.append(f"{t['task_id']},{lbl},R1,0,0,1,0,0,4,4,4,4,4,4,yes,\n")
            bad_csv = d / "bad_cnt.csv"
            bad_csv.write_text("".join(bad_cnt_rows), encoding="utf-8")
            p_badc = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--summarize-scores", str(bad_csv), "--mapping", str(map_path)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_badc.returncode, 1)
            bad_res = json.loads(p_badc.stdout)
            self.assertEqual(bad_res["status"], "INCOMPLETE_SCORE_SHEET")
            self.assertTrue(any("excess_metaphor_count" in e for e in bad_res["errors"]))
            self.assertTrue(any("non-negative integer" in e for e in bad_res["errors"]))

            # Complete 2-rater table with disagreement triggers NEEDS_ARBITRATION!
            arb_rows = [arb_header]
            for t in tasks_36:
                for lbl in ("A", "B"):
                    arb_rows.append(f"{t['task_id']},{lbl},R1,0,0,1,0,0,5,5,5,5,5,5,yes,\n")
                    if t["task_id"] == "G01" and lbl == "A":
                        arb_rows.append(f"{t['task_id']},{lbl},R2,2,0,1,0,0,2,2,2,2,2,2,no,\n")
                    else:
                        arb_rows.append(f"{t['task_id']},{lbl},R2,0,0,1,0,0,5,5,5,5,5,5,yes,\n")
            arb_csv.write_text("".join(arb_rows), encoding="utf-8")
            p_arb = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--summarize-scores", str(arb_csv), "--mapping", str(map_path)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(p_arb.returncode, 1)
            self.assertEqual(json.loads(p_arb.stdout)["status"], "NEEDS_ARBITRATION")

    def test_37_sync_dual_write_and_promote_state_in_unified_tx(self) -> None:
        sync_src = (SCRIPTS_DIR / "sync_obsidian.py").read_text(encoding="utf-8")
        promo_src = (SCRIPTS_DIR / "promote_chapter.py").read_text(encoding="utf-8")
        self.assertIn("prepare_auto_asset_upsert", sync_src)
        self.assertIn("MultiFileTransaction", sync_src)
        self.assertIn("partial_needs_recovery", sync_src)
        self.assertIn("build_next_chapter_state", promo_src)
        self.assertIn("state_file_path(root, ch_num)", promo_src)

    def test_38_reconcile_multi_term_cooccurrence_and_confidence(self) -> None:
        from lib.reconcile import reconcile_prose_with_graph
        graph = {
            "schema_version": "2.0.0", "chapter_number": 1,
            "scenes": [{
                "scene_id": "s1", "time": "20:00", "location": "码头仓库",
                "participants": [{"name": "陆野", "goal": "取货", "knows": [], "does_not_know": [], "uses_knowledge": []}],
                "preconditions": ["陆野到达"],
                "trigger_event": "陆野拆开铁箱发现伪造印章",
                "protagonist_action": "陆野撕毁旧合同并锁死库门",
                "resistance": "看守阻拦", "key_choice": "留证", "cost_paid": "损耗",
                "direct_consequence": "看守被迫交出真实提单",
                "state_changes": [], "reader_gains": [], "open_questions": [],
                "resources_before": {}, "resources_delta": {}, "resources_after": {},
                "counterfactual_check": "x",
            }],
            "causal_edges": [],
        }
        # Generic filler mentioning '确认/检查/时间' must NOT emit event_order_mismatch!
        clean_prose = "\n\n".join([
            "# 第1章 码头",
            "陆野在码头仓库确认了时间。",
            "他先检查了一遍门窗，准备等待机会。",
            "陆野拆开铁箱，里面竟然藏着一枚伪造印章。",
            "他当场撕毁旧合同，反手锁死库门。",
            "看守无路可退，被迫交出真实提单。",
        ])
        rep_clean = reconcile_prose_with_graph(clean_prose, graph, registry_names={"陆野", "码头仓库"})
        self.assertFalse(any(c["check"] == "event_order_mismatch" for c in rep_clean["candidates_for_logic_auditor"]))
        self.assertTrue(rep_clean["event_anchors"])
        self.assertIn("confidence", rep_clean["event_anchors"][0])

        # Genuinely reversed multi-term events MUST emit event_order_mismatch with anchor evidence!
        rev_prose = "\n\n".join([
            "# 第1章 码头",
            "陆野刚进码头仓库，就撕毁旧合同并锁死库门。",
            "很久之后，陆野才拆开铁箱，发现了那枚伪造印章。",
            "最后看守被迫交出真实提单。",
        ])
        rep_rev = reconcile_prose_with_graph(rev_prose, graph, registry_names={"陆野", "码头仓库"})
        om = [c for c in rep_rev["candidates_for_logic_auditor"] if c["check"] == "event_order_mismatch"]
        self.assertTrue(om)
        self.assertGreaterEqual(om[0]["confidence"], 0.70)
        self.assertIn("anchor_evidence", om[0])

    def test_39_entities_general_suffix_span_pollution_and_category_collisions(self) -> None:
        from lib.entities import audit_entities
        reg = {
            "schema_version": "2.0.0", "book_title": "Test",
            "entities": [
                {"entity_id": "c1", "type": "character", "canonical_name": "程知微", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
                {"entity_id": "c2", "type": "character", "canonical_name": "药师", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
                {"entity_id": "l1", "type": "location", "canonical_name": "白沙糖铺", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
                {"entity_id": "r1", "type": "currency", "canonical_name": "药贴", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            ],
        }
        clean = "程知微蹲下来查看门框底部和胸部伤口，在白沙糖铺里与药师核对了两张药贴，准备等待站务过来。\n"
        rep = audit_entities(clean, registry=reg)
        self.assertEqual(rep["blocking_count"], 0, rep)
        self.assertEqual(rep["unregistered_candidates"], [], rep)
        self.assertEqual(rep["registry_collisions"], [], rep)

        # Bare pollution word '白沙' in standalone proper-noun context MUST still block!
        dirty = "程知微从口袋里掏出一枚白沙，递给了门外的值班员。\n"
        rep_d = audit_entities(dirty, registry=reg)
        self.assertGreaterEqual(rep_d["blocking_count"], 1)

        # Motion-verb split + 协会 org suffix MUST extract BOTH subject and org!
        new_ent = "楚云岫走进灰墙协会，取出一枚星砂药剂。\n"
        rep_n = audit_entities(new_ent, registry=reg)
        got = {c["name"] for c in rep_n["unregistered_candidates"]}
        self.assertIn("楚云岫", got)
        self.assertIn("灰墙协会", got)

    def test_40_config_mandatory_deny_overlap_and_enum_rejected(self) -> None:
        from lib.config import ConfigError, load_defaults
        base = load_defaults()
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Unknown scope
            c1 = json.loads(json.dumps(base)); c1["permissions_default_allow"].append("bogus:scope")
            p1 = d / "c1.json"; p1.write_text(json.dumps(c1), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_defaults(p1)
            # Missing mandatory deny
            c2 = json.loads(json.dumps(base)); c2["permissions_default_deny"].remove("obsidian:write")
            p2 = d / "c2.json"; p2.write_text(json.dumps(c2), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_defaults(p2)
            # Allow/deny overlap
            c3 = json.loads(json.dumps(base)); c3["permissions_default_allow"].append("draft:write")
            p3 = d / "c3.json"; p3.write_text(json.dumps(c3), encoding="utf-8")
            with self.assertRaises(ConfigError):
                load_defaults(p3)

    def test_41_brief_anti_self_approval_and_host_key_file_isolation(self) -> None:
        from lib.consistency import validate_gate_inputs
        from lib.state import InvalidStateTransitionError, save_chapter_state, verify_approved_chapter
        from lib.writer_packet import compute_canonical_sha256
        cg = {"schema_version": "2.0.0", "chapter_number": 1, "scenes": [{"scene_id": "s1", "time": "20:00", "location": "南站", "participants": [{"name": "甲", "goal": "走", "knows": [], "does_not_know": [], "uses_knowledge": []}], "preconditions": ["x"], "trigger_event": "x", "protagonist_action": "x", "resistance": "x", "key_choice": "x", "cost_paid": "x", "direct_consequence": "x", "state_changes": [], "reader_gains": [], "open_questions": [], "resources_before": {}, "resources_delta": {}, "resources_after": {}, "counterfactual_check": "x"}], "causal_edges": []}
        reg = {"schema_version": "2.0.0", "book_title": "T", "entities": [{"entity_id": "c1", "type": "character", "canonical_name": "候选甲", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "candidate", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""}]}
        brief = {
            "schema_version": "2.2.0", "chapter_number": 1, "chapter_function": "入局",
            "emotional_debt": "d", "payoff_plan": "p", "causal_graph_ref": "ch01_cg.json",
            "causal_graph_sha256": compute_canonical_sha256(cg),
            "knowledge_boundaries": {}, "state_changes": [],
            "allowed_new_entities": {"max_total": 1, "max_major": 2, "approved_names": ["候选甲", "周衍"]},
            "metaphor_budget": {"max_explicit": 2, "forbidden_domains": []},
            "immutable_facts": [],
            "end_hook": {"type": "t", "specificity": "s", "stake": "k", "info_gap": "g", "fairness": True, "payoff_difficulty": "low", "next_chapter_payoff_300": "n"},
        }
        errs = validate_gate_inputs(prose_text="# 第1章\n", cli_chapter=1, cg_path=Path("ch01_cg.json"), graph_data=cg, reg_data=reg, brief_data=brief, packet_data=None)
        self.assertTrue(any("max_major" in e for e in errs))
        self.assertTrue(any("brief_self_approves_pollution_term" in e for e in errs))
        self.assertTrue(any("brief_self_approves_non_approved_entity" in e for e in errs))

        # Key file inside project_root or weak key MUST fail; isolated key file binds key_id cleanly!
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            proj = d / "proj"; (proj / "drafts").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"; ch.write_text("# 第1章\n正文。\n", encoding="utf-8")
            ev = proj / "drafts" / "ev.json"; ev.write_text('{"ok":true}\n', encoding="utf-8")
            pkt = proj / "drafts" / "ch01_packet.json"
            raw_pkt = {"schema_version": "2.2.0", "chapter_number": 1}
            raw_pkt["packet_hash"] = compute_canonical_sha256(raw_pkt)
            pkt.write_text(json.dumps(raw_pkt), encoding="utf-8")
            perms = PermissionSet.from_grants(["draft:write", "chapter:promote", "project:memory:write"])
            for st in ("idea", "outlined", "brief_ready", "drafting", "draft_ready", "in_review"):
                save_chapter_state(proj, chapter_number=1, new_status=st, draft_path=ch if "draft" in st else None, packet_path=pkt if st == "brief_ready" else None, permissions=perms)
            # Weak key rejected!
            with self.assertRaises(InvalidStateTransitionError):
                save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms, approval_key="12345678")
            # Key file inside project_root rejected!
            bad_kf = proj / "secret.key"; bad_kf.write_text("StrongHostKey-9843-XYZ!\n", encoding="utf-8")
            old_env = os.environ.get("CHAPTERFLOW_APPROVAL_KEY_FILE")
            try:
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = str(bad_kf)
                with self.assertRaises(InvalidStateTransitionError):
                    save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms)
                # External key file (>=24 chars) outside project & skill succeeds!
                ext_kf = d / "host_approval.key"; ext_kf.write_text("StrongHostKey-9843-XYZ-v027-SECURE!\n", encoding="utf-8")
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = str(ext_kf)
                st_rec = save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms)
                self.assertEqual(st_rec["host_approval_binding"]["mode"], "key_file")
                self.assertNotIn("StrongHostKey", json.dumps(st_rec))
                verify_approved_chapter(proj, 1, ch, packet_path=pkt, evidence_path=ev)
            finally:
                if old_env is None:
                    os.environ.pop("CHAPTERFLOW_APPROVAL_KEY_FILE", None)
                else:
                    os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = old_env

    def test_42_promote_and_sync_require_real_packet_and_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            proj = d / "proj"; (proj / "drafts").mkdir(parents=True)
            vault = d / "vault"; (vault / ".obsidian").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"; ch.write_text("# 第1章\n正文。\n", encoding="utf-8")
            p1 = subprocess.run([sys.executable, str(SCRIPTS_DIR / "promote_chapter.py"), str(proj), str(ch), "--allow-promote", "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p1.returncode, 0)
            self.assertIn("REQUIRES real --packet", p1.stdout + p1.stderr)
            p2 = subprocess.run([sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch), "--obsidian-vault", str(vault), "--allow-obsidian-write", "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p2.returncode, 0)
            self.assertIn("real --packet", p2.stdout + p2.stderr)

    def test_43_router_object_scope_stage_plan_and_future_quarantine(self) -> None:
        from lib.router import parse_request
        from lib.context_builder import build_context, render_context_markdown
        r = parse_request("番茄连载：第3章不要写正文只出细纲，但第4章可以写草稿，不要回写 Obsidian")
        self.assertTrue(r["should_trigger"])
        self.assertIn("stage_plan", r)
        self.assertIn("scoped_constraints", r)
        ch3_stage = next((s for s in r["stage_plan"] if s.get("chapter_range") == [3, 3]), None)
        ch4_stage = next((s for s in r["stage_plan"] if s.get("chapter_range") == [4, 4]), None)
        self.assertIsNotNone(ch3_stage)
        self.assertNotIn("draft:write", ch3_stage["stage_permissions"])
        self.assertIsNotNone(ch4_stage)
        self.assertIn("draft:write", ch4_stage["stage_permissions"])
        self.assertNotIn("obsidian:write", r["suggested_permissions"])

        # Future spoiler raw text MUST be quarantined (replaced), NOT leaked verbatim in write context!
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            (proj / "memory").mkdir()
            secret_spoiler = "幕后真凶其实一直是门房老张，留到后面揭晓"
            (proj / "memory" / "setting.md").write_text(f"# 设定\n主城分为三区。\n{secret_spoiler}。\n", encoding="utf-8")
            ctx = build_context(proj, target_chapter=2, mode="write", permissions=PermissionSet.read_only(), dry_run=True)
            self.assertNotIn("门房老张", ctx["setting_excerpt"])
            self.assertIn("已隔离未来风险原文", ctx["setting_excerpt"])
            self.assertNotIn("门房老张", json.dumps(ctx["unstructured_future_risk_hints"], ensure_ascii=False))
            md = render_context_markdown(ctx)
            self.assertNotIn("门房老张", md)

    def test_44_regression_v023_fpr_threshold_gate_nonzero(self) -> None:
        p = subprocess.run(
            [sys.executable, str(SKILL_DIR / "tests" / "regression_v023" / "run_regression_v023.py"), "--max-fpr", "-0.01"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout)["status"], "FAIL")

    def test_45_permissions_default_deny_loaded_into_set(self) -> None:
        p_def = PermissionSet.default()
        for sc in ("draft:write", "context:obsidian:read", "project:memory:write", "chapter:promote", "obsidian:write", "external:publish"):
            self.assertIn(sc, p_def.denied)
            self.assertFalse(p_def.has(sc))
        # Explicit grant lifts config default deny for draft:write, keeping all other defaults denied.
        p_w = PermissionSet.from_grants(["draft:write"])
        self.assertTrue(p_w.has("draft:write"))
        self.assertNotIn("draft:write", p_w.denied)
        self.assertIn("obsidian:write", p_w.denied)
        # Explicit deny still beats explicit grant!
        with self.assertRaises(ScopeDeniedError):
            PermissionSet.from_grants(["draft:write"], denied_scopes=["draft:write"])

    def test_46_require_key_file_host_signing_isolation(self) -> None:
        from lib.state import InvalidStateTransitionError, save_chapter_state
        from lib.writer_packet import compute_canonical_sha256
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            proj = d / "proj"; (proj / "drafts").mkdir(parents=True)
            ch = proj / "drafts" / "ch01.md"; ch.write_text("# 第1章\n正文。\n", encoding="utf-8")
            ev = proj / "drafts" / "ev.json"; ev.write_text('{"ok":true}\n', encoding="utf-8")
            pkt = proj / "drafts" / "ch01_packet.json"
            raw_pkt = {"schema_version": "2.2.0", "chapter_number": 1}
            raw_pkt["packet_hash"] = compute_canonical_sha256(raw_pkt)
            pkt.write_text(json.dumps(raw_pkt), encoding="utf-8")
            perms = PermissionSet.from_grants(["draft:write", "chapter:promote", "project:memory:write"])
            for st in ("idea", "outlined", "brief_ready", "drafting", "draft_ready", "in_review"):
                save_chapter_state(proj, chapter_number=1, new_status=st, draft_path=ch if "draft" in st else None, packet_path=pkt if st == "brief_ready" else None, permissions=perms)
            old_req = os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE")
            old_kf = os.environ.get("CHAPTERFLOW_APPROVAL_KEY_FILE")
            try:
                os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = "1"
                os.environ.pop("CHAPTERFLOW_APPROVAL_KEY_FILE", None)
                # Inline approval_key MUST be refused under CHAPTERFLOW_REQUIRE_KEY_FILE=1!
                with self.assertRaises(InvalidStateTransitionError):
                    save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms, approval_key="StrongInlineKey-9988!")
                # External key file (>=24 chars) works!
                ext_kf = d / "isolated.key"; ext_kf.write_text("StrongIsolatedKey-9988-v027-SECURE!\n", encoding="utf-8")
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = str(ext_kf)
                rec = save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms)
                self.assertEqual(rec["host_approval_binding"]["mode"], "key_file")
            finally:
                if old_req is None:
                    os.environ.pop("CHAPTERFLOW_REQUIRE_KEY_FILE", None)
                else:
                    os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = old_req
                if old_kf is None:
                    os.environ.pop("CHAPTERFLOW_APPROVAL_KEY_FILE", None)
                else:
                    os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = old_kf

    def test_47_sync_unconfirmed_host_gate_and_quarantine(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            proj = d / "proj"; (proj / "drafts").mkdir(parents=True)
            vault = d / "vault"; (vault / ".obsidian").mkdir(parents=True)
            ch = proj / "drafts" / "ch01_draft.md"; ch.write_text("# 第1章 测试\n正文内容足够长。\n", encoding="utf-8")
            # Bare --allow-unconfirmed-proposal without reason/token MUST fail!
            p1 = subprocess.run([sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch), "--obsidian-vault", str(vault), "--allow-obsidian-write", "--allow-unconfirmed-proposal", "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p1.returncode, 0)
            self.assertIn("unconfirmed-reason", p1.stdout + p1.stderr)
            # Reason without expected token configured MUST fail!
            env_no_tok = {k: v for k, v in os.environ.items() if k not in {"CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN", "CHAPTERFLOW_EXPECTED_SYNC_TOKEN"}}
            p2 = subprocess.run([sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch), "--obsidian-vault", str(vault), "--allow-obsidian-write", "--allow-unconfirmed-proposal", "--unconfirmed-reason", "临时备份待审", "--json"], env=env_no_tok, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p2.returncode, 0)
            self.assertIn("CHAPTERFLOW_EXPECTED_SYNC_TOKEN", p2.stdout + p2.stderr)
            # Wrong token (even long!) MUST fail!
            env_bad = dict(env_no_tok, CHAPTERFLOW_EXPECTED_SYNC_TOKEN="RealHostGateToken-4455-OK!", CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN="WrongLongToken-9999-NOPE!")
            p_bad = subprocess.run([sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch), "--obsidian-vault", str(vault), "--allow-obsidian-write", "--allow-unconfirmed-proposal", "--unconfirmed-reason", "临时备份待审", "--json"], env=env_bad, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p_bad.returncode, 0)
            self.assertIn("does not match", p_bad.stdout + p_bad.stderr)
            # With reason + EXACT matching host token, writes strictly to segregated 未确认提案/ folder!
            env_tok = dict(env_no_tok, CHAPTERFLOW_EXPECTED_SYNC_TOKEN="RealHostGateToken-4455-OK!", CHAPTERFLOW_UNCONFIRMED_SYNC_TOKEN="RealHostGateToken-4455-OK!")
            p3 = subprocess.run([sys.executable, str(SCRIPTS_DIR / "sync_obsidian.py"), str(proj), str(ch), "--obsidian-vault", str(vault), "--allow-obsidian-write", "--allow-unconfirmed-proposal", "--unconfirmed-reason", "临时备份待审", "--json"], env=env_tok, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p3.returncode, 0, p3.stdout + p3.stderr)
            self.assertFalse((vault / "ChapterFlow自动资产" / "钩子与断章库.md").exists())
            self.assertTrue((vault / "ChapterFlow自动资产" / "未确认提案").is_dir())

    def test_48_alias_anti_self_approval_in_registry(self) -> None:
        from lib.consistency import validate_gate_inputs
        reg = {
            "schema_version": "2.0.0", "book_title": "T",
            "entities": [
                {"entity_id": "c1", "type": "character", "canonical_name": "合法甲", "aliases": ["周衍", "坏变体", "未批乙"], "forbidden_variants": ["坏变体"], "first_seen_chapter": 1, "status": "approved", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
                {"entity_id": "c2", "type": "character", "canonical_name": "未批乙", "aliases": [], "forbidden_variants": [], "first_seen_chapter": 1, "status": "candidate", "source": "author", "naming_rationale": "", "reader_explanation": "", "related_entities": [], "notes": ""},
            ],
        }
        errs = validate_gate_inputs(prose_text="# 第1章\n", cli_chapter=1, cg_path=None, graph_data=None, reg_data=reg, brief_data=None, packet_data=None)
        self.assertTrue(any("entity_alias_self_approves_pollution_term" in e for e in errs))
        self.assertTrue(any("entity_alias_conflicts_forbidden_variant" in e for e in errs))
        self.assertTrue(any("entity_alias_launders_non_approved" in e for e in errs))

    def test_49_all_source_future_quarantine_and_rule_upgrades(self) -> None:
        from lib.context_builder import build_context
        from lib.language_integrity import audit_language_integrity
        from lib.metaphors import audit_metaphors
        from lib.reconcile import _extract_resource_numbers_in_prose
        # Future quarantine across ledger foreshadowing, summaries hook_note, obsidian note, WNA!
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            proj = d / "proj"; (proj / "memory").mkdir(parents=True)
            vault = d / "vault"; (vault / ".obsidian" / "plugins" / "web-novel-assistant").mkdir(parents=True)
            (proj / "memory" / "ledger.md").write_text(
                "# 台账\n## 2. 伏笔台账\n| 编号 | 埋设 | 内容 | 等级 | 状态 | 窗口 |\n|---|---|---|---|---|---|\n"
                "| F1 | 第1章 | 幕后真凶其实一直是会计，留到后面揭晓 | 高 | 待回收 | 第2章 |\n",
                encoding="utf-8",
            )
            (proj / "memory" / "summaries.md").write_text(
                "### 第1章 · 开局\n- **核心推进**：常规盘点\n- **章末卡点**：终局揭晓真相在阁楼密室\n",
                encoding="utf-8",
            )
            (vault / "钩子笔记.md").write_text("普通钩子。\n最终反转在地下室秘密暗门。\n", encoding="utf-8")
            (vault / ".obsidian" / "plugins" / "web-novel-assistant" / "data.json").write_text(
                json.dumps({"foreshadowing": [{"title": "后来才知道的密钥", "description": "未来真相是假钥匙", "status": "pending", "plantedChapter": 1}], "timeline": [{"time": "t1", "title": "大结局曝光叛徒", "items": [{"chapter": 1}]}]}, ensure_ascii=False),
                encoding="utf-8",
            )
            perms = PermissionSet.from_grants(["context:obsidian:read"])
            ctx = build_context(proj, target_chapter=2, mode="write", permissions=perms, explicit_obsidian_vault=str(vault), obsidian_queries=["钩子"], dry_run=True)
            ctx_dump = json.dumps(ctx, ensure_ascii=False)
            for secret in ("会计", "阁楼密室", "秘密暗门", "假钥匙", "叛徒"):
                self.assertNotIn(secret, ctx_dump, f"future spoiler leaked verbatim: {secret}")

        # Chinese numeral parsing + smooth metaphor budget + non-blocking pronoun advisory!
        self.assertIn(14.0, _extract_resource_numbers_in_prose("最终实收十四份报销单，并封存。", "报销单"))
        self.assertIn(9.0, _extract_resource_numbers_in_prose("托盘上还剩九支蓝盖血样管。", "血样管"))
        mrep = audit_metaphors("# 第1章\n" + "普通叙述。" * 360 + "\n门像铁墙一样。\n\n" + "常规推进。" * 100 + "\n声音如同鼓点。\n", max_per_2000_words=2)
        self.assertEqual(mrep["warnings_count"], 0, mrep)
        lrep = audit_language_integrity("# 第1章\n" + "桌面整洁安静，灯光明亮稳定。\n\n" * 7 + "他走过去看了一眼。\n")
        self.assertGreaterEqual(lrep["advisory_count"], 1)
        self.assertEqual(lrep["strict_semantic_count"], 0)
        self.assertEqual(lrep["status"], "PASS_WITH_ADVISORIES")

    def test_50_ood_gate_nonzero_and_reject_ai_rater(self) -> None:
        p_ood = subprocess.run(
            [sys.executable, str(SKILL_DIR / "tests" / "regression_v024" / "run_regression_v024.py"), "--max-fpr", "-0.01"],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertNotEqual(p_ood.returncode, 0)
        self.assertEqual(json.loads(p_ood.stdout)["status"], "FAIL")

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            tasks_36 = json.loads((SKILL_DIR / "tests" / "golden" / "golden_tasks_36.json").read_text(encoding="utf-8"))
            full_map = {t["task_id"]: {"A": "v01", "B": "v02"} for t in tasks_36}
            mp = d / "map.json"; mp.write_text(json.dumps(full_map), encoding="utf-8")
            hdr = "task_id,blind_label,rater_id,logic_errors_count,omission_fragment_count,metaphor_count,excess_metaphor_count,unregistered_entities_count,logic_score_1_5,clarity_score_1_5,language_score_1_5,naming_score_1_5,metaphor_score_1_5,hook_score_1_5,accept_yes_no,notes\n"
            rows = [hdr] + [f"{t['task_id']},{lbl},ai_grader,0,0,1,0,0,4,4,4,4,4,4,yes,\n" for t in tasks_36 for lbl in ("A", "B")]
            cp = d / "ai.csv"; cp.write_text("".join(rows), encoding="utf-8")
            p_ai = subprocess.run([sys.executable, str(SKILL_DIR / "tests" / "golden" / "run_golden_pipeline.py"), "--summarize-scores", str(cp), "--mapping", str(mp)], capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(p_ai.returncode, 0)
            self.assertEqual(json.loads(p_ai.stdout)["status"], "REJECTED_NON_HUMAN_RATER")

    def test_51_permissions_three_source_anti_drift(self) -> None:
        cfg = json.loads((SKILL_DIR / "config" / "defaults.json").read_text(encoding="utf-8"))
        allow = set(cfg["permissions_default_allow"])
        deny = set(cfg["permissions_default_deny"])
        self.assertEqual(allow, {"context:chat", "context:project:read", "project:memory:propose"})
        self.assertIn("draft:write", deny)
        perm_md = (SKILL_DIR / "references" / "permissions.md").read_text(encoding="utf-8")
        skill_md = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        for s in allow:
            self.assertIn(s, perm_md)
            self.assertIn(s, skill_md)
        for s in deny:
            self.assertIn(s, perm_md)
            self.assertIn(s, skill_md)
        self.assertIn("`draft:write` | **默认关闭**", perm_md)

    def test_52_router_explicit_denied_blocks_runtime_writes(self) -> None:
        from lib.router import build_permissions_from_route, parse_request
        r = parse_request("按番茄节奏构思第3章，不要写正文，不要同步，不要定稿，不要读 Obsidian")
        self.assertIn("draft:write", r["explicit_denied"])
        self.assertIn("obsidian:write", r["explicit_denied"])
        self.assertIn("chapter:promote", r["explicit_denied"])
        self.assertIn("context:obsidian:read", r["explicit_denied"])
        with self.assertRaises(ScopeDeniedError):
            build_permissions_from_route(r, extra_grants=["draft:write"])
        with self.assertRaises(ScopeDeniedError):
            build_permissions_from_route(r, extra_grants=["obsidian:write"])

    def test_53_require_key_file_default_on_and_min_len_24(self) -> None:
        from lib.state import InvalidStateTransitionError, save_chapter_state
        from lib.writer_packet import compute_canonical_sha256
        old_req = os.environ.pop("CHAPTERFLOW_REQUIRE_KEY_FILE", None)
        old_kf = os.environ.pop("CHAPTERFLOW_APPROVAL_KEY_FILE", None)
        try:
            with tempfile.TemporaryDirectory() as td:
                d = Path(td)
                proj = d / "proj"; (proj / "drafts").mkdir(parents=True)
                ch = proj / "drafts" / "ch01.md"; ch.write_text("# 第1章\n正文。\n", encoding="utf-8")
                ev = proj / "drafts" / "ev.json"; ev.write_text('{"ok":true}\n', encoding="utf-8")
                pkt = proj / "drafts" / "pkt.json"
                raw_pkt = {"schema_version": "2.2.0", "chapter_number": 1}
                raw_pkt["packet_hash"] = compute_canonical_sha256(raw_pkt)
                pkt.write_text(json.dumps(raw_pkt), encoding="utf-8")
                perms = PermissionSet.from_grants(["draft:write"])
                for st in ("idea", "outlined", "brief_ready", "drafting", "draft_ready", "in_review"):
                    save_chapter_state(proj, chapter_number=1, new_status=st, draft_path=ch if "draft" in st else None, packet_path=pkt if st == "brief_ready" else None, permissions=perms)
                # Default ON refuses inline key!
                with self.assertRaises(InvalidStateTransitionError):
                    save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms, approval_key="A" * 10 + "bcdefghijklmnop12345")
                # Short key file (<24 chars) refused!
                short_kf = d / "short.key"; short_kf.write_text("ShortKey-123456!\n", encoding="utf-8")
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = str(short_kf)
                with self.assertRaises(InvalidStateTransitionError):
                    save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms)
                # >=24 char external key file passes!
                long_kf = d / "long.key"; long_kf.write_text("ValidLongHostKey-9843-XYZ-v027-SECURE!\n", encoding="utf-8")
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = str(long_kf)
                rec = save_chapter_state(proj, chapter_number=1, new_status="approved", draft_path=ch, packet_path=pkt, evidence_path=ev, approver="ed", review_evidence="ev.json", permissions=perms)
                self.assertEqual(rec["status"], "approved")
        finally:
            if old_req is not None:
                os.environ["CHAPTERFLOW_REQUIRE_KEY_FILE"] = old_req
            if old_kf is not None:
                os.environ["CHAPTERFLOW_APPROVAL_KEY_FILE"] = old_kf
            else:
                os.environ.pop("CHAPTERFLOW_APPROVAL_KEY_FILE", None)

    def test_54_check_logic_tables_hard_gate(self) -> None:
        # Blank templates MUST fail exit=1
        p_tpl = subprocess.run([sys.executable, str(SCRIPTS_DIR / "check_logic_tables.py"), str(SKILL_DIR / "templates"), "--json"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p_tpl.returncode, exit_codes.CHECK_FAILED)
        # Missing 1 of 6 beat fields MUST fail exit=1
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "antagonist-plan.md").write_text("# 反派计划卡\n- 目标：夺取钥匙\n- 资源：两名跟班与铁门\n- 底线：不留下录像\n- 失败条件：监控拍到正脸\n- 每步算计：先骗开门再夺物\n", encoding="utf-8")
            (d / "information-ledger.md").write_text("# 信息表\n| 线索 | 谁知道 | 何时知道 | 读者知道 |\n|---|---|---|---|\n| 红漆 | 主角 | 拍2 | 是 |\n| 假单 | 反派 | 拍1 | 否 |\n\n揭 1 谜，留 2 谜。\n", encoding="utf-8")
            good_beat = "# 节拍表\n情绪曲线：压抑 → 侥幸 → 恐惧/爆发 → 钩子\n### 拍 1\n- 目标：核验门锁\n- 动机：避免误入埋伏\n- 知识边界：不知门后人数\n- 对方反制：门外催促施压\n- 代价：放弃加价奖\n- 状态变化：免罚归零\n### 拍 2\n- 目标：识破伪装\n- 动机：核对工牌\n- 知识边界：只看得到反光\n- 对方反制：抬手遮牌\n- 代价：手电耗电\n- 状态变化：识破假护士\n### 拍 3\n- 目标：守住防线\n- 动机：熬到闭锁\n- 知识边界：不知主管权限来源\n- 对方反制：假绿灯吓唬\n- 代价：掌心出血\n- 状态变化：拿住纸条证据\n"
            (d / "beat-sheet.md").write_text(good_beat, encoding="utf-8")
            p_ok = subprocess.run([sys.executable, str(SCRIPTS_DIR / "check_logic_tables.py"), str(d), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p_ok.returncode, exit_codes.OK, p_ok.stdout)
            bad_beat = good_beat.replace("- 代价：手电耗电\n", "")
            (d / "beat-sheet.md").write_text(bad_beat, encoding="utf-8")
            p_bad = subprocess.run([sys.executable, str(SCRIPTS_DIR / "check_logic_tables.py"), str(d), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p_bad.returncode, exit_codes.CHECK_FAILED)
            # chapterflow.py check --tables-dir hard-stops before check
            dr = d / "draft.md"; dr.write_text("# 第1章\n正文。\n", encoding="utf-8")
            p_cli = subprocess.run([sys.executable, str(SCRIPTS_DIR / "chapterflow.py"), "check", str(dr), "--tables-dir", str(d), "--json"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(p_cli.returncode, exit_codes.CHECK_FAILED)

    def test_55_drill_bank_balance_and_proactive_samples(self) -> None:
        p = subprocess.run([sys.executable, str(SCRIPTS_DIR / "draw_logic_drills.py"), "--stats"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0)
        st = json.loads(p.stdout)
        self.assertEqual(st["total_questions"], 60)
        self.assertEqual(st["option_counts"], {"3": 60})
        self.assertGreaterEqual(st["genre_count"], 6)
        for k in ("A", "B", "C"):
            self.assertGreaterEqual(st["answer_pct"][k], 25.0)
            self.assertLessEqual(st["answer_pct"][k], 40.0)
        self.assertLessEqual(st["uniform_random_guess_pct"], 40.0)
        self.assertLessEqual(st["max_constant_guess_pct"], 40.0)
        self.assertGreaterEqual(st["proactive_counter_move_samples"], 16)


if __name__ == "__main__":
    unittest.main(verbosity=2)
