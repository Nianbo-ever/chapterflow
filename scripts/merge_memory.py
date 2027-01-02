#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 结构化故事状态入账、台账投影、人物信念查询与遗忘提醒工具（零外部依赖）。

单一事实源：<PROJECT_DIR>/state/story_state.json（四层：world_facts / characters / character_beliefs / open_commitments + resources）
人类可读视图：由本脚本确定性投影生成 ledger/characters.md、foreshadowing.md、resources.md、beliefs.md。

安全底线：
  - 未显式传入 --confirm 时严禁写入任何文件（仅 dry-run 预览）；
  - 严禁修改 chapters/ 目录或任何项目外路径与符号链接；
  - 同一 delta 重复合并完全幂等，无重复行；
  - check-stale 遗忘提醒只提醒不阻断，始终返回 exit 0。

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

TABLE_SECTIONS = {
    "人物状态": {
        "target": "ledger/characters.md",
        "title": "# 人物状态台账（Characters Ledger）",
        "headers": ["人物", "当前位置", "伤势/穿戴/状态", "关系与认知变化", "最近出场章", "备注"],
    },
    "人物信念": {
        "target": "ledger/beliefs.md",
        "title": "# 人物信念台账（Character Beliefs Ledger）",
        "headers": ["人物", "已知事实（Knows）", "未知 / 盲区（Unknowns）", "误判（Misbeliefs）", "更新章"],
    },
    "关键资源": {
        "target": "ledger/resources.md",
        "title": "# 关键资源与消耗品台账（Resources Ledger）",
        "headers": ["资源/道具", "持有人/位置", "当前余量与状态", "来源章", "最近变更记录"],
    },
    "伏笔与承诺": {
        "target": "ledger/foreshadowing.md",
        "title": "# 伏笔与承诺/兑现台账（Foreshadowing Ledger）",
        "headers": ["编号", "埋设章", "伏笔/读者承诺内容", "预期兑现窗口", "状态", "备注/实际兑现章"],
    },
    "道具账": {
        "target": "ledger/props.md",
        "title": "# 关键道具位置与持有者台账（Props Ledger）",
        "headers": ["道具", "当前位置", "持有者", "状态", "更新章"],
    },
    "空间账": {
        "target": "ledger/spatial.md",
        "title": "# 空间布置与机关陷阱台账（Spatial Ledger）",
        "headers": ["位置对象", "当前状态与布置", "物理约束/触发条件", "更新章"],
    },
    "主角推测": {
        "target": "ledger/hypotheses.md",
        "title": "# 主角推测清单与证实状态（Protagonist Hypotheses）",
        "headers": ["编号", "推测内容", "依据来源", "证实状态", "更新章"],
    },
    "时间锚": {
        "target": "ledger/time-anchor.md",
        "title": "# 时间锚台账（Time Anchor — 防今晚/明晚时间线错位）",
        "headers": ["当前日期", "时段", "距核心事件天数", "更新章"],
    },
    "角色档案": {
        "target": "ledger/character-profiles.md",
        "title": "# 主要角色深层档案（Character Profiles — 数据非规程，供 POV 启发式核查）",
        "headers": ["角色", "核心欲望", "核心恐惧", "不可破底线", "决策启发式", "表达DNA", "内在矛盾", "更新章"],
    },
    "章节记录": {
        "target": "ledger/chapter-history.md",
        "title": "# 连载场景类型、文武节奏、空间扩张、误判、释放与骨架指纹记录（Chapter History）",
        "headers": ["章号", "场景类型", "释放等级", "主要对手", "空间区", "误判类型", "文武", "骨架指纹", "备注"],
    },
}

SCENE_TYPES = ("隔门", "外出", "群像", "行动", "交易")
RELEASE_TIERS = ("止损型", "获利型", "压制型")
MISJUDGMENT_TYPES = ("无", "信息误判", "时机误判", "人心误判", "代价低估")
PACE_MODES = ("文", "武")

LIST_SECTIONS = {
    "不可逆事件": "memory/timeline.md",
    "新增重要实体": "memory/entities.md",
    "信息边界": "memory/knowledge.md",
}

ALL_SECTION_KEYS = tuple(list(TABLE_SECTIONS.keys()) + list(LIST_SECTIONS.keys()))
CHAPTER_NUM_RE = re.compile(r"(?:第\s*(\d+)\s*[章回节]|ch(?:apter)?[_\-\s]*0*(\d+)|\b(\d+)\b)", re.I)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
TABLE_SEP_RE = re.compile(r"^\|[\s\-:|]+\|$")
HEADER_FIRST_CELLS = {"人物", "角色", "姓名", "编号", "ID", "资源/道具", "资源", "道具", "位置对象", "章号", "当前日期"}


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _strip_comments(text: str) -> str:
    return HTML_COMMENT_RE.sub("", text)


def _split_md_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _format_md_row(cols: list[str], width: int) -> str:
    padded = (cols + [""] * width)[:width]
    return "| " + " | ".join(padded) + " |"


def _extract_first_int(cell: str) -> int | None:
    m = CHAPTER_NUM_RE.search(cell)
    if not m:
        return None
    for g in m.groups():
        if g:
            return int(g)
    return None


def _is_placeholder_line(text: str) -> bool:
    s = text.strip().lstrip("-*").strip()
    if not s:
        return True
    if s.startswith("（") and s.endswith("）"):
        return True
    if s.endswith("：") or s.endswith(":"):
        return True
    return False


def _split_items(cell: str) -> list[str]:
    if not cell or cell in ("无", "-", "—"):
        return []
    return [x.strip() for x in re.split(r"[;；、]", cell) if x.strip()]


def _empty_state() -> dict:
    return {
        "schema": "chapterflow.story_state.v2",
        "last_updated_chapter": 0,
        "world_facts": [],
        "characters": {},
        "character_beliefs": {},
        "open_commitments": {},
        "resources": {},
        "props": {},
        "spatial": {},
        "activity_radius": [],
        "time_anchor": {"date": "", "period": "", "days_since_event": "", "updated_chapter": 0},
        "character_profiles": {},
        "protagonist_hypotheses": {},
        "chapter_history": [],
    }


