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
        for token in ("点开率", "完读率", "追读率", "humanizer-zh", "兜底"):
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

    def test_11_style_fingerprint_extract_compare_and_diff_feedback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            s1 = Path(td) / "s1.md"
            s2 = Path(td) / "s2.md"
            s1.write_text("“门没锁。”他推开铁门。冷风灌进来。\n\n“谁在里头？”没人应声。手电扫过墙角。\n", encoding="utf-8")
            s2.write_text("“把钥匙交出来。”老周没抬头。铁管敲在桌上。\n\n“休想。”他退后一步。门栓咔哒落锁。\n", encoding="utf-8")

            r_ext = run_py(STYLE_FP, "extract", str(s1), str(s2), "--avoid", "空气仿佛凝固", "--json")
            self.assertEqual(r_ext.returncode, 0, r_ext.stderr)
            fp_path = Path(td) / "fp.json"
            fp_path.write_text(r_ext.stdout, encoding="utf-8")

            new_ch = Path(td) / "new.md"
            new_ch.write_text("空气仿佛凝固了，这是一段极长且完全没有对话的叙述段落" + ("描写" * 40) + "。\n", encoding="utf-8")
            r_cmp = run_py(STYLE_FP, "compare", str(fp_path), str(new_ch), "--json")
            self.assertEqual(r_cmp.returncode, 0, r_cmp.stderr)
            cmp_data = json.loads(r_cmp.stdout)
            self.assertIn("空气仿佛凝固", cmp_data["avoid_hits"])
            self.assertTrue(len(cmp_data["drift_notices"]) >= 1)

            r_diff = run_py(STYLE_FP, "diff-feedback", str(new_ch), str(s1), "--json")
            self.assertEqual(r_diff.returncode, 0, r_diff.stderr)
            self.assertIn("word_delta", json.loads(r_diff.stdout))

    def test_12_merge_memory_dry_run_confirm_and_stale_reminders(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "drafts").mkdir()
            (root / "ledger").mkdir()
            delta = root / "drafts" / "ch05_delta.md"
            delta.write_text(
                "- **对应章节**：第 5 章\n\n"
                "## 不可逆事件\n- 陆远拆掉了 B 区应急阀门。\n\n"
                "## 关键资源\n- 防爆手电电量降至 20%。\n",
                encoding="utf-8",
            )
            # 无 --confirm 仅预览，不写入
            r_dry = run_py(MERGE_MEM, "apply", str(root), str(delta), "--json")
            self.assertEqual(r_dry.returncode, 0, r_dry.stderr)
            self.assertFalse(json.loads(r_dry.stdout)["written"])
            self.assertFalse((root / "memory" / "timeline.md").exists())

            # 带 --confirm 才安全写入
            r_ok = run_py(MERGE_MEM, "apply", str(root), str(delta), "--confirm", "--json")
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertTrue(json.loads(r_ok.stdout)["written"])
            self.assertIn("应急阀门", (root / "memory" / "timeline.md").read_text(encoding="utf-8"))
            self.assertIn("20%", (root / "ledger" / "resources.md").read_text(encoding="utf-8"))

            # 遗忘提醒：只提醒不阻断（exit 0，blocking=False）
            (root / "ledger" / "characters.md").write_text(
                "| 人物 | 当前位置 | 状态 | 关系 | 最近出场章 |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| 老陈 | 配电间 | 正常 | 盟友 | 第 1 章 |\n",
                encoding="utf-8",
            )
            (root / "ledger" / "foreshadowing.md").write_text(
                "| 编号 | 埋设章 | 内容 | 预期兑现窗口 | 状态 |\n"
                "| --- | --- | --- | --- | --- |\n"
                "| F-01 | 第 1 章 | 牛皮纸袋秘密 | 第 4 章 | 待兑现 |\n",
                encoding="utf-8",
            )
            r_stale = run_py(MERGE_MEM, "check-stale", str(root), "--chapter", "7", "--json")
            self.assertEqual(r_stale.returncode, 0, r_stale.stderr)
            stale = json.loads(r_stale.stdout)
            self.assertFalse(stale["blocking"])
            self.assertEqual(stale["reminder_count"], 2)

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
