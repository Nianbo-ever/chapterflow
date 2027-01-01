#!/usr/bin/env python3
"""ChapterFlow v0.2 prose purity, AI-slop, language-integrity, metaphor, and entity precheck."""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.atomic_io import reject_symlink_path  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.entities import audit_entities, load_registry  # noqa: E402
from lib.language_integrity import audit_language_integrity  # noqa: E402
from lib.metaphors import audit_metaphors  # noqa: E402
from lib.metrics import CJK_RE, QUOTE_RE, count_segment_words, strip_frontmatter_preserve_lines  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, map_exception_to_exit_code  # noqa: E402

AUTHOR_CANONICAL_ALIASES = {
    "肘子": "会说话的肘子", "会说话的肘子": "会说话的肘子", "zhouzi": "会说话的肘子",
    "三九": "三九音域", "三九音域": "三九音域", "sanjiu": "三九音域",
    "卖报": "卖报小郎君", "卖报小郎君": "卖报小郎君", "maibao": "卖报小郎君",
    "乌贼": "爱潜水的乌贼", "爱潜水的乌贼": "爱潜水的乌贼", "wuzei": "爱潜水的乌贼",
    "狐尾": "狐尾的笔", "狐尾的笔": "狐尾的笔", "huwei": "狐尾的笔",
    "杀虫队": "杀虫队队员", "杀虫队队员": "杀虫队队员", "shachong": "杀虫队队员",
    "佛前": "佛前献花", "佛前献花": "佛前献花", "foqian": "佛前献花",
    "小花": "张小花", "张小花": "张小花", "zhangxiaohua": "张小花",
    "三风": "三风11", "三风11": "三风11", "sanfeng": "三风11",
    "江南": "江南", "jiangnan": "江南",
    "柳岸": "柳岸花又明", "柳岸花又明": "柳岸花又明", "liuanhuayouming": "柳岸花又明",
}

BLOCKING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "workflow_jargon_leak",
        re.compile(
            r"(?:\b(?:chapterflow|novel-architect|novel-writer|novel-critic|novel-polisher|"
            r"Auto-Flow|Write-Flow|Logic Gate|Reader Gate|Comprehension Gate|"
            r"NEED_REVISION|STOP_FOR_AUTHOR|REVIEW_REQUIRED|PASS_WITH_NOTES|"
            r"check_chapter\.py|count_words\.py|lint_prose\.py|query_benchmarks\.py|init_memory\.py|"
            r"build_context\.py|promote_chapter\.py|sync_obsidian\.py|"
            r"chapter-brief|chapter-report|arc-conception|writer-packet|sidecar|drafts/)\b|"
            r"一级背景|二级剧情设定|三级核心规则|上下文构思采集包)"
        ),
    ),
    (
        "meta_report_leak",
        re.compile(r"(?:设定一致性核对表|红线核对|自检报告|字数统计|本章新创名词|未升格为\s*Canon|质检与记忆增量卡|<!--|-->)"),
    ),
    ("placeholder_or_code_leak", re.compile(r"(?:\[待补充\]|\{待填\}|TODO:|FIXME:|```)")),
    ("markdown_bold_in_prose", re.compile(r"\*\*[^*\n]{1,100}\*\*")),
    (
        "obsidian_syntax_leak",
        re.compile(r"(?:!?\[\[[^\]\n]{1,120}\]\]|%%[^%\n]{0,200}%%|^\s*%%\s*$|^\s*>\s*\[![a-zA-Z0-9_-]+\]|==[^=\n]{1,120}==)"),
    ),
]

