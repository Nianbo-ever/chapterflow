"""Modular, bounded, future-safe, metadata-fast context builder for ChapterFlow v0.2."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

from .atomic_io import atomic_write_text, ensure_within_base, reject_symlink_path
from .chapter_utils import (
    CN_NUM_CLASS,
    extract_chapter_num,
    filter_future_lines,
    parse_chapter_range,
    quarantine_unstructured_future_risks,
    scan_unstructured_future_risks,
    validate_chapter_num,
)
from .config import anonymize_label, get_local_cache_dir
from .encoding import ChapterFlowIOError, read_text_strict
from .metrics import CJK_RE, QUOTE_RE, extract_prose_paragraphs
from .obsidian import index_and_query_notes, resolve_vault_for_operation
from .permissions import PermissionSet, ScopeDeniedError
from .state import assert_not_state_dir

SKIP_SUFFIX_RE = re.compile(r"(?:_brief|_report|_context|_outline|_arc|_plan|_notes?|_packet)$", re.IGNORECASE)
TEXT_EXTS = frozenset({".md", ".txt"})
MONOLITHIC_HEADING_RE = re.compile(
    rf"(?m)^(?:#{{1,3}}\s*)?(第\s*(?:\d+|[{CN_NUM_CLASS}]+)\s*章(?:[\s　:：·\-—、][^\n。！？]{{0,36}})?)\s*$"
)


def _truncate(text: str, max_chars: int) -> str:
    s = text.strip()
    if len(s) <= max_chars:
        return s
    return s[:max_chars].rstrip() + "\n…（已按上下文预算截断）"


def _is_chapter_file(path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() not in TEXT_EXTS:
        return False
    if SKIP_SUFFIX_RE.search(path.stem):
        return False
    return extract_chapter_num(path.stem) is not None


def _discover_chapters(root: Path, *, max_chapter_exclusive: int | None = None) -> tuple[dict[int, tuple[Path, str]], int]:
    """Metadata-only discovery: scans filenames and mtimes without reading chapter bodies."""
    found: dict[int, tuple[Path, str]] = {}
    scanned = 0
    for label, directory in (("chapters", root / "chapters"), ("drafts", root / "drafts"), ("root", root)):
        if not directory.is_dir():
            continue
        try:
            reject_symlink_path(directory, base_dir=root)
        except ChapterFlowIOError:
            continue
        for entry in sorted(directory.iterdir(), key=lambda p: p.name.lower()):
            scanned += 1
            if not _is_chapter_file(entry):
                continue
            try:
                reject_symlink_path(entry, base_dir=root)
            except ChapterFlowIOError:
                continue
            num = extract_chapter_num(entry.stem)
            if num is None:
                continue
            if max_chapter_exclusive is not None and num >= max_chapter_exclusive:
                continue
            if num not in found:
                found[num] = (entry, label)
            else:
                prev_path, prev_src = found[num]
                if prev_src == label:
                    try:
                        if entry.stat().st_mtime > prev_path.stat().st_mtime:
                            found[num] = (entry, label)
                    except OSError:
                        pass
    return dict(sorted(found.items())), scanned


def _classify_ending(last_para: str) -> str:
    if not last_para:
        return "未知"
    tags = [f"{len(last_para)}字"]
    if re.search(r"^[【\[].+[】\]]$", last_para):
        tags.append("面板/系统定格")
    elif re.search(r'[”」"]$', last_para):
        tags.append("对话收尾")
    else:
        tags.append("叙述收尾")
    if last_para.endswith(("？", "?”", "？”", "？」")):
        tags.append("反问钩")
    elif last_para.endswith(("！", "!”", "！”", "！」")):
        tags.append("强感叹")
    elif len(last_para) <= 25:
        tags.append("短句重击")
    return " / ".join(tags)


def _extract_tail_anchor(text: str, fallback_title: str, rel_path: str, source_type: str) -> dict[str, Any]:
    title, paras = extract_prose_paragraphs(text)
    selected: list[str] = []
    total = 0
    for p in reversed(paras):
        selected.append(p)
        total += len(p)
        if total >= 220 and len(selected) >= 3:
            break
        if total >= 380:
            break
    selected.reverse()
    tail_text = "\n".join(selected)
    if len(tail_text) > 500:
        tail_text = "…" + tail_text[-500:]
    last_p = paras[-1] if paras else ""
    return {
        "title": title or fallback_title,
        "rel_path": rel_path,
        "source_type": source_type,
        "tail_text": tail_text,
        "last_paragraph": last_p,
        "last_para_len": len(last_p),
        "ending_morphology": _classify_ending(last_p),
    }


def _parse_summaries(path: Path, target_chapter: int) -> tuple[dict[str, Any], int, int]:
    raw = read_text_strict(path)
    bytes_read = len(raw.encode("utf-8"))
    redacted_total = 0

    anchor_block = ""
    am = re.search(r"##\s*上一章断章原文锚点[^\n]*\n(.*?)(?=\n---|\n##\s|$)", raw, flags=re.DOTALL)
    if am:
        cand = am.group(1).strip()
        if "（每章定稿后粘贴末尾" not in cand and "{第 0 章" not in cand:
            anchor_block, r1 = filter_future_lines(cand, target_chapter)
            redacted_total += r1

    blocks = list(re.finditer(r"(?m)^###\s+(.+)$", raw))
    entries: list[dict[str, Any]] = []
    for idx, m in enumerate(blocks):
        header = m.group(1).strip()
        start = m.end()
        end = blocks[idx + 1].start() if idx + 1 < len(blocks) else len(raw)
        body = raw[start:end].strip()
        if "{章节标题}" in header or "{2 句客观事件总结}" in body:
            continue
        num = extract_chapter_num(header)
        if num is None or num >= target_chapter:
            if num is not None and num >= target_chapter:
                redacted_total += 1
            continue
        body_clean, r2 = filter_future_lines(body, target_chapter)
        redacted_total += r2
        hook_m = re.search(r"章末卡点\*{0,2}[：:]\s*(.+)", body_clean)
        entries.append({
            "chapter": num,
            "header": header,
            "body": body_clean,
            "hook_note": hook_m.group(1).strip() if hook_m else "",
        })
    entries.sort(key=lambda x: x["chapter"])
    # Detect max chapter strictly among ALL entries only for auto-target calculation.
    all_nums = [extract_chapter_num(m.group(1)) for m in blocks]
    valid_nums = [n for n in all_nums if n is not None]
    return {
        "anchor_block": anchor_block,
        "entries": entries,
        "max_chapter_all": max(valid_nums) if valid_nums else None,
    }, bytes_read, redacted_total


def _parse_ledger(path: Path, target_chapter: int, *, mode: str = "conceive") -> tuple[dict[str, Any], int, int]:
    raw = read_text_strict(path)
    bytes_read = len(raw.encode("utf-8"))
    redacted = 0

    status_lines: list[str] = []
    alerts: list[dict[str, Any]] = []
    cooldown_lines: list[str] = []
    section = "other"

    for line in raw.splitlines():
        s = line.strip()
        if re.match(r"^##\s*", s):
            if "角色实时状态" in s or re.match(r"^##\s*1\.", s):
                section = "status"
                continue
            if "伏笔台账" in s or re.match(r"^##\s*2\.", s):
                section = "foreshadow"
                continue
            if "冷却表" in s or re.match(r"^##\s*3\.", s):
                section = "cooldown"
                continue
            section = "other"

        if section == "status":
            if "{健康/" in s or "{主角名}" in s:
                continue
            if s.startswith("|") and not set(s.replace("|", "").strip()) <= {"-", ":"}:
                cols = [c.strip() for c in s.strip("|").split("|")]
                if len(cols) >= 2 and cols[0] not in {"角色", "人物", "姓名"}:
                    row_ch = extract_chapter_num(cols[1])
                    if row_ch is not None and row_ch >= target_chapter:
                        redacted += 1
                        continue
            filtered, r = filter_future_lines(line, target_chapter)
            if r:
                redacted += r
                continue
            status_lines.append(filtered)
        elif section == "foreshadow":
            if not s.startswith("|"):
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) < 5 or cols[0] in ("编号", "---") or set(cols[0]) <= {"-", ":"} or "{具体物件" in s:
                continue
            fid, planted_str, content, level, status = cols[:5]
            window = cols[5] if len(cols) >= 6 else ""
            if any(x in status for x in ("已回收", "完结", "作废")):
                continue
            planted_ch = extract_chapter_num(planted_str)
            if planted_ch is not None and planted_ch >= target_chapter:
                redacted += 1
                continue
            age = (target_chapter - planted_ch) if planted_ch is not None else None
            win_rng = parse_chapter_range(window, allow_unlabeled=True) if window else None
            # In strict write mode, hide future recovery windows whose start OR end exceeds target_chapter!
            if mode == "write" and win_rng is not None and win_rng[1] > target_chapter:
                redacted += 1
                continue
            urgency = "常规挂账"
            if win_rng is not None:
                ws, we = win_rng
                if target_chapter > we:
                    urgency = f"已逾期（预期 {window}）"
                elif ws <= target_chapter <= we:
                    urgency = f"正处回收窗口（预期 {window}）"
                elif target_chapter == ws - 1:
                    urgency = f"临近窗口（预期 {window}）"
            elif age is not None and age >= 5:
                urgency = f"已挂 {age} 章，建议核查推进"
            alerts.append({
                "id": fid,
                "planted": planted_str,
                "age": age,
                "level": level,
                "status": status,
                "window": window or "未定",
                "urgency": urgency,
                "content": content,
            })
        elif section == "cooldown":
            if not s.startswith("- ") or "{无}" in s or "第 N-" in s or "第 N 章" in s:
                continue
            line_ch = extract_chapter_num(s)
            if line_ch is not None and line_ch >= target_chapter:
                redacted += 1
                continue
            cooldown_lines.append(s)

    return {
        "character_status": _truncate("\n".join(status_lines), 1400),
        "foreshadowing_alerts": alerts,
        "cooldown_lines": cooldown_lines[-3:],
        "cooldown_policy": "risk_hint_only",
    }, bytes_read, redacted


def _parse_wna_future_safe(vault_dir: Path, target_chapter: int, *, mode: str = "conceive") -> tuple[dict[str, Any] | None, int, int]:
    """Read WebNovel Assistant data.json strictly filtering out future foreshadowing/timeline nodes."""
    data_path = vault_dir / ".obsidian" / "plugins" / "web-novel-assistant" / "data.json"
    if not data_path.is_file():
        return None, 0, 0
    reject_symlink_path(data_path, base_dir=vault_dir)
    raw = read_text_strict(data_path)
    bytes_read = len(raw.encode("utf-8"))
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ChapterFlowIOError("DECODE_ERROR", f"invalid JSON in web-novel-assistant data.json: {exc}", exc)
    if not isinstance(data, dict):
        return None, bytes_read, 0

    redacted = 0
    timeline_out: list[dict[str, Any]] = []
    raw_tl = data.get("timeline")
    tl_list = raw_tl if isinstance(raw_tl, list) else (raw_tl.get("entries", []) if isinstance(raw_tl, dict) else [])
    for idx, item in enumerate(tl_list):
        if not isinstance(item, dict):
            continue
        chapters_in_node: list[int] = []
        raw_items = item.get("items")
        if isinstance(raw_items, list):
            for sub in raw_items:
                if isinstance(sub, dict) and sub.get("chapter"):
                    cn = extract_chapter_num(str(sub["chapter"]))
                    if cn is not None:
                        chapters_in_node.append(cn)
        elif item.get("chapter"):
            cn = extract_chapter_num(str(item["chapter"]))
            if cn is not None:
                chapters_in_node.append(cn)
        # Future filter: drop nodes whose earliest chapter >= target_chapter or whose title leaks future chapters.
        if chapters_in_node and min(chapters_in_node) >= target_chapter:
            redacted += 1
            continue
        title = str(item.get("title") or item.get("summary") or "")
        filtered_title, rt = filter_future_lines(title, target_chapter)
        if rt:
            redacted += 1
            continue
        timeline_out.append({
            "index": idx,
            "time": str(item.get("time") or ""),
            "title": filtered_title[:80],
            "chapters": [c for c in chapters_in_node if c < target_chapter],
        })

    foreshadow_out: list[dict[str, Any]] = []
    raw_fs = data.get("foreshadowing")
    fs_list = raw_fs if isinstance(raw_fs, list) else (raw_fs.get("entries", []) if isinstance(raw_fs, dict) else [])
    for entry in fs_list:
        if not isinstance(entry, dict):
            continue
        status = str(entry.get("status") or "").lower()
        if status and status not in {"planned", "pending", "partially_recovered"}:
            continue
        planted = entry.get("plantedChapter") or entry.get("startChapter")
        planted_ch = planted if isinstance(planted, int) else extract_chapter_num(str(planted or ""))
        if planted_ch is not None and planted_ch >= target_chapter:
            redacted += 1
            continue
        title = str(entry.get("title") or entry.get("name") or "")
        desc = str(entry.get("description") or entry.get("detail") or "")
        rec = entry.get("expectedRecovery")
        target_label = ""
        if isinstance(rec, dict):
            sc = rec.get("startChapter")
            ec = rec.get("endChapter")
            if mode == "write":
                if (isinstance(ec, int) and ec > target_chapter) or (isinstance(sc, int) and sc > target_chapter):
                    redacted += 1
                    continue
            elif isinstance(sc, int) and sc > target_chapter and planted_ch is None:
                redacted += 1
                continue
            if isinstance(sc, int):
                target_label = f"第{sc}章" if not isinstance(ec, int) or ec == sc else f"第{sc}-{ec}章"
        _, r1 = filter_future_lines(title, target_chapter)
        _, r2 = filter_future_lines(desc, target_chapter)
        if r1 or r2:
            redacted += 1
            continue
        foreshadow_out.append({
            "title": title[:60],
            "description": desc[:120],
            "status": status or "pending",
            "target_label": target_label,
        })

    return {"foreshadowing_alerts": foreshadow_out[:8], "timeline_nodes": timeline_out[:8]}, bytes_read, redacted


def _load_incremental_index(project_root: Path, *, dry_run: bool) -> tuple[dict[str, Any], Path]:
    key = hashlib.sha256(str(project_root.resolve()).encode("utf-8")).hexdigest()[:16]
    cache_path = get_local_cache_dir() / f"context_index_{key}.json"
    if cache_path.is_file():
        try:
            data = json.loads(read_text_strict(cache_path))
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                return data, cache_path
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    _ = dry_run
    return {"entries": {}}, cache_path


def _save_incremental_index(cache_path: Path, data: dict[str, Any], *, dry_run: bool) -> None:
    if dry_run:
        return
    try:
        atomic_write_text(cache_path, json.dumps(data, ensure_ascii=False), backup=False, dry_run=False)
    except OSError:
        pass


def build_context(
    root: Path,
    *,
    target_chapter: int | None = None,
    count: int = 1,
    recent_k: int = 5,
    budget_chars: int = 14000,
    mode: str = "write",
    permissions: PermissionSet | None = None,
    explicit_obsidian_vault: str | None = None,
    obsidian_queries: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    if mode not in {"conceive", "write"}:
        raise ValueError(f"invalid context mode '{mode}', expected 'conceive' or 'write'")
    t0 = time.perf_counter()
    if permissions is None:
        raise ScopeDeniedError("context:project:read", "explicit PermissionSet is required (permissions=None never auto-grants)")
    perms = permissions
    perms.require("context:project:read", "reading project directory requires context:project:read")

    if count < 1 or count > 20:
        raise ValueError(f"count must be in [1, 20], got {count}")
    if recent_k < 1 or recent_k > 20:
        raise ValueError(f"recent_k must be in [1, 20], got {recent_k}")
    if target_chapter is not None:
        validate_chapter_num(target_chapter)

    project_root = Path(root)
    reject_symlink_path(project_root)
    project_root = project_root.resolve()
    if not project_root.is_dir():
        raise ChapterFlowIOError("NOT_FOUND", f"project directory does not exist: {project_root.name}")

    # Step 1: metadata-only discovery (fast even for 1,000+ chapters).
    all_chapters, scanned_files = _discover_chapters(project_root)
    summaries_path = project_root / "memory" / "summaries.md"
    setting_path = project_root / "memory" / "setting.md"
    ledger_path = project_root / "memory" / "ledger.md"

    max_from_files = max(all_chapters.keys()) if all_chapters else 0
    max_from_sum = 0
    if summaries_path.is_file():
        reject_symlink_path(summaries_path, base_dir=project_root)
        raw_sum_peek = read_text_strict(summaries_path)
        nums = [extract_chapter_num(m.group(1)) for m in re.finditer(r"(?m)^###\s+(.+)$", raw_sum_peek)]
        valid = [n for n in nums if n is not None]
        if valid:
            max_from_sum = max(valid)

    latest_ch = max(max_from_files, max_from_sum)
    resolved_target = validate_chapter_num(target_chapter if target_chapter is not None else (latest_ch + 1 if latest_ch > 0 else 1))
    prev_ch = resolved_target - 1

    bytes_read = 0
    redacted_future_lines = 0
    index_data, index_cache_path = _load_incremental_index(project_root, dry_run=dry_run)
    index_entries: dict[str, Any] = index_data["entries"]
    index_dirty = False

    prior_ch_nums = [n for n in sorted(all_chapters.keys()) if n < resolved_target]

    # Step 2: read ONLY summaries/setting/ledger + last chapter anchor (and recent snapshots if needed).
    summaries_info = {"anchor_block": "", "entries": []}
    if summaries_path.is_file():
        s_info, br, red = _parse_summaries(summaries_path, resolved_target)
        summaries_info = s_info
        bytes_read += br
        redacted_future_lines += red
    recent_summaries = summaries_info["entries"][-recent_k:]

    prev_anchor: dict[str, Any] | None = None
    if prev_ch >= 1 and prev_ch in all_chapters:
        ppath, psrc = all_chapters[prev_ch]
        raw_prev = read_text_strict(ppath)
        bytes_read += len(raw_prev.encode("utf-8"))
        # Filter any accidental future-chapter spoilers embedded in previous chapter anchor.
        raw_prev_clean, red_anc = filter_future_lines(raw_prev, resolved_target, mode=mode)
        redacted_future_lines += red_anc
        prev_anchor = _extract_tail_anchor(raw_prev_clean, ppath.stem, ppath.relative_to(project_root).as_posix(), psrc)
        try:
            st = ppath.stat()
            ck = str(prev_ch)
            index_entries[ck] = {"mtime_ns": st.st_mtime_ns, "size": st.st_size, "ending": prev_anchor["ending_morphology"]}
            index_dirty = True
        except OSError:
            pass
    elif summaries_info["anchor_block"] and resolved_target == latest_ch + 1:
        prev_anchor = {
            "title": f"第 {prev_ch} 章（来自 summaries.md 锚点）",
            "rel_path": "memory/summaries.md",
            "source_type": "memory/summaries.md",
            "tail_text": summaries_info["anchor_block"],
            "last_paragraph": "",
            "last_para_len": 0,
            "ending_morphology": "来自摘要锚点",
        }

    # Incremental ending morphology lookup for last 3 prior chapters only (never reads all 1000!).
    recent_hooks: list[dict[str, Any]] = []
    for num in prior_ch_nums[-3:]:
        cpath, _ = all_chapters[num]
        try:
            st = cpath.stat()
            ck = str(num)
            cached = index_entries.get(ck)
            if isinstance(cached, dict) and cached.get("mtime_ns") == st.st_mtime_ns and cached.get("size") == st.st_size:
                morph = cached.get("ending", "未知")
            else:
                txt = read_text_strict(cpath)
                bytes_read += len(txt.encode("utf-8"))
                _, paras = extract_prose_paragraphs(txt)
                morph = _classify_ending(paras[-1] if paras else "")
                index_entries[ck] = {"mtime_ns": st.st_mtime_ns, "size": st.st_size, "ending": morph}
                index_dirty = True
            recent_hooks.append({"chapter": num, "morphology": morph})
        except OSError:
            continue

    setting_excerpt = ""
    if setting_path.is_file():
        reject_symlink_path(setting_path, base_dir=project_root)
        raw_set = read_text_strict(setting_path)
        bytes_read += len(raw_set.encode("utf-8"))
        clean_set, red = filter_future_lines(raw_set, resolved_target, mode=mode)
        redacted_future_lines += red
        setting_excerpt = _truncate(clean_set, 2200)

    ledger_info: dict[str, Any] = {"character_status": "", "foreshadowing_alerts": [], "cooldown_lines": [], "cooldown_policy": "risk_hint_only"}
    if ledger_path.is_file():
        reject_symlink_path(ledger_path, base_dir=project_root)
        l_info, br, red = _parse_ledger(ledger_path, resolved_target, mode=mode)
        ledger_info = l_info
        bytes_read += br
        redacted_future_lines += red

    # Outline window: 'conceive' may see planned window (marked future_plan_allowed), 'write' strictly blocks future outline chapters!
    outline_window: list[dict[str, Any]] = []
    outline_dir = project_root / "outline"
    if outline_dir.is_dir() and mode == "conceive":
        reject_symlink_path(outline_dir, base_dir=project_root)
        win = set(range(max(1, resolved_target - 1), resolved_target + count + 1))
        for fpath in sorted(outline_dir.rglob("*")):
            if not fpath.is_file() or fpath.suffix.lower() not in TEXT_EXTS:
                continue
            reject_symlink_path(fpath, base_dir=project_root)
            scanned_files += 1
            raw_o = read_text_strict(fpath)
            bytes_read += len(raw_o.encode("utf-8"))
            sections = re.split(rf"(?m)(?=^#{{1,4}}\s+|^第\s*(?:\d+|[{CN_NUM_CLASS}]+)\s*章)", raw_o)
            matched = []
            for sec in sections:
                sec_s = sec.strip()
                if not sec_s:
                    continue
                rng = parse_chapter_range(sec_s.splitlines()[0])
                if rng and any(rng[0] <= c <= rng[1] for c in win):
                    filtered_sec, red = filter_future_lines(sec_s, resolved_target + count + 1, allow_target_itself=True, mode="conceive")
                    redacted_future_lines += red
                    matched.append(_truncate(filtered_sec, 650))
            if matched:
                outline_window.append({
                    "file": fpath.relative_to(project_root).as_posix(),
                    "is_future_plan": True,
                    "excerpt": "\n\n".join(matched[:4]),
                })

    # Optional Obsidian read (OFF by default; explicit vault + context:obsidian:read scope required).
    obsidian_info: dict[str, Any] | None = None
    vault_dir = resolve_vault_for_operation(
        explicit_vault=explicit_obsidian_vault,
        permissions=perms,
        required_scope="context:obsidian:read",
        dry_run=dry_run,
    )
    if vault_dir is not None:
        obs_scan = index_and_query_notes(
            vault_dir,
            queries=obsidian_queries or [],
            target_chapter=resolved_target,
            mode=mode,
            max_body_reads=8,
        )
        wna, wna_bytes, wna_red = _parse_wna_future_safe(vault_dir, resolved_target, mode=mode)
        scanned_files += obs_scan["scanned_files"]
        bytes_read += obs_scan["bytes_read"] + wna_bytes
        redacted_future_lines += obs_scan["redacted_future_lines"] + obs_scan["redacted_future_paths"] + wna_red
        obsidian_info = {
            "scanned_notes": obs_scan["scanned_files"],
            "body_reads": obs_scan["body_reads"],
            "redacted_future_paths": obs_scan["redacted_future_paths"],
            "notes": obs_scan["notes"],
            "webnovel_assistant": wna,
        }

    # Draft report is only read if previous chapter is unpromoted and still a draft, labeled clearly as UNCONFIRMED_DRAFT.
    unconfirmed_draft_note = ""
    if prev_ch >= 1 and all_chapters.get(prev_ch, (None, ""))[1] == "drafts":
        draft_report = project_root / "drafts" / f"{all_chapters[prev_ch][0].stem}_report.md"
        if draft_report.is_file():
            reject_symlink_path(draft_report, base_dir=project_root)
            raw_r = read_text_strict(draft_report)
            bytes_read += len(raw_r.encode("utf-8"))
            clean_r, red = filter_future_lines(raw_r, resolved_target)
            redacted_future_lines += red
            unconfirmed_draft_note = _truncate(clean_r, 800)

    if index_dirty:
        _save_incremental_index(index_cache_path, index_data, dry_run=dry_run)

    has_std = any(p.is_file() for p in (setting_path, ledger_path, summaries_path))
    ctx_mode = "standard_memory" if has_std else ("cold_start_prose_only" if all_chapters else "fresh_project_no_context")
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # Quarantine unstructured spoiler-cue raw text across ALL context sources in strict write mode!
    unstructured_risks: list[dict[str, Any]] = []
    if mode == "write":
        setting_excerpt, r_set = quarantine_unstructured_future_risks(setting_excerpt, "memory/setting.md")
        unstructured_risks.extend(r_set)
        clean_led, r_led = quarantine_unstructured_future_risks(ledger_info.get("character_status", ""), "memory/ledger.md")
        ledger_info["character_status"] = clean_led
        unstructured_risks.extend(r_led)
        clean_cd: list[str] = []
        for idx_cd, cl in enumerate(ledger_info.get("cooldown_lines", [])):
            c_txt, r_cd = quarantine_unstructured_future_risks(cl, f"ledger:cooldown:{idx_cd}")
            if c_txt:
                clean_cd.append(c_txt)
            unstructured_risks.extend(r_cd)
        ledger_info["cooldown_lines"] = clean_cd
        clean_fs_alerts: list[dict[str, Any]] = []
        for fa in ledger_info.get("foreshadowing_alerts", []):
            fa_copy = dict(fa)
            c_cont, r_fc = quarantine_unstructured_future_risks(str(fa_copy.get("content") or ""), f"ledger:fs:{fa_copy.get('id')}")
            fa_copy["content"] = c_cont
            c_win, r_fw = quarantine_unstructured_future_risks(str(fa_copy.get("window") or ""), f"ledger:fs_win:{fa_copy.get('id')}")
            fa_copy["window"] = c_win
            unstructured_risks.extend(r_fc + r_fw)
            clean_fs_alerts.append(fa_copy)
        ledger_info["foreshadowing_alerts"] = clean_fs_alerts
        if prev_anchor:
            clean_anc_t, r_at = quarantine_unstructured_future_risks(prev_anchor.get("title", ""), "prev_anchor_title")
            prev_anchor["title"] = clean_anc_t
            clean_anc, r_anc = quarantine_unstructured_future_risks(prev_anchor.get("tail_text", ""), "prev_anchor")
            prev_anchor["tail_text"] = clean_anc
            clean_lp, _ = quarantine_unstructured_future_risks(prev_anchor.get("last_paragraph", ""), "prev_anchor_last")
            prev_anchor["last_paragraph"] = clean_lp
            unstructured_risks.extend(r_at + r_anc)
        for rs in recent_summaries:
            clean_sh, r_sh = quarantine_unstructured_future_risks(rs.get("header", ""), f"summaries_hdr:ch{rs.get('chapter')}")
            rs["header"] = clean_sh
            clean_sb, r_sb = quarantine_unstructured_future_risks(rs.get("body", ""), f"summaries:ch{rs.get('chapter')}")
            rs["body"] = clean_sb
            clean_hn, r_hn = quarantine_unstructured_future_risks(rs.get("hook_note", ""), f"summaries_hook:ch{rs.get('chapter')}")
            rs["hook_note"] = clean_hn
            unstructured_risks.extend(r_sh + r_sb + r_hn)
        if unconfirmed_draft_note:
            unconfirmed_draft_note, r_ud = quarantine_unstructured_future_risks(unconfirmed_draft_note, "unconfirmed_prev_draft_note")
            unstructured_risks.extend(r_ud)
        if obsidian_info:
            for n in obsidian_info.get("notes", []):
                clean_ex, r_ox = quarantine_unstructured_future_risks(str(n.get("excerpt") or ""), f"obsidian:{n.get('file')}")
                n["excerpt"] = clean_ex
                unstructured_risks.extend(r_ox)
            wna = obsidian_info.get("webnovel_assistant")
            if isinstance(wna, dict):
                for fa in wna.get("foreshadowing_alerts", []):
                    fa["title"], r1 = quarantine_unstructured_future_risks(str(fa.get("title") or ""), "wna:fs_title")
                    fa["description"], r2 = quarantine_unstructured_future_risks(str(fa.get("description") or ""), "wna:fs_desc")
                    unstructured_risks.extend(r1 + r2)
                for tn in wna.get("timeline_nodes", []):
                    tn["title"], r3 = quarantine_unstructured_future_risks(str(tn.get("title") or ""), "wna:tl_title")
                    unstructured_risks.extend(r3)
        redacted_future_lines += sum(1 for rk in unstructured_risks if rk.get("quarantined"))

    packet: dict[str, Any] = {
        "schema_version": "2.3.0",
        "project_ref": anonymize_label(str(project_root)),
        "context_mode": mode,
        "memory_mode": ctx_mode,
        "target_chapter": resolved_target,
        "conceive_count": count,
        "target_range": f"第 {resolved_target} 章" if count == 1 else f"第 {resolved_target}–{resolved_target + count - 1} 章",
        "prev_anchor": prev_anchor,
        "recent_summaries": recent_summaries,
        "recent_hooks": recent_hooks,
        "unconfirmed_prev_draft_note": unconfirmed_draft_note,
        "setting_excerpt": setting_excerpt,
        "ledger": ledger_info,
        "outline_window": outline_window,
        "obsidian_references": obsidian_info,
        "unstructured_future_risk_hints": unstructured_risks,
        "telemetry": {
            "scanned_files": scanned_files,
            "bytes_read": bytes_read,
            "elapsed_ms": elapsed_ms,
            "redacted_future_lines": redacted_future_lines,
            "budget_chars": budget_chars,
            "cache_outside_skill_dir": True,
        },
    }
    # P0.5: Hide latest chapter & total chapter count metadata in strict write mode!
    if mode == "conceive":
        packet["latest_detected_chapter"] = latest_ch
        packet["chapter_files_count"] = len(all_chapters)
    md_rendered = render_context_markdown(packet)
    packet["telemetry"]["rendered_chars"] = len(md_rendered)
    packet["telemetry"]["budget_exceeded"] = len(md_rendered) > budget_chars
    return packet


def render_context_markdown(packet: dict[str, Any]) -> str:
    tel = packet["telemetry"]
    if packet.get("context_mode") == "conceive" and "chapter_files_count" in packet:
        meta_line = f"- **模式**：`{packet['memory_mode']}` | `context_mode={packet['context_mode']}` | 已扫描章节：`{packet['chapter_files_count']}` | 最新章：`{packet['latest_detected_chapter']}`"
    else:
        meta_line = f"- **模式**：`{packet['memory_mode']}` | `context_mode={packet.get('context_mode', 'write')}`（write 模式已隐藏最新章号与章节总数）"
    lines: list[str] = [
        f"# 上下文采集包：{packet['target_range']}",
        "",
        meta_line,
        f"- **计量**：扫描 `{tel['scanned_files']}` 文件 / 读取 `{tel['bytes_read']}` 字节 / 耗时 `{tel['elapsed_ms']}ms` / 已过滤未来事实 `{tel['redacted_future_lines']}` 行",
        "",
        "## 1. 上章断章锚点",
    ]
    anc = packet.get("prev_anchor")
    if anc:
        lines.append(f"- 来源：`{anc['rel_path']}` · {anc['title']} ({anc['ending_morphology']})")
        lines.append("```text")
        lines.append(anc["tail_text"])
        lines.append("```")
    else:
        lines.append("（无上一章锚点）")

    lines.append("")
    lines.append("## 2. 近期摘要")
    for e in packet.get("recent_summaries", []):
        lines.append(f"### {e['header']}")
        lines.append(e["body"])
    if not packet.get("recent_summaries"):
        lines.append("（暂无摘要）")

    if packet.get("unconfirmed_prev_draft_note"):
        lines.append("")
        lines.append("## 2.5 上章未确认草稿增量（仅参考，非 Canon）")
        lines.append(packet["unconfirmed_prev_draft_note"])

    if packet.get("recent_hooks"):
        lines.append("")
        lines.append("## 3. 近 3 章断章形态")
        for h in packet["recent_hooks"]:
            lines.append(f"- 第 {h['chapter']} 章：{h['morphology']}")

    lines.append("")
    lines.append("## 4. 伏笔预警与重复风险提示")
    for a in packet["ledger"].get("foreshadowing_alerts", []):
        lines.append(f"- **[{a['id']}]** {a['planted']} → {a['urgency']}：{a['content']}")
    if packet["ledger"].get("cooldown_lines"):
        lines.append("**高辨识度意象重复风险提示（非强制创新）**：")
        lines.extend(packet["ledger"]["cooldown_lines"])

    if packet.get("outline_window"):
        lines.append("")
        lines.append("## 5. 卷纲窗口")
        for hit in packet["outline_window"]:
            lines.append(f"### `{hit['file']}`")
            lines.append(hit["excerpt"])

    if packet.get("setting_excerpt"):
        lines.append("")
        lines.append("## 6. 核心设定（已过滤未来事实）")
        lines.append(packet["setting_excerpt"])

    if packet["ledger"].get("character_status"):
        lines.append("")
        lines.append("## 7. 角色实时状态")
        lines.append(packet["ledger"]["character_status"])

    obs = packet.get("obsidian_references")
    if obs:
        lines.append("")
        lines.append(f"## 8. Obsidian 授权只读摘录（扫描 {obs['scanned_notes']}，精读 {obs['body_reads']}）")
        for n in obs.get("notes", []):
            lines.append(f"### `{n['file']}`")
            lines.append(n["excerpt"])
        wna = obs.get("webnovel_assistant")
        if wna:
            for fa in wna.get("foreshadowing_alerts", []):
                lines.append(f"- [伏笔] {fa['title']} {fa['target_label']}：{fa['description']}")
            for tn in wna.get("timeline_nodes", []):
                lines.append(f"- [时间线] {tn['time']} {tn['title']}")

    if packet.get("unstructured_future_risk_hints"):
        lines.append("")
        lines.append("## 9. 已隔离的未结构化未来风险记录（REVIEW_REQUIRED，原文已移除）")
        for rk in packet["unstructured_future_risk_hints"][:10]:
            lines.append(f"- [{rk['source']}:L{rk['line']}] 线索词 `{rk['cue']}` | hash=`{rk.get('content_sha256_prefix', '')}` | quarantined=`{rk.get('quarantined', True)}`")

    return "\n".join(lines).rstrip() + "\n"


def write_context_output(
    out_arg: str,
    project_root: Path,
    content: str,
    *,
    permissions: PermissionSet | None = None,
    allow_canon_write: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Write context output strictly inside project_root/drafts/ by default.

    v0.2.3 security: permissions MUST be explicitly passed (None raises ScopeDeniedError!).
    """
    if permissions is None:
        raise ScopeDeniedError("draft:write", "explicit PermissionSet is required (permissions=None never auto-grants)")
    perms = permissions
    base_root = project_root.resolve()
    drafts_dir = ensure_within_base(base_root / "drafts", base_root, reject_symlinks=True)
    raw = Path(out_arg)
    target = raw if raw.is_absolute() else (base_root / raw)
    assert_not_state_dir(target, base_root)

    if allow_canon_write:
        perms.require("project:memory:write", "writing context outside drafts/ requires project:memory:write")
        safe_target = ensure_within_base(target, base_root, reject_symlinks=True)
        if safe_target.exists() and not force:
            raise FileExistsError(f"refusing to overwrite existing file without --force: {safe_target.name}")
        return atomic_write_text(safe_target, content, base_dir=base_root, backup=True, dry_run=dry_run)

    perms.require("draft:write", "writing context output inside drafts/ requires draft:write")
    safe_target = ensure_within_base(target, drafts_dir, reject_symlinks=True)
    assert_not_state_dir(safe_target, base_root)
    if safe_target.exists() and not force:
        raise FileExistsError(f"refusing to overwrite existing draft/report/packet file without --force: {safe_target.name}")
    return atomic_write_text(safe_target, content, base_dir=drafts_dir, backup=True, dry_run=dry_run)