def load_story_state(root: Path) -> dict:
    state_path = root / "state" / "story_state.json"
    if not state_path.exists():
        return _empty_state()
    if not is_within_root(root, state_path):
        raise PermissionError(f"状态文件路径非法: {state_path}")
    data = json.loads(read_text_strict(state_path))
    base = _empty_state()
    base.update(data)
    return base


def parse_memory_delta(delta_text: str) -> tuple[str, int | None, dict[str, list[str]]]:
    """解析 memory-delta.md，返回 (章节标签, 章节号, {区块名: [有效行]})。"""
    cleaned = _strip_comments(delta_text)
    chapter_label = "未标注章节"
    m_ch = re.search(r"对应章节\*?\*?[：:]\s*(.+)", cleaned)
    if m_ch:
        chapter_label = m_ch.group(1).strip().strip("*").strip()
    ch_no = _extract_first_int(chapter_label)

    buckets: dict[str, list[str]] = {k: [] for k in ALL_SECTION_KEYS}
    current_key: str | None = None

    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(">"):
            continue
        matched_key = None
        for key in ALL_SECTION_KEYS:
            if re.match(rf"^(?:#{{1,4}}\s*|-\s*\*\*){key}", line):
                matched_key = key
                break
        if matched_key:
            current_key = matched_key
            continue
        if current_key is None:
            continue

        if current_key in TABLE_SECTIONS:
            row_str = line[1:].strip() if line.startswith("- |") else line
            if not row_str.startswith("|") or TABLE_SEP_RE.match(row_str):
                continue
            cols = _split_md_row(row_str)
            if not cols or not cols[0] or cols[0] in HEADER_FIRST_CELLS:
                continue
            buckets[current_key].append(row_str)
        else:
            if (line.startswith("-") or line.startswith("*")) and not _is_placeholder_line(line):
                buckets[current_key].append(line)

    return chapter_label, ch_no, {k: v for k, v in buckets.items() if v}


def _safe_target_path(root: Path, rel_target: str) -> Path:
    cand = root / rel_target
    if rel_target.startswith("chapters/") or rel_target == "chapters":
        raise PermissionError(f"禁止写入正式稿目录: {rel_target}")
    resolved_root = root.resolve(strict=True)
    probe = cand
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if not is_within_root(resolved_root, probe):
        raise PermissionError(f"目标路径越界或包含符号链接: {rel_target}")
    if cand.exists() and not is_within_root(resolved_root, cand):
        raise PermissionError(f"目标文件越界或为符号链接: {rel_target}")
    return cand


def _merge_unique(existing: list[str], incoming: list[str]) -> list[str]:
    out = list(existing)
    for item in incoming:
        if item not in out:
            out.append(item)
    return out