AI_SLOP_PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    ("cliche_buyoude", re.compile(r"不由得|禁不住|情不自禁"), 1),
    ("cliche_yisi_combo", re.compile(r"(?:闪过|掠过|浮现|泛起|透出|带着)一丝(?:难以察觉|不易察觉|复杂|冰冷|苦涩|诡异|异样|莫名|冷笑|嘲讽|狠厉)"), 0),
    ("cliche_kongqi", re.compile(r"空气(?:仿佛|似乎|瞬间)?凝固|时间(?:仿佛|似乎)静止"), 0),
    ("cliche_zuijiao", re.compile(r"嘴角(?:微微)?(?:勾起|扬起|浮现|扯出)一抹"), 0),
    ("cliche_shenxi", re.compile(r"深吸(?:了)?一口气"), 1),
    ("cliche_yanshen", re.compile(r"眼神(?:中|里)?闪过|眸中闪过|瞳孔(?:骤然|猛地)一缩"), 1),
    ("cliche_xinzhong", re.compile(r"心中暗道|心里暗想|暗自思忖|不禁感叹"), 0),
    ("cliche_fangfu", re.compile(r"仿佛在诉说|宛如一头|犹如实质"), 0),
    ("cliche_body_ticks", re.compile(r"指节(?:发白|泛白|捏得发白)|垂下眼眸|垂眸|顿了半拍|喉结(?:微微)?滚动|骨节分明"), 1),
    ("cliche_vague_modifiers", re.compile(r"说不清道不明|莫名地感到|仿佛某种|意味深长地|若有所思地"), 1),
    ("cliche_bushi_ershi", re.compile(r"不是[^，。！？\n]{1,18}[，,]?而是"), 1),
    ("cliche_bujin_gengshi", re.compile(r"不仅仅?是?[^，。！？\n]{1,20}[，,]?更是"), 0),
    ("cliche_essay_tone", re.compile(r"值得注意的是|不可否认的是|换句话说|总而言之|归根结底|从某种意义上"), 0),
    (
        "cliche_weak_ending",
        re.compile(r"这一切(?:才)?刚刚开始|更大的(?:风暴|危机|麻烦|阴谋)(?:正在|即将)?(?:酝酿|到来|等待)|真正的(?:较量|战斗|考验)(?:才)?(?:刚刚|正式)?(?:开始|拉开帷幕)"),
        0,
    ),
    ("meta_narration_leak", re.compile(r"正如前文所述|正如上章所说|读者可能会"), 0),
    ("overused_si_cliche", re.compile(r"死死(?:盯着|扣住|咬住|贴着|攥着|拉着|按住|护着|抓着)|死寂|焊死|锁死|堵死|钉死|卡死|压死|踩死|死守|死磕|死局|死地|死穴|死命|死咬|死撑|死扛|死活"), 1),
    ("tomato_compliance_alert", re.compile(r"海洛因|冰毒|摇头丸|鸦片|开膛破肚|肠穿肚烂|脑浆迸裂"), 0),
]

EM_DASH_NON_INTERRUPT_RE = re.compile(r"——(?![”」』\"])")
EXCLAM_RE = re.compile(r"！")


def normalize_authors(name: str | None) -> list[str]:
    if not name:
        return []
    out: list[str] = []
    for part in re.split(r"[,，+/|、]+", name):
        k = part.strip()
        if not k:
            continue
        val = AUTHOR_CANONICAL_ALIASES.get(k) or AUTHOR_CANONICAL_ALIASES.get(k.lower()) or k
        if val not in out:
            out.append(val)
    return out


def _check_tail_compression(prose_paras: list[tuple[int, str, int]]) -> dict[str, Any] | None:
    total = sum(w for _, _, w in prose_paras)
    if total < 1200 or len(prose_paras) < 12:
        return None
    half = total / 2.0
    first, second, acc = [], [], 0
    for item in prose_paras:
        if acc < half:
            first.append(item)
            acc += item[2]
        else:
            second.append(item)
    if len(first) < 4 or len(second) < 4:
        return None

    def stats(items: list[tuple[int, str, int]]) -> tuple[float, float]:
        words = sum(w for _, _, w in items)
        avg = words / max(1, len(items))
        dw = sum(count_segment_words(m.group(0)) for _, t, _ in items for m in QUOTE_RE.finditer(t))
        return round(avg, 1), round(dw * 100.0 / max(1, words), 1)

    fa, fd = stats(first)
    sa, sd = stats(second)
    if (sa >= fa * 1.65 and sa >= 55.0) or (fd >= 22.0 and sd <= 6.0 and sa >= fa * 1.35):
        return {
            "severity": "REVIEW_REQUIRED",
            "rule": "tail_compression_risk",
            "count": 1,
            "max_allowed": 0,
            "examples": [{"line": second[0][0], "snippet": f"前半均段 {fa}/对话 {fd}% -> 后半均段 {sa}/对话 {sd}%"}],
        }
    return None


