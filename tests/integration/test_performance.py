"""Performance regression tests for ChapterFlow v0.2 targets:
- 100 chapters context build < 2.0s
- 1,000 chapters incremental build < 5.0s
- single chapter check < 1.0s
- 10,000 notes Vault metadata-first scan without full body read
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lib.context_builder import build_context  # noqa: E402
from lib.obsidian import index_and_query_notes  # noqa: E402
from lib.permissions import PermissionSet  # noqa: E402


class TestPerformanceTargets(unittest.TestCase):
    def test_100_chapters_context_under_2s(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td) / "cache"
            os.environ["CHAPTERFLOW_CACHE_DIR"] = str(cache_dir)
            proj = Path(td) / "book100"
            (proj / "chapters").mkdir(parents=True)
            for i in range(1, 101):
                (proj / "chapters" / f"ch{i:03d}.md").write_text(f"# 第{i}章\n宋明远完成第{i}次巡检。\n", encoding="utf-8")
            pkt = build_context(proj, target_chapter=101, permissions=PermissionSet.default(), dry_run=False)
            self.assertLess(pkt["telemetry"]["elapsed_ms"], 2000.0, f"took {pkt['telemetry']['elapsed_ms']}ms")
            print(f"\n[PERF] 100 chapters (~25B/file, warm cache=no): {pkt['telemetry']['elapsed_ms']}ms | scanned={pkt['telemetry']['scanned_files']} | bytes={pkt['telemetry']['bytes_read']}")

    def test_1000_chapters_incremental_under_5s(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td) / "cache"
            os.environ["CHAPTERFLOW_CACHE_DIR"] = str(cache_dir)
            proj = Path(td) / "book1000"
            (proj / "chapters").mkdir(parents=True)
            for i in range(1, 1001):
                (proj / "chapters" / f"ch{i:04d}.md").write_text(f"# 第{i}章\n巡检记录{i}。\n", encoding="utf-8")
            # Warm cache.
            _ = build_context(proj, target_chapter=1001, permissions=PermissionSet.default(), dry_run=False)
            # Incremental build after adding 1 chapter.
            (proj / "chapters" / "ch1001.md").write_text("# 第1001章\n新增章节记录。\n", encoding="utf-8")
            pkt = build_context(proj, target_chapter=1002, permissions=PermissionSet.default(), dry_run=False)
            self.assertLess(pkt["telemetry"]["elapsed_ms"], 5000.0, f"took {pkt['telemetry']['elapsed_ms']}ms")
            print(f"[PERF] 1000 chapters incremental (~25B/file, warm cache=yes, +1 file): {pkt['telemetry']['elapsed_ms']}ms | scanned={pkt['telemetry']['scanned_files']} | bytes={pkt['telemetry']['bytes_read']}")

    def test_single_chapter_check_under_1s(self) -> None:
        demo = SKILL_DIR / "examples" / "synthetic-demo"
        t0 = time.perf_counter()
        proc = subprocess.run(
            [
                sys.executable, str(SCRIPTS_DIR / "check_chapter.py"),
                str(demo / "ch01_draft.md"),
                "--causal-graph", str(demo / "ch01_causal_graph.json"),
                "--registry", str(demo / "entity_registry.json"),
                "--brief", str(demo / "ch01_brief.json"),
                "--target", "400", "--draft-mode", "--json",
            ],
            capture_output=True, text=True, encoding="utf-8",
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms, 1000.0, f"single chapter check took {elapsed_ms:.1f}ms")
        data = json.loads(proc.stdout)
        # Verify performance AND zero deterministic blocking errors (paraphrased demo consequence may emit REVIEW_REQUIRED).
        self.assertIn(proc.returncode, (0, 1), proc.stdout + proc.stderr)
        blocking_total = sum(
            s.get("report", {}).get("blocking_count", 0)
            for s in data.get("stages", [])
            if isinstance(s.get("report"), dict)
        )
        self.assertEqual(blocking_total, 0, proc.stdout)
        print(f"[PERF] single chapter check: {elapsed_ms:.1f}ms (status={data.get('status')}, blocking={blocking_total})")

    def test_10000_notes_metadata_first_no_full_read(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            vault = Path(td) / "vault10k"
            (vault / ".obsidian").mkdir(parents=True)
            for b in range(100):
                sub = vault / f"folder_{b:02d}"
                sub.mkdir()
                for n in range(100):
                    name = f"钩子_精选_{b}_{n}.md" if (b == 0 and n < 5) else f"note_{b}_{n}.md"
                    (sub / name).write_text("普通笔记内容，不应该被全量读取正文。" * 10, encoding="utf-8")
            res = index_and_query_notes(vault, queries=["精选"], target_chapter=5, max_body_reads=5)
            self.assertEqual(res["scanned_files"], 10000)
            self.assertLessEqual(res["body_reads"], 5)
            print(f"[PERF] 10,000 notes: {res['elapsed_ms']}ms | scanned={res['scanned_files']} | body_reads={res['body_reads']} | bytes={res['bytes_read']}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
