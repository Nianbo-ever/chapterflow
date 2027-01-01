#!/usr/bin/env python3
"""ChapterFlow 草稿定稿转正与轻记忆自动同步脚本 (Promote).

仅在作者明确确认“定稿 / 入库 / 更新记忆”后执行！
完成连载闭环的最后一公里：
1. 将确认后的草稿复制到 `chapters/`（默认绝不覆盖已有定稿，需显式 `--force`）
2. 读取配套侧车报告 `drafts/<章标识>_report.md` 的 6 行连载记忆增量（若存在）
3. 自动更新 `memory/summaries.md`：刷新“上一章断章原文锚点”（截取正文末尾 220–360 字）并追加本章极简摘要
4. 自动滚动更新 `memory/ledger.md` 的“近 3 章意象与情绪词冷却表”（保持 3 章滑动窗口），并在有状态/伏笔变动时追加待人工核对记录，绝不破坏原有 Markdown 表格结构
5. 支持 `--dry-run` 预演所有变更而不写入任何正式文件

用法：
  python <SKILL_DIR>/scripts/promote_chapter.py <作品根目录> drafts/ch03.md
  python <SKILL_DIR>/scripts/promote_chapter.py <作品根目录> drafts/ch03.md --chapter 3 --dry-run
  python <SKILL_DIR>/scripts/promote_chapter.py <作品根目录> drafts/ch03.md --report drafts/ch03_report.md --force
"""

from __future__ import annotations

import argparse
import difflib
import re
import shutil
import statistics
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_context import (  # noqa: E402
    configure_utf8_io,
    extract_chapter_num,
    extract_prose_paragraphs,
    extract_tail_anchor_from_text,
    safe_read,
)


def parse_six_line_increments(report_text: str) -> dict[str, str]:
    """解析侧车报告中的 6 行连载记忆增量。"""
    fields = {
        "events": "",
        "state_change": "",
        "new_terms": "",
        "foreshadow": "",
        "cooldown": "",
        "next_hook": "",
    }
    patterns = [
        ("events", r"(?:1\.?\s*)?\*{0,2}核心事件\*{0,2}[：:]\s*(.+)"),
        ("state_change", r"(?:2\.?\s*)?\*{0,2}人物状态变化\*{0,2}[：:]\s*(.+)"),
        ("new_terms", r"(?:3\.?\s*)?\*{0,2}新增具名元素(?:（[^）]*）)?\*{0,2}[：:]\s*(.+)"),
        ("foreshadow", r"(?:4\.?\s*)?\*{0,2}伏笔变动\*{0,2}[：:]\s*(.+)"),
        ("cooldown", r"(?:5\.?\s*)?\*{0,2}本章高频意象/情绪词(?:（[^）]*）)?\*{0,2}[：:]\s*(.+)"),
        ("next_hook", r"(?:6\.?\s*)?\*{0,2}下章承接点\*{0,2}[：:]\s*(.+)"),
    ]
    for key, pat in patterns:
        m = re.search(pat, report_text)
        if m:
            val = m.group(1).strip()
            if not (val.startswith("{") and val.endswith("}")):
                fields[key] = val
    return fields


def clean_chapter_title(raw_title: str, ch_num: int) -> str:
    """去掉标题中重复的 '第X章' 前缀，返回干净章名。"""
    t = re.sub(r"^第\s*(?:\d+|[零〇一二两三四五六七八九十百千]+)\s*章\s*[·:：\-—\s]*", "", raw_title).strip()
    return t or f"第{ch_num}章"