def _check_rhythm(prose_paras: list[tuple[int, str, int]]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    if len(prose_paras) >= 20:
        lens = [w for _, _, w in prose_paras if w > 0]
        if len(lens) >= 20:
            mean_len = statistics.mean(lens)
            cv = statistics.pstdev(lens) / max(1.0, mean_len)
            if mean_len >= 22.0 and cv < 0.28:
                hits.append({
                    "severity": "REVIEW_REQUIRED",
                    "rule": "monotonous_paragraph_rhythm",
                    "count": 1,
                    "max_allowed": 0,
                    "examples": [{"line": prose_paras[0][0], "snippet": f"段落方差过低（均段 {mean_len:.1f}, CV={cv:.2f}）"}],
                })
    return hits


def _load_memory_rules(project_root: Path | None) -> tuple[list[tuple[str, str]], list[str]]:
    if project_root is None:
        return [], []
    forbidden_aliases: list[tuple[str, str]] = []
    setting_p = project_root / "memory" / "setting.md"
    if setting_p.is_file():
        in_table = False
        for line in read_text_strict(setting_p).splitlines():
            s = line.strip()
            if "专有名词唯一锁定表" in s or re.match(r"^##\s*3\.", s):
                in_table = True
                continue
            if in_table and s.startswith("## "):
                break
            if not in_table or not s.startswith("|"):
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) < 3 or cols[0] in ("类别", "---") or set(cols[0]) <= {"-", ":"}:
                continue
            canonical, aliases_cell = cols[1], cols[2]
            if "{" in aliases_cell or aliases_cell in {"", "无", "暂无", "-"}:
                continue
            for raw_a in re.split(r"[、，,；;/|]+", aliases_cell):
                a = raw_a.strip().strip("“”\"'‘’")
                if len(a) >= 2 and a != canonical:
                    forbidden_aliases.append((a, canonical))

    cooldown_terms: list[str] = []
    ledger_p = project_root / "memory" / "ledger.md"
    if ledger_p.is_file():
        in_cd = False
        for line in read_text_strict(ledger_p).splitlines():
            s = line.strip()
            if "冷却表" in s or "重复风险提示" in s or re.match(r"^##\s*3\.", s):
                in_cd = True
                continue
            if in_cd and s.startswith("## "):
                break
            if not in_cd or not s.startswith("- ") or "{无}" in s or "第 N" in s:
                continue
            parts = re.split(r"[：:]", s, maxsplit=1)
            if len(parts) < 2:
                continue
            for raw_t in re.split(r"[、，,；;/|]+", parts[1].strip()):
                t = raw_t.strip().strip("“”\"'‘’")
                if len(t) >= 2 and t not in cooldown_terms:
                    cooldown_terms.append(t)
    return forbidden_aliases, cooldown_terms


