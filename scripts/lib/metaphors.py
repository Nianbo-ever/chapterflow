"""Metaphor and imagery density, adjacency, and mixed source-domain detector."""

from __future__ import annotations

import re
from typing import Any

from .metrics import count_segment_words, strip_frontmatter_preserve_lines

EXPLICIT_METAPHOR_RE = re.compile(
    r"(?:好似|犹如|宛如|如同|仿佛|像是|好像|像(?:一[只条头柄把座股道阵场团抹片颗双尊盏]|个)?(?![素样往是]|是|个没事人)|似的)"
)

# Heuristic source-domain buckets for mixed-metaphor warnings.
SOURCE_DOMAINS: dict[str, tuple[str, ...]] = {
    "water": ("潮水", "海浪", "浪潮", "溺水", "浮木", "汪洋", "波涛", "江河", "淹没", "漩涡", "雨幕"),
    "blade": ("利刃", "刀锋", "利剑", "匕首", "铁刃", "劈开", "切开", "割开", "锐利", "寒芒", "斩断"),
    "abyss": ("深渊", "黑洞", "无底洞", "地狱", "炼狱", "鬼门关", "泥沼"),
    "fire_weather": ("火山", "火焰", "烈焰", "熔岩", "雷霆", "风暴", "暴雨", "狂风", "飓风", "冰窖", "寒冰", "雪崩"),
    "beast": ("野兽", "猛兽", "恶狼", "饿狼", "毒蛇", "壁虎", "猎物", "獠牙", "怪物", "巨兽", "雄狮"),
    "machine_weight": ("重锤", "铁锤", "巨石", "泰山", "千斤", "机器", "齿轮", "绞肉机", "炸弹", "火药桶"),
}

# Non-metaphor colloquial exclusions for "像" / "好像".
FALSE_POSITIVE_PATTERNS = (
    re.compile(r"好像(?:要|会|是|在|没|不|有|刚|已经|听见|看到|觉得|说过)"),
    re.compile(r"像(?:什么|怎么|这样|那样|他|她|我|你)(?!(?:一|般|似的))"),
)


def _detect_domains(text: str) -> list[str]:
    found: list[str] = []
    for domain, kws in SOURCE_DOMAINS.items():
        if any(kw in text for kw in kws):
            found.append(domain)
    return found


