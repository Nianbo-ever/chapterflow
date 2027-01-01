"""Strict chapter number parsing/validation and future-fact leakage filtering."""

from __future__ import annotations

import re

MIN_CHAPTER_NUM = 1
MAX_CHAPTER_NUM = 20000

CN_NUM_CLASS = r"零〇一二两三四五六七八九十百千"
CN_DIGITS = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}

# Reject negative numbers explicitly (e.g. ch-3, 第-2章, -1).
INVALID_NEG_CHAPTER_RE = re.compile(
    r"(?:(?:^|[_\-\s/\\])(?:ch|chap|chapter|c)\s*-\s*\d+|第\s*-\s*\d+\s*章|^-\d+)",
    re.IGNORECASE,
)

CHAPTER_NUM_PATTERNS = [
    re.compile(r"第\s*(\d+)\s*章"),
    re.compile(r"(?:^|[_\s/\\])(?:ch|chap|chapter|c)[_\s]*0*(\d+)(?:\D|$)", re.IGNORECASE),
    re.compile(r"^0*(\d+)(?:[_\-\s.]|$)"),
]
CN_CHAPTER_RE = re.compile(rf"第\s*([{CN_NUM_CLASS}]+)\s*章")
RANGE_RE = re.compile(
    rf"第\s*(\d+|[{CN_NUM_CLASS}]+)\s*(?:章)?\s*[-–—~～至到]\s*(?:第\s*)?(\d+|[{CN_NUM_CLASS}]+)\s*章"
)
ANY_CHAPTER_REF_RE = re.compile(rf"第\s*(\d+|[{CN_NUM_CLASS}]+)\s*章")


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
        lo = chinese_to_int(m.group(1))
        hi = chinese_to_int(m.group(2))
        if lo is not None and hi is not None:
            if lo < MIN_CHAPTER_NUM or hi > MAX_CHAPTER_NUM:
                return None
            return (min(lo, hi), max(lo, hi))
    single = extract_chapter_num(text)
    if single is not None:
        return (single, single)
    return None


def line_mentions_future_chapter(line: str, target_chapter: int) -> bool:
    """Return True if a line references any chapter >= target_chapter (strictly future or unreached)."""
    if target_chapter <= 0:
        return False
    # Check ranges first: allow lines whose range starts before target_chapter? No — if end >= target
    # for spoilers, flag when start >= target_chapter (except foreshadowing window metadata which is handled separately).
    for m in ANY_CHAPTER_REF_RE.finditer(line):
        val = chinese_to_int(m.group(1))
        if val is not None and val >= target_chapter:
            return True
    return False


def path_has_future_chapter(rel_path: str, target_chapter: int) -> bool:
    """Return True if a relative file path/name explicitly references a chapter >= target_chapter."""
    if not rel_path or target_chapter <= 0:
        return False
    # Check ranges first (e.g. 第10-15章) and single chapter references (第12章 / ch09 / chapter_10).
    for m in RANGE_RE.finditer(rel_path):
        lo = chinese_to_int(m.group(1))
        hi = chinese_to_int(m.group(2))
        if lo is not None and hi is not None and min(lo, hi) >= target_chapter:
            return True
    for m in ANY_CHAPTER_REF_RE.finditer(rel_path):
        val = chinese_to_int(m.group(1))
        if val is not None and val >= target_chapter:
            return True
    for m in re.finditer(r"(?:^|[_\-\s/\\])(?:ch|chap|chapter|c)[_\-\s]*0*(\d+)(?:\D|$)", rel_path, re.IGNORECASE):
        val = int(m.group(1))
        if val >= target_chapter:
            return True
    return False


def filter_future_lines(
    text: str,
    target_chapter: int,
    *,
    allow_target_itself: bool = False,
    mode: str = "write",
) -> tuple[str, int]:
    """Structurally strip lines referencing future chapters.

    mode='write': strictly blocks future facts AND future recovery windows >= threshold.
    mode='conceive': allows explicit planning window headers ('预期回收窗口'/'目标:') to pass through.
    """
    if not text:
        return "", 0
    kept: list[str] = []
    redacted = 0
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    for line in text.splitlines():
        if mode == "conceive" and re.search(r"预期回收窗口|目标[：:]|回收窗口", line):
            kept.append(line)
            continue
        is_future = False
        for m in RANGE_RE.finditer(line):
            lo = chinese_to_int(m.group(1))
            if lo is not None and lo >= threshold:
                is_future = True
                break
        if not is_future:
            for m in ANY_CHAPTER_REF_RE.finditer(line):
                val = chinese_to_int(m.group(1))
                if val is not None and val >= threshold:
                    is_future = True
                    break
        if is_future:
            redacted += 1
        else:
            kept.append(line)
    return "\n".join(kept).strip(), redacted
