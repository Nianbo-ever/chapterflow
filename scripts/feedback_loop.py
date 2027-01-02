#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 作者改稿回流闭环脚本（零外部依赖）。

触发条件：
  - 作者累计待回流改稿 >= 3 章，或
  - 单章改动率（1 - SequenceMatcher ratio）>= 15%（0.15）。
  未达阈值时不生成回流草案；达阈值时生成 drafts/feedback_draft_ch<N>.md；
  仅经作者显式 --confirm 才增量修订 distill/author/style-card.md 并保留版本历史记录。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY_VIOLATION
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from collect_context import is_within_root, read_text_strict
from count_words import count_segment_words, split_semantic_paragraphs, strip_non_prose
from style_fingerprint import analyze_diff_feedback


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _load_log(root: Path) -> dict:
    log_path = root / ".chapterflow" / "feedback_log.json"
    if not log_path.exists():
        return {"schema": "chapterflow.feedback_log.v1", "entries": [], "style_card_version": 1}
    return json.loads(read_text_strict(log_path))


def _save_log(root: Path, data: dict) -> None:
    log_path = root / ".chapterflow" / "feedback_log.json"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _extract_anchor_candidate(edited_path: Path) -> str:
    cleaned = strip_non_prose(read_text_strict(edited_path))
    paras = split_semantic_paragraphs(cleaned)
    # 选择长度在 40–180 字之间最贴近成品手感的段落作为锚段候选
    ranked = sorted(paras, key=lambda p: abs(count_segment_words(p) - 90))
    return ranked[0][:220] if ranked else ""


def record_revision(
    project_dir: Path,
    chapter: int,
    draft_path: Path,
    edited_path: Path,
    min_chapters: int = 3,
    min_change_ratio: float = 0.15,
) -> dict:
    root = project_dir.resolve(strict=True)
    for p in (draft_path, edited_path):
        if not is_within_root(root, p):
            raise PermissionError(f"拒绝读取项目外或符号链接路径: {p}")

    diff_stats = analyze_diff_feedback(draft_path, edited_path)
    change_ratio = float(diff_stats["change_ratio"])
    log = _load_log(root)

    entry = {
        "chapter": chapter,
        "draft": draft_path.resolve().relative_to(root).as_posix(),
        "edited": edited_path.resolve().relative_to(root).as_posix(),
        "change_ratio": change_ratio,
        "avg_para_delta": diff_stats["avg_para_delta"],
        "avg_sentence_delta": diff_stats["avg_sentence_delta"],
        "dialogue_ratio_delta": diff_stats["dialogue_ratio_delta"],
        "applied": False,
        "recorded_at": datetime.now().isoformat(timespec="seconds"),
    }
    # 同章覆盖更新，防重复刷日志
    log["entries"] = [e for e in log["entries"] if not (e.get("chapter") == chapter and not e.get("applied"))]
    log["entries"].append(entry)
    _save_log(root, log)

    pending = [e for e in log["entries"] if not e.get("applied")]
    hit_by_ratio = change_ratio >= min_change_ratio
    hit_by_count = len(pending) >= min_chapters
    triggered = hit_by_ratio or hit_by_count

    draft_out: str | None = None
    if triggered:
        reasons = []
        if hit_by_ratio:
            reasons.append(f"第 {chapter} 章改动率 {change_ratio:.1%} >= {min_change_ratio:.0%}")
        if hit_by_count:
            reasons.append(f"累计待回流改稿 {len(pending)} 章 >= {min_chapters} 章")
        anchor_cand = _extract_anchor_candidate(edited_path)
        out_path = root / "drafts" / f"feedback_draft_ch{chapter:02d}.md"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        content = (
            f"# 改稿回流草案（第 {chapter} 章触发 — 待作者确认）\n\n"
            f"> 触发原因：{'；'.join(reasons)}\n"
            f"> 确认后运行：`python scripts/feedback_loop.py apply <PROJECT_DIR> {out_path.relative_to(root).as_posix()} --confirm`\n\n"
            f"## 1. 节奏与分布指纹变化建议\n"
            f"- 均段字数变化：{diff_stats['avg_para_delta']:+.1f} 字\n"
            f"- 均句长变化：{diff_stats['avg_sentence_delta']:+.1f} 字\n"
            f"- 对话占比变化：{diff_stats['dialogue_ratio_delta']:+.1%}\n"
            f"- 建议：用最新终稿重跑 `style_fingerprint.py extract` 更新 `distill/author/style-fingerprint.json`\n\n"
            f"## 2. 新增作者自有锚段候选\n"
            f"> {anchor_cand}\n\n"
            f"## 3. 错题本增量候选（待人工勾选）\n"
            f"- （根据本次第 {chapter} 章手改原因，勾选是否追加新条目至 `craft/mistake-log.md` 与 `craft/write-positive.md`）\n"
        )
        out_path.write_text(content, encoding="utf-8")
        draft_out = out_path.relative_to(root).as_posix()

    return {
        "chapter": chapter,
        "change_ratio": change_ratio,
        "pending_revisions": len(pending),
        "triggered": triggered,
        "draft_file": draft_out,
        "style_card_modified": False,
    }


