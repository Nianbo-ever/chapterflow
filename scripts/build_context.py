#!/usr/bin/env python3
"""ChapterFlow 上下文自动采集与连续性摘要脚本 (v2).

扫描作品目录，自动兼容标准 `memory/`、`novel_memory/`、无记忆库冷启动（分章文件或单文件全本合集 `正文.md`/`全本.txt`），
提取供“联系上下文自动构思章节（Conceive）”与“出章闭环（Write-Flow）”使用的轻量化上下文包，避免全量读入撑爆窗口。

核心采集内容：
1. 自动识别最新章号与目标构思章号（严格屏蔽 >= target_chapter 的未来章节，防止回溯构思剧透）
2. 上一章断章原文锚点（优先取上一章正文末尾 220–380 字，回退到 summaries.md 锚点）
3. 最近 K 章摘要（有 summaries.md / novel_memory 读摘要；冷启动无摘要时自动抓取近 3 章首/中/尾关键快照）
4. 近 3 章断章形态参考（字数 + 对话/叙述/问句/面板定格特征，防连续多章钩子雷同）
5. 核心设定、专有名词锁定与人物声纹（有则截取精要，防超长）
6. 角色实时状态、近 3 章意象冷却表与**伏笔账龄预警**（支持阿拉伯数字与中文数字窗口，自动标出到期/逾期伏笔）
7. 对应目标章与后续窗口的卷纲/大纲片段（来自 outline/，支持中文与阿拉伯数字章节区间匹配）
8. 可选：本地 Obsidian 笔记库（`.obsidian/` 自动识别或 `--obsidian-vault` 指定）按需只读摘录（钩子/断章库与设定/人物/灵感参考，自动剥离双链与隐藏注释）

用法：
  python <SKILL_DIR>/scripts/build_context.py <作品根目录>
  python <SKILL_DIR>/scripts/build_context.py D:/novels/my-book --chapter 12 --count 3
  python <SKILL_DIR>/scripts/build_context.py . --obsidian-vault D:/Obsidian/Writing --obsidian-query "钩子,赛博"
  python <SKILL_DIR>/scripts/build_context.py . --out drafts/ch12_context.md
  python <SKILL_DIR>/scripts/build_context.py . --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

CHAPTER_NUM_PATTERNS = [
    re.compile(r"第\s*(\d+)\s*章"),
    re.compile(r"(?:^|[_\-\s/\\])(?:ch|chap|chapter|c)[_\-\s]*0*(\d+)(?:\D|$)", re.IGNORECASE),
    re.compile(r"^0*(\d+)(?:[_\-\s.]|$)"),
]

CN_NUM_CLASS = r"零〇一二两三四五六七八九十百千"
CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
CN_CHAPTER_RE = re.compile(rf"第\s*([{CN_NUM_CLASS}]+)\s*章")
RANGE_RE = re.compile(
    rf"第\s*(\d+|[{CN_NUM_CLASS}]+)\s*(?:章)?\s*[-–—~～至到]\s*(?:第\s*)?(\d+|[{CN_NUM_CLASS}]+)\s*章"
)
MONOLITHIC_HEADING_RE = re.compile(
    rf"(?m)^(?:#{{1,3}}\s*)?(第\s*(?:\d+|[{CN_NUM_CLASS}]+)\s*章(?:[\s　:：·\-—、][^\n。！？]{{0,36}})?)\s*$"
)

SKIP_SUFFIX_RE = re.compile(
    r"(?:_brief|_report|_context|_outline|_arc|_plan|_notes?)$",
    re.IGNORECASE,
)
TEXT_EXTS = {".md", ".txt"}

OBSIDIAN_HOOK_KEYWORDS = (
    "钩子", "断章", "卡点", "悬念", "开篇", "黄金三章", "爽点", "反转", "留存", "hook", "cliffhanger",
)
OBSIDIAN_MATERIAL_KEYWORDS = (
    "设定", "世界观", "人物", "角色", "声纹", "伏笔", "大纲", "卷纲", "细纲", "桥段", "灵感", "金句", "技法", "节奏", "吐槽",
)
OBSIDIAN_SKIP_DIRS = {".obsidian", ".trash", ".git", ".agents", "node_modules", "__pycache__"}
OBSIDIAN_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
OBSIDIAN_COMMENT_RE = re.compile(r"%%.*?%%", re.DOTALL)
OBSIDIAN_EMBED_RE = re.compile(r"!\[\[[^\]]+\]\]")
OBSIDIAN_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|([^\]]+))?\]\]")
OBSIDIAN_HIGHLIGHT_RE = re.compile(r"==([^=\n]+)==")
OBSIDIAN_CALLOUT_RE = re.compile(r"(?m)^\s*>\s*\[![a-zA-Z0-9_-]+\][+-]?\s*")
OBSIDIAN_INLINE_TAG_RE = re.compile(r"(?<!\S)#([^\s#.,;:!?，。；：！？()（）\[\]{}<>\"'`]+)")


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def chinese_to_int(text: str) -> int | None:
    if not text:
        return None
    if text.isdigit():
        return int(text)
    total = 0
    num = 0
    for ch in text:
        if ch in CN_DIGITS:
            num = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if num == 0:
                num = 1
            total += num * unit
            num = 0
        else:
            return None
    return total + num


def extract_chapter_num(text: str) -> int | None:
    for pat in CHAPTER_NUM_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
    m_cn = CN_CHAPTER_RE.search(text)
    if m_cn:
        return chinese_to_int(m_cn.group(1))
    return None


def parse_chapter_range(text: str) -> tuple[int, int] | None:
    """解析 '第3-5章' / '第十到十二章' / '第8章'，返回 (lo, hi)。"""
    m = RANGE_RE.search(text)
    if m:
        lo = chinese_to_int(m.group(1))
        hi = chinese_to_int(m.group(2))
        if lo is not None and hi is not None:
            return (min(lo, hi), max(lo, hi))
    single = extract_chapter_num(text)
    if single is not None:
        return (single, single)
    nums = [int(x) for x in re.findall(r"\d+", text)]
    if nums:
        return (min(nums), max(nums))
    return None


def safe_read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="gb18030", errors="replace")
    except OSError:
        return ""


def truncate_text(text: str, max_chars: int) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "\n...（已按轻量化窗口截断）"


def is_chapter_prose_file(path: Path) -> bool:
    if not path.is_file() or path.suffix.lower() not in TEXT_EXTS:
        return False
    if SKIP_SUFFIX_RE.search(path.stem):
        return False
    return extract_chapter_num(path.stem) is not None


def discover_chapter_files(root: Path) -> dict[int, tuple[Path, str]]:
    """按优先级 chapters/ > drafts/ > 根目录 收集一章一文件的正文。"""
    found: dict[int, tuple[Path, str]] = {}
    search_sources = [
        ("chapters", root / "chapters"),
        ("drafts", root / "drafts"),
        ("root", root),
    ]
    for source_label, directory in search_sources:
        if not directory.is_dir():
            continue
        entries = sorted(directory.iterdir(), key=lambda p: p.name.lower())
        for entry in entries:
            if not is_chapter_prose_file(entry):
                continue
            num = extract_chapter_num(entry.stem)
            if num is None:
                continue
            if num not in found:
                found[num] = (entry, source_label)
            else:
                prev_path, prev_src = found[num]
                if prev_src == source_label and entry.stat().st_mtime > prev_path.stat().st_mtime:
                    found[num] = (entry, source_label)
    return dict(sorted(found.items()))


def discover_monolithic_chapters(root: Path) -> tuple[dict[int, tuple[str, str, str]], str | None]:
    """兼容单文件全本/多章合集（如 正文.md / 全本.txt），按章节标题自动切分。"""
    candidates: list[Path] = []
    for folder in (root, root / "chapters"):
        if not folder.is_dir():
            continue
        for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if not entry.is_file() or entry.suffix.lower() not in TEXT_EXTS:
                continue
            if SKIP_SUFFIX_RE.search(entry.stem):
                continue
            if entry.name.lower() in {"readme.md", "setting.md", "ledger.md", "summaries.md"}:
                continue
            candidates.append(entry)

    best_map: dict[int, tuple[str, str, str]] = {}
    best_rel: str | None = None
    for fpath in candidates:
        text = safe_read(fpath)
        matches = list(MONOLITHIC_HEADING_RE.finditer(text))
        if len(matches) < 2:
            continue
        parsed: dict[int, tuple[str, str, str]] = {}
        rel = fpath.relative_to(root).as_posix()
        for idx, m in enumerate(matches):
            heading = m.group(1).strip()
            ch_num = extract_chapter_num(heading)
            if ch_num is None:
                continue
            start = m.end()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            body = text[start:end].strip()
            if body:
                parsed[ch_num] = (heading, f"# {heading}\n\n{body}\n", rel)
        if len(parsed) > len(best_map):
            best_map = parsed
            best_rel = rel

    return dict(sorted(best_map.items())), best_rel


def extract_prose_paragraphs(text: str) -> tuple[str, list[str]]:
    """返回 (标题, 正文段落列表)，自动跳过 HTML 注释与空行。"""
    cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    lines = [line.strip() for line in cleaned.splitlines()]
    title = ""
    paras: list[str] = []
    for line in lines:
        if not line:
            continue
        if not title and line.startswith("#"):
            title = line.lstrip("#").strip()
            continue
        if line.startswith("#") or line.startswith("---"):
            continue
        paras.append(line)
    return title, paras


def classify_ending_morphology(last_para: str) -> str:
    if not last_para:
        return "未知"
    tags: list[str] = []
    n = len(last_para)
    tags.append(f"{n}字")
    if re.search(r"^[【\[].+[】\]]$", last_para):
        tags.append("面板/系统/消息定格")
    elif re.search(r'[”」"]$', last_para):
        tags.append("对话收尾")
    else:
        tags.append("叙述/画面收尾")
    if last_para.endswith(("？", "?”", "？”", "？」")):
        tags.append("反问钩")
    elif last_para.endswith(("！", "!”", "！”", "！」")):
        tags.append("强感叹")
    elif n <= 25:
        tags.append("短句重击")
    return " / ".join(tags)


def extract_tail_anchor_from_text(
    text: str,
    fallback_title: str,
    rel_path: str,
    source_type: str,
    min_chars: int = 220,
    max_chars: int = 380,
) -> dict[str, Any]:
    title, paras = extract_prose_paragraphs(text)
    selected: list[str] = []
    total = 0
    for para in reversed(paras):
        selected.append(para)
        total += len(para)
        if total >= min_chars and len(selected) >= 3:
            break
        if total >= max_chars:
            break
    selected.reverse()
    tail_text = "\n".join(selected)
    if len(tail_text) > max_chars + 120:
        tail_text = "……" + tail_text[-(max_chars + 120):]
    last_para = paras[-1] if paras else ""
    return {
        "title": title or fallback_title,
        "rel_path": rel_path,
        "source_type": source_type,
        "tail_text": tail_text,
        "last_paragraph": last_para,
        "last_para_len": len(last_para),
        "ending_morphology": classify_ending_morphology(last_para),
    }


def extract_cold_snapshot_from_text(
    text: str,
    fallback_title: str,
    max_head: int = 160,
    max_mid: int = 160,
    max_tail: int = 200,
) -> dict[str, str]:
    title, paras = extract_prose_paragraphs(text)
    head_parts: list[str] = []
    h_len = 0
    for p in paras:
        head_parts.append(p)
        h_len += len(p)
        if h_len >= max_head:
            break

    # 中段关键采样（从 35%-65% 优先取带对话或关键动作的段落，避免遗漏中段新角色/核心物件）
    mid_excerpt = ""
    if len(paras) >= 6:
        lo = int(len(paras) * 0.35)
        hi = max(lo + 1, int(len(paras) * 0.65))
        mid_pool = paras[lo:hi]
        picked = [p for p in mid_pool if ("“" in p or "「" in p or "？" in p or "！" in p)]
        if not picked:
            picked = mid_pool
        mid_parts: list[str] = []
        m_len = 0
        for p in picked:
            mid_parts.append(p)
            m_len += len(p)
            if m_len >= max_mid:
                break
        mid_excerpt = truncate_text(" ".join(mid_parts), max_mid)

    tail_parts: list[str] = []
    t_len = 0
    for p in reversed(paras):
        tail_parts.append(p)
        t_len += len(p)
        if t_len >= max_tail:
            break
    tail_parts.reverse()
    last_para = paras[-1] if paras else ""
    return {
        "title": title or fallback_title,
        "head": truncate_text(" ".join(head_parts), max_head),
        "mid": mid_excerpt,
        "tail": truncate_text(" ".join(tail_parts), max_tail),
        "ending_morphology": classify_ending_morphology(last_para),
    }


def parse_summaries_md(path: Path) -> dict[str, Any]:
    text = safe_read(path)
    if not text.strip():
        return {"anchor_block": "", "all_entries": [], "max_chapter": None}

    anchor_block = ""
    anchor_match = re.search(
        r"##\s*上一章断章原文锚点[^\n]*\n(.*?)(?=\n---|\n##\s|$)",
        text,
        flags=re.DOTALL,
    )
    if anchor_match:
        raw_anchor = anchor_match.group(1).strip()
        if "（每章定稿后粘贴末尾" not in raw_anchor and "{第 0 章" not in raw_anchor:
            anchor_block = raw_anchor

    chapter_blocks = list(re.finditer(r"(?m)^###\s+(.+)$", text))
    entries: list[dict[str, Any]] = []
    for idx, match in enumerate(chapter_blocks):
        header = match.group(1).strip()
        start = match.end()
        end = chapter_blocks[idx + 1].start() if idx + 1 < len(chapter_blocks) else len(text)
        body = text[start:end].strip()
        if "{章节标题}" in header or "{2 句客观事件总结}" in body:
            continue
        num = extract_chapter_num(header)
        if num is None:
            continue
        hook_m = re.search(r"章末卡点\*{0,2}[：:]\s*(.+)", body)
        entries.append({
            "chapter": num,
            "header": header,
            "body": body,
            "hook_note": hook_m.group(1).strip() if hook_m else "",
        })

    entries.sort(key=lambda item: item["chapter"])
    max_chapter = entries[-1]["chapter"] if entries else None
    return {
        "anchor_block": anchor_block,
        "all_entries": entries,
        "max_chapter": max_chapter,
    }


def parse_ledger_md(path: Path, target_chapter: int) -> dict[str, Any]:
    text = safe_read(path)
    if not text.strip():
        return {"character_status": "", "foreshadowing_alerts": [], "cooldown_lines": []}

    alerts: list[dict[str, Any]] = []
    cooldown_lines: list[str] = []
    status_lines: list[str] = []
    section = "other"

    for line in text.splitlines():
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
            if "{健康/" not in s and "{主角名}" not in s:
                status_lines.append(line)
        elif section == "foreshadow":
            if not s.startswith("|"):
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) < 5:
                continue
            if cols[0] in ("编号", "---") or set(cols[0]) <= {"-", ":"}:
                continue
            if "{具体物件" in s:
                continue

            fid, planted_str, content, level, status = cols[:5]
            window = cols[5] if len(cols) >= 6 else ""
            if "已回收" in status or "完结" in status or "作废" in status:
                continue

            planted_ch = extract_chapter_num(planted_str)
            # 若回溯构思早期章节，跳过埋设在目标章之后的伏笔
            if planted_ch is not None and planted_ch >= target_chapter:
                continue
            age = (target_chapter - planted_ch) if planted_ch is not None else None

            win_range = parse_chapter_range(window) if window else None
            urgency = "常规挂账"
            if win_range is not None:
                win_start, win_end = win_range
                if target_chapter > win_end:
                    urgency = f"已逾期（预期 {window}，建议尽快推进或回收）"
                elif win_start <= target_chapter <= win_end:
                    urgency = f"正处回收窗口（预期 {window}，本章优先兑现或推进一步）"
                elif target_chapter == win_start - 1:
                    urgency = f"临近窗口（预期 {window}，可顺手铺垫）"
            elif age is not None:
                if "当章" in level and age >= 1:
                    urgency = f"当章伏笔未清（已挂 {age} 章，需核查补救）"
                elif ("跨章" in level or "阳谋" in level) and age >= 5:
                    urgency = f"跨章账龄偏长（已挂 {age} 章，建议尽快推进/引爆）"
                elif age >= 12:
                    urgency = f"长线暗线沉睡 {age} 章（可顺手补 1 块拼图防遗忘）"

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
            if s.startswith("- ") and "{无}" not in s:
                cooldown_lines.append(s)

    char_status = "\n".join(status_lines).strip()
    if not char_status and not alerts and not cooldown_lines:
        char_status = truncate_text(text, 1600)
    else:
        char_status = truncate_text(char_status, 1400)

    return {
        "character_status": char_status,
        "foreshadowing_alerts": alerts,
        "cooldown_lines": cooldown_lines,
    }


def extract_outline_window(root: Path, target_chapter: int, count: int) -> list[dict[str, str]]:
    """从 outline/ 提取与目标章及随后窗口相关的段落（支持中文与阿拉伯数字章节区间）。"""
    outline_dir = root / "outline"
    if not outline_dir.is_dir():
        return []

    target_range = set(range(max(1, target_chapter - 1), target_chapter + count + 2))
    hits: list[dict[str, str]] = []

    files = sorted(
        [p for p in outline_dir.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_EXTS],
        key=lambda p: p.name.lower(),
    )
    split_re = re.compile(rf"(?m)(?=^#{{1,4}}\s+|^第\s*(?:\d+|[{CN_NUM_CLASS}]+)\s*章)")
    for fpath in files:
        text = safe_read(fpath)
        if not text.strip():
            continue
        sections = split_re.split(text)
        matched_chunks: list[str] = []
        for sec in sections:
            sec_s = sec.strip()
            if not sec_s:
                continue
            first_line = sec_s.splitlines()[0]
            rng = parse_chapter_range(first_line)
            if rng is not None:
                lo, hi = rng
                if any(lo <= c <= hi for c in target_range):
                    matched_chunks.append(truncate_text(sec_s, 650))

        if matched_chunks:
            hits.append({
                "file": fpath.relative_to(root).as_posix(),
                "mode": "matched_window",
                "excerpt": "\n\n".join(matched_chunks[:6]),
            })
        elif len(files) <= 2 and len(text) <= 2500:
            hits.append({
                "file": fpath.relative_to(root).as_posix(),
                "mode": "compact_full",
                "excerpt": truncate_text(text, 1600),
            })

    return hits


def collect_auxiliary_memory(root: Path) -> list[dict[str, str]]:
    """兼容 novel_memory/（如 text-humanizer）与 bible/ 等已有记忆目录。"""
    aux: list[dict[str, str]] = []
    for folder_name in ("novel_memory", "bible", "state"):
        folder = root / folder_name
        if not folder.is_dir():
            continue
        files = sorted(
            [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in TEXT_EXTS],
            key=lambda p: p.name.lower(),
        )
        for fpath in files[:6]:
            content = safe_read(fpath)
            if content.strip():
                aux.append({
                    "file": fpath.relative_to(root).as_posix(),
                    "excerpt": truncate_text(content, 1200),
                })
    return aux


def _vault_cache_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "obsidian_vault_cache.json"


def _save_cached_vault(vault_dir: Path) -> None:
    try:
        cache_file = _vault_cache_path()
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(
            json.dumps({"vault_path": str(vault_dir.resolve())}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except OSError:
        pass


def _load_cached_vault() -> Path | None:
    cache_file = _vault_cache_path()
    if not cache_file.is_file():
        return None
    try:
        data = json.loads(safe_read(cache_file))
        raw = str(data.get("vault_path") or "").strip()
        if raw:
            cand = Path(raw).expanduser()
            if cand.is_dir() and (cand / ".obsidian").is_dir():
                return cand.resolve()
    except Exception:
        return None
    return None


def _probe_obsidian_json_registry() -> Path | None:
    """离线读取 Obsidian 桌面端配置 obsidian.json，无需打开 Obsidian 即可定位最近使用的 Vault。"""
    candidates: list[Path] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "obsidian" / "obsidian.json")
    home = Path.home()
    candidates.extend([
        home / "AppData" / "Roaming" / "obsidian" / "obsidian.json",
        home / "Library" / "Application Support" / "obsidian" / "obsidian.json",
        home / ".config" / "obsidian" / "obsidian.json",
    ])
    for cfg_path in candidates:
        try:
            if not cfg_path.is_file():
                continue
            data = json.loads(safe_read(cfg_path))
        except Exception:
            continue
        vaults = data.get("vaults")
        if not isinstance(vaults, dict):
            continue
        scored: list[tuple[int, int, Path]] = []
        for entry in vaults.values():
            if not isinstance(entry, dict):
                continue
            raw_p = str(entry.get("path") or "").strip()
            if not raw_p:
                continue
            try:
                p = Path(raw_p).expanduser()
                if p.is_dir() and (p / ".obsidian").is_dir():
                    is_open = 1 if entry.get("open") else 0
                    ts = int(entry.get("ts") or 0)
                    scored.append((is_open, ts, p.resolve()))
            except Exception:
                continue
        if scored:
            scored.sort(key=lambda x: (-x[0], -x[1]))
            return scored[0][2]
    return None


def _probe_active_obsidian_vault_via_cli() -> Path | None:
    """尝试通过已启用的全局 obsidian CLI 自动获取当前活跃 Vault 路径（只读、2 秒超时、失败静默）。"""
    exe = shutil.which("obsidian") or shutil.which("Obsidian.com")
    if not exe:
        return None
    try:
        res = subprocess.run(
            [exe, "vault", "info=path"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=2.5,
        )
    except Exception:
        return None
    for line in (res.stdout or "").splitlines():
        cand_str = line.strip()
        if not cand_str or cand_str.lower().startswith(("command line interface", "the cli is unable", "error")):
            continue
        if "\t" in cand_str:
            cand_str = cand_str.split("\t", 1)[-1].strip()
        try:
            cand = Path(cand_str).expanduser()
            if cand.is_dir() and (cand / ".obsidian").is_dir():
                return cand.resolve()
        except OSError:
            continue
    return None


def discover_local_obsidian_vault(
    root: Path,
    explicit_vault: str | None,
    no_obsidian: bool,
) -> Path | None:
    if no_obsidian:
        return None
    if explicit_vault:
        candidate = Path(explicit_vault).expanduser().resolve()
        if candidate.is_dir():
            _save_cached_vault(candidate)
            return candidate
        return None
    env_vault = os.environ.get("CHAPTERFLOW_OBSIDIAN_VAULT", "").strip()
    if env_vault:
        candidate = Path(env_vault).expanduser().resolve()
        if candidate.is_dir():
            _save_cached_vault(candidate)
            return candidate
    for ancestor in (root, *list(root.parents)[:3]):
        if (ancestor / ".obsidian").is_dir():
            return ancestor.resolve()

    # 优先尝试活跃 CLI（开着 Obsidian 时跟紧当前焦点库），否则无缝降级为离线直读 obsidian.json 与本地缓存
    for finder in (_probe_active_obsidian_vault_via_cli, _probe_obsidian_json_registry, _load_cached_vault):
        found = finder()
        if found is not None:
            _save_cached_vault(found)
            return found
    return None


def parse_obsidian_note(raw: str) -> tuple[list[str], str]:
    """提取 Obsidian 笔记的标签并清洗双链/隐藏注释/Callout 标记，返回 (tags, clean_body)。"""
    tags: list[str] = []
    body = raw
    m = OBSIDIAN_FRONTMATTER_RE.match(raw)
    if m:
        fm = m.group(1)
        body = raw[m.end():]
        in_tags = False
        for line in fm.splitlines():
            stripped = line.strip()
            if re.match(r"^tags\s*:", stripped, re.IGNORECASE):
                rest = stripped.split(":", 1)[1].strip()
                if rest.startswith("[") and rest.endswith("]"):
                    for item in rest[1:-1].split(","):
                        t = item.strip().strip("\"'#")
                        if t:
                            tags.append(t)
                    in_tags = False
                elif rest:
                    for item in re.split(r"[\s,]+", rest):
                        t = item.strip().strip("\"'#")
                        if t:
                            tags.append(t)
                    in_tags = False
                else:
                    in_tags = True
                continue
            if in_tags:
                if stripped.startswith("- "):
                    t = stripped[2:].strip().strip("\"'#")
                    if t:
                        tags.append(t)
                elif stripped:
                    in_tags = False

    body = OBSIDIAN_COMMENT_RE.sub("", body)
    for tm in OBSIDIAN_INLINE_TAG_RE.finditer(body):
        tag_val = tm.group(1).strip()
        if tag_val and not tag_val.isdigit() and tag_val not in tags:
            tags.append(tag_val)

    body = OBSIDIAN_EMBED_RE.sub("", body)
    body = OBSIDIAN_WIKILINK_RE.sub(lambda mm: (mm.group(2) or mm.group(1)).strip(), body)
    body = OBSIDIAN_HIGHLIGHT_RE.sub(r"\1", body)
    body = OBSIDIAN_CALLOUT_RE.sub("", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return tags, body


def extract_focused_excerpt(body: str, keywords: tuple[str, ...], max_chars: int = 420) -> str:
    if len(body) <= max_chars:
        return body
    blocks = [b.strip() for b in re.split(r"\n\s*\n", body) if b.strip()]
    matched = [b for b in blocks if any(k in b.lower() for k in keywords)]
    if matched:
        return truncate_text("\n\n".join(matched[:4]), max_chars)
    return truncate_text(body, max_chars)


def _as_entry_list(obj: Any) -> list[dict[str, Any]]:
    """兼容 WebNovel Assistant 直接数组或 {entries: [...]} / {items: [...]} / 按书名分组字典。"""
    if isinstance(obj, list):
        return [x for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for key in ("entries", "items", "records", "list"):
            val = obj.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
        out: list[dict[str, Any]] = []
        for val in obj.values():
            if isinstance(val, list):
                out.extend(x for x in val if isinstance(x, dict))
        return out
    return []


def parse_webnovel_assistant_data(
    vault_dir: Path,
    target_chapter: int | None,
) -> dict[str, Any] | None:
    """只读解析 WebNovel Assistant 插件 data.json 中的文本内容逻辑数据（伏笔/时间线/Lore目录）。"""
    data_path = vault_dir / ".obsidian" / "plugins" / "web-novel-assistant" / "data.json"
    if not data_path.is_file():
        return None
    try:
        data = json.loads(safe_read(data_path))
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    lore_folders: list[str] = []
    for key in ("loreFolderName", "seriesLoreFolderName"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            lore_folders.append(val.strip().strip("/\\"))

    timeline_entries = _as_entry_list(data.get("timeline"))
    node_id_to_idx: dict[str, int] = {}
    time_to_idx: dict[str, int] = {}
    current_node_idx = -1
    timeline_summary: list[dict[str, Any]] = []

    for idx, item in enumerate(timeline_entries):
        nid = str(item.get("nodeId") or "").strip()
        t_str = str(item.get("time") or "").strip()
        title = str(item.get("title") or item.get("summary") or item.get("description") or "").strip()
        if nid and nid not in node_id_to_idx:
            node_id_to_idx[nid] = idx
        if t_str and not item.get("timePending") and t_str not in time_to_idx:
            time_to_idx[t_str] = idx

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

        if target_chapter is not None and any(c <= target_chapter for c in chapters_in_node):
            current_node_idx = max(current_node_idx, idx)

        timeline_summary.append({
            "index": idx,
            "node_id": nid,
            "time": t_str,
            "title": title[:80],
            "chapters": chapters_in_node[:5],
        })

    def _resolve_node_idx(node_id: Any, node_label: Any) -> int:
        nid = str(node_id or "").strip()
        if nid and nid in node_id_to_idx:
            return node_id_to_idx[nid]
        lbl = str(node_label or "").strip()
        if lbl and lbl in time_to_idx:
            return time_to_idx[lbl]
        return -1

    def _safe_ch_int(val: Any) -> int | None:
        if val is None or isinstance(val, bool):
            return None
        if isinstance(val, int):
            return val
        s = str(val).strip()
        if s.isdigit():
            return int(s)
        return extract_chapter_num(s)

    active_statuses = {"planned", "pending", "partially_recovered"}
    chapter_lead = 3
    timeline_lead = 1
    urgency_rank = {"overdue": 0, "current": 1, "upcoming": 2}
    foreshadowing_alerts: list[dict[str, Any]] = []

    for entry in _as_entry_list(data.get("foreshadowing")):
        status = str(entry.get("status") or "").strip().lower()
        if status and status not in active_statuses:
            continue
        title = str(entry.get("title") or entry.get("name") or entry.get("content") or "").strip()
        desc = str(entry.get("description") or entry.get("detail") or "").strip()
        if not title and not desc:
            continue
        rec = entry.get("expectedRecovery")
        urgency = ""
        target_label = ""
        delta = 0
        if isinstance(rec, dict):
            kind = str(rec.get("kind") or "")
            sc = _safe_ch_int(rec.get("startChapter"))
            ec = _safe_ch_int(rec.get("endChapter"))
            if kind == "chapter" and sc is not None and target_chapter is not None:
                v = sc
                target_label = f"第{v}章"
                if target_chapter > v:
                    urgency, delta = "overdue", v - target_chapter
                elif target_chapter == v:
                    urgency, delta = "current", 0
                elif target_chapter >= v - chapter_lead:
                    urgency, delta = "upcoming", v - target_chapter
            elif (
                kind == "chapter-range"
                and sc is not None
                and ec is not None
                and target_chapter is not None
            ):
                lo = min(sc, ec)
                hi = max(sc, ec)
                target_label = f"第{lo}–{hi}章"
                if target_chapter > hi:
                    urgency, delta = "overdue", hi - target_chapter
                elif lo <= target_chapter <= hi:
                    urgency, delta = "current", 0
                elif target_chapter >= lo - chapter_lead:
                    urgency, delta = "upcoming", lo - target_chapter
            elif kind == "timeline-node" and current_node_idx >= 0:
                v = _resolve_node_idx(rec.get("startNodeId"), rec.get("startNode"))
                if v >= 0:
                    target_label = str(rec.get("startNode") or f"时间节点#{v+1}")
                    if current_node_idx > v:
                        urgency, delta = "overdue", v - current_node_idx
                    elif current_node_idx == v:
                        urgency, delta = "current", 0
                    elif current_node_idx >= v - timeline_lead:
                        urgency, delta = "upcoming", v - current_node_idx
            elif kind == "timeline-range" and current_node_idx >= 0:
                v1 = _resolve_node_idx(rec.get("startNodeId"), rec.get("startNode"))
                v2 = _resolve_node_idx(rec.get("endNodeId"), rec.get("endNode"))
                if v1 >= 0 or v2 >= 0:
                    lo = min(v1, v2) if (v1 >= 0 and v2 >= 0) else (v1 if v1 >= 0 else v2)
                    hi = max(v1, v2) if (v1 >= 0 and v2 >= 0) else lo
                    target_label = f"{rec.get('startNode') or ''}–{rec.get('endNode') or ''}".strip("–")
                    if current_node_idx > hi:
                        urgency, delta = "overdue", hi - current_node_idx
                    elif lo <= current_node_idx <= hi:
                        urgency, delta = "current", 0
                    elif current_node_idx >= lo - timeline_lead:
                        urgency, delta = "upcoming", lo - current_node_idx
        foreshadowing_alerts.append({
            "title": title[:60],
            "description": desc[:120],
            "status": status or "pending",
            "urgency": urgency or "active",
            "target_label": target_label,
            "delta": delta,
        })

    foreshadowing_alerts.sort(key=lambda x: (urgency_rank.get(x["urgency"], 3), x["delta"], x["title"]))

    return {
        "lore_folders": lore_folders,
        "foreshadowing_alerts": foreshadowing_alerts[:8],
        "timeline_nodes": timeline_summary[:8],
    }


def _detect_current_book_dirname(project_root: Path) -> str:
    """识别当前作品在 ChapterFlow自动资产/ 下的书名目录，用于多书隔离防串味。"""
    setting_path = project_root / "memory" / "setting.md"
    if setting_path.is_file():
        text = safe_read(setting_path)
        m = re.search(r"书名(?:\s*/\s*暂定名)?\s*\*\*\s*[：:]\s*([^\n]+)", text)
        if m:
            raw_title = m.group(1).strip().strip("{}《》")
            if raw_title and raw_title not in {"书名", "待定", "无"}:
                return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", raw_title).strip(". ")
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", project_root.name).strip(". ")


def extract_tail_sections_excerpt(body: str, max_chars: int = 480) -> str:
    """对按时间顺序追加的自动沉淀日志（如 ChapterFlow自动资产/），优先截取最新章节段落而非最旧开头。"""
    if len(body) <= max_chars:
        return body
    sections = re.split(r"(?m)(?=^###\s+)", body)
    sections = [s.strip() for s in sections if s.strip() and s.strip().startswith("### ")]
    if not sections:
        return "…（已截取最新片段）\n" + body[-max_chars:].lstrip()
    picked: list[str] = []
    total = 0
    for sec in reversed(sections):
        if picked and total + len(sec) + 2 > max_chars:
            break
        picked.append(sec)
        total += len(sec) + 2
    picked.reverse()
    result = "\n\n".join(picked)
    return result if len(result) <= max_chars + 120 else result[-max_chars:].lstrip()


def collect_obsidian_references(
    vault_dir: Path,
    project_root: Path,
    extra_queries: list[str],
    target_chapter: int | None = None,
    has_local_memory: bool = False,
    max_hooks: int = 3,
    max_materials: int = 3,
) -> dict[str, Any]:
    """只读扫描本地 Obsidian Vault 与 WebNovel Assistant 文本逻辑数据（伏笔/时间线/Lore/钩子）。"""
    excluded_project_dirs = {
        (project_root / name).resolve()
        for name in ("chapters", "drafts", "memory", "novel_memory", "bible", "state", "outline")
    }
    # 若 Vault 同时存放多部小说目录（如 novels/<书A>、novels/<书B>），自动隔离其他兄弟书目录防串味
    sibling_book_dirs: set[Path] = set()
    try:
        for child in vault_dir.iterdir():
            if not child.is_dir() or child.name.startswith(".") or child.name == "ChapterFlow自动资产":
                continue
            resolved_child = child.resolve()
            if resolved_child == project_root.resolve() or resolved_child in project_root.resolve().parents:
                continue
            if any((child / marker).is_dir() for marker in ("drafts", "chapters", "memory", "novel_memory")):
                sibling_book_dirs.add(resolved_child)
    except OSError:
        pass
    current_book_dir = _detect_current_book_dirname(project_root).lower()
    wna_data = parse_webnovel_assistant_data(vault_dir, target_chapter)
    lore_folders_l = tuple(f.lower() for f in (wna_data["lore_folders"] if wna_data else ["设定", "系列"]))
    norm_extra = tuple(q.strip().lower() for q in extra_queries if q.strip())
    hook_kws = tuple(k.lower() for k in OBSIDIAN_HOOK_KEYWORDS)
    mat_kws = norm_extra + tuple(k.lower() for k in OBSIDIAN_MATERIAL_KEYWORDS)

    md_files: list[Path] = []
    try:
        all_md = sorted(vault_dir.rglob("*.md"), key=lambda p: p.as_posix().lower())
    except OSError:
        all_md = []
    for fpath in all_md:
        rel_parts = fpath.relative_to(vault_dir).parts
        if any(part in OBSIDIAN_SKIP_DIRS or part.startswith(".") for part in rel_parts[:-1]):
            continue
        # 多书隔离 + 双源去重：
        # 1) 始终跳过 ChapterFlow自动资产/<其他书名>/；
        # 2) 本地已有标准 memory/ 时，跳过本书自动沉淀副本，避免与 Sections 2/4/6/7 重复灌入（跨书钩子库始终保留）
        if len(rel_parts) >= 3 and rel_parts[0] == "ChapterFlow自动资产":
            if rel_parts[1].lower() not in {current_book_dir, project_root.name.lower()}:
                continue
            if has_local_memory:
                continue
        resolved = fpath.resolve()
        if any(resolved == ex or ex in resolved.parents for ex in excluded_project_dirs):
            continue
        if any(resolved == sb or sb in resolved.parents for sb in sibling_book_dirs):
            continue
        md_files.append(fpath)
        if len(md_files) >= 800:
            break

    hook_candidates: list[tuple[int, dict[str, Any]]] = []
    mat_candidates: list[tuple[int, dict[str, Any]]] = []

    for fpath in md_files:
        raw = safe_read(fpath)
        if not raw.strip():
            continue
        tags, clean_body = parse_obsidian_note(raw)
        if not clean_body:
            continue
        rel = fpath.relative_to(vault_dir).as_posix()
        rel_l = rel.lower()
        is_auto_log = rel.startswith("ChapterFlow自动资产/")
        tags_l = " ".join(tags).lower()
        headings_l = " ".join(re.findall(r"(?m)^#{1,4}\s+(.+)$", clean_body)).lower()
        body_l = (clean_body[-2500:] if is_auto_log else clean_body[:2500]).lower()

        h_score = 0
        for kw in hook_kws:
            if kw in rel_l:
                h_score += 8
            if kw in tags_l:
                h_score += 7
            if kw in headings_l:
                h_score += 5
            if kw in body_l:
                h_score += 2

        m_score = 0
        if any(rel_l.startswith(lf + "/") or f"/{lf}/" in rel_l for lf in lore_folders_l):
            m_score += 6
        for kw in norm_extra:
            if kw in rel_l:
                m_score += 10
            if kw in tags_l:
                m_score += 8
            if kw in headings_l:
                m_score += 6
            if kw in body_l:
                m_score += 3
        for kw in OBSIDIAN_MATERIAL_KEYWORDS:
            kw_l = kw.lower()
            if kw_l in rel_l:
                m_score += 5
            if kw_l in tags_l:
                m_score += 4
            if kw_l in headings_l:
                m_score += 3
            if kw_l in body_l:
                m_score += 1

        if h_score >= 4:
            hook_excerpt = (
                extract_tail_sections_excerpt(clean_body, 480)
                if is_auto_log
                else extract_focused_excerpt(clean_body, hook_kws + norm_extra, 420)
            )
            hook_candidates.append((
                h_score,
                {
                    "file": rel,
                    "tags": tags[:6],
                    "excerpt": hook_excerpt,
                },
            ))
        if m_score >= 4:
            mat_excerpt = (
                extract_tail_sections_excerpt(clean_body, 480)
                if is_auto_log
                else extract_focused_excerpt(clean_body, mat_kws, 420)
            )
            mat_candidates.append((
                m_score,
                {
                    "file": rel,
                    "tags": tags[:6],
                    "excerpt": mat_excerpt,
                },
            ))

    hook_candidates.sort(key=lambda x: (-x[0], x[1]["file"]))
    mat_candidates.sort(key=lambda x: (-x[0], x[1]["file"]))

    picked_hooks = [item for _, item in hook_candidates[:max_hooks]]
    picked_hook_files = {item["file"] for item in picked_hooks}
    picked_materials = [
        item for _, item in mat_candidates
        if item["file"] not in picked_hook_files
    ][:max_materials]

    return {
        "vault_root": str(vault_dir),
        "scanned_notes": len(md_files),
        "queries": list(extra_queries),
        "hooks": picked_hooks,
        "materials": picked_materials,
        "webnovel_assistant": wna_data,
    }


CONFLICT_TYPE_LEXICON: list[tuple[str, tuple[str, ...]]] = [
    ("高压对质/审讯博弈", ("质问", "对质", "审讯", "谈判", "拆穿", "逼问", "谎言", "筹码", "威胁", "栽赃", "甩锅", "反咬", "压价", "交易条件", "协议", "签字")),
    ("生死战斗/危机逃亡", ("逃亡", "追杀", "爆炸", "开火", "鲜血", "突围", "袭击", "怪物", "厉鬼", "警报", "倒计时", "搏杀", "斩", "枪声", "撞击", "围攻", "逃命")),
    ("探索调查/规则解密", ("调查", "线索", "档案", "监控", "规则", "密码", "验尸", "潜入", "密室", "异常", "搜索", "推演", "账本", "日志", "尸检", "地图", "痕迹")),
    ("捡漏变现/种田升级", ("变现", "合成", "升级", "打造", "系统", "奖励", "物资", "据点", "收获", "进账", "积分", "信用点", "黑市", "拍卖", "扩容", "强化", "战利品")),
    ("日常烟火/情感拉扯", ("饭桌", "回家", "日常", "吐槽", "约会", "喝酒", "修罗场", "打闹", "暧昧", "闲聊", "晚饭", "父母", "妹妹", "早餐", "聚餐", "奶茶")),
]
QUOTE_SPAN_RE = re.compile(r"“[^”\n]{1,400}”|「[^」\n]{1,400}」|\"[^\"\n]{1,400}\"")
CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


def extract_registered_characters(setting_text: str, ledger_text: str) -> list[str]:
    """从 memory/setting.md 核心人物卡与 memory/ledger.md 角色实时状态提取具名角色表。"""
    names: list[str] = []

    def _scan_table(text: str, start_markers: tuple[str, ...]) -> None:
        in_sec = False
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("## "):
                in_sec = any(m in s for m in start_markers)
                continue
            if not in_sec or not s.startswith("|"):
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if not cols:
                continue
            raw = re.sub(r"[*`]", "", cols[0]).strip()
            raw = re.split(r"[（(\[/、]", raw, maxsplit=1)[0].strip()
            if not raw or set(raw) <= {"-", ":"} or "{" in raw or "}" in raw:
                continue
            if raw in {"角色", "人物", "姓名", "角色名", "主角名", "关键配角", "成员", "名称", "代号", "势力", "类别", "项目", "时间", "编号", "无", "暂无"}:
                continue
            if 2 <= len(raw) <= 8 and raw not in names:
                names.append(raw)

    if setting_text:
        _scan_table(setting_text, ("核心人物", "人物卡", "主要角色", "角色"))
    if ledger_text:
        _scan_table(ledger_text, ("角色实时状态", "人物状态", "角色状态"))
    return names[:20]


def classify_chapter_conflict_and_tension(text: str) -> tuple[str, str, float]:
    """判定单章主导冲突场景类型、情绪张力档位（高压/中压/换气）与对话占比。"""
    cjk_total = max(1, len(CJK_CHAR_RE.findall(text)))
    quote_cjk = sum(len(CJK_CHAR_RE.findall(m.group(0))) for m in QUOTE_SPAN_RE.finditer(text))
    dial_pct = round(quote_cjk * 100.0 / cjk_total, 1)

    scores: dict[str, int] = {}
    for label, kws in CONFLICT_TYPE_LEXICON:
        cnt = sum(text.count(kw) for kw in kws)
        scores[label] = cnt
    if dial_pct >= 32.0:
        scores["高压对质/审讯博弈"] += 2

    best_label, best_score = max(scores.items(), key=lambda x: x[1])
    if best_score == 0:
        best_label = "高压对质/审讯博弈" if dial_pct >= 30.0 else "探索调查/规则解密"

    crisis_hits = scores["生死战斗/危机逃亡"] + scores["高压对质/审讯博弈"]
    relax_hits = scores["日常烟火/情感拉扯"] + scores["捡漏变现/种田升级"]
    exclam_rate = text.count("！") / (cjk_total / 10000.0)
    if best_label == "生死战斗/危机逃亡" or (crisis_hits >= relax_hits + 4) or (best_label == "高压对质/审讯博弈" and exclam_rate >= 35.0):
        tension = "高压"
    elif best_label == "日常烟火/情感拉扯" or (relax_hits >= crisis_hits + 3 and best_label != "探索调查/规则解密"):
        tension = "换气"
    else:
        tension = "中压"

    return best_label, tension, dial_pct


def analyze_cross_chapter_pacing(
    prior_all_nums: list[int],
    resolved_target: int,
    get_chapter_text: Any,
    summary_by_num: dict[int, dict[str, Any]],
    registered_chars: list[str],
    window: int = 5,
) -> dict[str, Any]:
    """扫描近 5 章冲突类型、情绪张力与全前文核心角色出场频次，生成防疲劳与角色失踪预警。"""
    if len(prior_all_nums) < 2:
        return {
            "recent_chapters": [],
            "fatigue_warnings": [],
            "character_stats": [],
            "absent_characters": [],
        }

    recent_nums = prior_all_nums[-window:]
    recent_chapters: list[dict[str, Any]] = []
    for num in recent_nums:
        cdata = get_chapter_text(num)
        if cdata is not None:
            _, txt, _, _ = cdata
            sample_text = txt
        elif num in summary_by_num:
            sample_text = summary_by_num[num].get("body", "")
        else:
            sample_text = ""
        ctype, tension, dial_pct = classify_chapter_conflict_and_tension(sample_text)
        recent_chapters.append({
            "chapter": num,
            "conflict_type": ctype,
            "tension": tension,
            "dialogue_pct": dial_pct,
        })

    fatigue_warnings: list[str] = []
    if len(recent_chapters) >= 2:
        last_type = recent_chapters[-1]["conflict_type"]
        streak = 1
        for item in reversed(recent_chapters[:-1]):
            if item["conflict_type"] == last_type:
                streak += 1
            else:
                break
        if streak >= 2:
            fatigue_warnings.append(
                f"连续 {streak} 章主导场景同属【{last_type}】，本章建议切换冲突形态（如穿插捡漏变现 / 实地探索 / 日常换气）防止审美疲劳。"
            )

        last_tension = recent_chapters[-1]["tension"]
        t_streak = 1
        for item in reversed(recent_chapters[:-1]):
            if item["tension"] == last_tension:
                t_streak += 1
            else:
                break
        if last_tension == "高压" and t_streak >= 3:
            fatigue_warnings.append(
                f"已连续 {t_streak} 章处于【高压】状态，本章建议穿插 1 处冷幽默/烟火算账换气，同时在暗处推大新局。"
            )
        elif last_tension == "换气" and t_streak >= 2:
            fatigue_warnings.append(
                f"已连续 {t_streak} 章偏【换气】铺垫，本章务必给足掀牌爽点或突发强危机拉回追读张力。"
            )

    # 核心角色出场统计与失踪预警（扫描所有 < target_chapter 的前文）
    char_stats: list[dict[str, Any]] = []
    absent_characters: list[dict[str, Any]] = []
    if registered_chars:
        recent_set = set(recent_nums)
        last_seen: dict[str, int | None] = {c: None for c in registered_chars}
        recent_hits: dict[str, int] = {c: 0 for c in registered_chars}

        for num in prior_all_nums:
            cdata = get_chapter_text(num)
            if cdata is not None:
                text_for_scan = cdata[1]
            elif num in summary_by_num:
                text_for_scan = summary_by_num[num].get("body", "")
            else:
                continue
            for cname in registered_chars:
                if cname in text_for_scan:
                    last_seen[cname] = num
                    if num in recent_set:
                        recent_hits[cname] += 1

        for cname in registered_chars:
            ls = last_seen[cname]
            gap = (resolved_target - ls) if ls is not None else None
            entry = {
                "name": cname,
                "recent_5_count": recent_hits[cname],
                "last_seen_chapter": ls,
                "gap_chapters": gap,
            }
            char_stats.append(entry)
            if ls is not None and gap is not None and gap >= 5:
                absent_characters.append(entry)

        absent_characters.sort(key=lambda x: -(x["gap_chapters"] or 0))

    return {
        "recent_chapters": recent_chapters,
        "fatigue_warnings": fatigue_warnings,
        "character_stats": char_stats,
        "absent_characters": absent_characters[:6],
    }


def build_context_packet(
    root: Path,
    target_chapter: int | None,
    count: int,
    recent_k: int,
    obsidian_vault: str | None = None,
    obsidian_queries: list[str] | None = None,
    no_obsidian: bool = False,
) -> dict[str, Any]:
    chapter_files = discover_chapter_files(root)
    monolithic_chapters: dict[int, tuple[str, str, str]] = {}
    monolithic_rel: str | None = None
    if not chapter_files:
        monolithic_chapters, monolithic_rel = discover_monolithic_chapters(root)

    memory_dir = root / "memory"
    setting_path = memory_dir / "setting.md"
    ledger_path = memory_dir / "ledger.md"
    summaries_path = memory_dir / "summaries.md"

    has_standard_memory = any(p.is_file() for p in (setting_path, ledger_path, summaries_path))
    has_novel_memory = (root / "novel_memory").is_dir()

    summaries_info = parse_summaries_md(summaries_path) if summaries_path.is_file() else {
        "anchor_block": "",
        "all_entries": [],
        "max_chapter": None,
    }

    prose_chapter_nums = sorted(chapter_files.keys()) if chapter_files else sorted(monolithic_chapters.keys())
    latest_from_files = prose_chapter_nums[-1] if prose_chapter_nums else None
    latest_from_summaries = summaries_info["max_chapter"]
    latest_candidates = [x for x in (latest_from_files, latest_from_summaries) if x is not None]
    latest_chapter = max(latest_candidates) if latest_candidates else 0

    resolved_target = target_chapter if target_chapter is not None else (latest_chapter + 1 if latest_chapter > 0 else 1)
    prev_chapter = resolved_target - 1

    # 严格按 chapter < resolved_target 过滤摘要，杜绝回溯构思时的未来章节剧透
    prior_summary_entries = [e for e in summaries_info["all_entries"] if e["chapter"] < resolved_target]
    recent_summaries = prior_summary_entries[-recent_k:]
    summarized_nums = {e["chapter"] for e in prior_summary_entries}

    def get_chapter_text(ch_num: int) -> tuple[str, str, str, str] | None:
        if ch_num in chapter_files:
            cpath, csrc = chapter_files[ch_num]
            return (cpath.stem, safe_read(cpath), cpath.relative_to(root).as_posix(), csrc)
        if ch_num in monolithic_chapters:
            heading, text, rel = monolithic_chapters[ch_num]
            return (heading, text, f"{rel}#{heading}", "monolithic_file")
        return None

    # 上一章断章锚点：优先读上一章实际正文，其次回退 summaries.md（仅在目标章等于最新+1 时使用 summaries 锚点避免错章）
    prev_anchor: dict[str, Any] | None = None
    if prev_chapter >= 1:
        prev_data = get_chapter_text(prev_chapter)
        if prev_data is not None:
            fb_title, txt, rel, src_type = prev_data
            prev_anchor = extract_tail_anchor_from_text(txt, fb_title, rel, src_type)
        elif summaries_info["anchor_block"] and resolved_target == latest_chapter + 1:
            prev_anchor = {
                "title": f"第 {prev_chapter} 章（来自 memory/summaries.md 锚点）",
                "source_type": "memory/summaries.md",
                "rel_path": "memory/summaries.md",
                "tail_text": summaries_info["anchor_block"],
                "last_paragraph": "",
                "last_para_len": 0,
                "ending_morphology": "来自摘要锚点",
            }

    # 冷启动兼容：当没有 summaries.md 历史条目但存在前文正文时，提取近 3 章首/中/尾快照
    cold_snapshots: list[dict[str, Any]] = []
    if not recent_summaries and prose_chapter_nums:
        prior_nums = [n for n in prose_chapter_nums if n < resolved_target]
        for num in prior_nums[-min(recent_k, 3):]:
            cdata = get_chapter_text(num)
            if cdata is None:
                continue
            fb_title, txt, rel, src_type = cdata
            snap = extract_cold_snapshot_from_text(txt, fb_title)
            cold_snapshots.append({
                "chapter": num,
                "rel_path": rel,
                "source_type": src_type,
                **snap,
            })

    # 近 3 章断章形态参考（融合正文末段形态与 summaries.md 卡点标注，帮助构思主动轮换钩子）
    recent_hooks: list[dict[str, Any]] = []
    prior_all_nums = sorted({n for n in prose_chapter_nums if n < resolved_target} | summarized_nums)
    summary_by_num = {e["chapter"]: e for e in prior_summary_entries}
    for num in prior_all_nums[-3:]:
        hook_item: dict[str, Any] = {"chapter": num, "morphology": "", "hook_note": "", "last_para_preview": ""}
        cdata = get_chapter_text(num)
        if cdata is not None:
            _, txt, _, _ = cdata
            _, paras = extract_prose_paragraphs(txt)
            last_p = paras[-1] if paras else ""
            hook_item["morphology"] = classify_ending_morphology(last_p)
            hook_item["last_para_preview"] = last_p[:45] + ("…" if len(last_p) > 45 else "")
        if num in summary_by_num and summary_by_num[num].get("hook_note"):
            hook_item["hook_note"] = summary_by_num[num]["hook_note"]
        if hook_item["morphology"] or hook_item["hook_note"]:
            recent_hooks.append(hook_item)

    setting_raw = safe_read(setting_path) if setting_path.is_file() else ""
    ledger_raw = safe_read(ledger_path) if ledger_path.is_file() else ""
    if setting_raw and len(setting_raw) > 2400 and "## 5. 作者亲笔偏好学习卡" in setting_raw:
        pref_idx = setting_raw.find("## 5. 作者亲笔偏好学习卡")
        setting_excerpt = truncate_text(setting_raw[:pref_idx], 1850) + "\n\n" + truncate_text(setting_raw[pref_idx:], 650)
    else:
        setting_excerpt = truncate_text(setting_raw, 2400) if setting_raw else ""
    ledger_info = parse_ledger_md(ledger_path, resolved_target) if ledger_path.is_file() else {
        "character_status": "",
        "foreshadowing_alerts": [],
        "cooldown_lines": [],
    }
    registered_chars = extract_registered_characters(setting_raw, ledger_raw)
    cross_chapter_pacing = analyze_cross_chapter_pacing(
        prior_all_nums=prior_all_nums,
        resolved_target=resolved_target,
        get_chapter_text=get_chapter_text,
        summary_by_num=summary_by_num,
        registered_chars=registered_chars,
        window=5,
    )
    outline_hits = extract_outline_window(root, resolved_target, count)
    aux_memory = collect_auxiliary_memory(root)

    vault_dir = discover_local_obsidian_vault(root, obsidian_vault, no_obsidian)
    obsidian_refs = (
        collect_obsidian_references(
            vault_dir,
            root,
            obsidian_queries or [],
            target_chapter=resolved_target,
            has_local_memory=has_standard_memory,
        )
        if vault_dir is not None
        else None
    )

    # 仅在上一章尚未转正写入 summaries.md 时，附带 drafts/*_report.md 的 6 行记忆增量（避免重复）
    latest_report_excerpt = ""
    if prev_chapter >= 1 and prev_chapter not in summarized_nums:
        drafts_dir = root / "drafts"
        if drafts_dir.is_dir():
            for fpath in sorted(drafts_dir.iterdir(), key=lambda p: p.name.lower()):
                if fpath.is_file() and fpath.stem.lower().endswith("_report"):
                    if extract_chapter_num(fpath.stem) == prev_chapter:
                        latest_report_excerpt = truncate_text(safe_read(fpath), 1400)
                        break

    if has_standard_memory:
        memory_mode = "standard_memory"
    elif has_novel_memory or aux_memory:
        memory_mode = "compatible_external_memory"
    elif monolithic_chapters:
        memory_mode = "cold_start_monolithic_file"
    elif chapter_files:
        memory_mode = "cold_start_prose_only"
    else:
        memory_mode = "fresh_project_no_context"

    return {
        "project_root": str(root),
        "memory_mode": memory_mode,
        "monolithic_source": monolithic_rel,
        "latest_detected_chapter": latest_chapter,
        "target_chapter": resolved_target,
        "conceive_count": count,
        "target_range": (
            f"第 {resolved_target} 章"
            if count == 1
            else f"第 {resolved_target}–{resolved_target + count - 1} 章"
        ),
        "chapter_files_count": len(prose_chapter_nums),
        "prev_chapter": prev_chapter if prev_chapter >= 1 else None,
        "prev_anchor": prev_anchor,
        "recent_summaries": recent_summaries,
        "cold_snapshots": cold_snapshots,
        "recent_hooks": recent_hooks,
        "cross_chapter_pacing": cross_chapter_pacing,
        "latest_draft_report": latest_report_excerpt,
        "setting_excerpt": setting_excerpt,
        "ledger": ledger_info,
        "outline_window": outline_hits,
        "auxiliary_memory": aux_memory,
        "obsidian_references": obsidian_refs,
    }


def render_markdown(packet: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 上下文构思采集包：{packet['target_range']}")
    lines.append("")
    lines.append(f"- **作品目录**：`{packet['project_root']}`")
    mono_note = f"（单文件合集：`{packet['monolithic_source']}`）" if packet.get("monolithic_source") else ""
    lines.append(
        f"- **识别模式**：`{packet['memory_mode']}`{mono_note}"
        f"（已扫描章节 `{packet['chapter_files_count']}` 章，识别最新章：第 `{packet['latest_detected_chapter']}` 章）"
    )
    lines.append(f"- **本次构思目标**：{packet['target_range']}（共 `{packet['conceive_count']}` 章）")
    lines.append("")

    if packet["memory_mode"] == "fresh_project_no_context":
        lines.append("> [提示] 当前目录未发现既有章节或记忆文件。若为开新书请进入规划模式（Plan）；若前文在对话中请直接基于对话内容构思，或先初始化 `memory/`。")
        return "\n".join(lines)

    # 1. 上章断章锚点
    lines.append("## 1. 上章断章原文锚点（无缝承接依据）")
    anchor = packet["prev_anchor"]
    if anchor:
        lines.append(f"- **来源**：`{anchor['rel_path']}` · {anchor['title']}")
        if anchor.get("last_paragraph"):
            lines.append(f"- **末段形态（{anchor.get('ending_morphology', '')}）**：{anchor['last_paragraph']}")
        lines.append("```text")
        lines.append(anchor["tail_text"])
        lines.append("```")
    else:
        lines.append("（未检测到上一章正文或断章锚点；如属跳章构思请核对前情。）")
    lines.append("")

    # 2. 近期剧情脉络
    lines.append("## 2. 近期剧情脉络")
    if packet["recent_summaries"]:
        for entry in packet["recent_summaries"]:
            lines.append(f"### {entry['header']}")
            lines.append(entry["body"])
            lines.append("")
    elif packet["cold_snapshots"]:
        lines.append("> 未检测到 `memory/summaries.md`，已自动启用冷启动模式抽取近期章节首/中/尾快照（建议构思后用 `init_memory.py` 建档）：")
        for snap in packet["cold_snapshots"]:
            lines.append(f"### 第 {snap['chapter']} 章 · {snap['title']}（`{snap['rel_path']}`）")
            lines.append(f"- **开篇**：{snap['head']}")
            if snap.get("mid"):
                lines.append(f"- **中段采样**：{snap['mid']}")
            lines.append(f"- **收尾（{snap.get('ending_morphology', '')}）**：{snap['tail']}")
            lines.append("")
    else:
        lines.append("（暂无近期章节摘要。）")
        lines.append("")

    if packet["latest_draft_report"]:
        lines.append("### 附：上一章未转正侧车报告增量（`drafts/*_report.md`）")
        lines.append(packet["latest_draft_report"])
        lines.append("")

    # 2.5 近 3 章断章形态参考
    if packet["recent_hooks"]:
        lines.append("## 3. 近 3 章断章形态参考（构思请主动轮换钩子）")
        for h in packet["recent_hooks"]:
            parts = [f"第 {h['chapter']} 章"]
            if h["morphology"]:
                parts.append(f"[{h['morphology']}]")
            if h["hook_note"]:
                parts.append(f"卡点：{h['hook_note']}")
            elif h["last_para_preview"]:
                parts.append(f"末句：{h['last_para_preview']}")
            lines.append("- " + " ".join(parts))
        lines.append("")

    # 3.5 跨章节奏、冲突分布与角色出场防疲劳预警
    pacing = packet.get("cross_chapter_pacing") or {}
    if pacing.get("recent_chapters"):
        lines.append("## 3.5 跨章节奏、冲突分布与角色出场预警（近 5 章防疲劳）")
        for rc in pacing["recent_chapters"]:
            lines.append(
                f"- 第 {rc['chapter']} 章：【{rc['conflict_type']}】· 张力 `{rc['tension']}` · 对话 `{rc['dialogue_pct']}%`"
            )
        if pacing.get("fatigue_warnings"):
            lines.append("")
            lines.append("**节奏防疲劳预警**：")
            for w in pacing["fatigue_warnings"]:
                lines.append(f"- [WARN] {w}")
        if pacing.get("absent_characters"):
            lines.append("")
            lines.append("**核心角色长久未出场提醒（≥5 章）**：")
            for ac in pacing["absent_characters"]:
                lines.append(
                    f"- `{ac['name']}` 已连续 {ac['gap_chapters']} 章未出场（上次：第 {ac['last_seen_chapter']} 章），构思时可酌情安排回归、传讯或侧面提及防断线。"
                )
        lines.append("")

    # 4. 伏笔账龄预警与意象冷却
    lines.append("## 4. 伏笔账龄预警与近 3 章意象冷却")
    alerts = packet["ledger"]["foreshadowing_alerts"]
    if alerts:
        for item in alerts:
            age_str = f"已挂 {item['age']} 章" if item["age"] is not None else "账龄未知"
            lines.append(
                f"- **[{item['id']}]**（{item['planted']} / {item['level']} / {age_str}）→ **{item['urgency']}**：{item['content']}"
            )
    else:
        lines.append("- 未检测到待回收伏笔记录（请结合上章锚点自然埋设或延续因果）。")

    cooldown = packet["ledger"]["cooldown_lines"]
    if cooldown:
        lines.append("")
        lines.append("**近 3 章冷却意象（构思与执笔需回避复读）**：")
        lines.extend(cooldown)
    lines.append("")

    # 5. 卷纲/后续大纲窗口
    lines.append("## 5. 下文卷纲 / 阶段大纲窗口")
    if packet["outline_window"]:
        for hit in packet["outline_window"]:
            lines.append(f"### 来源：`{hit['file']}`（{hit['mode']}）")
            lines.append(hit["excerpt"])
            lines.append("")
    else:
        lines.append("（未检测到 `outline/` 对应大纲片段，构思时请按上文因果惯性三链自主推演。）")
        lines.append("")

    # 6. 核心设定与人物实时台账
    if packet["setting_excerpt"]:
        lines.append("## 6. 核心设定、专有名词锁定与人物声纹（`memory/setting.md`）")
        lines.append(packet["setting_excerpt"])
        lines.append("")

    if packet["ledger"]["character_status"]:
        lines.append("## 7. 角色实时状态（`memory/ledger.md`）")
        lines.append(packet["ledger"]["character_status"])
        lines.append("")

    if packet["auxiliary_memory"]:
        lines.append("## 附：兼容记忆目录摘录（`novel_memory/` / `bible/` / `state/`）")
        for item in packet["auxiliary_memory"]:
            lines.append(f"### `{item['file']}`")
            lines.append(item["excerpt"])
            lines.append("")

    obs = packet.get("obsidian_references")
    if obs:
        lines.append("## 8. Obsidian 笔记库按需参考（钩子与写作素材，只读提炼）")
        lines.append(
            f"> 来源 Vault：`{obs['vault_root']}`（只读扫描 `{obs['scanned_notes']}` 篇笔记；"
            "仅用于规划与构思提炼，写入骨架须转译为自然剧情语言，严禁整段塞入执笔或照搬原句）"
        )
        lines.append("")
        if obs["hooks"]:
            lines.append("### 8.1 钩子与开篇 / 断章参考")
            for item in obs["hooks"]:
                tag_str = f"（标签：`{'`, `'.join(item['tags'])}`）" if item["tags"] else ""
                lines.append(f"#### `{item['file']}`{tag_str}")
                lines.append(item["excerpt"])
                lines.append("")
        if obs["materials"]:
            lines.append("### 8.2 设定 / 人物 / 伏笔 / 桥段参考")
            for item in obs["materials"]:
                tag_str = f"（标签：`{'`, `'.join(item['tags'])}`）" if item["tags"] else ""
                lines.append(f"#### `{item['file']}`{tag_str}")
                lines.append(item["excerpt"])
                lines.append("")
        wna = obs.get("webnovel_assistant")
        if wna and (wna["foreshadowing_alerts"] or wna["timeline_nodes"]):
            lines.append("### 8.3 WebNovel Assistant 文本逻辑数据（伏笔预警 / 时间线节点）")
            if wna["foreshadowing_alerts"]:
                urgency_label = {"overdue": "已逾期", "current": "正处回收窗口", "upcoming": "临近回收", "active": "待回收"}
                for fa in wna["foreshadowing_alerts"]:
                    u_txt = urgency_label.get(fa["urgency"], "待回收")
                    t_txt = f"（目标：{fa['target_label']}）" if fa["target_label"] else ""
                    desc_txt = f"：{fa['description']}" if fa["description"] else ""
                    lines.append(f"- **[{u_txt}]** {fa['title']}{t_txt}{desc_txt}")
            if wna["timeline_nodes"]:
                lines.append("")
                lines.append("**时间线参考节点**：")
                for tn in wna["timeline_nodes"]:
                    ch_txt = f"（相关章节：{', '.join(str(c) for c in tn['chapters'])}）" if tn["chapters"] else ""
                    node_label = tn["time"] or tn["node_id"] or f"节点#{tn['index'] + 1}"
                    lines.append(f"- {node_label} {tn['title']}{ch_txt}".strip())
            lines.append("")
        if not obs["hooks"] and not obs["materials"] and not (wna and (wna["foreshadowing_alerts"] or wna["timeline_nodes"])):
            lines.append("（未命中高相关钩子或写作素材笔记，可用 `--obsidian-query` 补充关键词或通过 `obsidian search` 定向检索。）")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 上下文自动采集与连续性摘要脚本 (v2)")
    parser.add_argument("project_dir", help="作品根目录路径")
    parser.add_argument("--chapter", type=int, default=None, help="目标构思章号（默认自动识别最新章 + 1）")
    parser.add_argument("--count", type=int, default=1, help="计划连贯构思的章数（默认 1；连章构思可传 3–5）")
    parser.add_argument("--recent", type=int, default=5, help="读取最近几章摘要（默认 5）")
    parser.add_argument("--obsidian-vault", default=None, help="可选：本地 Obsidian Vault 路径（未开客户端时的只读兜底检索；目录含 .obsidian/ 时也会自动识别）")
    parser.add_argument("--obsidian-query", default="", help="可选：Obsidian 额外检索关键词，逗号分隔（如 '钩子,赛博,主角名'）")
    parser.add_argument("--no-obsidian", action="store_true", help="关闭本地 Obsidian Vault 自动识别与扫描")
    parser.add_argument("--out", default=None, help="可选：将采集结果写入指定路径（建议落盘 drafts/）")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结构化上下文包")
    args = parser.parse_args()

    if args.count < 1 or args.count > 20:
        print("[ERROR] --count 需在 1 到 20 之间", file=sys.stderr)
        return 2

    root = Path(args.project_dir).resolve()
    if not root.exists():
        print(f"[ERROR] 作品目录不存在: {root}", file=sys.stderr)
        return 2

    extra_queries = [q.strip() for q in re.split(r"[,，;；]+", args.obsidian_query) if q.strip()]
    packet = build_context_packet(
        root=root,
        target_chapter=args.chapter,
        count=args.count,
        recent_k=max(1, args.recent),
        obsidian_vault=args.obsidian_vault,
        obsidian_queries=extra_queries,
        no_obsidian=args.no_obsidian,
    )

    output = json.dumps(packet, ensure_ascii=False, indent=2) if args.json else render_markdown(packet)

    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = root / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")
        print(f"[OK] 上下文采集包已生成: {out_path}（目标：{packet['target_range']}，模式：{packet['memory_mode']}）")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