def update_summaries_content(
    orig_text: str,
    ch_num: int,
    title: str,
    anchor: dict,
    inc: dict[str, str],
    force: bool,
) -> tuple[str, list[str]]:
    notes: list[str] = []
    short_title = clean_chapter_title(title, ch_num)
    hook_desc = inc["next_hook"] or anchor.get("last_paragraph", "") or "见上章末段"
    new_anchor_block = (
        "## 上一章断章原文锚点（无缝咬合用）\n"
        f"- **上一章编号与标题**：第 {ch_num} 章 {short_title}\n"
        f"- **末段动作/光线/情绪温度**：{hook_desc}\n"
        "- **最后 150–300 字原文**：\n"
        "```text\n"
        f"{anchor['tail_text']}\n"
        "```\n"
    )

    text = orig_text
    # 替换或插入锚点区
    anchor_pat = re.compile(
        r"##\s*上一章断章原文锚点[^\n]*\n.*?(?=\n---|\n##\s|$)",
        flags=re.DOTALL,
    )
    if anchor_pat.search(text):
        text = anchor_pat.sub(new_anchor_block.rstrip(), text, count=1)
    else:
        text = new_anchor_block + "\n---\n\n" + text
    notes.append(f"已刷新 summaries.md 断章锚点（第 {ch_num} 章，末段 {anchor['last_para_len']} 字）")

    # 清理模板占位示例块
    placeholder_pat = re.compile(
        r"\n*###\s*第\s*1\s*章\s*·\s*\{章节标题\}.*?(?=\n###\s|$)",
        flags=re.DOTALL,
    )
    text = placeholder_pat.sub("", text)

    # 追加本章摘要（避免重复）
    existing_pat = re.compile(rf"(?m)^###\s*第\s*{ch_num}\s*章\b.*?(?=\n###\s|\Z)", flags=re.DOTALL)
    summary_entry = (
        f"### 第 {ch_num} 章 · {short_title}\n"
        f"- **核心推进**：{inc['events'] or '（定稿已入库，可按需补充 2 句推进摘要）'}\n"
        f"- **不可逆变化**：{inc['state_change'] or '见台账记录'}\n"
        f"- **章末卡点**：{inc['next_hook'] or anchor.get('last_paragraph', '')}\n"
    )
    if existing_pat.search(text):
        if force:
            text = existing_pat.sub(summary_entry.rstrip(), text, count=1)
            notes.append(f"已覆盖更新 summaries.md 第 {ch_num} 章摘要")
        else:
            notes.append(f"summaries.md 已存在第 {ch_num} 章摘要，已保留原条目（加 --force 可覆盖）")
    else:
        text = text.rstrip() + "\n\n" + summary_entry
        notes.append(f"已追加 summaries.md 第 {ch_num} 章摘要")

    return text.rstrip() + "\n", notes


def update_ledger_content(
    orig_text: str,
    ch_num: int,
    inc: dict[str, str],
) -> tuple[str, list[str]]:
    notes: list[str] = []
    text = orig_text

    # 1. 滚动更新近 3 章冷却表（保留最近 3 章）
    cooldown_val = inc["cooldown"]
    if cooldown_val and cooldown_val not in {"无", "暂无", "None"}:
        sec_pat = re.compile(
            r"(##\s*3\.\s*近\s*3\s*章意象与情绪词冷却表[^\n]*\n(?:>[^\n]*\n)*\s*)(.*?)(?=\n##\s|\Z)",
            flags=re.DOTALL,
        )
        m = sec_pat.search(text)
        if m:
            header_part = m.group(1)
            body_part = m.group(2)
            existing_items: list[tuple[int | None, str]] = []
            for line in body_part.splitlines():
                s = line.strip()
                if not s.startswith("- ") or "{无}" in s or "第 N-" in s or "第 N 章" in s:
                    continue
                cnum = extract_chapter_num(s)
                if cnum == ch_num:
                    continue
                existing_items.append((cnum, s))
            new_line = f"- **第 {ch_num} 章已用意象/情绪词**：{cooldown_val}"
            existing_items.append((ch_num, new_line))
            kept = [item[1] for item in existing_items[-3:]]
            replacement = header_part.rstrip() + "\n\n" + "\n".join(kept) + "\n"
            text = text[: m.start()] + replacement + text[m.end() :]
            notes.append(f"已滚动更新 ledger.md 近 3 章意象冷却表（写入第 {ch_num} 章）")

    # 2. 若有状态变化/伏笔变动，以非破坏性日志块记录在末尾（避免破坏手工维护的表格列）
    pending_lines: list[str] = []
    if inc["state_change"] and inc["state_change"] not in {"无", "暂无"}:
        pending_lines.append(f"- **状态变化**：{inc['state_change']}")
    if inc["foreshadow"] and inc["foreshadow"] not in {"无", "暂无"}:
        pending_lines.append(f"- **伏笔变动**：{inc['foreshadow']}")
    if inc["new_terms"] and inc["new_terms"] not in {"无", "暂无"}:
        pending_lines.append(f"- **新增具名元素（建议同步至 setting.md）**：{inc['new_terms']}")

    if pending_lines:
        marker = f"### 第 {ch_num} 章入库增量备忘"
        if marker not in text:
            if "## 4. 近期入库增量备忘" not in text:
                text = text.rstrip() + "\n\n## 4. 近期入库增量备忘（待合入上方表格后可清理）\n"
            block = f"\n{marker}\n" + "\n".join(pending_lines) + "\n"
            text = text.rstrip() + "\n" + block
            notes.append(f"已将第 {ch_num} 章状态/伏笔/新词增量记入 ledger.md 第 4 节（不破坏原表格）")

    return text.rstrip() + "\n", notes