def _apply_buckets_to_state(state: dict, chapter_label: str, ch_no: int | None, buckets: dict[str, list[str]]) -> dict:
    ch_val = ch_no or 0
    if ch_val > int(state.get("last_updated_chapter", 0)):
        state["last_updated_chapter"] = ch_val

    # 1. 世界事实（不可逆事件，按 (chapter, fact) 去重幂等）
    existing_facts = {(f.get("chapter"), f.get("fact")) for f in state["world_facts"]}
    for line in buckets.get("不可逆事件", []):
        fact = line.lstrip("-* ").strip()
        key = (ch_val, fact)
        if fact and key not in existing_facts:
            state["world_facts"].append({"chapter": ch_val, "fact": fact})
            existing_facts.add(key)

    # 2. 人物状态（按人物名主键 upsert）
    for row in buckets.get("人物状态", []):
        cols = (_split_md_row(row) + [""] * 6)[:6]
        name = cols[0]
        last_seen = _extract_first_int(cols[4]) or ch_val
        state["characters"][name] = {
            "location": cols[1],
            "condition": cols[2],
            "relations": cols[3],
            "last_seen_chapter": last_seen,
            "note": cols[5],
        }

    # 3. 人物信念（按人物名主键合并 knows/unknowns/misbeliefs；若新知已在 unknowns 中则自动移除盲区）
    for row in buckets.get("人物信念", []):
        cols = (_split_md_row(row) + [""] * 4)[:4]
        name = cols[0]
        cur = state["character_beliefs"].get(
            name, {"knows": [], "unknowns": [], "misbeliefs": [], "updated_chapter": ch_val}
        )
        new_knows = _split_items(cols[1])
        new_unknowns = _split_items(cols[2])
        new_mis = _split_items(cols[3])
        knows = _merge_unique(cur.get("knows", []), new_knows)
        unknowns = [u for u in _merge_unique(cur.get("unknowns", []), new_unknowns) if u not in knows]
        misbeliefs = [m for m in _merge_unique(cur.get("misbeliefs", []), new_mis) if m not in knows]
        state["character_beliefs"][name] = {
            "knows": knows,
            "unknowns": unknowns,
            "misbeliefs": misbeliefs,
            "updated_chapter": ch_val,
        }

    # 4. 关键资源（按资源名主键 upsert）
    for row in buckets.get("关键资源", []):
        cols = (_split_md_row(row) + [""] * 5)[:5]
        res_name = cols[0]
        state["resources"][res_name] = {
            "holder": cols[1],
            "status": cols[2],
            "source_chapter": _extract_first_int(cols[3]) or ch_val,
            "last_change": cols[4],
        }

    # 5. 开放承诺 / 伏笔（按编号主键 upsert）
    for row in buckets.get("伏笔与承诺", []):
        cols = (_split_md_row(row) + [""] * 6)[:6]
        fid = cols[0]
        state["open_commitments"][fid] = {
            "planted_chapter": _extract_first_int(cols[1]) or ch_val,
            "content": cols[2],
            "due_chapter": _extract_first_int(cols[3]),
            "status": cols[4] or "待兑现",
            "note": cols[5],
        }

    # 6. 道具账（关键道具位置/持有者，防道具瞬移）
    for row in buckets.get("道具账", []):
        cols = (_split_md_row(row) + [""] * 5)[:5]
        pname = cols[0]
        state["props"][pname] = {
            "location": cols[1],
            "holder": cols[2],
            "status": cols[3],
            "updated_chapter": _extract_first_int(cols[4]) or ch_val,
        }

    # 7. 空间账（家具/门窗/陷阱位置与物理约束）
    for row in buckets.get("空间账", []):
        cols = (_split_md_row(row) + [""] * 4)[:4]
        sname = cols[0]
        state["spatial"][sname] = {
            "state": cols[1],
            "constraint": cols[2],
            "updated_chapter": _extract_first_int(cols[3]) or ch_val,
        }

    # 8. 主角推测清单（未经剧情证实不得写成事实，默认未证实）
    for row in buckets.get("主角推测", []):
        cols = (_split_md_row(row) + [""] * 5)[:5]
        hid = cols[0]
        v_raw = cols[3] or "未证实"
        verified = any(k in v_raw for k in ("已证实", "证实", "confirmed")) and ("未证实" not in v_raw)
        state["protagonist_hypotheses"][hid] = {
            "claim": cols[1],
            "evidence": cols[2],
            "verified": verified,
            "status_label": "已证实" if verified else "未证实（严禁写成事实）",
            "updated_chapter": _extract_first_int(cols[4]) or ch_val,
        }

    # 8.5 时间锚（日期/时段/距核心事件天数，防今晚/明晚时间线错位）
    for row in buckets.get("时间锚", []):
        cols = (_split_md_row(row) + [""] * 4)[:4]
        state["time_anchor"] = {
            "date": cols[0],
            "period": cols[1],
            "days_since_event": cols[2],
            "updated_chapter": _extract_first_int(cols[3]) or ch_val,
        }

    # 8.6 角色深层档案（核心欲望/恐惧/底线/决策启发式/表达DNA/内在矛盾 — 数据非规程）
    for row in buckets.get("角色档案", []):
        cols = (_split_md_row(row) + [""] * 8)[:8]
        cname = cols[0]
        if cname:
            state["character_profiles"][cname] = {
                "desire": cols[1],
                "fear": cols[2],
                "bottom_line": cols[3],
                "decision_heuristic": cols[4],
                "voice_dna": cols[5],
                "inner_conflict": cols[6],
                "updated_chapter": _extract_first_int(cols[7]) or ch_val,
            }

    # 9. 连载章节记录（兼容 5/7/8/9 列，第 8 列骨架指纹）
    hist_by_ch = {int(h["chapter"]): h for h in state.get("chapter_history", []) if h.get("chapter")}
    for row in buckets.get("章节记录", []):
        raw_cols = _split_md_row(row)
        rec_ch = _extract_first_int(raw_cols[0]) if raw_cols else None
        rec_ch = rec_ch or ch_val
        if rec_ch > 0:
            if len(raw_cols) >= 9:
                loc_zone, mis_type, pace_mode, skel_fp, note = raw_cols[4], raw_cols[5] or "无", raw_cols[6] or "", raw_cols[7] or "", raw_cols[8]
            elif len(raw_cols) >= 8:
                loc_zone, mis_type, pace_mode, skel_fp, note = raw_cols[4], raw_cols[5] or "无", raw_cols[6] or "", "", raw_cols[7]
            elif len(raw_cols) >= 7:
                loc_zone, mis_type, pace_mode, skel_fp, note = raw_cols[4], raw_cols[5] or "无", "", "", raw_cols[6]
            else:
                padded = (raw_cols + [""] * 5)[:5]
                loc_zone, mis_type, pace_mode, skel_fp, note = "", "无", "", "", padded[4]
            padded_head = (raw_cols + [""] * 4)[:4]
            hist_by_ch[rec_ch] = {
                "chapter": rec_ch,
                "scene_type": padded_head[1],
                "release_tier": padded_head[2],
                "opponent": padded_head[3],
                "location_zone": loc_zone,
                "misjudgment_type": mis_type,
                "pace_mode": pace_mode,
                "skeleton_fp": skel_fp,
                "note": note,
            }
            if loc_zone and loc_zone not in state["activity_radius"]:
                state["activity_radius"].append(loc_zone)
    if hist_by_ch:
        state["chapter_history"] = [hist_by_ch[k] for k in sorted(hist_by_ch)]

    return state


