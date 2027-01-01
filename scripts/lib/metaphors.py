"""Metaphor, implicit metaphor, personification, and imagery-stacking detector (v0.2.1).

Key fixes:
- Accepts Writer Packet / Brief budget: max_explicit, forbidden_domains, whitelist ([{phrase, reason}]).
- Whitelist ONLY exempts the exact matched metaphor span — NEVER the entire line!
- Whitelist entries missing a non-empty `reason` are rejected with a warning.
- Tightens budget automatically for short chapters (< short_chapter_word_threshold).
- Adds implicit metaphor, personification, and imagery-stacking candidate detectors with negative controls.
"""

from __future__ import annotations

import re
from typing import Any

from .metrics import count_segment_words, strip_frontmatter_preserve_lines

EXPLICIT_METAPHOR_RE = re.compile(
    r"(?:像[^，。！？\n]{1,10}?似的|好似|犹如|宛如|如同|仿佛|像是|好像|像(?:一[只条头柄把座股道阵场团抹片颗双尊盏]|个)?(?![素样往是]|个没事人)|似的)"
)

IMPLICIT_METAPHOR_RE = re.compile(
    r"(?:化作|变成|成了)一[只条头柄把座股道阵场团抹片颗双尊盏](?!正常|普通|标准|真实)|成了[^，。！？\n]{1,10}的(?:囚笼|牢笼|坟墓|傀儡|祭品|棋子|利刃|毒药|泥沼)"
)

PERSONIFICATION_RE = re.compile(
    r"(?:夜色|黑暗|城市|走廊|沉默|空气|恐惧|绝望|时间|命运|寒风|雨水|影子|霓虹|墙壁)(?:在|正|轻轻|缓缓|死死)?(?:吞没|啃噬|撕咬|嘲笑|喘息|盯住|盯着|低语|叹息|咆哮|哭泣|咽下|掐住|笼罩着他|逼近着)"
)

SOURCE_DOMAINS: dict[str, tuple[str, ...]] = {
    "water": ("潮水", "海浪", "浪潮", "溺水", "浮木", "汪洋", "波涛", "江河", "淹没", "漩涡", "雨幕"),
    "blade": ("利刃", "刀锋", "利剑", "匕首", "铁刃", "劈开", "切开", "割开", "锐利", "寒芒", "斩断"),
    "abyss": ("深渊", "黑洞", "无底洞", "地狱", "炼狱", "鬼门关", "泥沼"),
    "fire_weather": ("火山", "火焰", "烈焰", "熔岩", "雷霆", "风暴", "暴雨", "狂风", "飓风", "冰窖", "寒冰", "雪崩"),
    "beast": ("野兽", "猛兽", "恶狼", "饿狼", "毒蛇", "壁虎", "猎物", "獠牙", "怪物", "巨兽", "雄狮"),
    "machine_weight": ("重锤", "铁锤", "巨石", "泰山", "千斤", "齿轮", "绞肉机", "炸弹", "火药桶"),
}

FALSE_POSITIVE_PATTERNS = (
    re.compile(r"好像(?:要|会|是|在|没|不|有|刚|已经|听见|看到|觉得|说过)"),
    re.compile(r"像(?:什么|怎么|这样|那样|他|她|我|你)(?!(?:一|般|似的))"),
)


def _detect_domains(text: str) -> list[str]:
    return [dom for dom, kws in SOURCE_DOMAINS.items() if any(kw in text for kw in kws)]


def _span_whitelisted(line: str, m_start: int, m_end: int, valid_wl: list[str]) -> str | None:
    """Return matched whitelist phrase ONLY if that phrase specifically overlaps the metaphor span."""
    for phrase in valid_wl:
        idx = line.find(phrase)
        while idx >= 0:
            p_end = idx + len(phrase)
            # Must overlap the actual metaphor marker span [m_start, m_end)!
            if idx <= m_start and p_end >= m_end:
                return phrase
            if max(idx, m_start) < min(p_end, m_end):
                return phrase
            idx = line.find(phrase, idx + 1)
    return None


