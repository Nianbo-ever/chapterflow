"""Strict chapter number parsing/validation and future-fact leakage filtering (v0.2.2).

Covers:
- '第99章', 'ch99', 'chap99', 'chapter_99', bare '99章' (without '第')
- Cross-target ranges ('第3-12章', '3-12章', 'ch3-ch12' when target=5 -> redacted!)
- Multi-line future section blocks (e.g. '## 第10章 ...' or '### ch12 ...' until next peer/higher heading)
- Structured chapter range dictionaries (chapter_range / revealed_chapter / chapter_number)
"""

from __future__ import annotations

import re
from typing import Any

MIN_CHAPTER_NUM = 1
MAX_CHAPTER_NUM = 20000

CN_NUM_CLASS = r"零〇一二两三四五六七八九十百千"
CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}

INVALID_NEG_CHAPTER_RE = re.compile(
    r"(?:(?:^|[_\-\s/\\])(?:ch|chap|chapter|c)\s*-\s*\d+|第\s*-\s*\d+\s*章|^-\d+)",
    re.IGNORECASE,
)

CHAPTER_NUM_PATTERNS = [
    re.compile(r"第\s*(\d+)\s*章"),
    re.compile(r"(?:^|[_\s/\\])(?:ch|chap|chapter|c)[_\s]*0*(\d+)(?:\D|$)", re.IGNORECASE),
    re.compile(r"(?<!\d)(\d+)\s*章"),
    re.compile(r"^0*(\d+)(?:[_\-\s.]|$)"),
]
CN_CHAPTER_RE = re.compile(rf"第\s*([{CN_NUM_CLASS}]+)\s*章")
RANGE_RE = re.compile(
    rf"(?:第\s*)?(\d+|[{CN_NUM_CLASS}]+)\s*(?:章)?\s*[-–—~～至到]\s*(?:第\s*)?(\d+|[{CN_NUM_CLASS}]+)\s*章|"
    r"(?:^|[\s（(【\[,;，；、])(?:ch|chap|chapter)\s*0*(\d+)\s*[-–—~～至到]\s*(?:ch|chap|chapter)?\s*0*(\d+)(?=\D|$)",
    re.IGNORECASE,
)
ANY_CHAPTER_REF_RE = re.compile(
    rf"(?:第\s*(\d+|[{CN_NUM_CLASS}]+)\s*章|(?<![\dA-Za-z])(\d+)\s*章|(?:^|[\s（(【\[,;，；、/\\_\-])(?:ch|chap|chapter)[_\-\s]*0*(\d+)(?=\D|$))",
    re.IGNORECASE,
)
MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")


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


def validate_chapter_num(num: int | None, *, min_ch: int = MIN_CHAPTER_NUM, max_ch: int = MAX_CHAPTER_NUM) -> int:
    if num is None or isinstance(num, bool) or not isinstance(num, int):
        raise ValueError(f"invalid chapter number: {num!r}")
    if num < min_ch or num > max_ch:
        raise ValueError(f"chapter number out of allowed range [{min_ch}, {max_ch}]: {num}")
    return num


def extract_chapter_num(text: str) -> int | None:
    """Extract a valid positive chapter number; reject 0, negative numbers, and extreme outliers."""
    if not text:
        return None
    if INVALID_NEG_CHAPTER_RE.search(text):
        return None
    for pat in CHAPTER_NUM_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                val = int(m.group(1))
            except ValueError:
                return None
            if MIN_CHAPTER_NUM <= val <= MAX_CHAPTER_NUM:
                return val
            return None
    m_cn = CN_CHAPTER_RE.search(text)
    if m_cn:
        val = chinese_to_int(m_cn.group(1))
        if val is not None and MIN_CHAPTER_NUM <= val <= MAX_CHAPTER_NUM:
            return val
    return None