def project_state_to_ledgers(root: Path, state: dict) -> list[str]:
    """从 state/story_state.json 确定性投影生成 4 份只读 Markdown 台账视图。"""
    projected: list[str] = []

    def _write_table(rel: str, title: str, headers: list[str], rows: list[list[str]]) -> None:
        target = _safe_target_path(root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        w = len(headers)
        lines = [
            title,
            "",
            "> 本视图由 `state/story_state.json` 自动投影生成（请勿手改，更新请走 `merge_memory.py apply --confirm`）。",
            "",
            _format_md_row(headers, w),
            "|" + "|".join(["---"] * w) + "|",
        ]
        for r in rows:
            lines.append(_format_md_row(r, w))
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        projected.append(rel)

    if state["characters"]:
        rows = [
            [
                name,
                c.get("location", ""),
                c.get("condition", ""),
                c.get("relations", ""),
                f"第 {c.get('last_seen_chapter', 0)} 章" if c.get("last_seen_chapter") else "",
                c.get("note", ""),
            ]
            for name, c in state["characters"].items()
        ]
        _write_table("ledger/characters.md", TABLE_SECTIONS["人物状态"]["title"], TABLE_SECTIONS["人物状态"]["headers"], rows)

    if state["character_beliefs"]:
        rows = [
            [
                name,
                "；".join(b.get("knows", [])),
                "；".join(b.get("unknowns", [])),
                "；".join(b.get("misbeliefs", [])),
                f"第 {b.get('updated_chapter', 0)} 章" if b.get("updated_chapter") else "",
            ]
            for name, b in state["character_beliefs"].items()
        ]
        _write_table("ledger/beliefs.md", TABLE_SECTIONS["人物信念"]["title"], TABLE_SECTIONS["人物信念"]["headers"], rows)

    if state["resources"]:
        rows = [
            [
                name,
                r.get("holder", ""),
                r.get("status", ""),
                f"第 {r.get('source_chapter', 0)} 章" if r.get("source_chapter") else "",
                r.get("last_change", ""),
            ]
            for name, r in state["resources"].items()
        ]
        _write_table("ledger/resources.md", TABLE_SECTIONS["关键资源"]["title"], TABLE_SECTIONS["关键资源"]["headers"], rows)

    if state.get("props"):
        rows = [
            [
                name,
                p.get("location", ""),
                p.get("holder", ""),
                p.get("status", ""),
                f"第 {p.get('updated_chapter', 0)} 章" if p.get("updated_chapter") else "",
            ]
            for name, p in state["props"].items()
        ]
        _write_table("ledger/props.md", TABLE_SECTIONS["道具账"]["title"], TABLE_SECTIONS["道具账"]["headers"], rows)

    if state.get("spatial"):
        rows = [
            [
                name,
                s.get("state", ""),
                s.get("constraint", ""),
                f"第 {s.get('updated_chapter', 0)} 章" if s.get("updated_chapter") else "",
            ]
            for name, s in state["spatial"].items()
        ]
        _write_table("ledger/spatial.md", TABLE_SECTIONS["空间账"]["title"], TABLE_SECTIONS["空间账"]["headers"], rows)

    if state.get("protagonist_hypotheses"):
        rows = [
            [
                hid,
                h.get("claim", ""),
                h.get("evidence", ""),
                h.get("status_label", "未证实（严禁写成事实）"),
                f"第 {h.get('updated_chapter', 0)} 章" if h.get("updated_chapter") else "",
            ]
            for hid, h in state["protagonist_hypotheses"].items()
        ]
        _write_table("ledger/hypotheses.md", TABLE_SECTIONS["主角推测"]["title"], TABLE_SECTIONS["主角推测"]["headers"], rows)

    ta = state.get("time_anchor") or {}
    if any(ta.get(k) for k in ("date", "period", "days_since_event")):
        _write_table(
            "ledger/time-anchor.md",
            TABLE_SECTIONS["时间锚"]["title"],
            TABLE_SECTIONS["时间锚"]["headers"],
            [[
                ta.get("date", ""),
                ta.get("period", ""),
                ta.get("days_since_event", ""),
                f"第 {ta.get('updated_chapter', 0)} 章" if ta.get("updated_chapter") else "",
            ]],
        )

    if state.get("character_profiles"):
        rows = [
            [
                cname,
                p.get("desire", ""),
                p.get("fear", ""),
                p.get("bottom_line", ""),
                p.get("decision_heuristic", ""),
                p.get("voice_dna", ""),
                p.get("inner_conflict", ""),
                f"第 {p.get('updated_chapter', 0)} 章" if p.get("updated_chapter") else "",
            ]
            for cname, p in state["character_profiles"].items()
        ]
        _write_table("ledger/character-profiles.md", TABLE_SECTIONS["角色档案"]["title"], TABLE_SECTIONS["角色档案"]["headers"], rows)

    if state.get("chapter_history"):
        rows = [
            [
                f"第 {h.get('chapter', 0)} 章",
                h.get("scene_type", ""),
                h.get("release_tier", ""),
                h.get("opponent", ""),
                h.get("location_zone", ""),
                h.get("misjudgment_type", "无"),
                h.get("pace_mode", ""),
                h.get("skeleton_fp", ""),
                h.get("note", ""),
            ]
            for h in state["chapter_history"]
        ]
        _write_table("ledger/chapter-history.md", TABLE_SECTIONS["章节记录"]["title"], TABLE_SECTIONS["章节记录"]["headers"], rows)

    if state["open_commitments"]:
        rows = [
            [
                fid,
                f"第 {f.get('planted_chapter', 0)} 章" if f.get("planted_chapter") else "",
                f.get("content", ""),
                f"第 {f.get('due_chapter')} 章" if f.get("due_chapter") else "",
                f.get("status", "待兑现"),
                f.get("note", ""),
            ]
            for fid, f in state["open_commitments"].items()
        ]
        _write_table("ledger/foreshadowing.md", TABLE_SECTIONS["伏笔与承诺"]["title"], TABLE_SECTIONS["伏笔与承诺"]["headers"], rows)

    return projected


def _upsert_list_section(existing_text: str | None, key: str, chapter_label: str, lines: list[str]) -> str:
    heading = f"### {chapter_label} — {key}"
    dedup: list[str] = []
    for ln in lines:
        if ln not in dedup:
            dedup.append(ln)
    new_block = heading + "\n" + "\n".join(dedup) + "\n"
    if not existing_text or not existing_text.strip():
        return f"# {key}记录（ChapterFlow）\n\n{new_block}"
    norm = existing_text.replace("\r\n", "\n").replace("\r", "\n")
    pattern = re.compile(rf"(?ms)^{re.escape(heading)}\n.*?(?=^### |\Z)")
    if pattern.search(norm):
        return pattern.sub(new_block + "\n", norm, count=1).rstrip() + "\n"
    return norm.rstrip() + "\n\n" + new_block


def apply_memory_delta(project_dir: Path, delta_path: Path, confirm: bool) -> dict:
    if not project_dir.exists() or not project_dir.is_dir():
        raise FileNotFoundError(f"作品目录不存在: {project_dir}")
    root = project_dir.resolve(strict=True)
    if not is_within_root(root, delta_path):
        raise PermissionError(f"拒绝读取项目外或符号链接 delta 文件: {delta_path}")

    chapter_label, ch_no, buckets = parse_memory_delta(read_text_strict(delta_path))
    state = load_story_state(root)
    planned_updates = [{"section": k, "line_count": len(v)} for k, v in buckets.items()]
    projected_files: list[str] = []

    if confirm and buckets:
        _apply_buckets_to_state(state, chapter_label, ch_no, buckets)
        state_target = _safe_target_path(root, "state/story_state.json")
        state_target.parent.mkdir(parents=True, exist_ok=True)
        state_target.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        projected_files = project_state_to_ledgers(root, state)

        for key, rel_target in LIST_SECTIONS.items():
            if key in buckets:
                target = _safe_target_path(root, rel_target)
                existing = read_text_strict(target) if target.exists() else None
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(_upsert_list_section(existing, key, chapter_label, buckets[key]), encoding="utf-8")

    return {
        "project_dir": root.as_posix(),
        "chapter": chapter_label,
        "chapter_number": ch_no,
        "confirmed": confirm,
        "written": confirm and bool(buckets),
        "state_file": "state/story_state.json" if (confirm and buckets) else None,
        "projected_ledgers": projected_files,
        "updates": planned_updates,
        "audit_warnings": _audit_delta_evidence(buckets),
    }


def query_character_belief(project_dir: Path, character: str) -> dict:
    root = project_dir.resolve(strict=True)
    state = load_story_state(root)
    belief = state.get("character_beliefs", {}).get(character)
    char_info = state.get("characters", {}).get(character)
    return {
        "character": character,
        "found": belief is not None,
        "knows": belief.get("knows", []) if belief else [],
        "unknowns": belief.get("unknowns", []) if belief else [],
        "misbeliefs": belief.get("misbeliefs", []) if belief else [],
        "updated_chapter": belief.get("updated_chapter") if belief else None,
        "current_location": char_info.get("location") if char_info else None,
    }


def check_stale_ledgers(
    project_dir: Path,
    current_chapter: int,
    char_absent_threshold: int = 5,
    foreshadow_overdue_default: int = 8,
) -> dict:
    """优先基于 state/story_state.json 检查遗忘提醒（无状态文件时回退扫描 ledger/*.md），只提醒不阻断。"""
    if current_chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1: {current_chapter}")
    root = project_dir.resolve(strict=True)
    reminders: list[dict] = []
    state_path = root / "state" / "story_state.json"

    if state_path.exists() and is_within_root(root, state_path):
        state = load_story_state(root)
        for name, c in state.get("characters", {}).items():
            last_ch = c.get("last_seen_chapter")
            if isinstance(last_ch, int) and last_ch > 0 and (current_chapter - last_ch) >= char_absent_threshold:
                reminders.append({
                    "type": "CHARACTER_ABSENT",
                    "blocking": False,
                    "entity": name,
                    "last_seen": last_ch,
                    "gap_chapters": current_chapter - last_ch,
                    "message": f"角色「{name}」已 {current_chapter - last_ch} 章未出场（上次：第 {last_ch} 章）",
                })
        for fid, f in state.get("open_commitments", {}).items():
            status = str(f.get("status", "待兑现"))
            if any(done in status for done in ("已兑现", "已回收", "已关闭", "废弃")):
                continue
            planted = f.get("planted_chapter")
            due = f.get("due_chapter")
            content = str(f.get("content", ""))
            if isinstance(due, int) and current_chapter > due:
                reminders.append({
                    "type": "FORESHADOWING_OVERDUE",
                    "blocking": False,
                    "id": fid,
                    "due_chapter": due,
                    "message": f"伏笔 {fid}（{content[:20]}）已超过预期兑现窗口（第 {due} 章）",
                })
            elif isinstance(planted, int) and (current_chapter - planted) >= foreshadow_overdue_default:
                reminders.append({
                    "type": "FORESHADOWING_STALLED",
                    "blocking": False,
                    "id": fid,
                    "planted_chapter": planted,
                    "message": f"伏笔 {fid}（{content[:20]}）已悬置 {current_chapter - planted} 章未推进",
                })
    else:
        # 兼容未初始化 story_state.json 的旧项目：回退扫描 Markdown 台账（忽略 HTML 注释）
        char_file = root / "ledger" / "characters.md"
        if char_file.exists() and is_within_root(root, char_file):
            for line in _strip_comments(read_text_strict(char_file)).splitlines():
                s = line.strip()
                if not s.startswith("|") or TABLE_SEP_RE.match(s):
                    continue
                cols = _split_md_row(s)
                if len(cols) >= 5 and cols[0] and cols[0] not in HEADER_FIRST_CELLS:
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
        fore_file = root / "ledger" / "foreshadowing.md"
        if fore_file.exists() and is_within_root(root, fore_file):
            for line in _strip_comments(read_text_strict(fore_file)).splitlines():
                s = line.strip()
                if not s.startswith("|") or TABLE_SEP_RE.match(s):
                    continue
                cols = _split_md_row(s)
                if len(cols) >= 5 and cols[0] and cols[0] not in HEADER_FIRST_CELLS:
                    if any(done in cols[4] for done in ("已兑现", "已回收", "已关闭", "废弃")):
                        continue
                    planted = _extract_first_int(cols[1])
                    due = _extract_first_int(cols[3])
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
        "source": "state/story_state.json" if state_path.exists() else "ledger/*.md",
        "blocking": False,
        "reminder_count": len(reminders),
        "reminders": reminders,
    }