def apply_feedback_draft(project_dir: Path, draft_file: Path, confirm: bool) -> dict:
    root = project_dir.resolve(strict=True)
    if not is_within_root(root, draft_file):
        raise PermissionError(f"拒绝读取项目外或符号链接草案: {draft_file}")

    draft_text = read_text_strict(draft_file)
    style_card_path = root / "distill" / "author" / "style-card.md"
    log = _load_log(root)
    next_ver = int(log.get("style_card_version", 1)) + 1

    if not confirm:
        return {
            "confirmed": False,
            "written": False,
            "target": "distill/author/style-card.md",
            "next_version": f"v{next_ver}",
            "note": "未传 --confirm，未修改风格卡。",
        }

    style_card_path.parent.mkdir(parents=True, exist_ok=True)
    existing = read_text_strict(style_card_path) if style_card_path.exists() else "# 定性风格卡与锚段库（Style Card）\n\n- **当前版本**：v1\n"
    existing = re.sub(r"(当前版本\*?\*?[：:]\s*)v\d+", rf"\1v{next_ver}", existing, count=1)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    append_block = (
        f"\n\n---\n## 增量修订记录 v{next_ver}（{stamp}｜来源：{draft_file.name}）\n\n"
        + draft_text.strip()
        + "\n"
    )
    style_card_path.write_text(existing.rstrip() + append_block, encoding="utf-8")

    for e in log["entries"]:
        e["applied"] = True
    log["style_card_version"] = next_ver
    _save_log(root, log)

    return {
        "confirmed": True,
        "written": True,
        "target": "distill/author/style-card.md",
        "version": f"v{next_ver}",
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 改稿回流闭环脚本")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rec = sub.add_parser("record", help="记录一次作者改稿，达阈值时自动生成回流草案")
    p_rec.add_argument("project_dir", help="作品根目录")
    p_rec.add_argument("--chapter", type=int, required=True, help="章号")
    p_rec.add_argument("--draft", required=True, help="AI 初稿路径（项目内）")
    p_rec.add_argument("--edited", required=True, help="作者手改终稿路径（项目内）")
    p_rec.add_argument("--min-chapters", type=int, default=3, help="累计触发章数阈值（默认 3）")
    p_rec.add_argument("--min-change-ratio", type=float, default=0.15, help="单章改动率阈值（默认 0.15）")

    p_app = sub.add_parser("apply", help="作者确认后增量修订风格卡并保留版本历史")
    p_app.add_argument("project_dir", help="作品根目录")
    p_app.add_argument("draft_file", help="回流草案路径（项目内）")
    p_app.add_argument("--confirm", action="store_true", help="显式确认写入风格卡")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "record":
            res = record_revision(
                Path(args.project_dir),
                chapter=args.chapter,
                draft_path=Path(args.draft),
                edited_path=Path(args.edited),
                min_chapters=args.min_chapters,
                min_change_ratio=args.min_change_ratio,
            )
        else:
            res = apply_feedback_draft(Path(args.project_dir), Path(args.draft_file), confirm=args.confirm)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except PermissionError as exc:
        print(f"[SECURITY] {exc}", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