def parse_chapter_range(text: str) -> tuple[int, int] | None:
    if not text or INVALID_NEG_CHAPTER_RE.search(text):
        return None
    m = RANGE_RE.search(text)
    if m:
        g1 = m.group(1) or m.group(3)
        g2 = m.group(2) or m.group(4)
        lo = chinese_to_int(g1) if g1 else None
        hi = chinese_to_int(g2) if g2 else None
        if lo is not None and hi is not None:
            if lo < MIN_CHAPTER_NUM or hi > MAX_CHAPTER_NUM:
                return None
            return (min(lo, hi), max(lo, hi))
    single = extract_chapter_num(text)
    if single is not None:
        return (single, single)
    return None


def is_structured_future(obj: dict[str, Any], target_chapter: int, *, allow_target_itself: bool = False) -> bool:
    """Check structured chapter-range metadata against target_chapter."""
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    for key in ("revealed_chapter", "chapter_number", "plantedChapter", "startChapter", "chapter"):
        val = obj.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= threshold:
            return True
    rng = obj.get("chapter_range")
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        hi = max(int(x) for x in rng if isinstance(x, int) and not isinstance(x, bool)) if any(isinstance(x, int) for x in rng) else None
        if hi is not None and hi >= threshold:
            return True
    return False


def line_mentions_future_chapter(line: str, target_chapter: int, *, allow_target_itself: bool = False) -> bool:
    """Return True if a line references any chapter OR cross-target range reaching >= threshold."""
    if target_chapter <= 0:
        return False
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    # Ranges: block if UPPER bound reaches >= threshold (catches cross-target '第3-12章' when target=5!).
    for m in RANGE_RE.finditer(line):
        g1 = m.group(1) or m.group(3)
        g2 = m.group(2) or m.group(4)
        lo = chinese_to_int(g1) if g1 else None
        hi = chinese_to_int(g2) if g2 else None
        if lo is not None and hi is not None and max(lo, hi) >= threshold:
            return True
    for m in ANY_CHAPTER_REF_RE.finditer(line):
        tok = m.group(1) or m.group(2) or m.group(3)
        val = chinese_to_int(tok) if tok else None
        if val is not None and val >= threshold:
            return True
    return False


def path_has_future_chapter(rel_path: str, target_chapter: int) -> bool:
    """Return True if a relative file path/name references a chapter or cross-target range >= target_chapter."""
    if not rel_path or target_chapter <= 0:
        return False
    return line_mentions_future_chapter(rel_path, target_chapter, allow_target_itself=False)


def filter_future_lines(
    text: str,
    target_chapter: int,
    *,
    allow_target_itself: bool = False,
    mode: str = "write",
) -> tuple[str, int]:
    """Structurally strip lines AND multi-line future heading blocks referencing future chapters.

    Covers: '第99章', 'ch99', '99章', cross-target ranges ('第3-12章'), and multi-line Markdown
    sections headed by a future chapter reference until next heading of equal or higher level.
    """
    if not text:
        return "", 0
    kept: list[str] = []
    redacted = 0
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    skip_until_level: int | None = None

    for line in text.splitlines():
        hm = MD_HEADING_RE.match(line.strip())
        if hm:
            lvl = len(hm.group(1))
            if skip_until_level is not None and lvl <= skip_until_level:
                skip_until_level = None
            if skip_until_level is None:
                is_plan_ok = (mode == "conceive" and bool(re.search(r"预期回收窗口|目标[：:]|回收窗口", line)))
                if not is_plan_ok and line_mentions_future_chapter(line, threshold, allow_target_itself=False):
                    skip_until_level = lvl
                    redacted += 1
                    continue
        if skip_until_level is not None:
            redacted += 1
            continue

        if mode == "conceive" and re.search(r"预期回收窗口|目标[：:]|回收窗口", line):
            kept.append(line)
            continue
        if line_mentions_future_chapter(line, threshold, allow_target_itself=False):
            redacted += 1
        else:
            kept.append(line)
    return "\n".join(kept).strip(), redacted