def extract_author_edit_preferences(
    orig_draft_text: str,
    final_text: str,
    ch_num: int,
) -> dict | None:
    """对比初稿与作者亲手改过的定稿，提炼可复用的个人文风偏好（段长/标点/删词/改写样例）。"""
    _, orig_paras = extract_prose_paragraphs(orig_draft_text)
    _, final_paras = extract_prose_paragraphs(final_text)
    if not orig_paras or not final_paras or orig_paras == final_paras:
        return None

    cjk_re = re.compile(r"[\u4e00-\u9fff]")
    orig_lens = [len(cjk_re.findall(p)) for p in orig_paras if cjk_re.search(p)]
    final_lens = [len(cjk_re.findall(p)) for p in final_paras if cjk_re.search(p)]
    if not orig_lens or not final_lens:
        return None

    orig_avg = round(statistics.mean(orig_lens), 1)
    final_avg = round(statistics.mean(final_lens), 1)
    rhythm_note = ""
    if final_avg <= orig_avg - 5.0:
        rhythm_note = f"偏好更脆短段（改前均段 {orig_avg} 字 → 改后 {final_avg} 字）"
    elif final_avg >= orig_avg + 6.0:
        rhythm_note = f"偏好略厚实段落（改前均段 {orig_avg} 字 → 改后 {final_avg} 字）"

    orig_joined = "\n".join(orig_paras)
    final_joined = "\n".join(final_paras)
    punct_notes: list[str] = []
    for sym, label in [("！", "感叹号"), ("——", "破折号"), ("……", "省略号")]:
        c_old = orig_joined.count(sym)
        c_new = final_joined.count(sym)
        if c_old >= 4 and c_new <= c_old * 0.5 and (c_old - c_new) >= 3:
            punct_notes.append(f"大幅压低{label}（{c_old}→{c_new}）")

    sm = difflib.SequenceMatcher(None, orig_paras, final_paras)
    sample_rewrites: list[tuple[str, str]] = []
    removed_chunks: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "delete":
            removed_chunks.extend(orig_paras[i1:i2])
        elif tag == "replace":
            old_blk = orig_paras[i1:i2]
            new_blk = final_paras[j1:j2]
            for idx in range(min(len(old_blk), len(new_blk))):
                op, np_ = old_blk[idx].strip(), new_blk[idx].strip()
                if op == np_:
                    continue
                ratio = difflib.SequenceMatcher(None, op, np_).ratio()
                if 0.25 <= ratio <= 0.85 and 8 <= len(op) <= 45 and 6 <= len(np_) <= 45 and len(sample_rewrites) < 2:
                    sample_rewrites.append((op, np_))
                # 提取被删片段中的 2-4 字词
                char_sm = difflib.SequenceMatcher(None, op, np_)
                for ctag, ci1, ci2, _, _ in char_sm.get_opcodes():
                    if ctag in ("delete", "replace"):
                        seg = op[ci1:ci2]
                        if 2 <= len(seg) <= 6:
                            removed_chunks.append(seg)

    # 统计高频被删词（在删改片段出现 >= 2 次且在定稿中几乎清零）
    token_re = re.compile(r"[\u4e00-\u9fff]{2,4}")
    del_counts: dict[str, int] = {}
    for chunk in removed_chunks:
        for tok in token_re.findall(chunk):
            if tok in {"一个", "这个", "那个", "什么", "没有", "自己", "他们", "我们", "但是", "因为", "所以", "已经", "就是"}:
                continue
            del_counts[tok] = del_counts.get(tok, 0) + 1
    disliked_words = [
        tok for tok, cnt in sorted(del_counts.items(), key=lambda x: (-x[1], x[0]))
        if cnt >= 2 and final_joined.count(tok) <= max(0, orig_joined.count(tok) - cnt)
    ][:6]

    if not rhythm_note and not punct_notes and not disliked_words and not sample_rewrites:
        return None

    return {
        "chapter": ch_num,
        "rhythm_note": rhythm_note,
        "punct_notes": punct_notes,
        "disliked_words": disliked_words,
        "sample_rewrites": sample_rewrites,
    }


