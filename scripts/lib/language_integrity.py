"""Language integrity checker with adversarial coverage & calibrated negative controls (v0.2.1).

Covers:
- Literal errors: unpaired brackets/quotes (stack-based, line-accurate), CN/ASCII punct mix,
  duplicate/conflicting terminal punct (ALLOWING legitimate '？！' and '！？'), missing terminal punct,
  repeated chars/words, common typos.
- Omission & grammar candidates:
  - '因为，所以他只能点头。' (orphaned/adjacent '因为，所以' even inside a full clause)
  - '把东西递过去。' (missing actor/referent in bare '把...' short clause)
  - Dialogue fragments ('“你……”', '“那件事，他。”')
  - Missing negation / quantifier / connector candidates
  - Subject-object inversion/mismatch (inanimate subject performing human-volition verb on person)
  - Unclear pronoun reference (multiple same-gender actors active OR distant referent)
- Negative controls (MUST NOT false-positive):
  - Legitimate colloquial ellipses ('嗯。', '行。', '走吧。', '晚安。')
  - System panels ('【警告：余量不足】')
  - Short dramatic freezes ('灯灭了。', '停电了。')
  - Legitimate '？！' and '！？'
  - Functional '……' and '——'
"""

from __future__ import annotations

import re
from typing import Any

from .entities import NAME_STOPWORDS, _is_probable_person_name
from .metrics import CJK_RE, strip_frontmatter_preserve_lines

ASCII_PUNCT_RE = re.compile(r"([\u4e00-\u9fff])([,.?!:;()])([\u4e00-\u9fff])")
ASCII_PUNCT_MAP = {",": "，", ".": "。", "?": "？", "!": "！", ":": "：", ";": "；", "(": "（", ")": "）"}
DUP_CHAR_RE = re.compile(r"([\u4e00-\u9fff])\1{2,}")
DUP_BIGRAM_RE = re.compile(r"([\u4e00-\u9fff]{2})\1")
ALLOWED_BIGRAM_DUP = frozenset({
    "往往", "处处", "次次", "家家", "天天", "年年", "常常", "渐渐", "慢慢", "好好",
    "哈哈", "呵呵", "嘿嘿", "呜呜", "咚咚", "哗哗", "啪啪", "嘀嘀", "滴滴", "咔咔",
    "嗡嗡", "呼呼", "嘶嘶", "咯咯", "吱吱", "轻轻", "悄悄", "稳稳", "静静", "冷冷",
    "淡淡", "深深", "紧紧", "狠狠", "重重", "默默", "急急", "匆匆",
})
# Allow legitimate '？！' and '！？' (2 chars); catch '。。', '，，', '。！', '！！！', etc.
DUP_TERMINAL_PUNCT_RE = re.compile(r"[。，；：、]{2,}|[！？]{3,}|！！|？？|。！|！。|。？|？。")

