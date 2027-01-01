"""Unified prose metrics, word counting, and statistical aggregation helpers."""

from __future__ import annotations

import re
import statistics
from typing import Any

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
WORD_RE = re.compile(r"[A-Za-z0-9]+")
NON_SPACE_RE = re.compile(r"\S")
FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
HEADING_OR_HR_RE = re.compile(r"^\s*(?:#{1,6}\s+.*|[-*_]{3,}\s*)$", re.MULTILINE)
SENT_SPLIT_RE = re.compile(r"[。！？…]+")
QUOTE_RE = re.compile(r"“[^”\n]{1,400}”|「[^」\n]{1,400}」|\"[^\"\n]{1,400}\"")


def strip_non_prose(text: str) -> str:
    text = text.lstrip("\ufeff")
    text = FRONTMATTER_RE.sub("", text)
    text = HTML_COMMENT_RE.sub("", text)
    text = FENCED_CODE_RE.sub("", text)
    text = HEADING_OR_HR_RE.sub("", text)
    return text


def strip_frontmatter_preserve_lines(raw: str) -> tuple[str, int]:
    cleaned = raw.lstrip("\ufeff")
    match = FRONTMATTER_RE.match(cleaned)
    if not match:
        return cleaned, 0
    return cleaned[match.end():], match.group(0).count("\n")


def extract_paragraphs(prose: str) -> list[str]:
    return [line.strip() for line in prose.splitlines() if line.strip()]


def extract_prose_paragraphs(text: str) -> tuple[str, list[str]]:
    cleaned = HTML_COMMENT_RE.sub("", text.lstrip("\ufeff"))
    cleaned = FRONTMATTER_RE.sub("", cleaned)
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


def count_segment_words(segment: str) -> int:
    return len(CJK_RE.findall(segment)) + len(WORD_RE.findall(segment))


def count_prose(text: str, include_punctuation: bool = False) -> dict[str, int]:
    prose = strip_non_prose(text)
    cjk_count = len(CJK_RE.findall(prose))
    alnum_words = len(WORD_RE.findall(prose))
    pure_total = cjk_count + alnum_words
    platform_total = len(NON_SPACE_RE.findall(prose))
    paragraphs = extract_paragraphs(prose)
    para_lengths = [count_segment_words(p) for p in paragraphs]
    long_paras = sum(1 for n in para_lengths if n > 200)
    total = platform_total if include_punctuation else pure_total
    avg_para = round(pure_total / len(paragraphs)) if paragraphs else 0
    return {
        "total_words": total,
        "pure_words": pure_total,
        "platform_chars_with_punct": platform_total,
        "cjk_chars": cjk_count,
        "alnum_tokens": alnum_words,
        "paragraph_count": len(paragraphs),
        "avg_words_per_paragraph": avg_para,
        "long_paragraphs_over_200": long_paras,
    }


def quantile_linear(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def aggregate_metric(records: list[dict[str, Any]], value_fn: Any, weight_key: str = "total_cjk_chars") -> dict[str, Any]:
    """Compute works-equal-weight median, IQR, char-weighted mean, missing count, and pooled status."""
    pairs: list[tuple[float, float]] = []
    missing = 0
    for rec in records:
        val = value_fn(rec)
        weight = rec.get(weight_key)
        if val is None or weight is None or weight <= 0:
            missing += 1
            continue
        pairs.append((float(val), float(weight)))
    if not pairs:
        return {
            "sample_count": 0,
            "missing_count": missing,
            "equal_weight_median": None,
            "iqr": [None, None],
            "char_weighted_mean": None,
            "chapter_pooled_median": None,
            "chapter_pooled_note": "unavailable: raw per-chapter arrays not stored in summary JSON",
        }
    vals = sorted(v for v, _ in pairs)
    total_w = sum(w for _, w in pairs)
    wmean = sum(v * w for v, w in pairs) / total_w
    return {
        "sample_count": len(pairs),
        "missing_count": missing,
        "equal_weight_median": round(statistics.median(vals), 2),
        "iqr": [round(quantile_linear(vals, 0.25), 2), round(quantile_linear(vals, 0.75), 2)],
        "char_weighted_mean": round(wmean, 2),
        "chapter_pooled_median": None,
        "chapter_pooled_note": "unavailable: raw per-chapter arrays not stored in summary JSON",
    }
