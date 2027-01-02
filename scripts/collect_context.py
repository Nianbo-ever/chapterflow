#!/usr/bin/env python3
"""ChapterFlow v0.4.0 — 安全前情采集工具（严格只读、路径/符号链接防逃逸、未来泄漏拦截、优先保最近章原文结尾）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY_VIOLATION
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_SMALL_UNITS = {"十": 10, "百": 100, "千": 1000}
CN_NUM_CLASS = r"[零〇一二两三四五六七八九十百千万]"

FULLWIDTH_TRANS = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)

# 匹配阿拉伯数字、全角数字（先归一化）、中文数字（含万位）及空格变体：
# 第5章 / 第 5 回 / 第十二节 / 第 一 万 二 千 章 / ch05 / chapter 12
CHAPTER_REF_RE = re.compile(
    rf"(?:第\s*(?:0*(\d{{1,6}})|({CN_NUM_CLASS}(?:\s*{CN_NUM_CLASS}){{0,10}}))\s*[章回节]|"
    rf"\bch(?:apter)?[_\-\s]*0*(\d{{1,6}})\b)",
    re.I,
)
PURE_NUM_STEM_RE = re.compile(r"^0*(\d{1,5})$")
# 稳健多数字文件名兜底：排除 4 位年份(1900-2099)、日期段(YYYY-MM-DD)、版本号(v1/v2/ver3)后取独立短数字
DATE_TOKEN_RE = re.compile(r"(?:^|(?<=[_\-\s]))(?:19|20)\d{2}[-_.]\d{1,2}[-_.]\d{1,2}(?=$|[_\-\s])")
YEAR_TOKEN_RE = re.compile(r"(?:^|(?<=[_\-\s]))(?:19|20)\d{2}(?=$|[_\-\s])")
VERSION_TOKEN_RE = re.compile(r"(?:^|(?<=[_\-\s]))(?:v|ver|rev|draft)[-_.]?\d+(?:\.\d+)*(?=$|[_\-\s])", re.I)
STANDALONE_NUM_RE = re.compile(r"(?:^|(?<=[_\-\s]))0*(\d{1,4})(?=$|[_\-\s])")

# 显式未来剧透标签（支持注释标记精确控制）
UNNUMBERED_FUTURE_RE = re.compile(
    r"(?:后续反转|未来真相|后期揭晓|后续剧透|未来走向|终局真相|幕后真相|未写章节|后续剧情|后期反转|大结局真相|"
    r"<!--\s*future-only\s*-->)",
    re.I,
)
# 合法回顾/豁免标记：明确标注回顾或历史回忆时降低误杀
SAFE_RETRO_RE = re.compile(
    r"(?:<!--\s*safe-retro\s*-->|^\s*(?:回顾|前情回顾|已发生|此前已揭晓)[：:])",
    re.I,
)

# 静态核心设定（按写前正向包优先级排序）
BOOK_CARD_CANDIDATES = ("book-card.md",)
VOICE_ANCHOR_CANDIDATES = (
    "distill/style-card.md",
    "distill/anchors.md",
    "style-card.md",
    "characters.md",
    "memory/characters.md",
)
STATIC_CANDIDATES = (
    "setting.md",
    "canon.md",
    "series-canon.md",
    "outline.md",
    "memory/canon.md",
    "memory/world.md",
    "ledger/foreshadowing.md",
    "ledger/characters.md",
    "ledger/resources.md",
)

CHAPTER_DIRS = ("chapters", "drafts", ".")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def normalize_ascii_width(text: str) -> str:
    return text.translate(FULLWIDTH_TRANS)


def _parse_cn_under_10000(s: str) -> int | None:
    if not s:
        return 0
    if all(ch in CN_DIGITS for ch in s):
        val = 0
        for ch in s:
            val = val * 10 + CN_DIGITS[ch]
        return val
    total = 0
    current = 0
    for ch in s:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_SMALL_UNITS:
            unit = CN_SMALL_UNITS[ch]
            if current == 0:
                current = 1
            total += current * unit
            current = 0
        else:
            return None
    return total + current


def parse_cn_int(token: str) -> int | None:
    """解析 1–99999999 的中文数字（支持万位与内部空格，如 '一 万 二 千 三 百'）。"""
    s = re.sub(r"\s+", "", token)
    if not s:
        return None
    if "万" in s:
        parts = s.split("万")
        if len(parts) != 2:
            return None
        high_str, low_str = parts
        high = 1 if high_str == "" else _parse_cn_under_10000(high_str)
        if high is None or high <= 0:
            return None
        if not low_str:
            return high * 10000
        # 处理口语简写如“一万二” -> 12000，“一万零二” -> 10002
        if len(low_str) == 1 and low_str in CN_DIGITS and low_str not in ("零", "〇"):
            low = CN_DIGITS[low_str] * 1000
        else:
            low = _parse_cn_under_10000(low_str)
            if low is None:
                return None
        return high * 10000 + low
    val = _parse_cn_under_10000(s)
    return val if (val is not None and val > 0) else None


def find_chapter_numbers(text: str) -> list[int]:
    norm = normalize_ascii_width(text)
    nums: list[int] = []
    for arab1, cn_tok, arab2 in CHAPTER_REF_RE.findall(norm):
        if arab1:
            nums.append(int(arab1))
        elif arab2:
            nums.append(int(arab2))
        elif cn_tok:
            val = parse_cn_int(cn_tok)
            if val is not None:
                nums.append(val)
    return nums


def has_symlink_component(root: Path, candidate: Path) -> bool:
    """逐级检查从 root 到 candidate 路径上是否存在任何符号链接组件，防止中间目录逃逸。"""
    resolved_root = root.resolve(strict=True)
    # 先对 candidate 做词法绝对化（不解引用 symlink）
    abs_cand = candidate if candidate.is_absolute() else (resolved_root / candidate)
    try:
        # 检查 candidate 本身及其所有位于 root 之下的祖先
        cur = abs_cand
        checked = 0
        while checked < 256:
            checked += 1
            if cur.is_symlink():
                return True
            if cur == resolved_root or cur == cur.parent:
                break
            cur = cur.parent
    except OSError:
        return True
    return False


def is_within_root(root: Path, candidate: Path) -> bool:
    """严格拒绝符号链接（含中间目录符号链接）与 .. 路径穿越。"""
    try:
        resolved_root = root.resolve(strict=True)
    except OSError:
        return False
    if has_symlink_component(resolved_root, candidate):
        return False
    try:
        resolved_cand = candidate.resolve(strict=True)
    except OSError:
        return False
    try:
        resolved_cand.relative_to(resolved_root)
        return True
    except ValueError:
        return False


def read_text_strict(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", raw, 0, min(len(raw), 16), f"无法解码: {path}")


def extract_chapter_number(path: Path) -> int | None:
    """稳健提取文件名章号：显式章号标记优先；多数字文件名自动排除日期、年份与版本号。"""
    stem = normalize_ascii_width(path.stem)
    nums = find_chapter_numbers(stem)
    if nums:
        return max(nums)
    m2 = PURE_NUM_STEM_RE.match(stem.strip())
    if m2:
        val = int(m2.group(1))
        if 1 <= val <= 99999:
            return val
    # 剥离日期、版本号、4位年份后再查找独立数字
    cleaned = DATE_TOKEN_RE.sub(" ", stem)
    cleaned = VERSION_TOKEN_RE.sub(" ", cleaned)
    cleaned = YEAR_TOKEN_RE.sub(" ", cleaned)
    fallback = [int(m.group(1)) for m in STANDALONE_NUM_RE.finditer(cleaned) if int(m.group(1)) > 0]
    if len(fallback) == 1:
        return fallback[0]
    return None


def _future_reason(text: str, current_chapter: int) -> str | None:
    nums = find_chapter_numbers(text)
    if nums and max(nums) >= current_chapter:
        return f"chapter_ref>={current_chapter}"
    if SAFE_RETRO_RE.search(text):
        return None
    m = UNNUMBERED_FUTURE_RE.search(text)
    if m:
        return f"future_keyword:{m.group(0)}"
    return None


def redact_future_lines(text: str, current_chapter: int) -> tuple[str, int, list[dict]]:
    """过滤包含当前章及未来章号（含万位/全角/回/节/空格变体）与无章号未来真相的行与小节。"""
    out_lines: list[str] = []
    redacted = 0
    details: list[dict] = []
    skip_section = False
    skip_level = 0
    skip_unheaded_block = False

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            skip_unheaded_block = False
            if skip_section and level <= skip_level:
                skip_section = False
            reason = _future_reason(heading.group(2), current_chapter)
            if reason:
                skip_section = True
                skip_level = level
                redacted += 1
                details.append({"line": lineno, "reason": f"heading:{reason}"})
                continue

        if skip_section:
            redacted += 1
            continue

        if not stripped:
            skip_unheaded_block = False
            out_lines.append(line)
            continue

        reason = _future_reason(line, current_chapter)
        if reason:
            redacted += 1
            details.append({"line": lineno, "reason": reason})
            norm_stripped = normalize_ascii_width(stripped)
            if re.match(
                r"^(?:第\s*(?:\d+|" + CN_NUM_CLASS + r"(?:\s*" + CN_NUM_CLASS + r"){0,10})\s*[章回节]|ch(?:apter)?\s*\d+)",
                norm_stripped,
                re.I,
            ):
                skip_unheaded_block = True
            continue

        if skip_unheaded_block:
            redacted += 1
            continue

        out_lines.append(line)

    return "\n".join(out_lines), redacted, details


def _resolve_extra_file(root: Path, raw_arg: str) -> Path:
    """支持项目内相对路径与项目内绝对路径，严格拦截项目外路径与符号链接。"""
    p = Path(raw_arg)
    cand = p if p.is_absolute() else (root / p)
    if not is_within_root(root, cand):
        raise PermissionError(f"路径越界或非法符号链接: {raw_arg}")
    return cand


def _assemble_with_budget(
    sections: list[dict],
    max_chars: int,
    tail_reserve: int,
) -> tuple[str, list[str], bool]:
    """按严格字符预算拼装上下文，保证 len(context) <= max_chars，且优先保最近章原文结尾不被设定挤占。"""
    sep = "\n\n"
    # 将最近一章（最高章号 prior_ch_）标记为最高优先级，预留 tail_reserve
    prior_indices = [i for i, s in enumerate(sections) if s["kind"].startswith("prior_ch_") and s["text"]]
    latest_idx = prior_indices[-1] if prior_indices else None

    # 规划每个段的最大预算
    ordered_indices: list[int] = []
    if latest_idx is not None:
        ordered_indices.append(latest_idx)
    for i, s in enumerate(sections):
        if i != latest_idx and s["text"]:
            ordered_indices.append(i)

    # 先为最近章计算保底内容（不超过 min(max_chars, tail_reserve) 或若只有最近章则可用满 max_chars）
    chosen_blocks: dict[int, str] = {}
    used = 0
    truncated = False

    def _fit_block(idx: int, cap: int, take_tail: bool) -> bool:
        nonlocal used, truncated
        sec = sections[idx]
        header = f"### [{sec['kind']}] {sec['path']}\n"
        sep_cost = len(sep) if chosen_blocks else 0
        avail = cap - sep_cost - len(header)
        if avail <= 0:
            truncated = True
            return False
        body = sec["text"]
        if len(body) > avail:
            body = body[-avail:] if take_tail else body[:avail]
            truncated = True
        block = header + body
        chosen_blocks[idx] = block
        used += sep_cost + len(block)
        return True

    if latest_idx is not None:
        other_nonempty = any(i != latest_idx and sections[i]["text"] for i in range(len(sections)))
        # 如果还有其他设定文件，给最近章分配 max(tail_reserve, 40% max_chars) 且不超过 max_chars
        latest_cap = max_chars if not other_nonempty else min(max_chars, max(tail_reserve, int(max_chars * 0.4)))
        _fit_block(latest_idx, latest_cap, take_tail=True)

    for idx in ordered_indices:
        if idx == latest_idx:
            continue
        remaining_total = max_chars - used
        if remaining_total <= 0:
            truncated = True
            break
        is_prior = sections[idx]["kind"].startswith("prior_ch_")
        _fit_block(idx, remaining_total, take_tail=is_prior)

    # 输出顺序：保持可读顺序（book-card / voice / extra / canon / 较早章 / 最近章结尾在最后紧贴执笔点）
    final_indices = sorted(chosen_blocks.keys())
    assembled_parts = [chosen_blocks[i] for i in final_indices]
    included_paths = [sections[i]["path"] for i in final_indices]
    context_text = sep.join(assembled_parts)
    # 二次硬防线：绝不允许超过 max_chars
    if len(context_text) > max_chars:
        context_text = context_text[:max_chars]
        truncated = True
    return context_text, included_paths, truncated


def collect_context(
    project_dir: Path,
    chapter: int,
    recent_chapters: int = 2,
    max_chars: int = 3000,
    tail_chars: int = 1000,
    extra_files: list[str] | None = None,
) -> dict:
    if chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1，收到: {chapter}")
    if recent_chapters < 0 or max_chars <= 0 or tail_chars < 0:
        raise ValueError("recent_chapters/tail_chars 必须 >= 0 且 max_chars 必须 > 0")
    if not project_dir.exists() or not project_dir.is_dir():
        raise FileNotFoundError(f"作品目录不存在: {project_dir}")

    root = project_dir.resolve(strict=True)
    sections: list[dict] = []
    skipped_future_files: list[str] = []
    redacted_total = 0
    redacted_details: list[dict] = []
    seen_paths: set[Path] = set()

    def _add_file(path: Path, kind: str) -> None:
        nonlocal redacted_total
        if not path.exists() or not path.is_file():
            return
        if not is_within_root(root, path):
            raise PermissionError(f"拒绝读取目录外或符号链接路径: {path}")
        resolved = path.resolve(strict=True)
        if resolved in seen_paths:
            return
        seen_paths.add(resolved)
        raw = read_text_strict(resolved)
        filtered, n_red, details = redact_future_lines(raw, chapter)
        redacted_total += n_red
        rel_str = resolved.relative_to(root).as_posix()
        for d in details:
            redacted_details.append({"path": rel_str, **d})
        sections.append({
            "kind": kind,
            "path": rel_str,
            "text": filtered.strip(),
            "redacted_lines": n_red,
        })

    # 1. book-card（精简正向包核心）
    for rel in BOOK_CARD_CANDIDATES:
        cand = root / rel
        if cand.exists():
            _add_file(cand, "book_card")

    # 2. 声音指纹与锚例
    for rel in VOICE_ANCHOR_CANDIDATES:
        cand = root / rel
        if cand.exists():
            _add_file(cand, "voice_anchor")

    # 3. 显式 --file（支持项目内相对或绝对路径）
    for raw_arg in extra_files or []:
        cand = _resolve_extra_file(root, raw_arg)
        _add_file(cand, "extra")

    # 4. 其余静态设定与台账
    for rel in STATIC_CANDIDATES:
        cand = root / rel
        if cand.exists():
            _add_file(cand, "canon")

    # 5. 已写前情章节
    prior_chapters: list[tuple[int, Path]] = []
    for sub in CHAPTER_DIRS:
        cdir = root if sub == "." else (root / sub)
        if not cdir.exists() or not cdir.is_dir():
            continue
        if cdir != root and not is_within_root(root, cdir):
            continue
        for item in sorted(cdir.iterdir()):
            if item.suffix.lower() not in (".md", ".txt") or not item.is_file():
                continue
            ch_no = extract_chapter_number(item)
            if ch_no is None:
                continue
            if not is_within_root(root, item):
                continue
            if ch_no >= chapter:
                skipped_future_files.append(item.relative_to(root).as_posix())
            else:
                prior_chapters.append((ch_no, item))

    by_num: dict[int, Path] = {}
    for ch_no, p in prior_chapters:
        by_num.setdefault(ch_no, p)
    chosen_nums = sorted(by_num.keys())[-recent_chapters:] if recent_chapters > 0 else []
    for ch_no in chosen_nums:
        _add_file(by_num[ch_no], f"prior_ch_{ch_no:02d}")

    effective_tail = min(tail_chars, max_chars)
    context_text, included_paths, truncated = _assemble_with_budget(
        sections, max_chars=max_chars, tail_reserve=effective_tail
    )

    return {
        "project_dir": root.as_posix(),
        "target_chapter": chapter,
        "read_only": True,
        "obsidian_enabled": False,
        "files_included": included_paths,
        "skipped_future_files": sorted(set(skipped_future_files)),
        "redacted_future_lines": redacted_total,
        "redacted_details": redacted_details,
        "char_count": len(context_text),
        "max_chars": max_chars,
        "tail_reserve": effective_tail,
        "truncated": truncated,
        "context": context_text,
    }


def search_prior_chapters(
    project_dir: Path,
    chapter: int,
    query: str,
    max_hits: int = 10,
) -> dict:
    """在已确认旧章（严格 < chapter，绝不读未来章）中按关键词检索原文细节，防写手遗忘或脑补。"""
    if chapter <= 1:
        return {"project_dir": str(project_dir), "target_chapter": chapter, "query": query, "hit_count": 0, "hits": []}
    if not query.strip():
        raise ValueError("search query 不能为空")
    root = project_dir.resolve(strict=True)
    chap_dir = root / "chapters"
    hits: list[dict] = []
    keywords = [k.strip() for k in re.split(r"[\s,，、]+", query.strip()) if k.strip()]
    if chap_dir.exists() and is_within_root(root, chap_dir):
        candidates: list[tuple[int, Path]] = []
        for p in sorted(chap_dir.iterdir()):
            if not p.is_file() or not is_within_root(root, p):
                continue
            ch_no = extract_chapter_number(p)
            if ch_no is not None and ch_no < chapter:
                candidates.append((ch_no, p))
        for ch_no, p in sorted(candidates, key=lambda x: x[0]):
            raw = read_text_strict(p).replace("\r\n", "\n")
            paras = [x.strip() for x in re.split(r"\n\s*\n+", raw) if x.strip()]
            for p_idx, para in enumerate(paras, start=1):
                if any(kw in para for kw in keywords):
                    hits.append({
                        "chapter": ch_no,
                        "file": p.relative_to(root).as_posix(),
                        "paragraph": p_idx,
                        "snippet": para[:160] + ("..." if len(para) > 160 else ""),
                    })
                    if len(hits) >= max_hits:
                        break
            if len(hits) >= max_hits:
                break
    return {
        "project_dir": root.as_posix(),
        "target_chapter": chapter,
        "query": query,
        "hit_count": len(hits),
        "hits": hits,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.4.0 安全前情采集（只读，优先保最近章结尾）")
    parser.add_argument("project_dir", help="作品根目录")
    parser.add_argument("--chapter", type=int, required=True, help="当前准备写的章号（严格过滤 >= N 的未来内容）")
    parser.add_argument("--recent-chapters", type=int, default=2, help="附带最近几章已写前情（默认 2）")
    parser.add_argument("--max-chars", type=int, default=3000, help="上下文最大字符预算（默认 3000，严格不超限）")
    parser.add_argument("--tail-chars", type=int, default=1000, help="为最近一章原文结尾预留的保底字符数（默认 1000）")
    parser.add_argument(
        "--file",
        action="append",
        default=[],
        help="额外读取项目内文件（支持相对路径或项目内绝对路径，可多次指定；项目外路径与符号链接会被拒绝）",
    )
    parser.add_argument("--search", help="可选：在旧章（< chapter）原文中按关键词检索具体细节（防道具/设定遗忘）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        if args.search:
            res = search_prior_chapters(Path(args.project_dir), chapter=args.chapter, query=args.search)
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(f"[SEARCH] 第 <{res['target_chapter']} 章检索「{res['query']}」命中 {res['hit_count']} 处：")
                for h in res["hits"]:
                    print(f"  - 第{h['chapter']}章 P{h['paragraph']} ({h['file']}): {h['snippet']}")
            return 0
        res = collect_context(
            Path(args.project_dir),
            chapter=args.chapter,
            recent_chapters=args.recent_chapters,
            max_chars=args.max_chars,
            tail_chars=args.tail_chars,
            extra_files=args.file,
        )
    except ValueError as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[SECURITY] {msg}", file=sys.stderr)
        return 4
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[IO_ERROR] {msg}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(
            f"# 前情上下文（目标第 {res['target_chapter']} 章 | 已纳入 {len(res['files_included'])} 文件 | "
            f"跳过未来文件 {len(res['skipped_future_files'])} | 脱敏未来行 {res['redacted_future_lines']} | "
            f"{res['char_count']}/{res['max_chars']} 字）\n\n{res['context']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