def audit_metaphors(
    text: str,
    *,
    max_per_2000_words: int = 2,
    max_per_1000_words: float = 1.0,
    short_chapter_word_threshold: int = 1000,
    short_chapter_max_explicit: int = 1,
    forbid_adjacent_paragraphs: bool = True,
    max_per_paragraph: int = 1,
    forbidden_domains: list[str] | None = None,
    whitelist: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    body, line_offset = strip_frontmatter_preserve_lines(text)

    # Validate whitelist entries: require non-empty phrase AND non-empty reason!
    valid_wl: list[str] = []
    wl_warnings: list[dict[str, Any]] = []
    for entry in (whitelist or []):
        phrase = str(entry.get("phrase") or "").strip() if isinstance(entry, dict) else ""
        reason = str(entry.get("reason") or "").strip() if isinstance(entry, dict) else ""
        if not phrase:
            continue
        if not reason:
            wl_warnings.append({
                "rule": "whitelist_missing_reason",
                "severity": "REVIEW_REQUIRED",
                "detail": f"白名单条目 '{phrase}' 缺少 reason，已拒绝豁免",
            })
            continue
        valid_wl.append(phrase)

    forb_doms = {str(d).strip() for d in (forbidden_domains or []) if str(d).strip()}

    lines = body.splitlines()
    title_idx: int | None = None
    for i, ln in enumerate(lines):
        if ln.strip():
            if re.match(r"^\s*#{1,3}\s+", ln):
                title_idx = i
            break

    total_words = 0
    hits: list[dict[str, Any]] = []
    exempted_hits: list[dict[str, Any]] = []
    implicit_candidates: list[dict[str, Any]] = []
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
            if any(fp.search(stripped[m.start():min(len(stripped), m.end() + 6)]) for fp in FALSE_POSITIVE_PATTERNS):
                continue
            wl_hit = _span_whitelisted(stripped, m.start(), m.end(), valid_wl)
            if wl_hit:
                exempted_hits.append({"line": real_line, "marker": m.group(0), "phrase": wl_hit})
                continue
            # Local span window for domain attribution (avoid blaming adjacent whitelisted phrase's nouns!).
            dom_win = stripped[max(0, m.start() - 2):min(len(stripped), m.end() + 14)]
            domains = _detect_domains(dom_win)
            entry = {
                "paragraph_index": para_index,
                "line": real_line,
                "marker": m.group(0),
                "context": stripped[max(0, m.start() - 6):min(len(stripped), m.end() + 14)],
                "domains": domains,
            }
            hits.append(entry)
            p_matches.append(entry)

        # Implicit metaphor & personification candidates.
        for m in IMPLICIT_METAPHOR_RE.finditer(stripped):
            if _span_whitelisted(stripped, m.start(), m.end(), valid_wl):
                continue
            implicit_candidates.append({
                "rule": "implicit_metaphor_candidate",
                "line": real_line,
                "paragraph_index": para_index,
                "match": m.group(0),
                "domains": _detect_domains(m.group(0)),
            })
        for m in PERSONIFICATION_RE.finditer(stripped):
            if _span_whitelisted(stripped, m.start(), m.end(), valid_wl):
                continue
            implicit_candidates.append({
                "rule": "personification_candidate",
                "line": real_line,
                "paragraph_index": para_index,
                "match": m.group(0),
            })

        p_domains = _detect_domains(stripped)
        # Imagery stacking without explicit markers (3+ domain keywords or 2+ distinct domains in one para).
        kw_count = sum(1 for dom_kws in SOURCE_DOMAINS.values() for kw in dom_kws if kw in stripped)
        if not p_matches and (len(p_domains) >= 2 or kw_count >= 3):
            implicit_candidates.append({
                "rule": "imagery_stacking_candidate",
                "line": real_line,
                "paragraph_index": para_index,
                "match": f"domains={p_domains}, imagery_hits={kw_count}",
            })

        if p_matches:
            para_hits.append((para_index, real_line, p_matches, p_domains))

    count = len(hits)
    density_per_1000 = round(count * 1000.0 / max(1, total_words), 2)
    if total_words < short_chapter_word_threshold:
        allowed_for_len = min(max_per_2000_words, short_chapter_max_explicit)
    elif total_words <= 2200:
        allowed_for_len = max_per_2000_words
    else:
        allowed_for_len = max(1, int(round(max_per_2000_words * (total_words / 2000.0))))

    warnings: list[dict[str, Any]] = list(wl_warnings)
    if count > allowed_for_len:
        warnings.append({
            "rule": "metaphor_budget_exceeded",
            "severity": "REVIEW_REQUIRED",
            "detail": f"检测到 {count} 处显性比喻（密度 {density_per_1000}/千字），超过当前篇幅预算 {allowed_for_len}",
        })
    elif total_words >= 400 and density_per_1000 > max_per_1000_words:
        warnings.append({
            "rule": "metaphor_density_high",
            "severity": "REVIEW_REQUIRED",
            "detail": f"每千字显性比喻密度 {density_per_1000} > 阈值 {max_per_1000_words}",
        })

    # Forbidden source domain violations.
    for h in hits:
        bad_d = [d for d in h["domains"] if d in forb_doms]
        if bad_d:
            warnings.append({
                "rule": "forbidden_metaphor_domain",
                "severity": "REVIEW_REQUIRED",
                "line": h["line"],
                "paragraph_index": h["paragraph_index"],
                "detail": f"第 {h['paragraph_index']} 段比喻命中禁用来源域: {', '.join(bad_d)}",
            })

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

    for ic in implicit_candidates:
        warnings.append({
            "rule": ic["rule"],
            "severity": "REVIEW_REQUIRED",
            "line": ic["line"],
            "paragraph_index": ic["paragraph_index"],
            "detail": f"疑似隐喻/拟人/意象堆叠候选: {ic['match']}",
        })

    status = "REVIEW_REQUIRED" if warnings else "PASS"
    return {
        "status": status,
        "note": "仅发现显性/隐性比喻、拟人与来源域候选；白名单按比喻跨度精确豁免并要求 reason。",
        "total_words": total_words,
        "explicit_metaphor_count": count,
        "exempted_count": len(exempted_hits),
        "implicit_candidate_count": len(implicit_candidates),
        "density_per_1000_words": density_per_1000,
        "budget_allowed": allowed_for_len,
        "forbidden_domains": sorted(forb_doms),
        "warnings_count": len(warnings),
        "hits": hits,
        "exempted_hits": exempted_hits,
        "implicit_candidates": implicit_candidates,
        "warnings": warnings,
    }


def format_metaphor_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 比喻与意象检查 | 显性:{report['explicit_metaphor_count']}/{report['budget_allowed']} "
        f"| 豁免:{report.get('exempted_count', 0)} | 隐性/拟人候选:{report.get('implicit_candidate_count', 0)} "
        f"| 密度:{report['density_per_1000_words']}/千字 | 警告:{report['warnings_count']}",
    ]
    for w in report["warnings"][:15]:
        loc = f"L{w['line']} " if "line" in w else ""
        lines.append(f"  [REVIEW] {loc}{w['rule']}: {w['detail']}")
    return lines
