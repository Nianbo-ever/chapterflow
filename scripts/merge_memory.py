#!/usr/bin/env python3
"""ChapterFlow v0.4.0 — 记忆增量确认后一键合并 + 台账遗忘提醒工具（零外部依赖）。

安全底线：
  - 未显式传入 --confirm 时严禁写入任何文件（仅 dry-run 预览）；
  - 严禁修改 chapters/ 目录或任何项目外路径与符号链接；
  - 遗忘提醒（check-stale）只提醒不阻断，始终返回 exit 0。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY_VIOLATION
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from collect_context import is_within_root, read_text_strict

SECTION_TARGETS = {
    "不可逆事件": "memory/timeline.md",
    "人物状态": "ledger/characters.md",
    "关键资源": "ledger/resources.md",
    "伏笔与承诺": "ledger/foreshadowing.md",
    "新增重要实体": "memory/entities.md",
    "信息边界": "memory/knowledge.md",
}

CHAPTER_NUM_RE = re.compile(r"(?:第\s*(\d+)\s*章|ch\s*0*(\d+)|\b(\d+)\b)", re.I)


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def parse_memory_delta(delta_text: str) -> tuple[str, dict[str, list[str]]]:
    """解析 memory-delta.md，返回 (章节标签, {目标键: [条目行]})。"""
    chapter_label = "未标注章节"
    m_ch = re.search(r"对应章节[：:]\s*(.+)", delta_text)
    if m_ch:
        chapter_label = m_ch.group(1).strip()

    buckets: dict[str, list[str]] = {k: [] for k in SECTION_TARGETS}
    current_key: str | None = None

    for raw_line in delta_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(">"):
            continue
        matched_key = None
        for key in SECTION_TARGETS:
            if re.match(rf"^(?:#{{1,4}}\s*|-\s*\*\*){key}", line):
                matched_key = key
                break
        if matched_key:
            current_key = matched_key
            # 若同一行冒号后直接带内容，也收录
            after = re.split(r"[：:]", line, maxsplit=1)
            if len(after) == 2:
                val = after[1].strip().strip("*").strip()
                if val and not (val.startswith("（") and val.endswith("）")):
                    buckets[current_key].append(val)
            continue
        if current_key and (line.startswith("-") or line.startswith("|") or line.startswith("*")):
            if not re.match(r"^\|[\s\-:|]+\|$", line):
                buckets[current_key].append(line)

    return chapter_label, {k: v for k, v in buckets.items() if v}


def _safe_target_path(root: Path, rel_target: str) -> Path:
    cand = root / rel_target
    if rel_target.startswith("chapters/") or rel_target == "chapters":
        raise PermissionError(f"禁止写入正式稿目录: {rel_target}")
    # 若目标文件尚不存在，检查其父目录（或存在的最近祖先）防符号链接与越界
    resolved_root = root.resolve(strict=True)
    probe = cand
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if not is_within_root(resolved_root, probe):
        raise PermissionError(f"目标路径越界或包含符号链接: {rel_target}")
    if cand.exists() and not is_within_root(resolved_root, cand):
        raise PermissionError(f"目标文件越界或为符号链接: {rel_target}")
    return cand


def apply_memory_delta(project_dir: Path, delta_path: Path, confirm: bool) -> dict:
    if not project_dir.exists() or not project_dir.is_dir():
        raise FileNotFoundError(f"作品目录不存在: {project_dir}")
    root = project_dir.resolve(strict=True)
    if not is_within_root(root, delta_path):
        raise PermissionError(f"拒绝读取项目外或符号链接 delta 文件: {delta_path}")

    chapter_label, buckets = parse_memory_delta(read_text_strict(delta_path))
    planned_updates: list[dict] = []

    for key, lines in buckets.items():
        rel_target = SECTION_TARGETS[key]
        target_path = _safe_target_path(root, rel_target)
        block = f"\n\n### {chapter_label} — {key}\n" + "\n".join(lines) + "\n"
        planned_updates.append({
            "section": key,
            "target": rel_target,
            "line_count": len(lines),
            "preview": block.strip(),
        })
        if confirm:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if target_path.exists():
                existing = read_text_strict(target_path)
                target_path.write_text(existing.rstrip() + block, encoding="utf-8")
            else:
                header = f"# {key}台账（ChapterFlow）\n"
                target_path.write_text(header + block, encoding="utf-8")

    return {
        "project_dir": root.as_posix(),
        "chapter": chapter_label,
        "confirmed": confirm,
        "written": confirm and bool(planned_updates),
        "updates": planned_updates,
    }


def _extract_first_int(cell: str) -> int | None:
    m = CHAPTER_NUM_RE.search(cell)
    if not m:
        return None
    for g in m.groups():
        if g:
            return int(g)
    return None


def check_stale_ledgers(
    project_dir: Path,
    current_chapter: int,
    char_absent_threshold: int = 5,
    foreshadow_overdue_default: int = 8,
) -> dict:
    """扫描 ledger/ 检查久未出场角色与逾期伏笔（只提醒不阻断）。"""
    if current_chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1: {current_chapter}")
    root = project_dir.resolve(strict=True)
    reminders: list[dict] = []

    # 1. 人物久未出场提醒
    char_file = root / "ledger" / "characters.md"
    if char_file.exists() and is_within_root(root, char_file):
        for line in read_text_strict(char_file).splitlines():
            if not line.strip().startswith("|") or re.match(r"^\|[\s\-:|]+\|$", line.strip()):
                continue
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cols) >= 5 and cols[0] not in ("角色", "姓名", "人物"):
                last_ch = _extract_first_int(cols[4])
                if last_ch is not None and (current_chapter - last_ch) >= char_absent_threshold:
                    reminders.append({
                        "type": "CHARACTER_ABSENT",
                        "blocking": False,
                        "entity": cols[0],
                        "last_seen": last_ch,
                        "gap_chapters": current_chapter - last_ch,
                        "message": f"角色「{cols[0]}」已 {current_chapter - last_ch} 章未出场（上次：第 {last_ch} 章）",
                    })

    # 2. 伏笔逾期提醒
    fore_file = root / "ledger" / "foreshadowing.md"
    if fore_file.exists() and is_within_root(root, fore_file):
        for line in read_text_strict(fore_file).splitlines():
            if not line.strip().startswith("|") or re.match(r"^\|[\s\-:|]+\|$", line.strip()):
                continue
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cols) >= 5 and cols[0] not in ("编号", "ID"):
                status = cols[4]
                if any(done in status for done in ("已兑现", "已回收", "已关闭", "废弃")):
                    continue
                planted = _extract_first_int(cols[1])
                due = _extract_first_int(cols[3]) if len(cols) >= 4 else None
                if due is not None and current_chapter > due:
                    reminders.append({
                        "type": "FORESHADOWING_OVERDUE",
                        "blocking": False,
                        "id": cols[0],
                        "due_chapter": due,
                        "message": f"伏笔 {cols[0]}（{cols[2][:20]}）已超过预期兑现窗口（第 {due} 章）",
                    })
                elif planted is not None and (current_chapter - planted) >= foreshadow_overdue_default:
                    reminders.append({
                        "type": "FORESHADOWING_STALLED",
                        "blocking": False,
                        "id": cols[0],
                        "planted_chapter": planted,
                        "message": f"伏笔 {cols[0]}（{cols[2][:20]}）已悬置 {current_chapter - planted} 章未推进",
                    })

    return {
        "project_dir": root.as_posix(),
        "current_chapter": current_chapter,
        "blocking": False,
        "reminder_count": len(reminders),
        "reminders": reminders,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.4.0 记忆增量合并与台账遗忘提醒")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_apply = sub.add_parser("apply", help="将作者确认后的 memory-delta.md 合并到 memory/ 与 ledger/")
    p_apply.add_argument("project_dir", help="作品根目录")
    p_apply.add_argument("delta_file", help="项目内 memory-delta.md 路径")
    p_apply.add_argument("--confirm", action="store_true", help="显式确认写入（不传则仅 dry-run 预览）")
    p_apply.add_argument("--json", action="store_true", help="输出 JSON")

    p_chk = sub.add_parser("check-stale", help="检查台账遗忘提醒（只提醒不阻断）")
    p_chk.add_argument("project_dir", help="作品根目录")
    p_chk.add_argument("--chapter", type=int, required=True, help="当前章号")
    p_chk.add_argument("--char-gap", type=int, default=5, help="角色久未出场提醒阈值（默认 5 章）")
    p_chk.add_argument("--foreshadow-gap", type=int, default=8, help="伏笔无窗口默认停滞阈值（默认 8 章）")
    p_chk.add_argument("--json", action="store_true", help="输出 JSON")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "apply":
            res = apply_memory_delta(Path(args.project_dir), Path(args.delta_file), confirm=args.confirm)
        else:
            res = check_stale_ledgers(
                Path(args.project_dir),
                current_chapter=args.chapter,
                char_absent_threshold=args.char_gap,
                foreshadow_overdue_default=args.foreshadow_gap,
            )
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        print(f"[SECURITY] {exc}", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
