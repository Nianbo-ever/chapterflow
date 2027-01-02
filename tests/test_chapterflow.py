#!/usr/bin/env python3
"""ChapterFlow v0.4.0 全量脚本、安全、边界与仓库结构回归测试。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
COUNT_WORDS = SCRIPTS / "count_words.py"
COLLECT_CTX = SCRIPTS / "collect_context.py"
LINT_PROSE = SCRIPTS / "lint_prose.py"
STYLE_FP = SCRIPTS / "style_fingerprint.py"
MERGE_MEM = SCRIPTS / "merge_memory.py"
DISTILL_EXT = SCRIPTS / "distill_extract.py"
DISTILL_AGG = SCRIPTS / "distill_aggregate.py"
PATTERN_IDX = SCRIPTS / "pattern_index.py"
DISTILL_VAL = SCRIPTS / "distill_validate.py"
ASSEMBLE_PACK = SCRIPTS / "assemble_pack.py"
FEEDBACK_LOOP = SCRIPTS / "feedback_loop.py"
GATE_CHECK = SCRIPTS / "gate_check.py"
EVAL_RUN = SCRIPTS / "eval_run.py"
CLI_ENTRY = SCRIPTS / "chapterflow.py"


def run_py(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class TestChapterFlowStructure(unittest.TestCase):
    def test_01_skill_structure_isolation_and_fallback(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        lines = skill_md.splitlines()
        self.assertLess(len(lines), 100, f"SKILL.md 过长: {len(lines)} 行")
        # 商业指标与兜底声明
        for token in ("点开率", "完读率", "追读率", "humanizer-zh", "兜底", "不因泛泛提到小说"):
            self.assertIn(token, skill_md)

        # 执笔上下文严格隔离：严禁加载 review.md 与 mistake-log.md
        write_md = (SKILL_ROOT / "modes" / "write.md").read_text(encoding="utf-8")
        self.assertIn("严禁加载 `modes/review.md` 与 `craft/mistake-log.md`", write_md)
        self.assertIn("800–1200 字原文", write_md)
        self.assertIn("craft/write-positive.md", write_md)

        # 审稿门禁：无硬伤 + 原句证据 + 最多两轮
        review_md = (SKILL_ROOT / "modes" / "review.md").read_text(encoding="utf-8")
        self.assertIn("情绪翻转", review_md)
        self.assertIn("信息释放", review_md)
        self.assertIn("最多返修两轮", review_md)

    def test_02_packs_unified_five_sections_and_depth(self) -> None:
        packs_dir = SKILL_ROOT / "packs"
        pack_files = sorted(packs_dir.glob("*.md"))
        self.assertGreaterEqual(len(pack_files), 3)
        required_headers = ("## 1. 读者承诺", "## 2. 开篇范式", "## 3. 兑现类型", "## 4. 对话声音", "## 5. 专属雷区")
        for pf in pack_files:
            content = pf.read_text(encoding="utf-8")
            for h in required_headers:
                self.assertIn(h, content, f"{pf.name} 缺少统一章节: {h}")
            self.assertGreaterEqual(content.count("原创微例句"), 2, f"{pf.name} 少于 2 个原创微例句")
            proc = run_py(COUNT_WORDS, str(pf), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            stats = json.loads(proc.stdout)
            self.assertGreaterEqual(stats["pure_words"], 800, f"{pf.name} 字数不足 800: {stats['pure_words']}")
            self.assertLessEqual(stats["pure_words"], 1500, f"{pf.name} 字数超过 1500: {stats['pure_words']}")


class TestCountWordsV04(unittest.TestCase):
    def test_03_semantic_paragraphs_and_markdown_stripping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample.md"
            p.write_text(
                "---\ntitle: 测试章\nai_assisted: true\n---\n"
                "Setext主标题\n=====\n\n"
                "Setext副标题\n-----\n\n"
                "# ATX标题\n\n"
                "第一段第一行软换行\n第一段第二行续接。\n\n"
                "第二段含 [可见链接](https://example.com/abc) 和裸链 https://test.org/x 以及 `inline_code`。\n\n"
                "~~~python\nprint('wave fence ignored')\n~~~\n\n"
                "```txt\nbacktick fence ignored\n```\n\n"
                "第三段有全角数字１２３和全角字母ＡＢＣ以及扩展字𠀀。\n",
                encoding="utf-8",
            )
            proc = run_py(COUNT_WORDS, str(p), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            # 恰好 3 个语义段（第一段软换行合并为 1 段，代码块与标题全剥离）
            self.assertEqual(data["paragraph_count"], 3)
            # 确认 URL 和代码未计入，锚文本与全角数字字母与扩展 B 汉字均已计入
            self.assertGreater(data["pure_words"], 35)
            self.assertLess(data["pure_words"], 60)

    def test_04_frontmatter_does_not_swallow_prose_with_hr(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "hr_start.md"
            p.write_text(
                "---\n\n这是开头分割线后的第一段正文绝不能被吞掉。\n\n---\n\n第二段正文。\n",
                encoding="utf-8",
            )
            proc = run_py(COUNT_WORDS, str(p), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["paragraph_count"], 2)
            self.assertGreaterEqual(data["pure_words"], 22)

    def test_05_count_words_encoding_and_bad_args(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "gbk.txt"
            p.write_bytes("中文编码测试段落。".encode("gb18030"))
            proc = run_py(COUNT_WORDS, str(p), "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["pure_words"], 8)

            bad_target = run_py(COUNT_WORDS, str(p), "--target", "0", "--json")
            self.assertEqual(bad_target.returncode, 2)

            missing = run_py(COUNT_WORDS, str(Path(td) / "nope.md"), "--json")
            self.assertEqual(missing.returncode, 3)


class TestCollectContextV04(unittest.TestCase):
    def test_06_max_chars_strict_bound_files_included_and_tail_priority(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "chapters").mkdir()
            (root / "book-card.md").write_text("书卡内容：" + ("设" * 600), encoding="utf-8")
            (root / "setting.md").write_text("巨长设定：" + ("世" * 3000), encoding="utf-8")
            (root / "chapters" / "ch01.md").write_text("第一章开头" + ("旧" * 800) + "第一章结尾锚点XYZ", encoding="utf-8")
            (root / "chapters" / "ch02.md").write_text("第二章开头" + ("前" * 900) + "第二章最新结尾关键句END999", encoding="utf-8")

            max_chars = 600
            proc = run_py(
                COLLECT_CTX, str(root), "--chapter", "3",
                "--max-chars", str(max_chars), "--tail-chars", "350", "--json",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            res = json.loads(proc.stdout)
            # 严格不超过 max_chars（修复旧版分隔符超限 bug）
            self.assertLessEqual(res["char_count"], max_chars)
            self.assertEqual(res["char_count"], len(res["context"]))
            # 最近一章原文结尾必须保留，不得被巨长设定挤占
            self.assertIn("第二章最新结尾关键句END999", res["context"])
            # files_included 必须仅含真正拼入 context 的文件
            for f in res["files_included"]:
                self.assertIn(f, res["context"], f"files_included 含未拼入文件: {f}")
            self.assertNotIn("setting.md", res["files_included"])

    def test_07_chapter_regex_variants_and_multidigit_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "chapters").mkdir()
            (root / "outline.md").write_text(
                "## 第四回 前情\n保留第四回内容。\n回顾：此前已揭晓老徐曾是电工。\n\n"
                "## 第５节 当前拦截\n全角五节机密。\n\n"
                "## 第 一 万 零 五 章 远期\n万位远期机密。\n\n"
                "## 备注\n后续反转：真正幕后黑手是物业。\n",
                encoding="utf-8",
            )
            # 多数字文件名含年份和版本号，章号为 4（前情）与 6（未来）
            (root / "chapters" / "2026-01-02_v2_04.md").write_text("第四章多数字文件保留。", encoding="utf-8")
            (root / "chapters" / "2026-01-02_v2_06.md").write_text("第六章多数字文件拦截。", encoding="utf-8")
            (root / "chapters" / "第１０回.md").write_text("第十回全角拦截。", encoding="utf-8")

            proc = run_py(COLLECT_CTX, str(root), "--chapter", "5", "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            res = json.loads(proc.stdout)
            self.assertIn("保留第四回内容", res["context"])
            self.assertIn("第四章多数字文件保留", res["context"])
            self.assertIn("老徐曾是电工", res["context"])  # 合法回顾不被误杀
            for leak in ("全角五节机密", "万位远期机密", "真正幕后黑手", "第六章多数字文件拦截", "第十回全角拦截"):
                self.assertNotIn(leak, res["context"], f"未拦截未来内容: {leak}")
            self.assertIn("chapters/2026-01-02_v2_06.md", res["skipped_future_files"])
            self.assertIn("chapters/第１０回.md", res["skipped_future_files"])

    def test_08_abs_file_path_inside_and_outside_and_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outer = Path(td)
            secret = outer / "secret.md"
            secret.write_text("OUTSIDE SECRET", encoding="utf-8")
            proj = outer / "proj"
            proj.mkdir()
            notes = proj / "notes.md"
            notes.write_text("项目内额外笔记OK", encoding="utf-8")

            # 项目内绝对路径应被允许
            ok = run_py(COLLECT_CTX, str(proj), "--chapter", "2", "--file", str(notes.resolve()), "--json")
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn("项目内额外笔记OK", json.loads(ok.stdout)["context"])

            # 项目外绝对路径与 .. 穿越均返回 4
            blk_abs = run_py(COLLECT_CTX, str(proj), "--chapter", "2", "--file", str(secret.resolve()), "--json")
            self.assertEqual(blk_abs.returncode, 4)
            blk_rel = run_py(COLLECT_CTX, str(proj), "--chapter", "2", "--file", "../secret.md", "--json")
            self.assertEqual(blk_rel.returncode, 4)

    def test_09_symlink_intermediate_dir_blocked(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import collect_context as cc  # noqa: E402
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as td:
            outer = Path(td)
            ext_dir = outer / "ext"
            ext_dir.mkdir()
            (ext_dir / "leak.md").write_text("SYMLINK LEAK", encoding="utf-8")
            proj = outer / "proj"
            proj.mkdir()
            link_dir = proj / "linked"
            try:
                os.symlink(ext_dir, link_dir, target_is_directory=True)
                proc = run_py(COLLECT_CTX, str(proj), "--chapter", "2", "--file", "linked/leak.md", "--json")
                self.assertEqual(proc.returncode, 4)
            except (OSError, NotImplementedError):
                # 无 symlink 权限时，直接用 mock 验证中间目录符号链接拦截逻辑
                sub = proj / "linked"
                sub.mkdir()
                f = sub / "leak.md"
                f.write_text("LEAK", encoding="utf-8")
                orig_is_symlink = Path.is_symlink

                def fake_is_symlink(self_path: Path) -> bool:
                    if self_path.name == "linked":
                        return True
                    return orig_is_symlink(self_path)

                with patch.object(Path, "is_symlink", fake_is_symlink):
                    self.assertTrue(cc.has_symlink_component(proj, f))
                    self.assertFalse(cc.is_within_root(proj, f))


class TestLintFingerprintAndMergeV04(unittest.TestCase):
    def test_10_lint_prose_hard_vs_soft_and_deletion_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            orig = Path(td) / "draft.md"
            orig.write_text(
                "林川把防盗门反锁，手背贴着冰冷铁皮停了两秒，门外脚步声慢慢退向楼梯拐角，他终于松了一口气。\n\n"
                "屋里煤气炉火苗发蓝，他掀开锅盖闻了闻热粥的香味，盘算着今晚还得把窗缝的密封胶条重新压一遍。\n\n"
                "手机屏幕亮起，电量只剩百分之十八，微信群里还在刷屏骂物业断水，他直接开了飞行模式。\n",
                encoding="utf-8",
            )
            # 软警告样本（AI 套话命中 3 次，但无硬错误 → exit 0）
            soft = Path(td) / "soft.md"
            soft.write_text(
                "空气仿佛凝固了，他嘴角勾起一抹冷笑，不由得后退半步，盯着门缝一动不动。\n",
                encoding="utf-8",
            )
            r_soft = run_py(LINT_PROSE, str(soft), "--json")
            self.assertEqual(r_soft.returncode, 0, r_soft.stderr)
            d_soft = json.loads(r_soft.stdout)
            self.assertEqual(d_soft["status"], "WARN")
            self.assertTrue(any(w["code"] == "AI_CLICHE_DENSITY" for w in d_soft["soft_warnings"]))

            # 硬失败：整段删除 + 删减超比例 → exit 1
            cut = Path(td) / "cut.md"
            cut.write_text("林川把防盗门反锁，手背贴着冰冷铁皮停了两秒。\n", encoding="utf-8")
            r_hard = run_py(LINT_PROSE, str(cut), "--compare-original", str(orig), "--json")
            self.assertEqual(r_hard.returncode, 1)
            d_hard = json.loads(r_hard.stdout)
            codes = {e["code"] for e in d_hard["hard_errors"]}
            self.assertIn("EXCESSIVE_DELETION", codes)
            self.assertIn("WHOLE_PARAGRAPH_DROPPED", codes)

    def test_11_style_fingerprint_distribution_and_band_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s1 = Path(td) / "s1.md"
            s2 = Path(td) / "s2.md"
            s1.write_text("“门没锁。”他推开铁门。冷风灌进来。\n\n“谁在里头？”没人应声。手电扫过墙角。\n", encoding="utf-8")
            s2.write_text("“把钥匙交出来。”老周没抬头。铁管敲在桌上。\n\n“休想。”他退后一步。门栓咔哒落锁。\n", encoding="utf-8")

            r_ext = run_py(STYLE_FP, "extract", str(s1), str(s2), "--avoid", "空气仿佛凝固", "--json")
            self.assertEqual(r_ext.returncode, 0, r_ext.stderr)
            fp_data = json.loads(r_ext.stdout)
            self.assertEqual(fp_data["schema"], "chapterflow.style_fingerprint.v3")
            self.assertEqual(fp_data["dimensions"], 8)
            self.assertNotIn("top_lexical_habits", fp_data)
            self.assertIn("eight_dim_profile", fp_data)
            self.assertIn("distributions", fp_data)
            self.assertIn("rhythm_bands", fp_data)
            fp_path = Path(td) / "fp.json"
            fp_path.write_text(r_ext.stdout, encoding="utf-8")

            # 同风格新章落在区间内 -> 无漂移提醒
            in_band = Path(td) / "in_band.md"
            in_band.write_text("“站住。”他拉开门栓。风雪扑脸。\n\n“别动。”脚步停住。手电照向门缝。\n", encoding="utf-8")
            r_in = run_py(STYLE_FP, "compare", str(fp_path), str(in_band), "--json")
            self.assertEqual(r_in.returncode, 0, r_in.stderr)
            self.assertEqual(json.loads(r_in.stdout)["drift_notices"], [])

            # 极端偏离新章落在区间外 -> 发出提醒
            new_ch = Path(td) / "new.md"
            new_ch.write_text("空气仿佛凝固了，这是一段极长且完全没有对话的叙述段落" + ("描写" * 40) + "。\n", encoding="utf-8")
            r_cmp = run_py(STYLE_FP, "compare", str(fp_path), str(new_ch), "--json")
            self.assertEqual(r_cmp.returncode, 0, r_cmp.stderr)
            cmp_data = json.loads(r_cmp.stdout)
            self.assertIn("空气仿佛凝固", cmp_data["avoid_hits"])
            self.assertTrue(len(cmp_data["out_of_band"]) >= 1)

            r_diff = run_py(STYLE_FP, "diff-feedback", str(new_ch), str(s1), "--json")
            self.assertEqual(r_diff.returncode, 0, r_diff.stderr)
            self.assertIn("change_ratio", json.loads(r_diff.stdout))

    def test_12_merge_memory_template_e2e_idempotent_and_no_false_stale(self) -> None:
        # 1. 直接对仓库 ledger/ 空模板运行 check-stale，示例行在注释内不触发假提醒
        r_tpl_stale = run_py(MERGE_MEM, "check-stale", str(SKILL_ROOT), "--chapter", "20", "--json")
        self.assertEqual(r_tpl_stale.returncode, 0, r_tpl_stale.stderr)
        self.assertEqual(json.loads(r_tpl_stale.stdout)["reminder_count"], 0)

        # 2. 基于 templates/memory-delta.md 原格式填写真实数据，走通 模板 -> 合并 -> 重复合并幂等 -> check-stale
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            tpl_text = (SKILL_ROOT / "templates" / "memory-delta.md").read_text(encoding="utf-8")
            filled = (
                tpl_text.replace("第 X 章", "第 2 章")
                .replace(
                    "## 人物状态\n| 人物 | 当前位置 | 伤势/穿戴/状态 | 关系与认知变化 | 最近出场章 | 备注 |\n|---|---|---|---|---|---|",
                    "## 人物状态\n| 人物 | 当前位置 | 伤势/穿戴/状态 | 关系与认知变化 | 最近出场章 | 备注 |\n|---|---|---|---|---|---|\n| 老陈 | 配电间 | 右手擦伤 | 已知物业藏油 | 第 2 章 | |",
                )
                .replace(
                    "## 伏笔与承诺\n| 编号 | 埋设章 | 伏笔/读者承诺内容 | 预期兑现窗口 | 状态 | 备注/实际兑现章 |\n|---|---|---|---|---|---|",
                    "## 伏笔与承诺\n| 编号 | 埋设章 | 伏笔/读者承诺内容 | 预期兑现窗口 | 状态 | 备注/实际兑现章 |\n|---|---|---|---|---|---|\n| F-01 | 第 2 章 | 信箱牛皮纸袋 | 第 5 章 | 待兑现 | |",
                )
                .replace(
                    "## 不可逆事件\n- （填写 2–3 句已发生且不可逆的世界事实，不写感想）",
                    "## 不可逆事件\n- 陆远拆掉了 B 区应急阀门。",
                )
            )
            delta = root / "drafts" / "ch02_delta.md"
            delta.write_text(filled, encoding="utf-8")

            # 无 --confirm 仅预览，不写入
            r_dry = run_py(MERGE_MEM, "apply", str(root), str(delta), "--json")
            self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
            dry_data = json.loads(r_dry.stdout)
            self.assertEqual(dry_data["chapter"], "第 2 章")
            self.assertFalse(dry_data["written"])
            self.assertFalse((root / "ledger" / "characters.md").exists())

            # 连续合并两次，校验幂等无重复行
            r_ok1 = run_py(MERGE_MEM, "apply", str(root), str(delta), "--confirm", "--json")
            r_ok2 = run_py(MERGE_MEM, "apply", str(root), str(delta), "--confirm", "--json")
            self.assertEqual(r_ok1.returncode, 0, r_ok1.stderr)
            self.assertEqual(r_ok2.returncode, 0, r_ok2.stderr)

            chars_text = (root / "ledger" / "characters.md").read_text(encoding="utf-8")
            fore_text = (root / "ledger" / "foreshadowing.md").read_text(encoding="utf-8")
            tl_text = (root / "memory" / "timeline.md").read_text(encoding="utf-8")
            self.assertEqual(chars_text.count("| 老陈 |"), 1, f"重复合并产生重复行:\n{chars_text}")
            self.assertEqual(fore_text.count("| F-01 |"), 1, f"重复合并产生重复行:\n{fore_text}")
            self.assertEqual(tl_text.count("### 第 2 章 — 不可逆事件"), 1, f"重复合并产生重复区块:\n{tl_text}")

            # 合并后的台账能被 check-stale 扫到真实人物与伏笔提醒
            r_stale = run_py(MERGE_MEM, "check-stale", str(root), "--chapter", "8", "--json")
            self.assertEqual(r_stale.returncode, 0, r_stale.stderr)
            stale = json.loads(r_stale.stdout)
            self.assertFalse(stale["blocking"])
            self.assertEqual(stale["reminder_count"], 2)

    def test_14_lint_structural_patterns_and_eval_zero_false_positive(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.md"
            bad.write_text(
                "这不是一场普通的交易，而是一场生死博弈。他感到一阵莫名的恐惧，冰冷的空气、漆黑的走廊、沉默的铁门压得他喘不过气。\n",
                encoding="utf-8",
            )
            r = run_py(LINT_PROSE, str(bad), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads(r.stdout)
            codes = {w["code"] for w in d["soft_warnings"]}
            self.assertTrue({"SYNONYM_TRIAD", "OFFICIALESE_DIALECTIC", "EMOTION_TELLING"}.issubset(codes))

        for sc in sorted((SKILL_ROOT / "eval" / "scenarios").glob("*.md")):
            r_ok = run_py(LINT_PROSE, str(sc), "--json")
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            hits = json.loads(r_ok.stdout)["metrics"]["structural_hits"]
            self.assertEqual(sum(hits.values()), 0, f"{sc.name} 正常文本误报结构招式: {hits}")

    def test_15_structured_state_3_chapters_belief_and_unconfirmed_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            d1 = root / "drafts" / "d1.md"
            d1.write_text(
                "- **对应章节**：第 1 章\n\n## 不可逆事件\n- 整栋楼断电。\n\n"
                "## 人物状态\n| 人物 | 当前位置 | 伤势/穿戴/状态 | 关系与认知变化 | 最近出场章 | 备注 |\n|---|---|---|---|---|---|\n| 陆远 | 702 | 正常 | 戒备 | 第 1 章 | |\n\n"
                "## 人物信念\n| 人物 | 已知事实 | 未知/盲区 | 误判（可选） |\n|---|---|---|---|\n| 陆远 | 暖气管有敲击码 | 纸条来源 | |\n\n"
                "## 伏笔与承诺\n| 编号 | 埋设章 | 伏笔/读者承诺内容 | 预期兑现窗口 | 状态 | 备注/实际兑现章 |\n|---|---|---|---|---|---|\n| F-01 | 第 1 章 | 纸条来源 | 第 4 章 | 待兑现 | |\n",
                encoding="utf-8",
            )
            # 未确认不得写入 story_state.json
            run_py(MERGE_MEM, "apply", str(root), str(d1))
            self.assertFalse((root / "state" / "story_state.json").exists())

            # 连续 3 章确认入账
            self.assertEqual(run_py(MERGE_MEM, "apply", str(root), str(d1), "--confirm").returncode, 0)
            d2 = root / "drafts" / "d2.md"
            d2.write_text(
                "- **对应章节**：第 2 章\n\n## 不可逆事件\n- 地下车库换药。\n\n"
                "## 人物信念\n| 人物 | 已知事实 | 未知/盲区 | 误判（可选） |\n|---|---|---|---|\n| 陆远 | 纸条来源 | 军区巡逻时间 | |\n",
                encoding="utf-8",
            )
            self.assertEqual(run_py(MERGE_MEM, "apply", str(root), str(d2), "--confirm").returncode, 0)
            d3 = root / "drafts" / "d3.md"
            d3.write_text(
                "- **对应章节**：第 3 章\n\n## 不可逆事件\n- 冷库反杀夺对讲机。\n\n"
                "## 关键资源\n| 资源/道具 | 持有人/位置 | 当前余量与状态 | 来源章 | 最近变更记录 |\n|---|---|---|---|---|\n| 对讲机 | 陆远 | 40% | 第 3 章 | 缴获 |\n",
                encoding="utf-8",
            )
            self.assertEqual(run_py(MERGE_MEM, "apply", str(root), str(d3), "--confirm").returncode, 0)

            st = json.loads((root / "state" / "story_state.json").read_text(encoding="utf-8"))
            self.assertEqual(len(st["world_facts"]), 3)
            for name in ("characters.md", "beliefs.md", "foreshadowing.md", "resources.md"):
                self.assertTrue((root / "ledger" / name).exists())

            qb = json.loads(run_py(MERGE_MEM, "query-belief", str(root), "--character", "陆远").stdout)
            self.assertIn("纸条来源", qb["knows"])
            self.assertNotIn("纸条来源", qb["unknowns"])
            self.assertIn("军区巡逻时间", qb["unknowns"])

    def test_16_distill_pipeline_extract_aggregate_gate_bm25_holdout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            recs = [
                {
                    "book_id": "b1",
                    "chapter": i,
                    "positioning": "兑现" if i % 2 == 0 else "喘息",
                    "opening_hook_type": "anomaly_hook",
                    "cliffhanger_hook_type": "reversal_hook" if i % 2 == 0 else "none",
                    "emotion_intensity": 4 if i % 2 == 0 else 2,
                    "has_payoff": (i % 2 == 0),
                    "info_revealed": ["线索"],
                    "new_questions": ["新问"],
                    "character_state_changes": ["状态"],
                    "pattern_mechanism": {
                        "name": "筹码亮牌打脸" if i % 2 == 0 else "日常喘息盘点",
                        "trigger_condition": "对手当众施压" if i % 2 == 0 else "高潮后回屋",
                        "action_sequence": ["先让对手亮完牌", "再用已有物证当场反杀打脸"] if i % 2 == 0 else ["先清点物资", "再引出新疑点"],
                        "expected_outcome": "产生打脸爽感" if i % 2 == 0 else "恢复呼吸感",
                        "emotion_effect": "解气" if i % 2 == 0 else "松弛",
                        "increment_type": "加深" if i % 2 == 0 else "推翻",
                        "prior_ref": "对照先验#2：三步亮旧筹码反杀" if i % 2 == 0 else "对照先验#3：高压后用有产出的喘息放大高潮",
                    },
                }
                for i in range(1, 11)
            ]
            j10 = root / "ten.jsonl"
            j10.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
            self.assertEqual(run_py(DISTILL_EXT, "validate", str(j10)).returncode, 0)

            agg = json.loads(run_py(DISTILL_AGG, "aggregate", str(j10), "--out-dir", str(root / "distill")).stdout)
            self.assertEqual(agg["chapter_count"], 10)
            self.assertEqual(agg["active_patterns"], 2)

            bad_card = root / "bad.json"
            bad_card.write_text(json.dumps({
                "id": "BAD", "title": "空卡", "trigger_condition": "任意",
                "action_sequence": ["节奏紧凑", "张力十足"], "emotion_effect": "震撼",
                "positioning": "兑现", "confidence": "low", "frequency": 1, "evidence_chapters": [1], "evidence_books": ["b1"],
            }, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(run_py(DISTILL_AGG, "validate-card", str(bad_card)).returncode, 1)

            hit = json.loads(run_py(PATTERN_IDX, "search", str(root / "distill" / "patterns"), "--query", "兑现 打脸").stdout)
            miss = json.loads(run_py(PATTERN_IDX, "search", str(root / "distill" / "patterns"), "--query", "火箭发射外太空").stdout)
            self.assertEqual(hit["hit_count"], 1)
            self.assertEqual(miss["hit_count"], 0)

            holdout = root / "holdout.jsonl"
            # 故意让喘息章在留出集失准（intensity=3），验证不达标模式卡被自动降级为 observe
            hrecs = [
                dict(recs[1], chapter=11),
                dict(recs[3], chapter=12),
                dict(recs[0], chapter=13, emotion_intensity=3),
                dict(recs[2], chapter=14, emotion_intensity=3),
            ]
            holdout.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in hrecs) + "\n", encoding="utf-8")
            hv = json.loads(run_py(DISTILL_VAL, str(root / "distill" / "patterns"), str(holdout), "--demote").stdout)
            self.assertGreater(hv["overall_hit_rate"], hv["overall_random_baseline"])
            self.assertEqual(len(hv["demoted_cards"]), 1)

    def test_17_assemble_pack_budget_trim_and_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "chapters").mkdir()
            (root / "chapters" / "ch01.md").write_text("前文" * 300 + "TAIL_ANCHOR_888", encoding="utf-8")
            sc = root / "sc02.md"
            sc.write_text("# 场景卡\n定位：兑现\n内容：反杀打脸。", encoding="utf-8")
            huge = root / "huge.md"
            huge.write_text("题材内容" * 800, encoding="utf-8")
            out_p = root / "pack.md"
            r = run_py(ASSEMBLE_PACK, str(root), "--chapter", "2", "--scene-card", str(sc), "--pack", str(huge), "--out", str(out_p), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads(r.stdout)
            self.assertLessEqual(d["char_count"], 6000)
            self.assertIn("TAIL_ANCHOR_888", out_p.read_text(encoding="utf-8"))
            self.assertTrue(any("genre_pack" in x for x in d["trim_log"]))
            self.assertEqual(
                run_py(ASSEMBLE_PACK, str(root), "--chapter", "2", "--scene-card", str(sc), "--pack", str(SKILL_ROOT / "craft" / "mistake-log.md")).returncode,
                4,
            )

    def test_18_feedback_loop_and_hard_gates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "chapters").mkdir()
            d1, e1 = root / "drafts" / "c1.md", root / "chapters" / "c1.md"
            d1.write_text("林川推开防盗门，冷风灌进来，他握紧了扳手。", encoding="utf-8")
            e1.write_text("林川推开防盗门，冷风灌进来，他攥紧了扳手。", encoding="utf-8")
            r1 = json.loads(run_py(FEEDBACK_LOOP, "record", str(root), "--chapter", "1", "--draft", str(d1), "--edited", str(e1)).stdout)
            self.assertFalse(r1["triggered"])

            d2, e2 = root / "drafts" / "c2.md", root / "chapters" / "c2.md"
            d2.write_text("空气仿佛凝固，他无比绝望。", encoding="utf-8")
            e2.write_text("忙音在耳边响着，他把欠条折平推回桌边，反手锁死铁门。", encoding="utf-8")
            r2 = json.loads(run_py(FEEDBACK_LOOP, "record", str(root), "--chapter", "2", "--draft", str(d2), "--edited", str(e2)).stdout)
            self.assertTrue(r2["triggered"])
            # 未确认不改风格卡
            run_py(FEEDBACK_LOOP, "apply", str(root), str(root / r2["draft_file"]))
            self.assertFalse((root / "distill" / "author" / "style-card.md").exists())
            run_py(FEEDBACK_LOOP, "apply", str(root), str(root / r2["draft_file"]), "--confirm")
            self.assertIn("v2", (root / "distill" / "author" / "style-card.md").read_text(encoding="utf-8"))

            # 三处硬门控跳步全部阻断 (exit 4)，正常路径放行 (exit 0)
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "write").returncode, 4)
            run_py(GATE_CHECK, "mark", str(root), "--chapter", "1", "--event", "scene-confirmed")
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "write").returncode, 0)
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "delta").returncode, 4)
            run_py(GATE_CHECK, "mark", str(root), "--chapter", "1", "--event", "review-pass")
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "delta").returncode, 0)
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "merge").returncode, 4)
            run_py(GATE_CHECK, "mark", str(root), "--chapter", "1", "--event", "delta-confirmed")
            self.assertEqual(run_py(GATE_CHECK, "check", str(root), "--chapter", "1", "--stage", "merge").returncode, 0)

    def test_19_eval_run_blind_packs_and_references_coverage(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out_dir = root / "eval_out"
            r = run_py(
                EVAL_RUN, "prepare", str(root),
                "--scenario-file", str(SKILL_ROOT / "eval" / "scenarios" / "apocalypse.md"),
                "--pack", str(SKILL_ROOT / "packs" / "apocalypse-survival.md"),
                "--out-dir", str(out_dir),
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            d = json.loads(r.stdout)
            self.assertEqual(d["total_blind_packs"], 9)
            # 盲化包体内不得泄露 Group A/B/C
            for bp in (out_dir / "blind_packs").glob("*.md"):
                txt = bp.read_text(encoding="utf-8")
                self.assertNotIn("Group A", txt)
                self.assertNotIn("Group B", txt)
                self.assertNotIn("Group C", txt)

            # 客观评分表主观分留空 TBD
            drafts_dir = out_dir / "mock_drafts"
            drafts_dir.mkdir()
            (drafts_dir / "blind_01.md").write_text("他推开铁门，手电光扫过结霜的水管。\n", encoding="utf-8")
            sc_out = out_dir / "metrics.md"
            r_sc = run_py(EVAL_RUN, "score", str(drafts_dir), "--out", str(sc_out))
            self.assertEqual(r_sc.returncode, 0, r_sc.stderr)
            self.assertIn("| TBD | TBD | TBD | TBD |", sc_out.read_text(encoding="utf-8"))

        # docs/REFERENCES.md 必须登记全部 8 个参考仓库
        ref_txt = (SKILL_ROOT / "docs" / "REFERENCES.md").read_text(encoding="utf-8")
        for repo in (
            "zenstory-ai/oh-story",
            "PenglongHuang/chinese-novelist-skill",
            "KKKKhazix/human-writing",
            "lingfengQAQ/webnovel-writer",
            "wordflowlab/novel-writer-skills",
            "Tomsawyerhu/Chinese-WebNovel-Skill",
            "ximencuisu/ximen-aimazi",
            "skyfiredao/dreampowers",
            "kangarooking/cangjie-skill",
            "alchaincyf/nuwa-skill",
            "beiyege-01/wenfeng-TGKZ-studio",
            "book-to-skill-distillation",
        ):
            self.assertIn(repo, ref_txt, f"REFERENCES.md 缺少来源: {repo}")

    def test_20_packs_15_and_cards_13_depth_gate(self) -> None:
        packs = sorted((SKILL_ROOT / "packs").glob("*.md"))
        self.assertEqual(len(packs), 15)
        for pf in packs:
            stats = json.loads(run_py(COUNT_WORDS, str(pf), "--json").stdout)
            self.assertGreaterEqual(stats["pure_words"], 900, f"{pf.name} 字数不足 900: {stats['pure_words']}")

        cards = sorted((SKILL_ROOT / "cards").glob("*.md"))
        self.assertEqual(len(cards), 13)
        for cf in cards:
            txt = cf.read_text(encoding="utf-8")
            stats = json.loads(run_py(COUNT_WORDS, str(cf), "--json").stdout)
            self.assertGreaterEqual(stats["pure_words"], 1000, f"{cf.name} 字数不足 1000: {stats['pure_words']}")
            self.assertGreaterEqual(txt.count("反例"), 2, f"{cf.name} 正反例不足 2 对")

    def test_21_lint_seven_new_ai_patterns_and_zero_eval_fp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ai7.md"
            p.write_text(
                "没有退路，没有援军，没有希望。他推开漆黑的阴冷的生锈的铁门，夜幕悄然降临。"
                "他深知如果现在不动手就完了。站住！！他冷笑着说道。\n\n他不知道的是，一切才刚刚开始。\n",
                encoding="utf-8",
            )
            r = run_py(LINT_PROSE, str(p), "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            codes = {w["code"] for w in json.loads(r.stdout)["soft_warnings"]}
            expected = {
                "PARALLEL_TRIAD", "ADJECTIVE_STACKING", "PSYCH_TELLING",
                "ENV_CLICHE", "DIALOGUE_TAG_BLOAT", "EXCLAMATION_OVERUSE", "SUMMARY_ENDING",
            }
            self.assertTrue(expected.issubset(codes), f"漏检招式: {expected - codes}")

            # 平台参数带检测（段均字数越界 + 对话占比越界软警告）
            long_no_dlg = Path(td) / "long_no_dlg.md"
            long_no_dlg.write_text(("陆远沿着地下管道缓慢前行并不断检查墙面结霜厚度与阀门编号。" * 10) + "\n", encoding="utf-8")
            r_plat = run_py(LINT_PROSE, str(long_no_dlg), "--platform", "tomato", "--json")
            self.assertEqual(r_plat.returncode, 0, r_plat.stderr)
            p_codes = {w["code"] for w in json.loads(r_plat.stdout)["soft_warnings"]}
            self.assertIn("AVG_PARA_OUT_OF_BAND", p_codes)
            self.assertIn("DIALOGUE_RATIO_OUT_OF_BAND", p_codes)

    def test_22_triple_check_cross_book_conflict_omission_and_lifecycle(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import distill_aggregate as da  # noqa: E402

        # 1. 跨书合并 + 冲突保留（同标题相反动作方向不强行合并）
        c_a = {
            "id": "T1", "title": "弱势破局", "trigger_condition": "对手强压，退路受限",
            "action_sequence": ["先立刻反击抢夺先机", "再亮出底牌震慑对手"],
            "expected_outcome": "立刻翻盘", "emotion_effect": "立刻反击爽感",
            "increment_type": "加深", "prior_ref": "对照先验#2：立刻反击方案",
            "positioning": "兑现", "frequency": 3, "evidence_chapters": [1, 2, 3], "evidence_books": ["b1"], "confidence": "medium",
        }
        c_b = {
            "id": "T2", "title": "弱势破局", "trigger_condition": "对手强压，局面不利",
            "action_sequence": ["先隐忍蓄压保存实力", "再借夜色迂回反杀"],
            "expected_outcome": "延迟翻盘", "emotion_effect": "隐忍蓄压后反杀",
            "increment_type": "推翻", "prior_ref": "对照先验#2：隐忍蓄压方案",
            "positioning": "兑现", "frequency": 3, "evidence_chapters": [4, 5, 6], "evidence_books": ["b2"], "confidence": "medium",
        }
        m_res = da.merge_cross_book_cards([c_a, c_b], total_books=2)
        self.assertEqual(m_res["merged_count"], 2)
        self.assertEqual(len(m_res["conflict_groups"]), 1)

        # 2. A 类增量筛：与基线一致的无偏差维度自动过滤不写风格卡
        with tempfile.TemporaryDirectory() as td:
            f1 = Path(td) / "a.md"
            f1.write_text("“站住。”他拉开门栓。风雪扑脸。\n\n“别动。”脚步停住。手电照向门缝。\n", encoding="utf-8")
            base_fp = Path(td) / "gb.json"
            base_fp.write_text(run_py(STYLE_FP, "extract", str(f1), "--json").stdout, encoding="utf-8")
            inc = json.loads(run_py(STYLE_FP, "extract", str(f1), "--genre-baseline", str(base_fp), "--json").stdout)["increment_filter"]
            self.assertFalse(inc["write_to_style_card"])
            self.assertGreaterEqual(len(inc["filtered_no_deviation"]), 4)

            # 3. 遗漏扫描：高频但缺增量标注的卡进入 observe 且出现在 omission_candidates
            recs = [
                {
                    "book_id": "b1", "chapter": i, "positioning": "推进",
                    "opening_hook_type": "anomaly_hook", "cliffhanger_hook_type": "crisis_hook",
                    "emotion_intensity": 3, "has_payoff": False,
                    "info_revealed": ["x"], "new_questions": ["y"], "character_state_changes": ["z"],
                    "pattern_mechanism": {
                        "name": "未标增量高频机制", "trigger_condition": "高压对峙",
                        "action_sequence": ["先封锁退路", "再试探底牌"],
                        "expected_outcome": "制造紧张感", "emotion_effect": "紧张",
                        "increment_type": "", "prior_ref": "",
                    },
                }
                for i in range(1, 5)
            ]
            jp = Path(td) / "om.jsonl"
            jp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in recs) + "\n", encoding="utf-8")
            agg = json.loads(run_py(DISTILL_AGG, "aggregate", str(jp), "--out-dir", str(Path(td) / "out")).stdout)
            self.assertEqual(len(agg["omission_candidates"]), 1)

    def test_23_unified_cli_propose_lifecycle_and_market_trends(self) -> None:
        r_help = run_py(CLI_ENTRY, "--help")
        self.assertEqual(r_help.returncode, 0)
        for sub in ("write", "review", "distill", "eval", "gate", "state"):
            self.assertIn(sub, r_help.stdout)

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "patterns").mkdir()
            (root / "patterns" / "P-01.json").write_text(
                json.dumps({"id": "P-01", "lifecycle": {"used_count": 0, "review_cited_count": 0, "author_override_count": 0, "consecutive_pass_rounds": 0}}),
                encoding="utf-8",
            )
            dr = root / "drafts" / "c1.md"
            dr.write_text("陆远把备用手电电量压到百分之二十。陆远翻开药盒背面，发现一张秘密纸条。\n", encoding="utf-8")
            out_d = root / "drafts" / "c1_delta.md"
            rp = run_py(CLI_ENTRY, "state", "propose", str(root), "--chapter", "1", "--draft", str(dr), "--out", str(out_d))
            self.assertEqual(rp.returncode, 0, rp.stderr)
            self.assertIn("陆远", json.loads(rp.stdout)["characters_detected"])
            ra = run_py(CLI_ENTRY, "state", "apply", str(root), str(out_d), "--confirm", "--patterns-dir", str(root / "patterns"), "--used-patterns", "P-01")
            self.assertEqual(ra.returncode, 0, ra.stderr)
            self.assertEqual(json.loads((root / "patterns" / "P-01.json").read_text(encoding="utf-8"))["lifecycle"]["used_count"], 1)

        trends = [p for p in (SKILL_ROOT / "market" / "trends").glob("*.md") if p.name != "README.md"]
        self.assertGreaterEqual(len(trends), 1)
        for ag in ("reviewer.md", "reader-tester.md", "bookkeeper.md"):
            self.assertTrue((SKILL_ROOT / "docs" / "agents" / ag).exists())

    def test_24_real_distill_summary_and_license_candidates(self) -> None:
        summary = json.loads((SKILL_ROOT / "distill" / "DISTILL_SUMMARY.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(summary["books_distilled"], 60)
        self.assertGreaterEqual(summary["active_after_holdout"], 30)
        self.assertGreaterEqual(summary["holdout_overall_hit_rate"], 0.6872)
        self.assertGreater(summary["holdout_overall_hit_rate"], summary["holdout_random_baseline"])
        self.assertGreaterEqual(summary["new_plus_overturn_ratio"], 0.30)
        pos_cov = summary["positioning_coverage"]
        for pos in ("入局", "推进", "兑现", "喘息", "反转", "高潮"):
            self.assertGreaterEqual(pos_cov.get(pos, 0), 3, f"定位 {pos} 活跃模式卡不足 3 张")

        # 锚段库五类齐全且每类 >=5 段、带完整四标签
        from collections import Counter
        ancs = json.loads((SKILL_ROOT / "distill" / "anchors" / "anchors.json").read_text(encoding="utf-8"))
        fn_cnt = Counter(a["function"] for a in ancs)
        for fn in ("开场", "博弈", "兑现", "喘息", "章末"):
            self.assertGreaterEqual(fn_cnt.get(fn, 0), 5, f"锚段功能 {fn} 少于 5 段")
        for a in ancs:
            for k in ("function", "emotion_arc", "syntax_features", "positioning", "text"):
                self.assertTrue(str(a.get(k, "")).strip(), f"锚段 {a.get('id')} 缺少标签 {k}")

        self.assertTrue((SKILL_ROOT / "LICENSE.candidate").exists())
        self.assertFalse((SKILL_ROOT / "LICENSE").exists(), "LICENSE 候选文件尚未经作者确认启用")
        self.assertTrue((SKILL_ROOT / "licenses" / "MIT-cangjie-skill.txt").exists())
        self.assertTrue((SKILL_ROOT / "licenses" / "MIT-nuwa-skill.txt").exists())

    def test_25_v062_branch_constraints_weighted_sampling_and_diversity(self) -> None:
        sys.path.insert(0, str(SCRIPTS))
        import assemble_pack as ap  # noqa: E402
        import branch_constraint as bc  # noqa: E402
        import eval_run as er  # noqa: E402
        import lint_prose as lp  # noqa: E402
        from collections import Counter

        # 1. 分叉约束池四类齐全，每类 >=6 条，--seed 可复现，--exclude 生效
        pool = bc.load_pool()
        cats = Counter(c["category"] for c in pool["constraints"])
        for cat in ("character", "strategy", "situation", "ending"):
            self.assertGreaterEqual(cats.get(cat, 0), 6, f"约束类别 {cat} 不足 6 条")
        d1 = bc.draw_constraints(count=1, seed=77)
        d2 = bc.draw_constraints(count=1, seed=77)
        self.assertEqual(d1["chosen"][0]["id"], d2["chosen"][0]["id"])
        d3 = bc.draw_constraints(count=1, exclude_ids=[d1["chosen"][0]["id"]], seed=77)
        self.assertNotEqual(d1["chosen"][0]["id"], d3["chosen"][0]["id"])

        # 2. 同场景加权随机抽样组装 5 次 >=3 种不同组合，固定 seed 100% 复现
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sc = root / "sc.md"
            sc.write_text("# 场景卡\n定位：兑现\n内容：极寒停电夜对手施压，主角用前文筹码反杀打脸。", encoding="utf-8")
            combos = [ap.assemble_write_pack(root, 1, sc, seed=s)["sources"]["patterns"] for s in (11, 22, 33, 44, 55)]
            self.assertGreaterEqual(len(set(combos)), 3, f"5 次抽样组合多样性不足: {combos}")
            self.assertEqual(
                ap.assemble_write_pack(root, 1, sc, seed=101)["sources"]["patterns"],
                ap.assemble_write_pack(root, 1, sc, seed=101)["sources"]["patterns"],
            )

            # 3. 放宽后的番茄段均带 35-55 + 具体资源数字零段均警告
            sample = (
                "敲门声响起时，陆远正把刚烤热的铁盒从炭炉上端下来。屋里炭又少了两块，按这个烧法撑不到月底，必须尽快想办法补货。\n\n"
                "“小陆，楼下超市刚被物业占了，我拿一条冻鱼换你半壶热水行不行？”门外喘得厉害，听得出是四楼老周。\n\n"
                "陆远挂死防盗链把门拉开十厘米缝，目光扫过楼梯间：“鱼放门口，先说清楚楼下有几个人、带没带铁棍。”\n\n"
                "“五个，手里都有消防斧，把一楼单元门锁死了。”老周把冻鱼塞进门缝，声音发颤，“孩子发烧三十九度，换半壶热水救命。”\n"
            )
            lt = lp.lint_text(sample, platform="tomato")
            self.assertEqual(lt["status"], "PASS", f"番茄 35-55 带应 PASS: {lt['soft_warnings']}")
            self.assertGreaterEqual(lt["metrics"]["avg_words_per_paragraph"], 35.0)
            self.assertLessEqual(lt["metrics"]["avg_words_per_paragraph"], 55.0)

            # 4. 多样性盲测包（3 约束 × 2 稿 = 6 包，盲化不泄露约束序号）
            div_res = er.prepare_diversity_packs(
                SKILL_ROOT,
                SKILL_ROOT / "eval" / "scenarios" / "apocalypse.md",
                root / "div_out",
                constraint_ids=["BC-C01", "BC-S02", "BC-E01"],
                repeats=2,
            )
            self.assertEqual(div_res["total_diversity_packs"], 6)
            self.assertTrue((SKILL_ROOT / "distill" / "ANTI_CLICHE.md").exists())

    def test_13_readme_metrics_match_reality(self) -> None:
        readme = (SKILL_ROOT / "README.md").read_text(encoding="utf-8")
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        all_files = [
            p for p in SKILL_ROOT.rglob("*")
            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts
        ]
        self.assertIn(f"**{len(all_files)} 个**", readme, f"README 文件数口径与实测 {len(all_files)} 不符")
        self.assertIn(
            f"**{len(skill_md.splitlines())} 行 / {len(skill_md):,} 字符**",
            readme,
            f"README SKILL.md 行数/字符数与实测 {len(skill_md.splitlines())}/{len(skill_md)} 不符",
        )
        # 统计本测试文件中的 test_ 方法总数并与 README 核对
        test_src = Path(__file__).read_text(encoding="utf-8")
        test_count = sum(1 for ln in test_src.splitlines() if ln.strip().startswith("def test_"))
        self.assertIn(f"**{test_count}/{test_count} 通过**", readme, f"README 测试数与实测 {test_count} 不符")

    def test_26_v063_rhetoric_dialogue_metrics_and_combo_constraints(self):
        """v0.6.3：修辞锚点库、套话比喻与对话4-gram检测、metrics.py 指标与组合抽样互斥校验。"""
        import branch_constraint as bc
        import lint_prose as lp
        import metrics as mt

        # 1. 修辞锚点库 >= 5 条（总 30 条）
        anchors = json.loads((SKILL_ROOT / "distill" / "anchors" / "anchors.json").read_text(encoding="utf-8"))
        rhetoric_anchors = [a for a in anchors if a.get("function") == "修辞"]
        self.assertGreaterEqual(len(rhetoric_anchors), 5)
        self.assertGreaterEqual(len(anchors), 30)

        # 2. lint_prose.py 套话比喻（含自定义扩展）与对话 4-gram 重复检测
        bad_text = (
            "门缝刚拉开，冷气刀子一样灌进来，他喘得像个破风箱，整个人如坠冰窖。\n\n"
            "“你肯定在屋里囤了货，快把东西交出来！”\n\n"
            "“别装蒜，你肯定在屋里囤了货，大家早就看见了！”\n\n"
            "“今天你不把门打开，你肯定在屋里囤了货这事没完！”\n"
        )
        res_bad = lp.lint_text(bad_text, extra_cliche_metaphors=["整个人如坠"])
        codes_bad = {w["code"] for w in res_bad["soft_warnings"]}
        self.assertIn("CLICHE_METAPHOR", codes_bad)
        self.assertIn("DIALOGUE_4GRAM_REPEAT", codes_bad)
        self.assertGreaterEqual(res_bad["metrics"]["structural_hits"]["cliche_metaphor"], 3)
        self.assertGreaterEqual(res_bad["metrics"]["structural_hits"]["dialogue_4gram_repeat"], 1)

        clean_text = (
            "防盗门只拉开十厘米窄缝，冷气贴着脚踝往上爬，像有人把冰箱抽屉抽开了一格。\n\n"
            "“全楼停暖六天，每户交两斤米凭什么翻五倍？”周姐把账本拍在门框上。\n\n"
            "“配电室蓄电池每天放两小时灯，维护规矩贴在大堂公告栏里。”老陈夹紧登记夹。\n\n"
            "“前天夜里车库那两桶零号柴油，谁拎进保安室储藏间的？”阿强拿扳手敲了敲栏杆。\n"
        )
        res_clean = lp.lint_text(clean_text)
        codes_clean = {w["code"] for w in res_clean["soft_warnings"]}
        self.assertNotIn("CLICHE_METAPHOR", codes_clean)
        self.assertNotIn("DIALOGUE_4GRAM_REPEAT", codes_clean)

        # 3. metrics.py 单文件与多文件两两重叠率
        with tempfile.TemporaryDirectory() as td:
            fa = Path(td) / "A.md"
            fb = Path(td) / "B.md"
            fa.write_text(clean_text, encoding="utf-8")
            fb.write_text(bad_text, encoding="utf-8")
            rep = mt.evaluate_files([fa, fb])
            self.assertEqual(len(rep["files"]), 2)
            self.assertGreater(rep["files"][0]["distinct_2"], 0.70)
            self.assertGreater(rep["files"][0]["distinct_3"], 0.80)
            self.assertEqual(len(rep["pairwise_overlap"]), 1)
            self.assertGreaterEqual(rep["pairwise_overlap"][0]["overlap_rate"], 0.0)
            self.assertLessEqual(rep["pairwise_overlap"][0]["overlap_rate"], 1.0)

        # 4. branch_constraint.py --combo 组合抽样 + 40 条约束池 + 互斥检测 + 同种子复现
        pool = bc.load_pool()
        cat_counts: dict[str, int] = {}
        for item in pool["constraints"]:
            cat_counts[item["category"]] = cat_counts.get(item["category"], 0) + 1
        for cat in ("character", "strategy", "situation", "ending"):
            self.assertGreaterEqual(cat_counts.get(cat, 0), 10, f"类别 {cat} 约束不足 10 条")

        combos = []
        for s in (42, 43, 44, 45, 46):
            r = bc.draw_combo_constraints(seed=s)
            self.assertEqual(len(r["chosen"]), 3)
            self.assertEqual([c["category"] for c in r["chosen"]], ["character", "strategy", "ending"])
            self.assertEqual(r["conflicts"], [])
            combos.append(tuple(c["id"] for c in r["chosen"]))
        # 5 次组合抽样零互斥且同种子 100% 可复现
        self.assertGreaterEqual(len(set(combos)), 3)
        r42_again = bc.draw_combo_constraints(seed=42)
        self.assertEqual([c["id"] for c in r42_again["chosen"]], list(combos[0]))
        # 显式验证互斥对会被 check_mutex 捕获
        mutex_map = bc._build_mutex_map(pool)
        conflict_pair = [{"id": "BC-S02"}, {"id": "BC-N03"}]
        self.assertEqual(len(bc.check_mutex(conflict_pair, mutex_map)), 1)

    def test_27_v064_upgrade_and_metrics_spec_regression(self):
        """v0.6.4：物理速查表、五人格协议、六层评测口径、群像分带 lint 与 metrics 口径回归测试。"""
        import lint_prose as lp
        import metrics as mt

        # 1. 物理速查表覆盖门锁/钉子/绳索/燃料与陷阱四维对数
        phys = (SKILL_ROOT / "craft" / "physics-cheatsheet.md").read_text(encoding="utf-8")
        for kw in ("A 级锁", "B 级锁", "钉子", "绳索", "机制木炭", "承重", "角度", "材料", "触发"):
            self.assertIn(kw, phys)

        # 2. 五人格协议与六层 eval/README.md 核查（无商业感觉分）
        personas = (SKILL_ROOT / "eval" / "reader-personas.md").read_text(encoding="utf-8")
        for p in ("题材老读者", "逻辑洁癖", "路人", "弃书边缘", "题材新人", "爽在哪一刻", "点不点下一章", "零智商警告"):
            self.assertIn(p, personas)
        eval_md = (SKILL_ROOT / "eval" / "README.md").read_text(encoding="utf-8")
        for kw in ("0.130", "0.138", "爽点三拍", "拍 1 期待", "拍 2 压抑", "拍 3 释放", "reader-personas.md"):
            self.assertIn(kw, eval_md)
        self.assertNotIn("商业三项（1–5 分）", eval_md)

        # 3. lint_prose.py --scene-type ensemble 群像段均带 35-50 检出碎段 (如 29.3) 与放行 35-50
        choppy_ensemble = "\n\n".join(
            [f"“第{i}句碎台词太短了，赶紧开门拿水。”老陈喊道。" for i in range(1, 13)]
        )
        res_choppy = lp.lint_text(choppy_ensemble, platform="tomato", scene_type="ensemble")
        self.assertIn("AVG_PARA_OUT_OF_BAND", {w["code"] for w in res_choppy["soft_warnings"]})
        self.assertLess(res_choppy["metrics"]["avg_words_per_paragraph"], 35.0)

        balanced_ensemble = "\n\n".join([
            "周姐把账本拍在门框上，手指点着老陈：“停暖六天收两斤米，翻五倍了，你算物业费还是高利贷？”",
            "老陈把登记夹往腋下一夹，扶正安全帽：“蓄电池每天放两小时应急灯，嫌贵明晚四楼我直接掐闸。”",
            "阿强拿扳手磕响水泥栏杆，斜眼冷笑：“前天夜里车库那两桶柴油谁拎走的，这会儿倒装起清官来了。”",
            "陆远隔着门板放稳呼吸，报出三楼冷库钥匙的去向，一句话把门外三人的火头全引到了老陈包上。",
            "周姐转头去拽老陈帆布包带，阿强横起扳手堵住楼梯口，三个人推搡着往三楼走，试探当场瓦解。",
            "等脚步声沉下转角，陆远才拉开一条门缝顺走管道台上半盒膨胀螺丝，刚好能加固阳台防盗窗。",
        ])
        res_bal = lp.lint_text(balanced_ensemble, platform="tomato", scene_type="ensemble")
        self.assertNotIn("AVG_PARA_OUT_OF_BAND", {w["code"] for w in res_bal["soft_warnings"]})
        self.assertGreaterEqual(res_bal["metrics"]["avg_words_per_paragraph"], 35.0)
        self.assertLessEqual(res_bal["metrics"]["avg_words_per_paragraph"], 50.0)

        # 4. metrics.py 口径回归用例：字数不含标点、空行切分语义段、n-gram 仅含 CJK/Alnum
        sample = "---\ntitle: test\n---\n\n# 标题不算正文\n\n甲乙丙丁，戊己！\n庚辛。\n\n甲乙丙丁。壬癸！"
        m = mt.compute_text_metrics(sample)
        # 剥离 frontmatter 与标题后：第1语义段 "甲乙丙丁，戊己！ 庚辛。" = 8字；第2语义段 "甲乙丙丁。壬癸！" = 6字；总14字，2段，段均7.0
        self.assertEqual(m["pure_words"], 14)
        self.assertEqual(m["paragraph_count"], 2)
        self.assertEqual(m["avg_words_per_paragraph"], 7.0)
        # 14 chars -> 11 个 4-gram，其中 "甲乙丙丁" 重复 1 次 -> 重复率 1/11 = 0.0909
        self.assertAlmostEqual(m["fourgram_repeat_rate"], round(1 / 11, 4), places=4)
        self.assertEqual(mt.METRICS_SPEC["version"], "chapterflow.metrics.v1")

    def test_28_v065_serialization_state_rotation_jit_and_physics_lint(self):
        """v0.6.5：状态四层扩容、上一章强制入账闸、旧章检索、场景/释放轮换、JIT上下文包与跨题材/门缝Lint。"""
        import assemble_pack as ap
        import collect_context as cc
        import gate_check as gc
        import lint_prose as lp
        import merge_memory as mm

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "chapters").mkdir()
            (root / "chapters" / "ch01.md").write_text("陆远把半板布洛芬塞进书桌抽屉最里层。\n\n门外零下三十五度。\n", encoding="utf-8")
            (root / "chapters" / "ch03.md").write_text("未来第三章秘密：地下室藏着发电机。\n", encoding="utf-8")

            # 1. 状态四层扩容（道具/空间/主角推测/章节记录）+ 投影
            d1 = root / "drafts" / "d1.md"
            d1.write_text(
                "- **对应章节**：第 1 章\n\n"
                "## 道具账\n| 道具 | 当前位置 | 持有者 | 状态 | 更新章 |\n|---|---|---|---|---|\n| 半板布洛芬 | 书桌抽屉 | 陆远 | 剩余4片 | 第1章 |\n\n"
                "## 空间账\n| 位置对象 | 当前状态与布置 | 物理约束/触发条件 | 更新章 |\n|---|---|---|---|\n| 602门槛外 | 撒碎玻璃+撤脚垫 | 薄胶底鞋踩中打滑 | 第1章 |\n\n"
                "## 主角推测\n| 编号 | 推测内容 | 依据来源 | 证实状态 | 更新章 |\n|---|---|---|---|---|\n| H-01 | 三成抽水归小王 | 门缝碎片窃听 | 未证实 | 第1章 |\n\n"
                "## 章节记录\n| 章号 | 场景类型 | 释放等级 | 主要对手 | 备注 |\n|---|---|---|---|---|\n"
                "| 第1章 | 隔门 | 止损型 | 老陈 | 拆撬门 |\n"
                "| 第2章 | 隔门 | 止损型 | 赵明 | 换磁卡 |\n",
                encoding="utf-8",
            )
            mm.apply_memory_delta(root, d1, confirm=True)
            st = mm.load_story_state(root)
            self.assertEqual(st["props"]["半板布洛芬"]["location"], "书桌抽屉")
            self.assertIn("602门槛外", st["spatial"])
            self.assertFalse(st["protagonist_hypotheses"]["H-01"]["verified"])
            self.assertTrue((root / "ledger" / "props.md").exists())
            self.assertTrue((root / "ledger" / "hypotheses.md").exists())

            # 2. 场景轮换与释放配比校验（连续3章隔门 + 连续3章止损 + 缺压制型）
            rot_bad = mm.check_rotation_and_release(root, next_scene_type="隔门", next_release_tier="止损型")
            bad_codes = {w["code"] for w in rot_bad["warnings"]}
            self.assertFalse(rot_bad["ok"])
            self.assertIn("SCENE_TYPE_STREAK", bad_codes)
            self.assertIn("STOP_LOSS_STREAK", bad_codes)
            self.assertIn("SUPPRESS_RELEASE_DUE", bad_codes)

            rot_ok = mm.check_rotation_and_release(root, next_scene_type="行动", next_release_tier="压制型")
            self.assertTrue(rot_ok["ok"])

            rot_trade = mm.check_rotation_and_release(root, next_scene_type="交易", next_release_tier="压制型")
            self.assertIn("TRADE_SUBPLOT_REQUIRED", {w["code"] for w in rot_trade["warnings"]})

            # 3. 门控：写第3章前强制校验第2章状态更新 + 行动级批评门控
            gc.mark_event(root, 3, "scene-confirmed")
            ok_blk, res_blk = gc.check_gate(root, 3, "write", require_prev_state=True, require_action_critique=True)
            self.assertFalse(ok_blk)
            self.assertIn("行动级批评", res_blk["reason"])

            gc.mark_event(root, 3, "action-critique-pass")
            ok_blk2, res_blk2 = gc.check_gate(root, 3, "write", require_prev_state=True, require_action_critique=True)
            self.assertFalse(ok_blk2)
            self.assertIn("状态更新", res_blk2["reason"])

            gc.mark_event(root, 2, "state-updated")
            ok_pass, _ = gc.check_gate(root, 3, "write", require_prev_state=True, require_action_critique=True)
            self.assertTrue(ok_pass)

            # 4. 旧章原文检索（命中 ch01，不泄漏 ch03 未来章）
            srch = cc.search_prior_chapters(root, chapter=2, query="抽屉 发电机")
            self.assertEqual(srch["hit_count"], 1)
            self.assertEqual(srch["hits"][0]["chapter"], 1)

            # 5. assemble_pack 即时上下文包：包头含注入清单与 token 估算，投影含道具/空间/未证实推测
            sc = root / "drafts" / "sc3.md"
            sc.write_text("# 场景卡\n- **场景类型**：行动\n- **释放当量等级**：压制型\n- 主角赴B2水泵间反制老陈。\n", encoding="utf-8")
            pack = ap.assemble_write_pack(root, chapter=2, scene_card_path=sc)
            self.assertEqual(pack["scene_type"], "行动")
            self.assertIn("注入清单", pack["pack_text"])
            self.assertIn("tokens", pack["pack_text"])
            self.assertIn("半板布洛芬@书桌抽屉", pack["pack_text"])
            self.assertIn("未经剧情证实严禁写成事实", pack["pack_text"])

        # 6. lint_prose 跨题材碎段警告（无 --platform）与门缝递面碗物理警告
        choppy_urban = "\n\n".join([f"第{i}段都市异能短句测试，只有二十几个字就立刻换行。" for i in range(1, 12)])
        res_u = lp.lint_text(choppy_urban)
        self.assertIn("AVG_PARA_OUT_OF_BAND", {w["code"] for w in res_u["soft_warnings"]})

        gap_bad = "陆远扣死防盗链拉开十厘米窄缝，顺手把一只热气腾腾的搪瓷面碗从缝里递了出去。\n"
        self.assertIn("DOOR_GAP_PHYSICS", {w["code"] for w in lp.lint_text(gap_bad)["soft_warnings"]})
        gap_ok = "陆远扣死防盗链拉开十厘米窄缝，避开大号搪瓷面碗，改递口径七厘米的细口保温杯。\n"
        self.assertNotIn("DOOR_GAP_PHYSICS", {w["code"] for w in lp.lint_text(gap_ok)["soft_warnings"]})

    def test_29_v066_suppress_map_inventory_misjudgment_and_coincidence(self):
        """v0.6.6：压制双要件、地图扩张校验、清点式段落 lint、误判去套路统计与巧合拦截规程。"""
        import lint_prose as lp
        import merge_memory as mm

        # 1. 规程与模板检查：压制双要件三格 + 巧合核查
        sc_tpl = (SKILL_ROOT / "templates" / "scene-card.md").read_text(encoding="utf-8")
        rev_md = (SKILL_ROOT / "modes" / "review.md").read_text(encoding="utf-8")
        for kw in ("谁吃瘪", "损失什么", "主角地位差", "关键转折巧合自检"):
            self.assertIn(kw, sc_tpl)
        for kw in ("写手自评不算数", "巧合核查", "删掉巧合剧情还成立吗"):
            self.assertIn(kw, rev_md)

        # 2. lint_prose.py 清点式段落检测 INVENTORY_DUMP
        dump_text = "陆远清点完屋里家底：炭十六块，罐头二十一听，水三桶，药四片，挂面两包，心里踏实了些。\n"
        res_dump = lp.lint_text(dump_text)
        self.assertIn("INVENTORY_DUMP", {w["code"] for w in res_dump["soft_warnings"]})

        clean_delta_text = "炭又少了两块。照这个烧法，撑不到月底，今晚必须去邻栋换一批干柴。\n"
        res_clean = lp.lint_text(clean_delta_text)
        self.assertNotIn("INVENTORY_DUMP", {w["code"] for w in res_clean["soft_warnings"]})

        # 3. merge_memory.py check-rotation：地图扩张（连续3章同空间/5章无新空间）+ 误判去套路（同类连用/连3章误判）
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            d = root / "drafts" / "d.md"
            d.write_text(
                "- **对应章节**：第 4 章\n\n"
                "## 章节记录\n"
                "| 章号 | 场景类型 | 释放等级 | 主要对手 | 空间区 | 误判类型 | 备注 |\n"
                "|---|---|---|---|---|---|---|\n"
                "| 第1章 | 隔门 | 获利型 | 老陈 | 本栋楼 | 信息误判 | |\n"
                "| 第2章 | 行动 | 压制型 | 小王 | 本栋楼 | 时机误判 | |\n"
                "| 第3章 | 群像 | 获利型 | 周姐 | 本栋楼 | 人心误判 | |\n"
                "| 第4章 | 交易 | 压制型 | 阿强 | 本栋楼 | 人心误判 | |\n",
                encoding="utf-8",
            )
            mm.apply_memory_delta(root, d, confirm=True)
            # 第5章继续困在本栋楼 + 继续人心误判
            rot_bad = mm.check_rotation_and_release(
                root,
                next_scene_type="外出",
                next_release_tier="压制型",
                next_location_zone="本栋楼",
                next_misjudgment_type="人心误判",
            )
            codes = {w["code"] for w in rot_bad["warnings"]}
            self.assertFalse(rot_bad["ok"])
            self.assertIn("SAME_LOCATION_STREAK", codes)
            self.assertIn("MAP_EXPANSION_DUE", codes)
            self.assertIn("MISJUDGMENT_REPEAT", codes)
            self.assertIn("MISJUDGMENT_OVERUSE", codes)

            # 第5章拓展到新空间「邻栋超市」+ 无误判章 -> 全绿
            rot_ok = mm.check_rotation_and_release(
                root,
                next_scene_type="外出",
                next_release_tier="压制型",
                next_location_zone="邻栋",
                next_misjudgment_type="无",
            )
            self.assertTrue(rot_ok["ok"], rot_ok["warnings"])

    def test_30_v067_d1d6_wenwu_time_anchor_new_space_and_gepa_evaluator(self):
        """v0.6.7：意境锚点、Distinct-2<0.72、文武配比、时间锚/依据句对账、新空间全量物理与 GEPA evaluator。"""
        import assemble_pack as ap
        import gepa_evaluator as ge
        import lint_prose as lp
        import merge_memory as mm

        # 1. 意境锚点 >= 5（总 35 条）+ MIT-humanizer 许可存在
        anchors = json.loads((SKILL_ROOT / "distill" / "anchors" / "anchors.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len([a for a in anchors if a.get("function") == "意境"]), 5)
        self.assertGreaterEqual(len(anchors), 35)
        self.assertTrue((SKILL_ROOT / "licenses" / "MIT-humanizer.txt").exists())

        # 2. lint_prose.py Distinct-2 < 0.72 软警告
        rep_low = ("他走到门边看了一眼门外，又走到门边看了一眼门外，门外一片漆黑什么也没有。" * 8) + "\n"
        res_low = lp.lint_text(rep_low)
        self.assertIn("LOW_DISTINCT_2", {w["code"] for w in res_low["soft_warnings"]})
        self.assertLess(res_low["metrics"]["distinct_2"], 0.72)

        # 3. 时间锚 + 文武节奏 + 依据句对账 + 新空间首章全量物理速查注入
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            d = root / "drafts" / "d.md"
            d.write_text(
                "- **对应章节**：第 3 章\n\n"
                "## 时间锚\n| 当前日期 | 时段 | 距核心事件天数 | 更新章 |\n|---|---|---|---|\n| 1月14日 | 凌晨两点 | 断电第8天 | 第3章 |\n\n"
                "## 关键资源\n| 资源/道具 | 持有人/位置 | 当前余量与状态 | 来源章 | 最近变更记录 |\n|---|---|---|---|---|\n"
                "| 机制炭 | 陆远 | 剩7块 | 第3章 | 少两块 |\n\n"
                "## 章节记录\n| 章号 | 场景类型 | 释放等级 | 主要对手 | 空间区 | 误判类型 | 文武 | 备注 |\n|---|---|---|---|---|---|---|---|\n"
                "| 第1章 | 隔门 | 压制型 | 老陈 | 六号楼 | 无 | 文 | |\n"
                "| 第2章 | 群像 | 压制型 | 周姐 | 六号楼 | 信息误判 | 文 | |\n",
                encoding="utf-8",
            )
            res_app = mm.apply_memory_delta(root, d, confirm=True)
            self.assertTrue((root / "ledger" / "time-anchor.md").exists())
            # 缺少正文依据句触发 MISSING_EVIDENCE_QUOTE 报警
            self.assertIn("MISSING_EVIDENCE_QUOTE", {w["code"] for w in res_app["audit_warnings"]})

            # 文戏连续3章 + 压制型全靠文戏 -> 触发 WEN_STREAK 与 SUPPRESS_NEEDS_ACTION
            rot_bad = mm.check_rotation_and_release(
                root, next_scene_type="交易", next_release_tier="获利型",
                next_location_zone="三号楼", next_misjudgment_type="无", next_pace_mode="文",
            )
            codes = {w["code"] for w in rot_bad["warnings"]}
            self.assertIn("WEN_STREAK", codes)
            self.assertIn("SUPPRESS_NEEDS_ACTION", codes)

            # 新空间首章（空间区=北街变电站，不在 activity_radius=['六号楼'] 中）-> 全量注入 physics-cheatsheet.md
            sc = root / "drafts" / "sc_new.md"
            sc.write_text("# 场景卡\n- **场景类型**：外出\n- **空间区**：北街变电站\n- 极寒夜突袭变电站。\n", encoding="utf-8")
            pack = ap.assemble_write_pack(root, chapter=3, scene_card_path=sc)
            self.assertIn("新空间首章:精简物理速查", pack["pack_text"])
            self.assertLessEqual(pack["rule_chars"], 1500)
            self.assertIn("humanizer", pack["pack_text"])
            self.assertIn("断电第8天", pack["pack_text"])

        # 4. GEPA evaluator 接口本地运行测试
        wp_text = (SKILL_ROOT / "craft" / "write-positive.md").read_text(encoding="utf-8")
        sc_val, side = ge.evaluate(wp_text)
        self.assertGreater(sc_val, 0.7)
        self.assertIn("feedback", side)

    def test_31_v068_modular_slimming_innovation_profiles_and_seam_lint(self):
        """v0.6.8：核心层瘦身(<=24845且每章规程<=1500)、创新/卷纲模块、角色卡入账、骨架防重与接缝检测。"""
        import assemble_pack as ap
        import lint_prose as lp
        import merge_memory as mm

        # 1. 核心 11 个规程文件总字数 <= v0.6.7 基线 (24845)
        core_files = [
            "SKILL.md", "craft/write-positive.md", "craft/logic-principles.md", "craft/prose-taste.md",
            "craft/mistake-log.md", "craft/physics-cheatsheet.md", "modes/conceive.md", "modes/write.md",
            "modes/review.md", "modes/polish.md", "templates/scene-card.md",
        ]
        total_core = sum(len((SKILL_ROOT / rel).read_text(encoding="utf-8")) for rel in core_files)
        self.assertLessEqual(total_core, 24845, f"核心规程总字数未瘦身: {total_core} > 24845")

        # 2. 按需模块存在且结构完整
        inn = (SKILL_ROOT / "modules" / "innovation.md").read_text(encoding="utf-8")
        vol = (SKILL_ROOT / "modules" / "volume-outline.md").read_text(encoding="utf-8")
        for kw in ("adhd", "brainstorming", "补偿", "认同", "掌控", "SKELETON_REPEAT"):
            self.assertIn(kw, inn)
        for kw in ("阶段目标", "爽点阶梯", "伏笔台账"):
            self.assertIn(kw, vol)

        # 3. 角色深层档案入状态账 + 骨架指纹防重 + 执笔包规程字数 <= 1500
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            d = root / "drafts" / "d.md"
            d.write_text(
                "- **对应章节**：第 2 章\n\n"
                "## 角色档案\n| 角色 | 核心欲望 | 核心恐惧 | 不可破底线 | 决策启发式 | 表达DNA | 内在矛盾 | 更新章 |\n|---|---|---|---|---|---|---|---|\n"
                "| 王桂芬 | 保住小孙子口粮 | 断药孤立 | 不害自家邻里孩子 | 先保近亲再算人情 | 短促叹气+反问 | 感激与出卖同体 | 第2章 |\n\n"
                "## 章节记录\n| 章号 | 场景类型 | 释放等级 | 主要对手 | 空间区 | 误判类型 | 文武 | 骨架指纹 | 备注 |\n|---|---|---|---|---|---|---|---|---|\n"
                "| 第1章 | 隔门 | 获利型 | 老刀 | 六号楼 | 无 | 文 | 试探→扣押→反杀 | |\n",
                encoding="utf-8",
            )
            mm.apply_memory_delta(root, d, confirm=True)
            self.assertTrue((root / "ledger" / "character-profiles.md").exists())

            rot_dup = mm.check_rotation_and_release(root, next_skeleton_fp="试探→扣押→反杀")
            self.assertFalse(rot_dup["ok"])
            self.assertIn("SKELETON_REPEAT", {w["code"] for w in rot_dup["warnings"]})

            sc = root / "drafts" / "sc.md"
            sc.write_text("# 场景卡\n- **场景类型**：外出\n- **空间区**：新空间测试区\n", encoding="utf-8")
            pack = ap.assemble_write_pack(root, chapter=2, scene_card_path=sc)
            self.assertLessEqual(pack["rule_chars"], 1500)
            self.assertIn("规程字数", pack["pack_text"])
            self.assertIn("感激与出卖同体", pack["pack_text"])

        # 4. lint_prose 接缝检测 ACTION_SEAM_REPEAT 与多章骨架重复检测
        seam_txt = "陆远扣死防盗链退后半步，盯着猫眼外的阴影。\n\n门外静了两秒，陆远扣死防盗链又把耳朵贴上了铁板。\n"
        self.assertIn("ACTION_SEAM_REPEAT", {w["code"] for w in lp.lint_text(seam_txt)["soft_warnings"]})
        dups = lp.check_skeleton_duplication(["A→B→C", "D→E→F", "A→B→C"])
        self.assertEqual(len(dups), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