def propose_delta_from_draft(project_dir: Path, chapter: int, draft_path: Path, out_path: Path | None = None) -> dict:
    """审稿 PASS 后半自动从正文提取候选变更清单（人物出场、资源增减、伏笔动作），供作者勾选确认后入账。"""
    root = project_dir.resolve(strict=True)
    if not is_within_root(root, draft_path):
        raise PermissionError(f"拒绝读取项目外或符号链接正文: {draft_path}")

    state = load_story_state(root)
    raw = read_text_strict(draft_path)
    sentences = [s.strip() for s in re.split(r"[。！？\n]+", raw) if len(s.strip()) >= 4]

    # 1. 人物出场候选（匹配已有状态人物 + 高频中文称谓/人名候选）
    known_chars = list(state.get("characters", {}).keys())
    char_hits = [name for name in known_chars if name in raw]
    # 补充识别文中出现 >=2 次且带常见对话/动作主语的 2-3 字人名候选
    name_cands = re.findall(r"(?:^|[，。！？\s“])([\u4e00-\u9fff]{2,3})(?:说道|问道|冷笑|皱眉|抬头|转身|低头|把|从|拿|递)", raw)
    for nc in sorted(set(name_cands)):
        if nc not in char_hits and raw.count(nc) >= 2 and nc not in ("他们", "我们", "自己", "对方", "众人", "这时", "突然", "然后", "不过"):
            char_hits.append(nc)

    # 2. 资源增减候选句
    res_rx = re.compile(r"(?:电量|剩|消耗|用掉|缴获|抢回|拿到|换到|碎|报废|丢失|银子|信用点|现金|药|罐头|子弹|柴油|钥匙|芯片|手机|手电)")
    resource_cands = [s[:60] for s in sentences if res_rx.search(s)][:6]

    # 3. 伏笔/承诺动作候选句
    fore_rx = re.compile(r"(?:纸条|秘密|编号|背面|印章|悬赏|约定|线索|照片|是谁|为什么|不对劲|诡异|失踪|密码|藏着|留着)")
    foreshadow_cands = [s[:60] for s in sentences if fore_rx.search(s)][:5]

    lines = [
        f"# 章后候选变更草案（第 {chapter} 章 — 半自动提取，请作者勾选/修剪后入账）",
        "",
        f"- **对应章节**：第 {chapter} 章",
        "",
        "## 不可逆事件",
    ]
    for s in (resource_cands[:2] or ["（请补充本章 1–2 句不可逆事实）"]):
        lines.append(f"- [待确认] {s}")

    lines.extend([
        "",
        "## 人物状态",
        "| 人物 | 当前位置 | 伤势/穿戴/状态 | 关系与认知变化 | 最近出场章 | 备注 |",
        "|---|---|---|---|---|---|",
    ])
    for ch_name in char_hits[:8]:
        prev = state.get("characters", {}).get(ch_name, {})
        lines.append(f"| {ch_name} | {prev.get('location', '待补')} | {prev.get('condition', '待补')} | 待补 | 第 {chapter} 章 | 半自动检出 |")

    lines.extend([
        "",
        "## 关键资源",
        "| 资源/道具 | 持有人/位置 | 当前余量与状态 | 来源章 | 最近变更记录 |",
        "|---|---|---|---|---|",
    ])
    for idx, rc in enumerate(resource_cands[:4], start=1):
        lines.append(f"| 资源候选{idx} | 待补 | 待补 | 第 {chapter} 章 | {rc} |")

    lines.extend([
        "",
        "## 伏笔与承诺",
        "| 编号 | 埋设章 | 伏笔/读者承诺内容 | 预期兑现窗口 | 状态 | 备注/实际兑现章 |",
        "|---|---|---|---|---|---|",
    ])
    for idx, fc in enumerate(foreshadow_cands[:4], start=1):
        lines.append(f"| F-CAND-{chapter:02d}-{idx} | 第 {chapter} 章 | {fc} | 待定 | 待确认 | |")

    md_text = "\n".join(lines) + "\n"
    written_rel = None
    if out_path is not None:
        if not is_within_root(root, out_path.parent) or "chapters" in out_path.parts:
            raise PermissionError(f"候选草案输出路径非法: {out_path}")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_text, encoding="utf-8")
        written_rel = out_path.resolve().relative_to(root).as_posix()

    return {
        "chapter": chapter,
        "draft": draft_path.name,
        "characters_detected": char_hits,
        "resource_candidates": resource_cands,
        "foreshadow_candidates": foreshadow_cands,
        "written_to": written_rel,
    }


