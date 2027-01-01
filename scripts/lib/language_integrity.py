"""Deterministic language integrity checks and semantic-review candidate extraction.

Clearly separates deterministic defects (punctuation pairing, duplicate chars/words,
missing/duplicate terminal punctuation, CN/ASCII punctuation mix) from semantic
candidates (fragment / missing subject or object / missing connector / pronoun distance /
ambiguous dialogue speaker) handed to the independent Language Proofreader.
"""

from __future__ import annotations

import re
from typing import Any

from .metrics import CJK_RE, strip_frontmatter_preserve_lines

ASCII_PUNCT_RE = re.compile(r"([\u4e00-\u9fff])([,.?!:;()])([\u4e00-\u9fff])")
ASCII_PUNCT_MAP = {",": "，", ".": "。", "?": "？", "!": "！", ":": "：", ";": "；", "(": "（", ")": "）"}
DUP_CHAR_RE = re.compile(r"([\u4e00-\u9fff])\1{2,}")
# Common accidental doubled 2-char words (exclude legitimate reduplications like 看看/想想/往往/慢慢).
DUP_BIGRAM_RE = re.compile(r"([\u4e00-\u9fff]{2})\1")
ALLOWED_BIGRAM_DUP = {"往往", "处处", "次次", "家家", "天天", "年年", "常常", "渐渐", "慢慢", "好好", "哈哈", "呵呵", "嘿嘿", "呜呜", "咚咚", "哗哗", "啪啪", "嘀嘀", "滴滴", "咔咔", "嗡嗡", "呼呼", "嘶嘶", "咯咯", "吱吱", "呜咽", "轻轻", "悄悄", "稳稳", "静静", "冷冷", "淡淡", "深深", "紧紧", "狠狠", "重重", "默默"}
DUP_TERMINAL_PUNCT_RE = re.compile(r"[。，；：、]{2,}|[！？]{4,}|。！|！。|。？|？。")

# Sentences/clauses that look truncated or missing subject/object/connector.
CONNECTOR_ONLY_CLAUSE_RE = re.compile(r"^(?:因为|所以|但是|可是|虽然|如果|只要|除非|于是|然后|而且|并且|不过)[，,、\s]*(?:所以|但是|可是|那么|就)?[。！？]?$")
DANGLING_OBJECT_VERB_RE = re.compile(
    r"(?:拿了|给了|看了|说了|打开了|关上了|放进|掏出|递给|推开|撞上|抓住|接过|放下|拿起|盯着|看到|听见|发现|以为|觉得|知道|决定|想要|因为|由于)[。！？]"
)
MISSING_SUBJECT_START_RE = re.compile(
    r"^(?:去了|回了|进了|出了|走了|跑了|坐下|站起|拿起|放下|打开|关上|看了|听了|说了|拿了|递了|没说话|没动|没看|没答|点了点头|摇了摇头|愣了一下|笑了笑)"
)
TERMINAL_OK_CHARS = tuple("。！？…—”」』》】）)\"'")
PRONOUN_RE = re.compile(r"(?<![其其其])(?:他|她|它)")
NUMBER_UNIT_RE = re.compile(r"(\d+|[一二两三四五六七八九十百千万]+)\s*(?:块|枚|张|颗|把|份|个|只|点)?\s*(信用点|灵晶|铜钱|银两|金币|锈币|块钱|元|米|公里|分钟|秒|小时|发|颗|枚|把)")

# Common easy typo candidates (high confidence only).
COMMON_TYPOS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"的说(?=[\s。！？，]|$)"), "常见错用（多余“的”或口癖）"),
    (re.compile(r"再\s*(?:不|也|没)\s*会"), "确认是否应为“再也不会”"),
    (re.compile(r"即然"), "错别字：应为“既然”"),
    (re.compile(r"帐本"), "异体/错别字建议：应为“账本”"),
    (re.compile(r"必须的(?!时候|步骤|条件)"), "确认“必须/必需”"),
    (re.compile(r"的地得|做做"), "异常重复字"),
    (re.compile(r"迫不急待"), "错别字：应为“迫不及待”"),
    (re.compile(r"按部就搬"), "错别字：应为“按部就班”"),
    (re.compile(r"一如继往"), "错别字：应为“一如既往”"),
    (re.compile(r"走头无路"), "错别字：应为“走投无路”"),
    (re.compile(r"再接再励"), "错别字：应为“再接再厉”"),
    (re.compile(r"鬼鬼崇崇"), "错别字：应为“鬼鬼祟祟”"),
]