# Orphaned/broken connectors even when followed by a clause ('因为，所以他只能点头。').
BROKEN_CONNECTOR_PAIR_RE = re.compile(
    r"(?:因为|虽然|如果|只要|既然|除非)[，,、\s]*(?:所以|但是|可是|那么|就|却)"
)
CONNECTOR_ONLY_CLAUSE_RE = re.compile(
    r"^(?:因为|所以|但是|可是|虽然|如果|只要|除非|于是|然后|而且|并且|不过)[，,、\s]*(?:所以|但是|可是|那么|就)?[。！？]?$"
)
BARE_BA_CLAUSE_RE = re.compile(r"^把[\u4e00-\u9fff]{1,12}(?:递|放|拿|扔|送|关|开|交|移|拖|拉|抓)(?:过去|过来|上去|下来|进去|出来|一下|掉)?[。！？]?$")
DANGLING_OBJECT_VERB_RE = re.compile(
    r"(?:拿了|给了|看了|说了|打开了|关上了|放进|掏出|递给|推开|撞上|抓住|接过|放下|拿起|盯着|看到|听见|发现|以为|觉得|知道|决定|想要|因为|由于)[。！？]"
)
MISSING_SUBJECT_START_RE = re.compile(
    r"^(?:去了|回了|进了|出了|走了|跑了|坐下|站起|拿起|放下|打开|关上|看了|听了|说了|拿了|递了|没说话|没动|没看|没答|点了点头|摇了摇头|愣了一下|笑了笑)"
)
# Dialogue fragments: very short incomplete clause ending in trailing particle/pronoun/comma-broken noun.
DIALOGUE_FRAGMENT_RE = re.compile(
    r"(?:^|[，,])\s*(?:你|我|他|她|它|这|那)(?:[的在把被])?[。…]?$|^(?:那件事|那个|这个|其实|如果|因为|虽然)[，,][\u4e00-\u9fff]{1,2}[。！?？]?$"
)
# Missing negation / quantifier / connector heuristics.
MISSING_NEGATION_RE = re.compile(r"不是不[\u4e00-\u9fff]{1,4}[，,]是[。！？]|一点也[\u4e00-\u9fff]{1,2}(?:没有|不是|不能|不会)?[，,]|(?:从来|压根|根本)(?:没有|不是|没|不)?(?=他|她|你|我|这|那|[。！？])")
MISSING_QUANTIFIER_RE = re.compile(r"(?<![第初周星])(?:两|三|四|五|六|七|八|九|十|\d+)\s*(?:水|纸|钥匙|账本|枪|刀|票|门|灯)(?![张枚颗把份个只扇盏根页米秒元块口杯条])(?=[，。！？、\s]|$)")
MISSING_CONNECTOR_CONFLICT_RE = re.compile(r"门没关[，,]?(?:他|她)进了|明明[\u4e00-\u9fff]{2,8}[，,](?:他|她)还是(?![没不])|已经[\u4e00-\u9fff]{2,6}[，,](?:还|却)没(?![有完])|不想[\u4e00-\u9fff]{1,4}[，,](?:他|她)(?:去|做|答|签)了")
# Subject-object inversion / inanimate actor performing human-volition verb on a person.
SUBJ_OBJ_MISMATCH_RE = re.compile(
    r"(?:账本|纸单|水票|钥匙|表格|文件|记录|门锁|铁门|木门)(?:签字|签名|喝|吃|问|回答|命令|推开|殴打|审问|批准|拒绝)了[\u4e00-\u9fff]{1,4}"
)

TERMINAL_OK_CHARS = tuple("。！？…—”」』》】）)\"'")
PRONOUN_RE = re.compile(r"(?:他|她|它)")
NUMBER_UNIT_RE = re.compile(
    r"(\d+|[一二两三四五六七八九十百千万]+)\s*(?:块|枚|张|颗|把|份|个|只|点)?\s*"
    r"(信用点|灵晶|铜钱|银两|金币|锈币|块钱|元|米|公里|分钟|秒|小时|发|颗|枚|把)"
)
PERSON_MENTION_RE = re.compile(r"([王李张刘陈杨黄赵周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤][\u4e00-\u9fff]{1,2}|值班员|巡检员|队长|主管)")

COMMON_TYPOS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"即然"), "错别字：应为“既然”"),
    (re.compile(r"帐本"), "异体/错别字建议：应为“账本”"),
    (re.compile(r"迫不急待"), "错别字：应为“迫不及待”"),
    (re.compile(r"按部就搬"), "错别字：应为“按部就班”"),
    (re.compile(r"一如继往"), "错别字：应为“一如既往”"),
    (re.compile(r"走头无路"), "错别字：应为“走投无路”"),
    (re.compile(r"再接再励"), "错别字：应为“再接再厉”"),
    (re.compile(r"鬼鬼崇崇"), "错别字：应为“鬼鬼祟祟”"),
]

# Negative-control whitelist: legitimate short utterances and dramatic freezes.
ALLOWED_SHORT_COMPLETE = frozenset({
    "操", "草", "靠", "行", "好", "滚", "停", "走", "走吧", "嗯", "哦", "啊", "滴", "嘀",
    "砰", "啪", "叮", "咔哒", "没了", "晚安", "救命", "不好", "等等", "别动", "闭嘴",
    "安静", "轰", "灯灭了", "停电了", "天亮了", "天黑了", "门关了", "门开了", "门响了一声",
    "雨停了", "风大了", "真的", "假的", "成交", "可以", "不行", "不对", "知道了", "没问题",
})


