#!/usr/bin/env python3
"""ChapterFlow 全自动 Obsidian 资产沉淀与复用回写脚本 (v1).

在章节完成并通过门禁后，自动从正文草稿与侧车报告（`drafts/<章标识>_report.md`）中提取可复用资产，
幂等增量写入 Obsidian Vault 专属目录 `ChapterFlow自动资产/`，供后续章节自动识别与复用：
1. `ChapterFlow自动资产/钩子与断章库.md` —— 自动沉淀章末卡点、末段形态与承接点（跨章/跨书复用与轮换防重）
2. `ChapterFlow自动资产/<书名>/连载记忆与伏笔.md` —— 自动沉淀 6 行连载记忆增量与伏笔变动
3. `ChapterFlow自动资产/<书名>/设定与人物增量.md` —— 当存在新增具名元素或人物状态变化时自动沉淀

安全边界：
- 仅增量写入 `<Vault>/ChapterFlow自动资产/`，绝不修改或覆盖用户在 Obsidian 中亲手写的其他笔记；
- 同书同章按标记幂等更新，重复运行绝不产生重复条目。

用法：
  python <SKILL_DIR>/scripts/sync_obsidian.py <作品根目录> drafts/ch05.md
  python <SKILL_DIR>/scripts/sync_obsidian.py <作品根目录> drafts/ch05.md --book "穹顶弦裂"
  python <SKILL_DIR>/scripts/sync_obsidian.py <作品根目录> drafts/ch05.md --obsidian-vault "<path/to/Obsidian Vault>"
  python <SKILL_DIR>/scripts/sync_obsidian.py <作品根目录> drafts/ch05.md --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_context import (  # noqa: E402
    classify_ending_morphology,
    configure_utf8_io,
    discover_local_obsidian_vault,
    extract_chapter_num,
    extract_prose_paragraphs,
    safe_read,
)

AUTO_ROOT_DIRNAME = "ChapterFlow自动资产"
INVALID_FS_CHARS_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    cleaned = INVALID_FS_CHARS_RE.sub("_", name.strip()).strip(". ")
    return cleaned or "未命名作品"


def detect_book_title(project_root: Path, explicit_book: str | None) -> str:
    if explicit_book and explicit_book.strip():
        return sanitize_filename(explicit_book)
    setting_path = project_root / "memory" / "setting.md"
    if setting_path.is_file():
        text = safe_read(setting_path)
        m = re.search(r"书名(?:\s*/\s*暂定名)?\s*\*\*\s*[：:]\s*([^\n]+)", text)
        if m:
            raw_title = m.group(1).strip().strip("{}《》")
            if raw_title and raw_title not in {"书名", "待定", "无"}:
                return sanitize_filename(raw_title)
    return sanitize_filename(project_root.name)


def locate_report_file(chapter_path: Path, project_root: Path | None = None) -> Path | None:
    candidates = [
        chapter_path.with_name(f"{chapter_path.stem}_report.md"),
        chapter_path.with_name(f"{chapter_path.stem}_sidecar.md"),
    ]
    if project_root is not None:
        drafts_dir = project_root / "drafts"
        candidates.extend([
            drafts_dir / f"{chapter_path.stem}_report.md",
            drafts_dir / f"{chapter_path.stem}_sidecar.md",
        ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def parse_six_line_memory(report_text: str) -> dict[str, str]:
    """从侧车报告解析 6 行连载记忆增量。"""
    fields = {
        "events": "",
        "character_changes": "",
        "new_terms": "",
        "foreshadowing": "",
        "cooldown": "",
        "next_hook": "",
    }
    if not report_text:
        return fields

    patterns = [
        ("events", r"(?:核心事件|本章核心事件)"),
        ("character_changes", r"(?:人物状态变化|角色状态(?:/装备/资产/认知)?变化)"),
        ("new_terms", r"(?:新增具名元素(?:（[^）]*）)?|专有名词(?:唯一叫法|锁定)?)"),
        ("foreshadowing", r"(?:伏笔变动|伏笔新增[、/]推进[或/]回收)"),
        ("cooldown", r"(?:本章高频意象(?:/情绪词)?(?:（[^）]*）)?|意象冷却)"),
        ("next_hook", r"(?:下章承接点|下章第\s*1\s*句承接点)"),
    ]
    for line in report_text.splitlines():
        s = line.strip()
        if not s:
            continue
        for key, label_pat in patterns:
            m = re.match(rf"^(?:\d+\.\s*|[-*]\s*)?\*\*?{label_pat}\*\*?\s*[：:]\s*(.+)$", s)
            if m and not fields[key]:
                val = m.group(1).strip()
                if val and not re.fullmatch(r"\{[^}]+\}", val):
                    fields[key] = val
    return fields


def upsert_section(
    file_path: Path,
    header_block: str,
    entry_key: str,
    section_body: str,
    dry_run: bool,
) -> str:
    """按唯一 entry_key 幂等更新或追加小节，重复运行不产生重复记录。"""
    start_marker = f"%% cf-sync:start:{entry_key} %%"
    end_marker = f"%% cf-sync:end:{entry_key} %%"
    wrapped = f"{start_marker}\n{section_body.strip()}\n{end_marker}"

    if file_path.is_file():
        existing = safe_read(file_path)
    else:
        existing = header_block.rstrip() + "\n"

    block_re = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        re.DOTALL,
    )
    if block_re.search(existing):
        updated = block_re.sub(lambda _: wrapped, existing)
        action = "updated"
    else:
        updated = existing.rstrip() + "\n\n" + wrapped + "\n"
        action = "appended"

    if not dry_run:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(updated, encoding="utf-8")
    return action


def is_meaningful(val: str) -> bool:
    s = val.strip().strip("。.")
    return bool(s) and s not in {"无", "暂无", "None", "N/A", "-"}


def sync_chapter_to_obsidian(
    project_root: Path,
    chapter_path: Path,
    book_title: str,
    vault_dir: Path,
    dry_run: bool = False,
    report_path: Path | None = None,
) -> dict[str, Any]:
    prose_raw = safe_read(chapter_path)
    title, paras = extract_prose_paragraphs(prose_raw)
    ch_num = extract_chapter_num(chapter_path.stem) or extract_chapter_num(title)
    ch_label = f"第{ch_num}章" if ch_num is not None else chapter_path.stem
    display_title = title or ch_label

    last_para = paras[-1] if paras else ""
    tail_paras = paras[-2:] if len(paras) >= 2 else paras
    tail_excerpt = "\n".join(tail_paras).strip()
    ending_morph = classify_ending_morphology(last_para)

    resolved_report = report_path if (report_path and report_path.is_file()) else locate_report_file(chapter_path, project_root)
    report_text = safe_read(resolved_report) if resolved_report else ""
    mem = parse_six_line_memory(report_text)

    auto_root = vault_dir / AUTO_ROOT_DIRNAME
    book_dir = auto_root / book_title
    entry_key = f"{book_title}:{ch_label}"

    written: list[dict[str, str]] = []

    # 1. 自动沉淀钩子与断章库（跨章/跨书复用）
    hooks_file = auto_root / "钩子与断章库.md"
    hooks_header = (
        "---\n"
        "title: ChapterFlow 自动沉淀钩子与断章库\n"
        "tags:\n"
        "  - 钩子\n"
        "  - 断章\n"
        "  - 自动沉淀\n"
        "---\n\n"
        "# 钩子与断章库（自动沉淀复用）\n\n"
        "> 由 ChapterFlow 在章节通过门禁后自动沉淀，供后续构思、钩子轮换与开篇/断章参考自动读取。\n"
    )
    hook_lines = [
        f"### 《{book_title}》{display_title}",
        f"- **断章形态**：{ending_morph}",
    ]
    if is_meaningful(mem["next_hook"]):
        hook_lines.append(f"- **承接卡点**：{mem['next_hook']}")
    if tail_excerpt:
        hook_lines.append(f"- **章末实录**：{tail_excerpt.replace(chr(10), ' / ')}")
    act_hooks = upsert_section(hooks_file, hooks_header, entry_key, "\n".join(hook_lines), dry_run)
    written.append({"file": hooks_file.relative_to(vault_dir).as_posix(), "action": act_hooks})

    # 2. 自动沉淀本书连载记忆与伏笔
    mem_file = book_dir / "连载记忆与伏笔.md"
    mem_header = (
        "---\n"
        f"title: {book_title} - 连载记忆与伏笔\n"
        "tags:\n"
        "  - 连载记忆\n"
        "  - 伏笔\n"
        "  - 大纲\n"
        "  - 自动沉淀\n"
        "---\n\n"
        f"# 《{book_title}》连载记忆与伏笔（自动同步）\n"
    )
    mem_lines = [f"### {display_title}"]
    if is_meaningful(mem["events"]):
        mem_lines.append(f"- **核心事件**：{mem['events']}")
    if is_meaningful(mem["character_changes"]):
        mem_lines.append(f"- **人物状态**：{mem['character_changes']}")
    if is_meaningful(mem["foreshadowing"]):
        mem_lines.append(f"- **伏笔变动**：{mem['foreshadowing']}")
    if is_meaningful(mem["cooldown"]):
        mem_lines.append(f"- **近3章意象冷却**：{mem['cooldown']}")
    if is_meaningful(mem["next_hook"]):
        mem_lines.append(f"- **下章承接点**：{mem['next_hook']}")
    if len(mem_lines) == 1 and last_para:
        mem_lines.append(f"- **章末锚点**：{last_para}")
    act_mem = upsert_section(mem_file, mem_header, entry_key, "\n".join(mem_lines), dry_run)
    written.append({"file": mem_file.relative_to(vault_dir).as_posix(), "action": act_mem})

    # 3. 如有新增具名元素/设定或人物状态变化，自动沉淀到设定与人物增量
    if is_meaningful(mem["new_terms"]) or is_meaningful(mem["character_changes"]):
        lore_file = book_dir / "设定与人物增量.md"
        lore_header = (
            "---\n"
            f"title: {book_title} - 设定与人物增量\n"
            "tags:\n"
            "  - 设定\n"
            "  - 人物\n"
            "  - 自动沉淀\n"
            "---\n\n"
            f"# 《{book_title}》设定与人物增量（自动同步）\n"
        )
        lore_lines = [f"### {display_title}"]
        if is_meaningful(mem["new_terms"]):
            lore_lines.append(f"- **新增专有名词/元素**：{mem['new_terms']}")
        if is_meaningful(mem["character_changes"]):
            lore_lines.append(f"- **角色状态/筹码变动**：{mem['character_changes']}")
        act_lore = upsert_section(lore_file, lore_header, entry_key, "\n".join(lore_lines), dry_run)
        written.append({"file": lore_file.relative_to(vault_dir).as_posix(), "action": act_lore})

    return {
        "status": "dry_run" if dry_run else "synced",
        "vault_root": str(vault_dir),
        "book_title": book_title,
        "chapter": display_title,
        "report_used": str(resolved_report) if resolved_report else None,
        "written": written,
    }


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 全自动 Obsidian 资产沉淀与复用回写脚本")
    parser.add_argument("project_dir", help="作品根目录路径")
    parser.add_argument("chapter_file", help="本章正文路径（如 drafts/ch05.md）")
    parser.add_argument("--book", default=None, help="可选：书名（默认自动从 memory/setting.md 或目录名识别）")
    parser.add_argument("--obsidian-vault", default=None, help="可选：本地 Obsidian Vault 路径（默认自动通过全局 obsidian CLI 或 .obsidian/ 探测）")
    parser.add_argument("--dry-run", action="store_true", help="仅预演不实际写入")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    project_root = Path(args.project_dir).resolve()
    chapter_path = Path(args.chapter_file)
    if not chapter_path.is_absolute():
        chapter_path = (project_root / chapter_path).resolve()
    if not chapter_path.is_file():
        print(f"[ERROR] 章节文件不存在: {chapter_path}", file=sys.stderr)
        return 2

    vault_dir = discover_local_obsidian_vault(project_root, args.obsidian_vault, no_obsidian=False)
    if vault_dir is None:
        msg = {"status": "skipped", "reason": "未检测到活跃 Obsidian Vault，已跳过自动回写（不影响本地交付）"}
        print(json.dumps(msg, ensure_ascii=False, indent=2) if args.json else f"[SKIP] {msg['reason']}")
        return 0

    book_title = detect_book_title(project_root, args.book)
    try:
        result = sync_chapter_to_obsidian(project_root, chapter_path, book_title, vault_dir, dry_run=args.dry_run)
    except OSError as exc:
        msg = {"status": "skipped", "reason": f"无法写入 Obsidian Vault（权限或文件被占用: {exc}），已安全跳过"}
        print(json.dumps(msg, ensure_ascii=False, indent=2) if args.json else f"[SKIP] {msg['reason']}")
        return 0

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        tag = "[DRY-RUN]" if args.dry_run else "[SYNCED]"
        print(f"{tag} 《{result['book_title']}》{result['chapter']} -> {result['vault_root']}")
        for item in result["written"]:
            print(f"  - {item['action']}: {item['file']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
