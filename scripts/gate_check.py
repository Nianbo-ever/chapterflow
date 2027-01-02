#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 三处流程硬门控脚本（零外部依赖）。

状态存放：<PROJECT_DIR>/.chapterflow/state.json
校验三道闸（跳步直接返回 exit 4 阻断）：
  1. write 闸：场景卡未经作者确认不得进入执笔；
  2. delta 闸：审稿未 PASS 不得生成入账 delta；
  3. merge 闸：delta 未经作者确认不得合并入账。

Exit codes:
  0 PASS | 2 BAD_ARGS | 3 IO_ERROR | 4 GATE_BLOCKED
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from collect_context import read_text_strict


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _state_path(project_dir: Path) -> Path:
    return project_dir.resolve(strict=True) / ".chapterflow" / "state.json"


def load_gate_state(project_dir: Path) -> dict:
    p = _state_path(project_dir)
    if not p.exists():
        return {"schema": "chapterflow.gate_state.v1", "chapters": {}}
    return json.loads(read_text_strict(p))


def save_gate_state(project_dir: Path, data: dict) -> None:
    p = _state_path(project_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _chapter_rec(state: dict, chapter: int) -> dict:
    key = str(chapter)
    if key not in state["chapters"]:
        state["chapters"][key] = {
            "scene_card_confirmed": False,
            "review_verdict": None,
            "delta_confirmed": False,
            "updated_at": None,
        }
    return state["chapters"][key]


def mark_event(project_dir: Path, chapter: int, event: str) -> dict:
    if chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1: {chapter}")
    state = load_gate_state(project_dir)
    rec = _chapter_rec(state, chapter)
    if event == "scene-confirmed":
        rec["scene_card_confirmed"] = True
    elif event == "review-pass":
        rec["review_verdict"] = "PASS"
    elif event == "review-revise":
        rec["review_verdict"] = "REVISE"
        rec["delta_confirmed"] = False
    elif event == "delta-confirmed":
        rec["delta_confirmed"] = True
    else:
        raise ValueError(f"未知事件: {event}")
    rec["updated_at"] = datetime.now().isoformat(timespec="seconds")
    save_gate_state(project_dir, state)
    return {"chapter": chapter, "event": event, "state": rec}


def check_gate(project_dir: Path, chapter: int, stage: str) -> tuple[bool, dict]:
    if chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1: {chapter}")
    state = load_gate_state(project_dir)
    rec = state.get("chapters", {}).get(str(chapter), {
        "scene_card_confirmed": False,
        "review_verdict": None,
        "delta_confirmed": False,
    })

    if stage == "write":
        ok = bool(rec.get("scene_card_confirmed"))
        reason = None if ok else f"硬门控阻断 [write]：第 {chapter} 章场景卡未经作者确认，禁止进入执笔。请先运行 gate_check.py mark --chapter {chapter} --event scene-confirmed"
    elif stage == "delta":
        ok = rec.get("review_verdict") == "PASS"
        reason = None if ok else f"硬门控阻断 [delta]：第 {chapter} 章审稿结果为 {rec.get('review_verdict')!r}（非 PASS），禁止生成入账 delta。"
    elif stage == "merge":
        ok = (rec.get("review_verdict") == "PASS") and bool(rec.get("delta_confirmed"))
        if not ok:
            if rec.get("review_verdict") != "PASS":
                reason = f"硬门控阻断 [merge]：第 {chapter} 章审稿尚未 PASS，禁止合并入账。"
            else:
                reason = f"硬门控阻断 [merge]：第 {chapter} 章 memory-delta 未经作者确认，禁止合并入账。请先运行 gate_check.py mark --chapter {chapter} --event delta-confirmed"
        else:
            reason = None
    else:
        raise ValueError(f"未知门控阶段: {stage}")

    return ok, {"chapter": chapter, "stage": stage, "allowed": ok, "reason": reason, "state": rec}


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 三处流程硬门控")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("check", help="检查指定章节是否允许进入某阶段")
    p_chk.add_argument("project_dir", help="作品根目录")
    p_chk.add_argument("--chapter", type=int, required=True, help="章号")
    p_chk.add_argument("--stage", required=True, choices=("write", "delta", "merge"), help="目标阶段")

    p_mk = sub.add_parser("mark", help="登记作者确认或审稿结果到 .chapterflow/state.json")
    p_mk.add_argument("project_dir", help="作品根目录")
    p_mk.add_argument("--chapter", type=int, required=True, help="章号")
    p_mk.add_argument(
        "--event",
        required=True,
        choices=("scene-confirmed", "review-pass", "review-revise", "delta-confirmed"),
        help="状态事件",
    )

    args = parser.parse_args(argv)
    try:
        if args.cmd == "mark":
            res = mark_event(Path(args.project_dir), args.chapter, args.event)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0
        else:
            ok, res = check_gate(Path(args.project_dir), args.chapter, args.stage)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if ok else 4
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
