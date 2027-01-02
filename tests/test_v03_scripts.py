#!/usr/bin/env python3
"""ChapterFlow v0.3.1 轻量安全与功能回归测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"
COUNT_WORDS = SCRIPTS / "count_words.py"
COLLECT_CTX = SCRIPTS / "collect_context.py"


class TestChapterFlowV03(unittest.TestCase):
    def test_01_skill_is_lightweight_and_bounded(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        lines = skill_md.splitlines()
        self.assertLess(len(lines), 500, f"SKILL.md 超过 500 行: {len(lines)}")
        self.assertLessEqual(len(skill_md), 1200, f"SKILL.md 超过 1200 字: {len(skill_md)}")
        # 正面与负面触发 + humanizer-zh 交接边界
        self.assertIn("番茄小说", skill_md)
        self.assertIn("humanizer-zh", skill_md)
        self.assertIn("不因泛泛提到小说", skill_md)

        # 执笔上下文白名单不可包含审稿清单或错题本
        write_md = (SKILL_ROOT / "modes" / "write.md").read_text(encoding="utf-8")
        self.assertIn("严禁加载 `modes/review.md` 与 `craft/mistake-log.md`", write_md)

        all_files = [
            p for p in SKILL_ROOT.rglob("*")
            if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts
        ]
        self.assertLessEqual(len(all_files), 40, f"可加载 Skill 文件数超过 40: {len(all_files)}")

    def test_02_count_words_accuracy_and_frontmatter(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "ch01.md"
            p.write_text(
                "---\nai_assisted: true\n---\n# 第1章 标题不计入\n\n第一段十个字啊测试一下。\n\n第二段有 English123 和中文。\n",
                encoding="utf-8",
            )
            proc = subprocess.run(
                [sys.executable, str(COUNT_WORDS), str(p), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["paragraph_count"], 2)
            self.assertEqual(data["pure_words"], 19)

    def test_03_count_words_missing_file_returns_3(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(COUNT_WORDS), "nonexistent_file_v03.md", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 3)

    def test_04_collect_context_filters_future_chapters_and_all_4_leak_types(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "chapters").mkdir()
            (root / "book-card.md").write_text("# 书卡\n主角：陈川\n", encoding="utf-8")
            (root / "outline.md").write_text(
                "# 大纲\n\n"
                "## 第四章 旧事\n陈川拿到门禁卡。\n\n"
                "## 第五章 本章机密\n第五章揭晓幕后黑手是站长。\n\n"
                "第 六 章 隐藏密室\n主角在六章发现地下室。\n\n"
                "## 第十二章 远期伏笔\n远期秘密绝不能泄入。\n\n"
                "后续反转：老徐其实没死。\n"
                "未来真相：护士长是内鬼。\n",
                encoding="utf-8",
            )
            (root / "chapters" / "第三章.md").write_text("第三章正文：雨夜送餐。", encoding="utf-8")
            (root / "chapters" / "ch04.md").write_text("第四章正文：锁死铁门。", encoding="utf-8")
            (root / "chapters" / "第五章.md").write_text("第五章中文文件正文：绝不能泄漏。", encoding="utf-8")
            (root / "chapters" / "ch06.md").write_text("第六章未来正文：绝不能泄漏。", encoding="utf-8")

            before_files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
            proc = subprocess.run(
                [sys.executable, str(COLLECT_CTX), str(root), "--chapter", "5", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            res = json.loads(proc.stdout)
            self.assertTrue(res["read_only"])
            self.assertFalse(res["obsidian_enabled"])
            self.assertIn("chapters/第五章.md", res["skipped_future_files"])
            self.assertIn("chapters/ch06.md", res["skipped_future_files"])
            # 前情保留
            self.assertIn("拿到门禁卡", res["context"])
            self.assertIn("第四章正文", res["context"])
            # 4 类未来泄漏全部拦截
            for forbidden in ("第五章揭晓幕后黑手", "隐藏密室", "发现地下室", "远期秘密", "后续反转", "未来真相", "绝不能泄漏"):
                self.assertNotIn(forbidden, res["context"], f"未来内容未拦截: {forbidden}")
            self.assertGreaterEqual(res["redacted_future_lines"], 6)

            # 只读验证：零副作用
            after_files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
            self.assertEqual(before_files, after_files)

    def test_05_collect_context_blocks_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            outer = Path(td)
            secret = outer / "secret.md"
            secret.write_text("TOP SECRET OUTSIDE PROJECT", encoding="utf-8")
            proj = outer / "proj"
            proj.mkdir()

            proc = subprocess.run(
                [sys.executable, str(COLLECT_CTX), str(proj), "--chapter", "2", "--file", "../secret.md", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 4, f"应返回 4 拦截越界: {proc.returncode} {proc.stderr}")

    def test_06_collect_context_rejects_bad_chapter_number(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proc = subprocess.run(
                [sys.executable, str(COLLECT_CTX), td, "--chapter", "0", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