def audit_metaphors(
    text: str,
    *,
    max_per_2000_words: int = 2,
    max_per_1000_words: float = 1.0,
    forbid_adjacent_paragraphs: bool = True,
    max_per_paragraph: int = 1,
    whitelist: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    body, line_offset = strip_frontmatter_preserve_lines(text)
    wl_phrases = [str(w.get("phrase") or "").strip() for w in (whitelist or []) if str(w.get("phrase") or "").strip()]

    lines = body.splitlines()
    title_idx: int | None = None
    for i, ln in enumerate(lines):
        if ln.strip():
            if re.match(r"^\s*#{1,3}\s+", ln):
                title_idx = i
            break

    total_words = 0
    hits: list[dict[str, Any]] = []
    para_hits: list[tuple[int, int, list[dict[str, Any]], list[str]]] = []
    para_index = 0

    for i, line in enumerate(lines):
        if i == title_idx:
            continue
        stripped = line.strip()
        if not stripped or re.match(r"^(?:#{1,6}\s+|[-*_]{3,}\s*)$", stripped):
            continue
        para_index += 1
        total_words += count_segment_words(stripped)
        real_line = i + 1 + line_offset

        p_matches: list[dict[str, Any]] = []
        for m in EXPLICIT_METAPHOR_RE.finditer(stripped):
            start = max(0, m.start() - 6)
            end = min(len(stripped), m.end() + 14)
            ctx = stripped[start:end]
            # Skip obvious non-metaphor "好像/像他".
            if any(fp.search(stripped[m.start():min(len(stripped), m.end() + 6)]) for fp in FALSE_POSITIVE_PATTERNS):
                continue
            if any(wl in stripped for wl in wl_phrases):
                continue
            domains = _detect_domains(stripped[max(0, m.start() - 4):min(len(stripped), m.end() + 16)])
            entry = {
                "paragraph_index": para_index,
                "line": real_line,
                "marker": m.group(0),
                "context": ctx,
                "domains": domains,
            }
            hits.append(entry)
            p_matches.append(entry)
        if p_matches:
            para_hits.append((para_index, real_line, p_matches, _detect_domains(stripped)))

    count = len(hits)
    density_per_1000 = round(count * 1000.0 / max(1, total_words), 2)
    allowed_for_len = max(1, int(round(max_per_2000_words * max(1.0, total_words / 2000.0))))
    if total_words <= 2200:
        allowed_for_len = max_per_2000_words

    warnings: list[dict[str, Any]] = []
    if count > allowed_for_len:
        warnings.append({
            "rule": "metaphor_budget_exceeded",
            "severity": "REVIEW_REQUIRED",
            "detail": f"检测到 {count} 处显性比喻标记（密度 {density_per_1000}/千字），超过当前篇幅预算 {allowed_for_len} 处",
        })
    elif total_words >= 400 and density_per_1000 > max_per_1000_words:
        warnings.append({
            "rule": "metaphor_density_high",
            "severity": "REVIEW_REQUIRED",
            "detail": f"每千字显性比喻密度 {density_per_1000} > 阈值 {max_per_1000_words}",
        })

    # Same-paragraph multiple metaphors & mixed source domains.
    for pidx, line_no, pms, p_domains in para_hits:
        if len(pms) > max_per_paragraph:
            warnings.append({
                "rule": "multi_metaphor_same_paragraph",
                "severity": "REVIEW_REQUIRED",
                "line": line_no,
                "paragraph_index": pidx,
                "detail": f"第 {pidx} 段同段含 {len(pms)} 处显性比喻（上限 {max_per_paragraph}）",
            })
        if len(p_domains) >= 2:
            warnings.append({
                "rule": "mixed_source_domains",
                "severity": "REVIEW_REQUIRED",
                "line": line_no,
                "paragraph_index": pidx,
                "detail": f"第 {pidx} 段疑似混用多个喻体来源域: {', '.join(p_domains)}",
            })

    # Adjacent-paragraph metaphor warning.
    if forbid_adjacent_paragraphs and len(para_hits) >= 2:
        for a, b in zip(para_hits, para_hits[1:]):
            if b[0] == a[0] + 1:
                warnings.append({
                    "rule": "adjacent_paragraph_metaphors",
                    "severity": "REVIEW_REQUIRED",
                    "line": b[1],
                    "paragraph_index": b[0],
                    "detail": f"相邻段落（第 {a[0]}、{b[0]} 段）连续使用显性比喻",
                })

    status = "REVIEW_REQUIRED" if warnings else "PASS"
    return {
        "status": status,
        "note": "脚本仅发现显性比喻候选与来源域风险；功能/来源/准确/唯一/不混杂五项最终由独立 Style Editor 判断。",
        "total_words": total_words,
        "explicit_metaphor_count": count,
        "density_per_1000_words": density_per_1000,
        "budget_allowed": allowed_for_len,
        "whitelist_applied": len(wl_phrases),
        "warnings_count": len(warnings),
        "hits": hits,
        "warnings": warnings,
    }


def format_metaphor_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 比喻与意象检查 | 显性比喻:{report['explicit_metaphor_count']}/{report['budget_allowed']} "
        f"| 密度:{report['density_per_1000_words']}/千字 | 警告:{report['warnings_count']}",
        f"  说明: {report['note']}",
    ]
    for w in report["warnings"]:
        loc = f"L{w['line']} " if "line" in w else ""
        lines.append(f"  [REVIEW] {loc}{w['rule']}: {w['detail']}")
    for h in report["hits"][:8]:
        dom = f" [{','.join(h['domains'])}]" if h["domains"] else ""
        lines.append(f"    - L{h['line']} 第{h['paragraph_index']}段 '{h['marker']}'{dom}: {h['context']}")
    return lines