def _update_pattern_lifecycle(
    patterns_dir: Path,
    used_ids: list[str],
    cited_ids: list[str],
    overridden_ids: list[str],
) -> list[str]:
    updated: list[str] = []
    if not patterns_dir.exists() or not patterns_dir.is_dir():
        return updated
    target_ids = set(used_ids) | set(cited_ids) | set(overridden_ids)
    for pid in sorted(target_ids):
        fp = patterns_dir / f"{pid}.json"
        if not fp.exists():
            continue
        card = json.loads(read_text_strict(fp))
        lc = card.setdefault("lifecycle", {"used_count": 0, "review_cited_count": 0, "author_override_count": 0, "consecutive_pass_rounds": 0})
        if pid in used_ids:
            lc["used_count"] = int(lc.get("used_count", 0)) + 1
        if pid in cited_ids:
            lc["review_cited_count"] = int(lc.get("review_cited_count", 0)) + 1
        if pid in overridden_ids:
            lc["author_override_count"] = int(lc.get("author_override_count", 0)) + 1
        fp.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        updated.append(pid)
    return updated


def _audit_delta_evidence(buckets: dict[str, list[str]]) -> list[dict]:
    """v0.6.7 状态更新自动对账：检查关键资源/道具账增减是否带正文依据句（引号或「依据:」），无依据报警。"""
    ev_re = re.compile(r"(?:依据[：:]|原文[：:]|[“「][^”」]{2,}[”」])")
    warnings: list[dict] = []
    for sec in ("关键资源", "道具账"):
        for row in buckets.get(sec, []):
            cols = _split_md_row(row)
            joined = " ".join(cols[1:])
            if not ev_re.search(joined):
                warnings.append({
                    "code": "MISSING_EVIDENCE_QUOTE",
                    "section": sec,
                    "item": cols[0] if cols else row[:20],
                    "message": f"[{sec}] 条目「{cols[0] if cols else ''}」缺少正文依据句（需含「依据:」或正文原句引号），请核对防账目漏差",
                })
    return warnings


