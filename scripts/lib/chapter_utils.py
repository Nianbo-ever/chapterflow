"""Strict chapter number parsing/validation and future-fact leakage filtering (v0.2.3).

Covers:
- '第99章', 'ch99', 'chap99', 'chapter_99', bare '99章'
- Cross-target ranges ('第3-12章', '3-12章', 'ch3-ch12') AND unlabeled structured ranges ('3-12', '03~12', [3,12])
- Multi-line future heading blocks AND non-heading indented/bullet/fenced multi-line blocks
- Unstructured forward-looking spoiler risk cue scanning (`scan_unstructured_future_risks`) so `write`
  context emits REVIEW_REQUIRED risk candidates instead of silently passing them.
"""

from __future__ import annotations

import hashlib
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
UNLABELED_RANGE_RE = re.compile(r"^\s*0*(\d+)\s*[-–—~～至到]\s*0*(\d+)\s*$")
ANY_CHAPTER_REF_RE = re.compile(
    rf"(?:第\s*(\d+|[{CN_NUM_CLASS}]+)\s*章|(?<![\dA-Za-z])(\d+)\s*章|(?:^|[\s（(【\[,;，；、/\\_\-])(?:ch|chap|chapter)[_\-\s]*0*(\d+)(?=\D|$))",
    re.IGNORECASE,
)
MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")

UNSTRUCTURED_SPOILER_CUE_RE = re.compile(
    r"(?:将来会|日后会|日后将|终局揭晓|最终反转|大结局|后来才知道|后来才发现|幕后真凶|未来真相|未来机密|"
    r"伏笔将在后面|留到后面揭晓|后文揭秘|后续才揭示|埋到后面|结局时才|其实一直是)"
)
QUARANTINE_PLACEHOLDER = "[已隔离未来风险原文，待人工核查]"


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


def parse_chapter_range(text: str, *, allow_unlabeled: bool = False) -> tuple[int, int] | None:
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
    if allow_unlabeled:
        mu = UNLABELED_RANGE_RE.match(text)
        if mu:
            lo, hi = int(mu.group(1)), int(mu.group(2))
            if MIN_CHAPTER_NUM <= lo <= MAX_CHAPTER_NUM and MIN_CHAPTER_NUM <= hi <= MAX_CHAPTER_NUM:
                return (min(lo, hi), max(lo, hi))
    single = extract_chapter_num(text)
    if single is not None:
        return (single, single)
    return None


def is_structured_future(obj: dict[str, Any], target_chapter: int, *, allow_target_itself: bool = False) -> bool:
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    for key in ("revealed_chapter", "chapter_number", "plantedChapter", "startChapter", "endChapter", "chapter"):
        val = obj.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val >= threshold:
            return True
        if isinstance(val, str):
            rng = parse_chapter_range(val, allow_unlabeled=True)
            if rng and rng[1] >= threshold:
                return True
    rng = obj.get("chapter_range")
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        ints = [int(x) for x in rng if isinstance(x, int) and not isinstance(x, bool)]
        if ints and max(ints) >= threshold:
            return True
    elif isinstance(rng, str):
        parsed = parse_chapter_range(rng, allow_unlabeled=True)
        if parsed and parsed[1] >= threshold:
            return True
    return False


def line_mentions_future_chapter(line: str, target_chapter: int, *, allow_target_itself: bool = False) -> bool:
    if target_chapter <= 0:
        return False
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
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
    if not rel_path or target_chapter <= 0:
        return False
    return line_mentions_future_chapter(rel_path, target_chapter, allow_target_itself=False)


def scan_unstructured_future_risks(text: str, source_label: str) -> list[dict[str, Any]]:
    """Surface unstructured spoiler-cue lines as opaque REVIEW_REQUIRED metadata (never echoes raw spoiler text!)."""
    risks: list[dict[str, Any]] = []
    if not text:
        return risks
    for idx, line in enumerate(text.splitlines(), 1):
        m = UNSTRUCTURED_SPOILER_CUE_RE.search(line)
        if m:
            digest = hashlib.sha256(line.encode("utf-8")).hexdigest()[:12]
            risks.append({
                "source": source_label,
                "line": idx,
                "cue": m.group(0),
                "severity": "REVIEW_REQUIRED",
                "quarantined": False,
                "content_sha256_prefix": digest,
            })
    return risks


def quarantine_unstructured_future_risks(text: str, source_label: str) -> tuple[str, list[dict[str, Any]]]:
    """Strip & replace unstructured future-spoiler lines (and indented continuation blocks) in write mode.

    Returns (sanitized_text, opaque_risk_records). Raw spoiler prose is NEVER retained in output!
    """
    if not text:
        return "", []
    out_lines: list[str] = []
    risks: list[dict[str, Any]] = []
    skip_indent_block: int | None = None

    for idx, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" \t"))
        if skip_indent_block is not None:
            if not stripped:
                skip_indent_block = None
                out_lines.append(line)
                continue
            if indent > skip_indent_block:
                digest = hashlib.sha256(line.encode("utf-8")).hexdigest()[:12]
                risks.append({
                    "source": source_label,
                    "line": idx,
                    "cue": "continuation_block",
                    "severity": "REVIEW_REQUIRED",
                    "quarantined": True,
                    "content_sha256_prefix": digest,
                })
                continue
            skip_indent_block = None

        m = UNSTRUCTURED_SPOILER_CUE_RE.search(line)
        if m:
            digest = hashlib.sha256(line.encode("utf-8")).hexdigest()[:12]
            risks.append({
                "source": source_label,
                "line": idx,
                "cue": m.group(0),
                "severity": "REVIEW_REQUIRED",
                "quarantined": True,
                "content_sha256_prefix": digest,
            })
            out_lines.append(f"{' ' * indent}{QUARANTINE_PLACEHOLDER}")
            if re.match(r"^(?:[-*+]|\d+\.)\s+", stripped) or stripped.endswith(("：", ":")):
                skip_indent_block = indent
        else:
            out_lines.append(line)
    return "\n".join(out_lines), risks


def filter_future_lines(
    text: str,
    target_chapter: int,
    *,
    allow_target_itself: bool = False,
    mode: str = "write",
) -> tuple[str, int]:
    """Structurally strip future lines, multi-line heading blocks, AND non-heading indented/bullet blocks."""
    if not text:
        return "", 0
    kept: list[str] = []
    redacted = 0
    threshold = (target_chapter + 1) if allow_target_itself else target_chapter
    skip_until_level: int | None = None
    skip_indent_block: int | None = None

    for line in text.splitlines():
        stripped = line.strip()
        indent = len(line) - len(line.lstrip(" \t"))
        hm = MD_HEADING_RE.match(stripped)

        if hm:
            skip_indent_block = None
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

        # Continuation lines of a non-heading future bullet/block (e.g. "- 第10章 秘密\n  后续详情").
        if skip_indent_block is not None:
            if not stripped:
                skip_indent_block = None
                kept.append(line)
                continue
            if indent > skip_indent_block:
                redacted += 1
                continue
            skip_indent_block = None

        if mode == "conceive" and re.search(r"预期回收窗口|目标[：:]|回收窗口", line):
            kept.append(line)
            continue
        if line_mentions_future_chapter(line, threshold, allow_target_itself=False):
            redacted += 1
            if re.match(r"^(?:[-*+]|\d+\.)\s+", stripped) or stripped.endswith(("：", ":")):
                skip_indent_block = indent
        else:
            kept.append(line)
    return "\n".join(kept).strip(), redacted