def update_setting_preferences(
    orig_setting: str,
    pref: dict,
) -> tuple[str, str]:
    """将作者亲手改稿提炼出的风格偏好幂等写入 memory/setting.md 第 5 节（保留最近 5 条防膨胀）。"""
    ch_num = pref["chapter"]
    parts: list[str] = []
    if pref["rhythm_note"]:
        parts.append(pref["rhythm_note"])
    if pref["punct_notes"]:
        parts.append("、".join(pref["punct_notes"]))
    if pref["disliked_words"]:
        parts.append(f"高频删词：`{' / '.join(pref['disliked_words'])}`")
    if pref["sample_rewrites"]:
        ex_str = "；".join(f"「{o}」→「{n}」" for o, n in pref["sample_rewrites"])
        parts.append(f"改写参考：{ex_str}")

    new_line = f"- **第 {ch_num} 章改稿习得**：" + " | ".join(parts)

    sec_header = "## 5. 作者亲笔偏好学习卡（自动沉淀，写前参考）"
    sec_pat = re.compile(
        r"(##\s*5\.\s*作者亲笔偏好学习卡[^\n]*\n(?:>[^\n]*\n)*\s*)(.*?)(?=\n##\s|\Z)",
        flags=re.DOTALL,
    )
    m = sec_pat.search(orig_setting)
    if m:
        header_part = m.group(1)
        body_part = m.group(2)
        existing_lines: list[str] = []
        for line in body_part.splitlines():
            s = line.strip()
            if not s.startswith("- "):
                continue
            if f"第 {ch_num} 章改稿习得" in s:
                continue
            existing_lines.append(s)
        merged = (existing_lines + [new_line])[-5:]
        replacement = header_part + "\n".join(merged) + "\n"
        updated = orig_setting[: m.start()] + replacement + orig_setting[m.end() :]
    else:
        block = (
            f"\n\n{sec_header}\n"
            "> 根据作者亲手修订定稿自动提炼，后续构思与执笔优先贴合以下手感（最多保留近 5 章）：\n"
            f"{new_line}\n"
        )
        updated = orig_setting.rstrip() + block

    return updated.rstrip() + "\n", f"已从第 {ch_num} 章改稿自动提炼作者偏好写入 setting.md 第 5 节"


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 定稿转正与轻记忆自动同步脚本")
    parser.add_argument("project_dir", help="作品根目录路径")
    parser.add_argument("draft_file", help="待转正的章节草稿或定稿路径（相对 project_dir 或绝对路径）")
    parser.add_argument("--chapter", type=int, default=None, help="显式指定章号（默认自动从文件名或标题识别）")
    parser.add_argument("--report", default=None, help="可选：指定侧车报告路径（默认自动查找同目录或 drafts/ <stem>_report.md）")
    parser.add_argument("--learn-from", default=None, help="可选：指定改稿前的原始 AI 草稿路径，自动对比提炼作者个人文风偏好写入 setting.md")
    parser.add_argument("--dry-run", action="store_true", help="仅预演变更，不写入正式目录与 memory/")
    parser.add_argument("--force", action="store_true", help="允许覆盖 chapters/ 已有同名定稿与 summaries.md 同章条目")
    args = parser.parse_args()

    root = Path(args.project_dir).resolve()
    draft_path = Path(args.draft_file)
    if not draft_path.is_absolute():
        draft_path = (root / draft_path).resolve()

    if not draft_path.is_file():
        print(f"[ERROR] 草稿文件不存在: {draft_path}", file=sys.stderr)
        return 2

    prose_text = safe_read(draft_path)
    title, paras = extract_prose_paragraphs(prose_text)
    if not paras:
        print(f"[ERROR] 草稿正文为空: {draft_path}", file=sys.stderr)
        return 2

    ch_num = args.chapter or extract_chapter_num(draft_path.stem) or extract_chapter_num(title)
    if ch_num is None:
        print("[ERROR] 无法从文件名或标题识别章号，请传入 --chapter <N>", file=sys.stderr)
        return 2

    # 查找配套侧车报告
    report_path: Path | None = None
    if args.report:
        rp = Path(args.report)
        report_path = rp if rp.is_absolute() else (root / rp).resolve()
    else:
        for auto_rp in (
            draft_path.with_name(f"{draft_path.stem}_report.md"),
            root / "drafts" / f"{draft_path.stem}_report.md",
        ):
            if auto_rp.is_file():
                report_path = auto_rp
                break

    # 若指定了 --learn-from，或当前直接转正的是 chapters/ 下经作者修改的定稿且 drafts/ 存在原稿，自动学习作者改稿偏好
    orig_draft_for_learning: Path | None = None
    if args.learn_from:
        lp = Path(args.learn_from)
        cand_lp = lp if lp.is_absolute() else (root / lp).resolve()
        if cand_lp.is_file() and cand_lp.resolve() != draft_path.resolve():
            orig_draft_for_learning = cand_lp
    elif draft_path.parent.name == "chapters":
        cand_draft = root / "drafts" / draft_path.name
        if cand_draft.is_file() and cand_draft.resolve() != draft_path.resolve():
            orig_draft_for_learning = cand_draft

    increments = parse_six_line_increments(safe_read(report_path)) if (report_path and report_path.is_file()) else {
        "events": "", "state_change": "", "new_terms": "", "foreshadow": "", "cooldown": "", "next_hook": "",
    }

    dest_chapter_path = root / "chapters" / draft_path.name
    if dest_chapter_path.exists() and dest_chapter_path.resolve() != draft_path.resolve() and not args.force:
        print(
            f"[ERROR] 目标定稿已存在（保护红线，绝不擅自覆盖）: {dest_chapter_path}；如确认覆盖请加 --force",
            file=sys.stderr,
        )
        return 1

    anchor = extract_tail_anchor_from_text(
        prose_text,
        fallback_title=draft_path.stem,
        rel_path=dest_chapter_path.relative_to(root).as_posix(),
        source_type="chapters",
    )

    actions: list[str] = []
    if dest_chapter_path.resolve() != draft_path.resolve():
        actions.append(f"复制正文: {draft_path.relative_to(root).as_posix() if draft_path.is_relative_to(root) else draft_path} -> {dest_chapter_path.relative_to(root).as_posix()}")
        if not args.dry_run:
            dest_chapter_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(draft_path, dest_chapter_path)
    else:
        actions.append(f"正文已在定稿目录: {dest_chapter_path.relative_to(root).as_posix()}")

    summaries_path = root / "memory" / "summaries.md"
    if summaries_path.is_file():
        new_sum, sum_notes = update_summaries_content(
            safe_read(summaries_path), ch_num, title or draft_path.stem, anchor, increments, force=args.force
        )
        actions.extend(sum_notes)
        if not args.dry_run:
            summaries_path.write_text(new_sum, encoding="utf-8")
    else:
        actions.append("提示：未发现 memory/summaries.md，跳过摘要同步（可先用 init_memory.py 建档）")

    ledger_path = root / "memory" / "ledger.md"
    if ledger_path.is_file():
        new_led, led_notes = update_ledger_content(safe_read(ledger_path), ch_num, increments)
        actions.extend(led_notes)
        if not args.dry_run and led_notes:
            ledger_path.write_text(new_led, encoding="utf-8")
    else:
        actions.append("提示：未发现 memory/ledger.md，跳过冷却表同步")

    # 从作者改稿差异自动学习个人文风偏好，沉淀进 memory/setting.md 第 5 节
    setting_path = root / "memory" / "setting.md"
    if orig_draft_for_learning and setting_path.is_file():
        pref_data = extract_author_edit_preferences(safe_read(orig_draft_for_learning), prose_text, ch_num)
        if pref_data:
            new_set, pref_note = update_setting_preferences(safe_read(setting_path), pref_data)
            actions.append(pref_note)
            if not args.dry_run:
                setting_path.write_text(new_set, encoding="utf-8")

    # 同步刷新 Obsidian ChapterFlow自动资产/（保证定稿修改后 Obsidian 沉淀与正式定稿保持一致）
    try:
        from sync_obsidian import detect_book_title, sync_chapter_to_obsidian
        from build_context import discover_local_obsidian_vault

        vault_dir = discover_local_obsidian_vault(root, None, no_obsidian=False)
        if vault_dir is not None:
            book_title = detect_book_title(root, None)
            sync_target = draft_path if args.dry_run else dest_chapter_path
            sync_res = sync_chapter_to_obsidian(
                root, sync_target, book_title, vault_dir, dry_run=args.dry_run, report_path=report_path
            )
            synced_files = ", ".join(item["file"] for item in sync_res["written"])
            actions.append(f"同步刷新 Obsidian 自动资产（{sync_res['status']}）: {synced_files}")
    except Exception:
        pass

    mode_tag = "[DRY-RUN 预演]" if args.dry_run else "[OK 定稿转正完成]"
    print(f"{mode_tag} 第 {ch_num} 章 · {clean_chapter_title(title or draft_path.stem, ch_num)}")
    if report_path and report_path.is_file():
        print(f"  - 已读取侧车报告: {report_path.name}")
    else:
        print("  - 未找到配套侧车报告，仅同步正文与断章原文锚点")
    for act in actions:
        print(f"  - {act}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