def lint_file(
    file_path: Path,
    author: str | None = None,
    platform: str = "tomato",
    project_dir: str | None = None,
    no_memory: bool = False,
    registry_path: str | None = None,
    include_quality_gates: bool = True,
) -> tuple[dict[str, Any], int]:
    try:
        reject_symlink_path(file_path)
        raw = read_text_strict(file_path)
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return {"error": msg}, code

    canonical_authors = normalize_authors(author)
    author_set = set(canonical_authors)
    body, line_offset = strip_frontmatter_preserve_lines(raw)
    lines = body.splitlines()

    title_idx: int | None = None
    for i, ln in enumerate(lines):
        if ln.strip():
            if re.match(r"^\s*#{1,3}\s+", ln):
                title_idx = i
            break

    blocking_hits: list[dict[str, Any]] = []
    prose_lines: list[tuple[int, str]] = []
    for i, ln in enumerate(lines):
        real_no = i + 1 + line_offset
        if i == title_idx:
            continue
        prose_lines.append((real_no, ln))
        for rule_id, pat in BLOCKING_PATTERNS:
            for m in pat.finditer(ln):
                blocking_hits.append({
                    "severity": "BLOCKING",
                    "rule": rule_id,
                    "line": real_no,
                    "match": m.group(0),
                    "snippet": ln.strip()[:80],
                })

    active_patterns = list(AI_SLOP_PATTERNS)
    em_limit = 0 if (author_set and author_set.issubset({"会说话的肘子", "佛前献花"})) else (14 if "张小花" in author_set else 8)
    active_patterns.append(("overused_em_dash", EM_DASH_NON_INTERRUPT_RE, em_limit))
    if author_set == {"佛前献花"}:
        active_patterns.append(("author_foqian_exclam_overload", EXCLAM_RE, 2))

    review_hits: list[dict[str, Any]] = []
    advisories: list[dict[str, Any]] = []

    for rule_id, pat, max_allowed in active_patterns:
        matches = [
            {"line": ln_no, "match": m.group(0), "snippet": line.strip()[:60]}
            for ln_no, line in prose_lines
            for m in pat.finditer(line)
        ]
        if len(matches) > max_allowed:
            review_hits.append({
                "severity": "REVIEW_REQUIRED",
                "rule": rule_id,
                "count": len(matches),
                "max_allowed": max_allowed,
                "examples": matches[:5],
            })

    # Wall-of-text detection.
    prose_paras: list[tuple[int, str, int]] = []
    long_paras: list[dict[str, Any]] = []
    p_idx = 0
    for ln_no, line in prose_lines:
        s = line.strip()
        if not s or re.match(r"^(?:#{1,6}\s+|[-*_]{3,}\s*)$", s):
            continue
        p_idx += 1
        wl = count_segment_words(s)
        prose_paras.append((ln_no, s, wl))
        if wl > 200:
            long_paras.append({"paragraph_index": p_idx, "line": ln_no, "words": wl, "preview": s[:40] + "…"})
    wall_limit = 0 if platform == "tomato" else 1
    if len(long_paras) > wall_limit:
        review_hits.append({
            "severity": "REVIEW_REQUIRED",
            "rule": "wall_of_text_paragraphs",
            "count": len(long_paras),
            "max_allowed": wall_limit,
            "examples": long_paras[:4],
        })

    # Tail compression and rhythm variance.
    tc = _check_tail_compression(prose_paras)
    if tc:
        review_hits.append(tc)
    review_hits.extend(_check_rhythm(prose_paras))

    # v0.2: integrated language integrity, metaphor budget, and entity governance!
    lang_report = audit_language_integrity(raw) if include_quality_gates else None
    meta_report = audit_metaphors(raw) if include_quality_gates else None

    linked_project: Path | None = None
    if not no_memory:
        if project_dir:
            p = Path(project_dir).resolve()
            linked_project = p if p.is_dir() else None
        else:
            r = file_path.resolve()
            for par in (r.parent, r.parent.parent):
                if (par / "memory").is_dir():
                    linked_project = par
                    break

    reg_data = None
    if registry_path:
        reg_data = load_registry(Path(registry_path))
    elif linked_project and (linked_project / "memory" / "entity_registry.json").is_file():
        reg_data = load_registry(linked_project / "memory" / "entity_registry.json")

    ent_report = audit_entities(raw, registry=reg_data) if include_quality_gates else None

    if lang_report:
        for d in lang_report["deterministic_issues"]:
            review_hits.append({
                "severity": "REVIEW_REQUIRED",
                "rule": d["rule"],
                "count": 1,
                "max_allowed": 0,
                "examples": [{"line": d["line"], "snippet": d["detail"]}],
            })
        for c in lang_report["semantic_candidates"]:
            review_hits.append({
                "severity": "REVIEW_REQUIRED",
                "rule": c["rule"],
                "count": 1,
                "max_allowed": 0,
                "examples": [{"line": c["line"], "snippet": c["detail"]}],
            })
    if meta_report:
        for w in meta_report["warnings"]:
            review_hits.append({
                "severity": "REVIEW_REQUIRED",
                "rule": w["rule"],
                "count": 1,
                "max_allowed": 0,
                "examples": [{"line": w.get("line", 0), "snippet": w["detail"]}],
            })
    if ent_report:
        for h in ent_report["drift_hits"]:
            blocking_hits.append({"severity": "BLOCKING", "rule": h["rule"], "line": h["line"], "match": f"{h['found']}->{h['canonical']}", "snippet": h["context"]})
        for h in ent_report["pollution_hits"]:
            blocking_hits.append({"severity": "BLOCKING", "rule": h["rule"], "line": h["line"], "match": h["found"], "snippet": h["context"]})
        if ent_report["unregistered_candidates"] or ent_report["budget_exceeded"] or ent_report["collisions"]:
            review_hits.append({
                "severity": "REVIEW_REQUIRED",
                "rule": "entity_governance_candidates",
                "count": ent_report["review_required_count"],
                "max_allowed": 0,
                "examples": [
                    {"line": c["first_line"], "snippet": f"{c['name']} (conf={c['confidence']})"}
                    for c in ent_report["unregistered_candidates"][:5]
                ],
            })

    # Legacy memory table drift (BLOCKING) & imagery cooldown downgraded to advisory risk hint!
    forbidden_aliases, cooldown_terms = _load_memory_rules(linked_project)
    for alias, canonical in forbidden_aliases:
        for ln_no, line in prose_lines:
            if alias in line:
                blocking_hits.append({
                    "severity": "BLOCKING",
                    "rule": "proper_noun_drift",
                    "line": ln_no,
                    "match": f"{alias}（应统一为：{canonical}）",
                    "snippet": line.strip()[:80],
                })
    for term in cooldown_terms:
        hits = [{"line": ln_no, "snippet": line.strip()[:60]} for ln_no, line in prose_lines if term in line]
        if hits:
            # v0.2: downgraded from forced innovation blocker to non-blocking repetition risk hint!
            advisories.append({
                "severity": "INFO_RISK_HINT",
                "rule": f"imagery_repeat_hint({term})",
                "count": len(hits),
                "note": "仅作高辨识度意象重复风险提示；普通准确表达可保留，切勿为此硬造新比喻。",
                "examples": hits[:3],
            })

    status = "BLOCKED" if blocking_hits else ("REVIEW_REQUIRED" if review_hits else "PASS")
    return {
        "file": file_path.name,
        "platform": platform,
        "author": "+".join(canonical_authors) if canonical_authors else None,
        "status": status,
        "blocking_count": len(blocking_hits),
        "review_required_count": len(review_hits),
        "advisory_count": len(advisories),
        "blocking": blocking_hits,
        "review_required": review_hits,
        "advisories": advisories,
        "quality_gates": {
            "language": lang_report,
            "metaphors": meta_report,
            "entities": ent_report,
        },
    }, exit_codes.OK


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.2 正文纯净度与质量门禁脚本")
    parser.add_argument("file")
    parser.add_argument("--author", default=None)
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    parser.add_argument("--project", default=None)
    parser.add_argument("--registry", default=None)
    parser.add_argument("--no-memory", action="store_true")
    parser.add_argument("--no-quality-gates", action="store_true")
    parser.add_argument("--strict", action="store_true", default=True)
    parser.add_argument("--no-strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args()
        strict = not args.no_strict
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)

    result, err = lint_file(
        Path(args.file),
        author=args.author,
        platform=args.platform,
        project_dir=args.project,
        no_memory=args.no_memory,
        registry_path=args.registry,
        include_quality_gates=not args.no_quality_gates,
    )
    if err:
        return emit_error(err, result["error"], as_json=args.json)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(
            f"[{result['status']}] 平台:{result['platform']} | 阻断:{result['blocking_count']} | "
            f"复核:{result['review_required_count']} | 提示:{result['advisory_count']}"
        )
        for item in result["blocking"]:
            print(f"  [BLOCKING] L{item['line']} ({item['rule']}): {item['match']} -> {item['snippet']}")
        for item in result["review_required"][:15]:
            ex = item["examples"][0] if item.get("examples") else {}
            print(f"  [REVIEW] {item['rule']} (L{ex.get('line', '?')}): {ex.get('snippet', '')}")
        for adv in result["advisories"][:6]:
            print(f"  [HINT] {adv['rule']}: {adv['note']}")

    if result["blocking_count"] > 0:
        return exit_codes.CHECK_FAILED
    if strict and result["review_required_count"] > 0:
        return exit_codes.CHECK_FAILED
    return exit_codes.OK


if __name__ == "__main__":
    sys.exit(main())