def check_unpaired_with_lines(prose_lines: list[tuple[int, str]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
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
                            "rule": "unpaired_bracket", "kind": "deterministic", "line": line_no,
                            "detail": f"多余闭合符号 '{close_ch}'",
                        })
        for ln in stack:
            issues.append({
                "rule": "unpaired_bracket", "kind": "deterministic", "line": ln,
                "detail": f"未闭合 '{open_ch}'",
            })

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
                            "rule": "unpaired_quote", "kind": "deterministic", "line": line_no,
                            "detail": f"多余右引号 '{close_ch}'",
                        })
            if len(stack) == 1:
                next_starts = (idx + 1 < len(non_empty)) and non_empty[idx + 1][1].startswith(open_ch)
                if next_starts and text.startswith(open_ch):
                    stack.pop()
        for ln in stack:
            issues.append({
                "rule": "unpaired_quote", "kind": "deterministic", "line": ln,
                "detail": f"未闭合左引号 '{open_ch}'",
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

    deterministic_issues: list[dict[str, Any]] = check_unpaired_with_lines(prose_lines)
    semantic_candidates: list[dict[str, Any]] = []

    last_named_para: int | None = None
    recent_actors: list[tuple[int, str]] = []
    consecutive_dialogue_no_tag = 0
    seen_currency_units: dict[str, list[int]] = {}
    currency_set = {"信用点", "灵晶", "铜钱", "银两", "金币", "锈币"}

    for idx_p, (line_no, text_line) in enumerate(prose_lines):
        is_system_panel = text_line.startswith(("【", "[")) and text_line.endswith(("】", "]"))

        # 1. CN/ASCII punctuation mix (skip URLs, emails, code spans).
        cleaned = re.sub(r"https?://\S+|www\.\S+|[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+|`[^`]*`", "", text_line)
        for m in ASCII_PUNCT_RE.finditer(cleaned):
            deterministic_issues.append({
                "rule": "cn_ascii_punctuation_mix", "kind": "deterministic", "line": line_no,
                "match": m.group(0), "suggestion": f"{m.group(1)}{ASCII_PUNCT_MAP[m.group(2)]}{m.group(3)}",
                "detail": f"汉字间误用半角标点 '{m.group(2)}'",
            })

        # 2. Duplicate/conflicting terminal punctuation (allows legitimate '？！' and '！？').
        for m in DUP_TERMINAL_PUNCT_RE.finditer(text_line):
            deterministic_issues.append({
                "rule": "duplicate_terminal_punctuation", "kind": "deterministic", "line": line_no,
                "match": m.group(0), "detail": f"重复或冲突标点: '{m.group(0)}'",
            })

        # 3. Missing terminal punctuation (skip legitimate system panels!).
        if not is_system_panel and not text_line.endswith(TERMINAL_OK_CHARS) and len(CJK_RE.findall(text_line)) >= 6:
            deterministic_issues.append({
                "rule": "missing_terminal_punctuation", "kind": "deterministic", "line": line_no,
                "detail": f"段落末尾缺少标点: '{text_line[-15:]}'",
            })

        # 4. Repeated chars / bigrams.
        for m in DUP_CHAR_RE.finditer(text_line):
            if m.group(1) not in "哈呵嘿啊哦呜嘶":
                deterministic_issues.append({
                    "rule": "repeated_char", "kind": "deterministic", "line": line_no,
                    "match": m.group(0), "detail": f"疑似连续重复字: '{m.group(0)}'",
                })
        for m in DUP_BIGRAM_RE.finditer(text_line):
            word = m.group(1)
            if word not in ALLOWED_BIGRAM_DUP and word[0] != word[1]:
                semantic_candidates.append({
                    "rule": "repeated_word_candidate", "kind": "semantic_candidate", "line": line_no,
                    "match": m.group(0), "detail": f"疑似误重复词语: '{m.group(0)}'",
                })

        # 5. Common typos.
        for pat, note in COMMON_TYPOS:
            m = pat.search(text_line)
            if m:
                semantic_candidates.append({
                    "rule": "typo_candidate", "kind": "semantic_candidate", "line": line_no,
                    "match": m.group(0), "detail": f"{note}（原文：{m.group(0)}）",
                })

        if is_system_panel:
            consecutive_dialogue_no_tag = 0
            continue

        # 6. Dialogue checks.
        is_pure_dialogue = text_line.startswith(("“", "「", '"')) and text_line.endswith(("”", "」", '"'))
        if is_pure_dialogue:
            consecutive_dialogue_no_tag += 1
            if consecutive_dialogue_no_tag >= 5:
                semantic_candidates.append({
                    "rule": "dialogue_speaker_ambiguity", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"连续 {consecutive_dialogue_no_tag} 段无说话人标签纯对话",
                })
            inner = text_line[1:-1].strip()
            if inner and inner.rstrip("。！？…—") not in ALLOWED_SHORT_COMPLETE:
                if DIALOGUE_FRAGMENT_RE.search(inner) or BROKEN_CONNECTOR_PAIR_RE.search(inner):
                    semantic_candidates.append({
                        "rule": "dialogue_fragment_candidate", "kind": "semantic_candidate", "line": line_no,
                        "detail": f"对话疑似残句或断连: '{text_line}'",
                    })
            continue
        consecutive_dialogue_no_tag = 0

        # Track narrative actors (avoid false-positive nouns like '墙上时钟嘀嗒' by requiring action/verb or gaze-object context).
        no_quotes = re.sub(r"“[^”]*”|「[^」]*」", "", text_line)
        actors_here: list[str] = []
        scan_pos = 0
        while scan_pos < len(no_quotes):
            m = PERSON_MENTION_RE.search(no_quotes, scan_pos)
            if not m:
                break
            nm = m.group(1)
            prev_ch = no_quotes[m.start() - 1] if m.start() > 0 else ""
            # Handle '看向顾长夜' where '向' is a directional preposition, not surname '向'.
            if nm.startswith("向") and prev_ch and prev_ch in "看望朝面转冲":
                scan_pos = m.start() + 1
                continue
            scan_pos = m.end()
            if nm in {"值班员", "巡检员", "队长", "主管"}:
                actors_here.append(nm)
                continue
            if prev_ch and ((prev_ch == "时" and nm.startswith("钟")) or prev_ch in "上下里外"):
                continue
            if re.search(r"[嘀嗒滴答轰砰哗啪咔嗡]", nm):
                continue
            prev_ctx = no_quotes[max(0, m.start() - 2):m.start()]
            has_verb_after = bool(re.match(
                r"^(?:说|问|答|笑|骂|道|喊|盯|看|听|递|拿|掏|推|拉|抓|放|蹲|站|坐|走|跑|进|出|抬|低|冷笑|咬牙|皱眉|转身|摆手|叹气|沉默|开口|接过|放下|点头|摇头|把|将|没有|没|先|又|在|向)",
                no_quotes[m.end():],
            ))
            has_obj_cue_before = bool(re.search(r"(?:看向|望向|盯着|望着|看着|告诉|问了|找|对|递给|推给)$", prev_ctx))
            if nm not in NAME_STOPWORDS and _is_probable_person_name(nm) and (has_verb_after or has_obj_cue_before):
                actors_here.append(nm)
        recent_actors = [(pi, nm) for pi, nm in recent_actors if idx_p - pi <= 3]
        for nm in actors_here:
            if nm not in [x[1] for x in recent_actors]:
                recent_actors.append((idx_p, nm))

        # 7. Sentence-level adversarial checks.
        raw_sents = re.findall(r"[^。！？]+(?:[？！!?。！？]{1,2})?", no_quotes)
        for sent in raw_sents:
            s = sent.strip()
            if not s:
                continue
            core = s.rstrip("。！？…—”」』\"' ")
            if not core or core in ALLOWED_SHORT_COMPLETE:
                continue

            if CONNECTOR_ONLY_CLAUSE_RE.match(s) or BROKEN_CONNECTOR_PAIR_RE.search(s):
                semantic_candidates.append({
                    "rule": "connector_only_fragment", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"疑似缺原因/缺分句的连接词错误: '{s}'",
                })
            if BARE_BA_CLAUSE_RE.match(s):
                semantic_candidates.append({
                    "rule": "missing_subject_or_referent_ba", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"“把”字短句疑似缺主语或指代不明: '{s}'",
                })
            elif MISSING_SUBJECT_START_RE.match(core):
                semantic_candidates.append({
                    "rule": "missing_subject_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"句首疑似省略主语: '{s}'",
                })
            if len(CJK_RE.findall(core)) <= 12 and DANGLING_OBJECT_VERB_RE.search(s) and not re.search(r"把[\u4e00-\u9fff]{1,6}", s):
                semantic_candidates.append({
                    "rule": "missing_object_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"疑似缺宾语/缺交代短句: '{s}'",
                })
            if MISSING_NEGATION_RE.search(s):
                semantic_candidates.append({
                    "rule": "missing_negation_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"疑似缺否定词/残缺否定结构: '{s}'",
                })
            if MISSING_QUANTIFIER_RE.search(s):
                semantic_candidates.append({
                    "rule": "missing_quantifier_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"数量词与名词间疑似缺量词: '{s}'",
                })
            if MISSING_CONNECTOR_CONFLICT_RE.search(s):
                semantic_candidates.append({
                    "rule": "missing_connector_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"转折/因果分句间疑似缺少连接词: '{s}'",
                })
            if SUBJ_OBJ_MISMATCH_RE.search(s):
                semantic_candidates.append({
                    "rule": "subject_object_mismatch_candidate", "kind": "semantic_candidate", "line": line_no,
                    "detail": f"疑似主宾错位（无生命主体执行人类动作）: '{s}'",
                })

        # Pronoun clarity checks — downgraded to NON-BLOCKING advisory candidates (v0.2.5)!
        if not PRONOUN_RE.match(no_quotes) and actors_here:
            last_named_para = idx_p
        elif no_quotes.startswith(("他", "她", "它")):
            if last_named_para is None or (idx_p - last_named_para) >= 6:
                semantic_candidates.append({
                    "rule": "pronoun_distance_risk", "kind": "advisory_candidate",
                    "severity": "ADVISORY", "blocking_in_strict": False, "line": line_no,
                    "detail": f"段首代词 '{no_quotes[0]}' 距上次明确主体较远或未先立名（非阻断建议）",
                })
            elif len({nm for _, nm in recent_actors}) >= 2 and no_quotes[0] in {"他", "她"}:
                semantic_candidates.append({
                    "rule": "ambiguous_pronoun_multi_actor", "kind": "advisory_candidate",
                    "severity": "ADVISORY", "blocking_in_strict": False, "line": line_no,
                    "detail": f"近邻存在多个主体（{', '.join(dict.fromkeys(nm for _, nm in recent_actors))}），段首 '{no_quotes[0]}' 指代可能不明（非阻断建议）",
                })
        # Also catch mid-line pronoun immediately after mentioning 2+ distinct actors in the same sentence!
        if len(set(actors_here)) >= 2 and re.search(r"[，,]\s*[他她]", no_quotes):
            semantic_candidates.append({
                "rule": "ambiguous_pronoun_multi_actor", "kind": "advisory_candidate",
                "severity": "ADVISORY", "blocking_in_strict": False, "line": line_no,
                "detail": f"同句存在多个主体（{', '.join(dict.fromkeys(actors_here))}），后半句代词指代可能不明（非阻断建议）",
            })

        # 8. Currency units tracking.
        for m in NUMBER_UNIT_RE.finditer(text_line):
            unit = m.group(2)
            if unit in currency_set:
                seen_currency_units.setdefault(unit, []).append(line_no)

    if len(seen_currency_units) >= 2:
        units_desc = ", ".join(f"{u}(L{lns[0]})" for u, lns in sorted(seen_currency_units.items()))
        semantic_candidates.append({
            "rule": "mixed_currency_units_candidate", "kind": "semantic_candidate",
            "line": next(iter(seen_currency_units.values()))[0],
            "detail": f"同章出现多种货币单位: {units_desc}",
        })

    advisory_candidates = [c for c in semantic_candidates if c.get("blocking_in_strict") is False]
    strict_candidates = [c for c in semantic_candidates if c.get("blocking_in_strict") is not False]
    total_det = len(deterministic_issues)
    total_sem = len(semantic_candidates)
    total_strict_sem = len(strict_candidates)
    total_adv = len(advisory_candidates)
    status = (
        "BLOCKED" if total_det > 0
        else ("REVIEW_REQUIRED" if total_strict_sem > 0 else ("PASS_WITH_ADVISORIES" if total_adv > 0 else "PASS"))
    )
    return {
        "status": status,
        "note": "确定性检查覆盖标点配对/混用/缺失/重复（放行合法‘？！/！？’、系统面板与短促定格）；代词风险已降级为非阻断建议候选（advisory_candidates）。",
        "deterministic_count": total_det,
        "semantic_candidate_count": total_sem,
        "strict_semantic_count": total_strict_sem,
        "advisory_count": total_adv,
        "deterministic_issues": deterministic_issues,
        "semantic_candidates": semantic_candidates,
        "advisory_candidates": advisory_candidates,
    }


def format_language_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 语言完整性检查 | 确定性错误:{report['deterministic_count']} | "
        f"语义复核候选:{report.get('strict_semantic_count', report['semantic_candidate_count'])} | "
        f"非阻断代词建议:{report.get('advisory_count', 0)}",
    ]
    for it in report["deterministic_issues"][:12]:
        lines.append(f"  [BLOCKING] L{it['line']} ({it['rule']}): {it['detail']}")
    for it in report["semantic_candidates"][:15]:
        tag = "ADVISORY" if it.get("blocking_in_strict") is False else "REVIEW"
        lines.append(f"  [{tag}] L{it['line']} ({it['rule']}): {it['detail']}")
    return lines