# Allowed colloquial single-word/short dramatic lines that are NOT broken sentences.
ALLOWED_SHORT_EXCLAM = {"操", "草", "靠", "行", "好", "滚", "停", "走", "嗯", "哦", "啊", "滴", "嘀", "砰", "啪", "叮", "咔哒", "没了", "晚安", "救命", "不好", "等等", "别动", "闭嘴", "安静", "轰"}


def check_unpaired_with_lines(prose_lines: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """Safely check quote/bracket pairing without crashing and report exact line locations."""
    issues: list[dict[str, Any]] = []
    # Stack-based pairing for strict brackets.
    for open_ch, close_ch in [("（", "）"), ("【", "】"), ("《", "》")]:
        stack: list[int] = []
        for line_no, line in prose_lines:
            for ch in line:
                if ch == open_ch:
                    stack.append(line_no)
                elif ch == close_ch:
                    if stack:
                        stack.pop()
                    else:
                        issues.append({
                            "rule": "unpaired_bracket",
                            "kind": "deterministic",
                            "line": line_no,
                            "detail": f"多余的闭合符号 '{close_ch}'（缺少配对的 '{open_ch}'）",
                        })
        for unclosed_line in stack:
            issues.append({
                "rule": "unpaired_bracket",
                "kind": "deterministic",
                "line": unclosed_line,
                "detail": f"未闭合的 '{open_ch}'（缺少配对的 '{close_ch}'）",
            })

    # Chinese quotes allow legitimate multi-paragraph continuation by same speaker.
    non_empty = [(ln, s.strip()) for ln, s in prose_lines if s.strip()]
    for open_ch, close_ch in [("“", "”"), ("‘", "’")]:
        stack = []
        for idx, (line_no, text) in enumerate(non_empty):
            for ch in text:
                if ch == open_ch:
                    stack.append(line_no)
                elif ch == close_ch:
                    if stack:
                        stack.pop()
                    else:
                        issues.append({
                            "rule": "unpaired_quote",
                            "kind": "deterministic",
                            "line": line_no,
                            "detail": f"多余的右引号 '{close_ch}'（缺少配对的 '{open_ch}'）",
                        })
            # If open quote left unclosed at paragraph end, allow ONLY if next paragraph starts with open_ch.
            if stack and len(stack) == 1:
                next_starts_quote = (idx + 1 < len(non_empty)) and non_empty[idx + 1][1].startswith(open_ch)
                if next_starts_quote and text.startswith(open_ch):
                    stack.pop()
        for unclosed_line in stack:
            issues.append({
                "rule": "unpaired_quote",
                "kind": "deterministic",
                "line": unclosed_line,
                "detail": f"未闭合的左引号 '{open_ch}'（缺少配对的 '{close_ch}'）",
            })
    return issues


def audit_language_integrity(text: str) -> dict[str, Any]:
    body, line_offset = strip_frontmatter_preserve_lines(text)
    raw_lines = body.splitlines()
    title_idx: int | None = None
    for idx, ln in enumerate(raw_lines):
        if ln.strip():
            if re.match(r"^\s*#{1,3}\s+", ln):
                title_idx = idx
            break

    prose_lines: list[tuple[int, str]] = []
    for idx, ln in enumerate(raw_lines):
        if idx == title_idx:
            continue
        stripped = ln.strip()
        if not stripped or re.match(r"^(?:#{1,6}\s+|[-*_]{3,}\s*)$", stripped):
            continue
        prose_lines.append((idx + 1 + line_offset, stripped))

    deterministic_issues: list[dict[str, Any]] = []
    semantic_candidates: list[dict[str, Any]] = []

    # 1. Pairing checks (safe stack-based, never crashes).
    deterministic_issues.extend(check_unpaired_with_lines(prose_lines))

    prev_para_had_subject_hint = False
    last_named_line: int | None = None
    consecutive_dialogue_no_tag = 0
    seen_currency_units: dict[str, list[int]] = {}
    currency_set = {"信用点", "灵晶", "铜钱", "银两", "金币", "锈币"}

    for idx_p, (line_no, text_line) in enumerate(prose_lines):
        # 2. CN/ASCII punctuation mix.
        cleaned_line = re.sub(r"https?://\S+|www\.\S+|[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+|`[^`]*`", "", text_line)
        for m in ASCII_PUNCT_RE.finditer(cleaned_line):
            deterministic_issues.append({
                "rule": "cn_ascii_punctuation_mix",
                "kind": "deterministic",
                "line": line_no,
                "match": m.group(0),
                "suggestion": f"{m.group(1)}{ASCII_PUNCT_MAP[m.group(2)]}{m.group(3)}",
                "detail": f"汉字间误用半角标点 '{m.group(2)}'",
            })

        # 3. Duplicate terminal punctuation.
        for m in DUP_TERMINAL_PUNCT_RE.finditer(text_line):
            deterministic_issues.append({
                "rule": "duplicate_terminal_punctuation",
                "kind": "deterministic",
                "line": line_no,
                "match": m.group(0),
                "detail": f"重复或冲突句末标点: '{m.group(0)}'",
            })

        # 4. Missing terminal punctuation (skip headings/pure UI lines/short dramatic beats? flag narrative >= 6 chars).
        if not text_line.endswith(TERMINAL_OK_CHARS) and len(CJK_RE.findall(text_line)) >= 6:
            deterministic_issues.append({
                "rule": "missing_terminal_punctuation",
                "kind": "deterministic",
                "line": line_no,
                "detail": f"段落末尾缺少标点: '{text_line[-15:]}'",
            })

        # 5. Repeated characters / repeated bigrams.
        for m in DUP_CHAR_RE.finditer(text_line):
            if m.group(1) not in "哈呵嘿啊哦呜嘶":
                deterministic_issues.append({
                    "rule": "repeated_char",
                    "kind": "deterministic",
                    "line": line_no,
                    "match": m.group(0),
                    "detail": f"疑似连续重复字: '{m.group(0)}'",
                })
        for m in DUP_BIGRAM_RE.finditer(text_line):
            word = m.group(1)
            if word not in ALLOWED_BIGRAM_DUP and not (word[0] == word[1]):
                semantic_candidates.append({
                    "rule": "repeated_word_candidate",
                    "kind": "semantic_candidate",
                    "line": line_no,
                    "match": m.group(0),
                    "detail": f"疑似误重复词语: '{m.group(0)}'",
                })

        # 6. High-confidence typo candidates.
        for pat, note in COMMON_TYPOS:
            m = pat.search(text_line)
            if m:
                semantic_candidates.append({
                    "rule": "typo_candidate",
                    "kind": "semantic_candidate",
                    "line": line_no,
                    "match": m.group(0),
                    "detail": f"{note}（原文：{m.group(0)}）",
                })

        # 7. Sentence-level omission / fragment / connector checks.
        is_pure_dialogue = text_line.startswith(("“", "「", '"')) and text_line.endswith(("”", "」", '"'))
        if is_pure_dialogue:
            consecutive_dialogue_no_tag += 1
            if consecutive_dialogue_no_tag >= 5:
                semantic_candidates.append({
                    "rule": "dialogue_speaker_ambiguity",
                    "kind": "semantic_candidate",
                    "line": line_no,
                    "detail": f"连续 {consecutive_dialogue_no_tag} 段无说话人标签的纯对话，请核查读者能否分清说话人",
                })
        else:
            consecutive_dialogue_no_tag = 0

        if not is_pure_dialogue and not text_line.startswith(("【", "[")):
            # Split into sentences keeping terminal punct.
            raw_sents = re.findall(r"[^。！？]+[。！？]?", text_line)
            for sent in raw_sents:
                s = sent.strip()
                if not s:
                    continue
                core = s.rstrip("。！？…—”」』\"' ")
                if core in ALLOWED_SHORT_EXCLAM:
                    continue
                if CONNECTOR_ONLY_CLAUSE_RE.match(s):
                    semantic_candidates.append({
                        "rule": "connector_only_fragment",
                        "kind": "semantic_candidate",
                        "line": line_no,
                        "detail": f"疑似缺主干/缺分句的连接词残句: '{s}'",
                    })
                    continue
                if len(CJK_RE.findall(core)) <= 12 and DANGLING_OBJECT_VERB_RE.search(s):
                    semantic_candidates.append({
                        "rule": "missing_object_candidate",
                        "kind": "semantic_candidate",
                        "line": line_no,
                        "detail": f"疑似缺宾语/缺交代的极短句: '{s}'",
                    })
                if MISSING_SUBJECT_START_RE.match(core):
                    semantic_candidates.append({
                        "rule": "missing_subject_candidate",
                        "kind": "semantic_candidate",
                        "line": line_no,
                        "detail": f"句首疑似省略主语（请确认能否无歧义恢复）: '{s}'",
                    })
                elif re.search(r"^[“「]|[\u4e00-\u9fff]{2,3}(?:说|问|答|盯|看|走|蹲|站|笑|骂)|他|她", core):
                    prev_para_had_subject_hint = True

            # Pronoun reference distance check (heuristic).
            if not PRONOUN_RE.match(text_line) and re.search(
                r"(?:^|[，。])[\u4e00-\u9fff]{2,4}(?:没有|没|把|在|先|伸手|转身|抬头|低头|蹲|站|坐|拿|掏|递|推|看|盯|说|问|答|笑|皱|接受)",
                text_line,
            ):
                last_named_line = line_no
            elif text_line.startswith(("他", "她", "它")):
                if last_named_line is None or (idx_p >= 4 and (line_no - last_named_line) >= 8):
                    semantic_candidates.append({
                        "rule": "pronoun_distance_risk",
                        "kind": "semantic_candidate",
                        "line": line_no,
                        "detail": f"段首代词 '{text_line[0]}' 距上次明确主体较远或未先立名，请核查指代是否明确",
                    })

        # 8. Currency/unit consistency tracking.
        for m in NUMBER_UNIT_RE.finditer(text_line):
            unit = m.group(2)
            if unit in currency_set:
                seen_currency_units.setdefault(unit, []).append(line_no)

    if len(seen_currency_units) >= 2:
        units_desc = ", ".join(f"{u}(L{lines[0]})" for u, lines in sorted(seen_currency_units.items()))
        semantic_candidates.append({
            "rule": "mixed_currency_units_candidate",
            "kind": "semantic_candidate",
            "line": next(iter(seen_currency_units.values()))[0],
            "detail": f"同章出现多种货币单位（请核查是否为设定允许的多币种或前后冲突）: {units_desc}",
        })

    _ = prev_para_had_subject_hint  # reserved for future cross-paragraph discourse graph
    total_det = len(deterministic_issues)
    total_sem = len(semantic_candidates)
    status = "BLOCKED" if total_det > 0 else ("REVIEW_REQUIRED" if total_sem > 0 else "PASS")
    return {
        "status": status,
        "note": "确定性检查覆盖标点配对/混用/缺失/重复；残句、缺主宾、连接词、指代与说话人歧义为语义候选，最终须由独立 Language Proofreader 复核。",
        "deterministic_count": total_det,
        "semantic_candidate_count": total_sem,
        "deterministic_issues": deterministic_issues,
        "semantic_candidates": semantic_candidates,
    }


def format_language_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 语言完整性检查 | 确定性错误:{report['deterministic_count']} | "
        f"语义复核候选:{report['semantic_candidate_count']}",
        f"  说明: {report['note']}",
    ]
    for it in report["deterministic_issues"][:12]:
        lines.append(f"  [BLOCKING] L{it['line']} ({it['rule']}): {it['detail']}")
    for it in report["semantic_candidates"][:15]:
        lines.append(f"  [REVIEW] L{it['line']} ({it['rule']}): {it['detail']}")
    return lines