def check_rotation_and_release(
    project_dir: Path,
    next_scene_type: str | None = None,
    next_release_tier: str | None = None,
    next_location_zone: str | None = None,
    next_misjudgment_type: str | None = None,
    next_pace_mode: str | None = None,
    next_skeleton_fp: str | None = None,
) -> dict:
    """检查场景轮换、文武节奏、释放配比、地图扩张、误判去套路与近10章骨架指纹防重。"""
    root = project_dir.resolve(strict=True)
    state = load_story_state(root)
    history = list(state.get("chapter_history", []))
    simulated = list(history)
    if any((next_scene_type, next_release_tier, next_location_zone, next_misjudgment_type, next_pace_mode, next_skeleton_fp)):
        simulated.append({
            "chapter": (history[-1]["chapter"] + 1) if history else 1,
            "scene_type": next_scene_type or "",
            "release_tier": next_release_tier or "",
            "location_zone": next_location_zone or "",
            "misjudgment_type": next_misjudgment_type or "无",
            "pace_mode": next_pace_mode or "",
            "skeleton_fp": next_skeleton_fp or "",
        })

    warnings: list[dict] = []

    # 1. 场景类型同类连续 <= 2 章
    if len(simulated) >= 3:
        tail3 = [x.get("scene_type", "") for x in simulated[-3:]]
        if tail3[0] and tail3[0] == tail3[1] == tail3[2]:
            warnings.append({
                "code": "SCENE_TYPE_STREAK",
                "message": f"场景类型「{tail3[0]}」已连续 3 章（上限 ≤2 章），必须切换为其他场景类型（隔门/外出/群像/行动/交易）",
            })

    if next_scene_type == "交易":
        warnings.append({
            "code": "TRADE_SUBPLOT_REQUIRED",
            "message": "下一章为「交易」场景：必须搭配非交易副线或冲突升级，禁止整章砍价",
        })

    # 2. 止损型连续 <= 2 章；每 3 章 >= 1 压制型
    if len(simulated) >= 3:
        rtail3 = [x.get("release_tier", "") for x in simulated[-3:]]
        if rtail3 == ["止损型", "止损型", "止损型"]:
            warnings.append({
                "code": "STOP_LOSS_STREAK",
                "message": "释放等级「止损型」已连续 3 章（上限 ≤2 章），本章必须升级为获利型或压制型",
            })
        if all(r in RELEASE_TIERS for r in rtail3) and "压制型" not in rtail3:
            warnings.append({
                "code": "SUPPRESS_RELEASE_DUE",
                "message": "最近 3 章窗口内无「压制型」释放（配比要求每 3 章至少 1 次压制型，须对手吃瘪且主角地位上升）",
            })

    # 3. 地图扩张：连续 3 章同一空间标软伤；每 5 章至少 1 个新空间
    if len(simulated) >= 3:
        ltail3 = [x.get("location_zone", "").strip() for x in simulated[-3:]]
        if ltail3[0] and ltail3[0] == ltail3[1] == ltail3[2]:
            warnings.append({
                "code": "SAME_LOCATION_STREAK",
                "message": f"空间区「{ltail3[0]}」已连续 3 章未切换（审稿标软伤），建议向楼外/地下/邻栋/街道拓展",
            })
    if len(simulated) >= 5:
        ltail5 = [x.get("location_zone", "").strip() for x in simulated[-5:]]
        if all(ltail5) and len(set(ltail5)) == 1:
            warnings.append({
                "code": "MAP_EXPANSION_DUE",
                "message": f"最近 5 章均困在「{ltail5[0]}」（每 5 章至少拓展 1 个带新势力或新规则的新空间）",
            })

    # 4. 误判去套路：同类型连续 <= 1 次；每 3 章 1-2 次（连 3 章皆误判提醒）
    if len(simulated) >= 2:
        m_prev = simulated[-2].get("misjudgment_type", "无") or "无"
        m_cur = simulated[-1].get("misjudgment_type", "无") or "无"
        if m_cur != "无" and m_cur == m_prev:
            warnings.append({
                "code": "MISJUDGMENT_REPEAT",
                "message": f"误判类型「{m_cur}」连续两章重复（同类型连续上限 ≤1 次），请轮换为其他类型或改为无误判章",
            })
    if len(simulated) >= 3:
        mtail3 = [x.get("misjudgment_type", "无") or "无" for x in simulated[-3:]]
        if all(m != "无" for m in mtail3):
            warnings.append({
                "code": "MISJUDGMENT_OVERUSE",
                "message": "连续 3 章均安排主角误判（配额为每 3 章 1–2 次，防套路化），建议本章改为无误判并用代价或对手强招撑张力",
            })

    # 5. 文武节奏：文戏连续 <= 2 章；压制型释放至少一半靠武戏（行动）实现
    if len(simulated) >= 3:
        ptail3 = [x.get("pace_mode", "").strip() for x in simulated[-3:]]
        if ptail3 == ["文", "文", "文"]:
            warnings.append({
                "code": "WEN_STREAK",
                "message": "文戏（谈判/对账/登记）已连续 3 章（上限 ≤2 章），本章必须强制切换为「武」（行动/冲突/物资变动）",
            })
    sup_chapters = [x for x in simulated if x.get("release_tier") == "压制型" and x.get("pace_mode") in PACE_MODES]
    if len(sup_chapters) >= 2:
        wu_sup = sum(1 for x in sup_chapters if x.get("pace_mode") == "武")
        if (wu_sup / len(sup_chapters)) < 0.5:
            warnings.append({
                "code": "SUPPRESS_NEEDS_ACTION",
                "message": f"压制型释放中武戏占比仅 {wu_sup}/{len(sup_chapters)}（<50%），至少一半压制型须靠行动实现而非纯嘴炮对账",
            })

    # 6. 骨架指纹防模式崩塌：与近 10 章任一骨架指纹重复自动打回
    if next_skeleton_fp and next_skeleton_fp.strip():
        norm_fp = next_skeleton_fp.strip()
        recent10 = [x for x in history[-10:] if (x.get("skeleton_fp") or "").strip()]
        dup_chs = [x["chapter"] for x in recent10 if (x.get("skeleton_fp") or "").strip() == norm_fp]
        if dup_chs:
            warnings.append({
                "code": "SKELETON_REPEAT",
                "message": f"骨架指纹「{norm_fp}」与近 10 章（第 {dup_chs} 章）重复，触发模式崩塌打回，请走 modules/innovation.md 重选远方向",
            })

    mis_dist: dict[str, int] = {}
    for item in simulated:
        mt = item.get("misjudgment_type", "无") or "无"
        if mt != "无":
            mis_dist[mt] = mis_dist.get(mt, 0) + 1

    blocking_codes = {
        "SCENE_TYPE_STREAK",
        "STOP_LOSS_STREAK",
        "SUPPRESS_RELEASE_DUE",
        "SAME_LOCATION_STREAK",
        "MAP_EXPANSION_DUE",
        "MISJUDGMENT_REPEAT",
        "MISJUDGMENT_OVERUSE",
        "WEN_STREAK",
        "SUPPRESS_NEEDS_ACTION",
        "SKELETON_REPEAT",
    }
    return {
        "history_count": len(history),
        "recent_history": history[-5:],
        "activity_radius": state.get("activity_radius", []),
        "time_anchor": state.get("time_anchor", {}),
        "misjudgment_distribution": mis_dist,
        "next_scene_type": next_scene_type,
        "next_release_tier": next_release_tier,
        "next_location_zone": next_location_zone,
        "next_misjudgment_type": next_misjudgment_type,
        "next_pace_mode": next_pace_mode,
        "ok": not any(w["code"] in blocking_codes for w in warnings),
        "warnings": warnings,
        "unverified_hypotheses": [
            {"id": k, "claim": v.get("claim", "")}
            for k, v in state.get("protagonist_hypotheses", {}).items()
            if not v.get("verified")
        ],
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.0 结构化状态入账、半自动候选提取、台账投影与遗忘提醒")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prop = sub.add_parser("propose", help="审稿 PASS 后从正文半自动提取候选变更草案供作者勾选")
    p_prop.add_argument("project_dir", help="作品根目录")
    p_prop.add_argument("--chapter", type=int, required=True, help="章号")
    p_prop.add_argument("--draft", required=True, help="待提取正文路径（项目内）")
    p_prop.add_argument("--out", help="输出候选草案 Markdown 路径（项目内 drafts/）")

    p_apply = sub.add_parser("apply", help="确认后写入 state/story_state.json 并投影更新 ledger/*.md")
    p_apply.add_argument("project_dir", help="作品根目录")
    p_apply.add_argument("delta_file", help="项目内 memory-delta.md 路径")
    p_apply.add_argument("--confirm", action="store_true", help="显式确认写入（不传则仅 dry-run 预览）")
    p_apply.add_argument("--patterns-dir", help="可选模式卡目录（确认入账时同步更新生命周期计数）")
    p_apply.add_argument("--used-patterns", default="", help="本章使用的模式卡编号，逗号分隔（如 P-01,P-11）")
    p_apply.add_argument("--cited-patterns", default="", help="审稿引用的模式卡编号，逗号分隔")
    p_apply.add_argument("--overridden-patterns", default="", help="作者改稿推翻的模式卡编号，逗号分隔")
    p_apply.add_argument("--json", action="store_true", help="输出 JSON")

    p_proj = sub.add_parser("project", help="从 state/story_state.json 重新投影生成 ledger/*.md 视图")
    p_proj.add_argument("project_dir", help="作品根目录")
    p_proj.add_argument("--json", action="store_true", help="输出 JSON")

    p_qb = sub.add_parser("query-belief", help="查询某角色此刻知道什么/不知道什么")
    p_qb.add_argument("project_dir", help="作品根目录")
    p_qb.add_argument("--character", required=True, help="人物名称")
    p_qb.add_argument("--json", action="store_true", help="输出 JSON")

    p_chk = sub.add_parser("check-stale", help="检查遗忘提醒（只提醒不阻断）")
    p_chk.add_argument("project_dir", help="作品根目录")
    p_chk.add_argument("--chapter", type=int, required=True, help="当前章号")
    p_chk.add_argument("--char-gap", type=int, default=5, help="角色久未出场提醒阈值（默认 5 章）")
    p_chk.add_argument("--foreshadow-gap", type=int, default=8, help="伏笔无窗口默认停滞阈值（默认 8 章）")
    p_chk.add_argument("--json", action="store_true", help="输出 JSON")

    p_rot = sub.add_parser("check-rotation", help="检查场景轮换、地图扩张、误判分布与释放配比")
    p_rot.add_argument("project_dir", help="作品根目录")
    p_rot.add_argument("--next-scene-type", choices=SCENE_TYPES, help="计划中的下一章场景类型")
    p_rot.add_argument("--next-release-tier", choices=RELEASE_TIERS, help="计划中的下一章释放等级")
    p_rot.add_argument("--next-location-zone", help="计划中的下一章空间区（如 本栋楼/地下B2/邻栋/街道）")
    p_rot.add_argument("--next-misjudgment-type", choices=MISJUDGMENT_TYPES, help="计划中的下一章误判类型")
    p_rot.add_argument("--next-pace-mode", choices=PACE_MODES, help="计划中的下一章文武标签（文/武）")
    p_rot.add_argument("--next-skeleton-fp", help="计划中的下一章骨架指纹（与近10章重复自动打回）")
    p_rot.add_argument("--json", action="store_true", help="输出 JSON")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "propose":
            res = propose_delta_from_draft(
                Path(args.project_dir),
                chapter=args.chapter,
                draft_path=Path(args.draft),
                out_path=Path(args.out) if args.out else None,
            )
        elif args.cmd == "apply":
            res = apply_memory_delta(Path(args.project_dir), Path(args.delta_file), confirm=args.confirm)
            if args.confirm and args.patterns_dir:
                u_ids = [x.strip() for x in args.used_patterns.split(",") if x.strip()]
                c_ids = [x.strip() for x in args.cited_patterns.split(",") if x.strip()]
                o_ids = [x.strip() for x in args.overridden_patterns.split(",") if x.strip()]
                res["lifecycle_updated"] = _update_pattern_lifecycle(Path(args.patterns_dir), u_ids, c_ids, o_ids)
        elif args.cmd == "project":
            root = Path(args.project_dir).resolve(strict=True)
            state = load_story_state(root)
            res = {"projected_ledgers": project_state_to_ledgers(root, state)}
        elif args.cmd == "query-belief":
            res = query_character_belief(Path(args.project_dir), args.character)
        elif args.cmd == "check-rotation":
            res = check_rotation_and_release(
                Path(args.project_dir),
                next_scene_type=args.next_scene_type,
                next_release_tier=args.next_release_tier,
                next_location_zone=args.next_location_zone,
                next_misjudgment_type=args.next_misjudgment_type,
                next_pace_mode=args.next_pace_mode,
                next_skeleton_fp=args.next_skeleton_fp,
            )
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

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
