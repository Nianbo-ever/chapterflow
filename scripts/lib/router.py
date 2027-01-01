"""Deterministic Skill/mode/permission-suggestion router (v0.2.3).

Key upgrades:
- Polish-only requests without plot/structure/ending changes hand off to `humanizer-zh`
  EVEN when `ChapterFlow` is explicitly mentioned!
- Clause-scoped parsing handles:
  - double negation ('不是不写第5章', '并非不能读本地项目') -> affirmative!
  - affirmative clause override ('不要读 Obsidian，改为读本地项目', '不要回写 Obsidian，但可以写草稿')!
  - compound multi-stage task lists ('先审第3章，再做L2精修，最后构思第4章') -> `pipeline_stages`!
- Minimal default permissions (`draft:write` is NOT default-suggested unless mode actually writes drafts or explicitly requested!).
- Tomato food/cooking false triggers stay blocked.
"""

from __future__ import annotations

import re
from typing import Any

from .config import load_defaults

TOMATO_FOOD_RE = re.compile(
    r"番茄(?:炒蛋|炒鸡蛋|鸡蛋|牛腩|牛肉|汤|面|酱|汁|锅|沙拉|炖|烩|食谱|菜谱|做法|热量|种植|成熟|大棚|价格|几块钱|怎么切|去皮|罐头)",
    re.IGNORECASE,
)

EXPLICIT_CHAPTERFLOW_RE = re.compile(
    r"chapterflow|(?<!非)番茄(?:小说|连载|节奏|题材|快节奏|门禁|后台字数|书评|爆款|榜单|签约|断章|风)|"
    r"题材微包|章节门禁|check_chapter|build_context|"
    r"writer[\s_-]*packet|因果图|实体注册表|obsidian\s*(?:钩子|断章|伏笔|资产|自动沉淀)|webnovel\s*assistant",
    re.IGNORECASE,
)
TOMATO_NOVEL_CONTEXT_RE = re.compile(
    r"(?<!非)番茄.*(?:小说|连载|章节|细纲|大纲|审稿|去\s*ai\s*味|第\s*\d+\s*章|钩子|门禁|写作|开书|开新书|节奏|"
    r"book\s*contract|构思|下一章|这章|赛博|科幻|悬疑|都市脑洞|末世|怪谈|女频|古言|高武|路子|思路)",
    re.IGNORECASE,
)

HUMANIZER_ONLY_RE = re.compile(
    r"(?:humanizer[\s_-]*zh|text[\s_-]*humanizer|(?:只|仅|纯)(?:做|要)?(?:润色|去\s*ai\s*味|降\s*ai)(?:[，,、\s]*(?:不改|不动|不要改|保留))?)",
    re.IGNORECASE,
)
PURE_POLISH_NO_PLOT_RE = re.compile(
    r"(?:不改剧情|不动剧情|不要动剧情|不改结构|不改章末|不要改结尾|保留原结构).{0,12}(?:润色|去\s*ai\s*味|降\s*ai)|"
    r"(?:润色|去\s*ai\s*味).{0,12}(?:不改剧情|不动剧情|不要动剧情|不改结构|不改章末|不要改结尾)",
    re.IGNORECASE,
)
MULTI_LINE_CANON_RE = re.compile(
    r"novel[\s_-]*control[\s_-]*station|复杂多线|多线\s*canon|长篇设定库总控|多卷\s*canon\s*仲裁|跨卷时间线冲突总控",
    re.IGNORECASE,
)
CHINESE_NOVELIST_RE = re.compile(
    r"chinese[\s_-]*novelist|从零(?:写|创作)?(?:一部|一本)?(?:普通)?(?:中文)?小说|非番茄(?:长篇|小说)",
    re.IGNORECASE,
)
NON_NOVEL_RE = re.compile(
    r"(?:写代码|修\s*bug|sql|docker|kubernetes|部署|财报|周报|ppt|邮件|翻译|雅思|简历|食谱|菜谱|做菜|旅游攻略|股票|健身计划|数学题)",
    re.IGNORECASE,
)
GENERIC_MENTION_ONLY_RE = re.compile(
    r"^(?:给我)?(?:讲个|聊点|随便写点|续写一段|润色一下|玩个梗|模仿某作者)?(?:小说|故事|段子|笑话|文章)?[。！?？]?$"
)

# Double negation normalization BEFORE single negation scanning!
DOUBLE_NEG_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?:不是|并非|并不是|也不|绝非)\s*(?:不|不能|不要|别)\s*(写正文|写第\s*\d+\s*章|写草稿|写)"), r"可以\1"),
    (re.compile(r"(?:不是|并非|并不是)\s*(?:不能|不要|不)\s*(读|读取|访问)"), r"可以\1"),
    (re.compile(r"(?:不是|并非|并不是)\s*(?:不能|不要|不)\s*(回写|写入|同步)"), r"可以\1"),
]

NEGATED_WRITE_BODY_RE = re.compile(r"(?:先别|不要|别|暂不|暂勿|禁止|不用|先不)\s*(?:写正文|出正文|写第\s*\d+\s*章|生成正文|写草稿|动笔|写入(?!正式记忆|canon|记忆库|obsidian)|写(?!入?(?:正式记忆|canon|记忆库|obsidian)))", re.IGNORECASE)
AFFIRM_DRAFT_WRITE_RE = re.compile(r"(?:但|改为|改用|可以|允许|帮我|请)?\s*(?:写草稿|写正文|出正文|写入草稿|生成草稿)")
NEGATED_OBSIDIAN_READ_RE = re.compile(r"(?:不要|别|禁止|暂不|不用|绝不|不许|不)\s*(?:读|读取|访问|查|检索|看|碰).{0,8}obsidian|obsidian.{0,6}(?:不要读|别读|不读|禁止读|禁止读取)", re.IGNORECASE)
AFFIRM_OBSIDIAN_READ_RE = re.compile(r"(?:但|改为|可以|允许)\s*(?:读|读取|访问|查).{0,8}obsidian", re.IGNORECASE)
NEGATED_OBSIDIAN_WRITE_RE = re.compile(r"(?:不要|别|禁止|暂不|不用|绝不|不许|不)\s*(?:回写|写入|同步|沉淀).{0,10}obsidian|obsidian.{0,6}(?:只读|不写入|别回写|不要回写)|(?:不要|别|禁止|暂不|不用|绝不|不许|不)\s*(?:回写|同步)", re.IGNORECASE)
AFFIRM_OBSIDIAN_WRITE_RE = re.compile(r"(?:但|改为|可以|允许)\s*(?:回写|写入|同步).{0,8}obsidian", re.IGNORECASE)
NEGATED_PROMOTE_RE = re.compile(r"(?:不要|别|禁止|暂不|不用|绝不|不许|先不)\s*(?:定稿|转正|入库|promote|晋升|覆盖\s*canon|写入正式记忆)", re.IGNORECASE)
CONCEIVE_HINT_RE = re.compile(
    r"联系上下文|构思下一章|构思第\s*\d+\s*章|怎么接|连推.*章|后续\s*\d+\s*[-–~至到]\s*\d+\s*章|几套走向|下一章怎么写|"
    r"(?:给|出|来|想|提供)(?:我)?(?:[二两三四234]个?|几个|几套|多个)(?:方向|方案|走向|思路)|先讨论方向",
    re.IGNORECASE,
)

MODE_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("deslop", "rewrite", re.compile(r"去\s*ai\s*味|deslop|精修|洗稿去痕|去痕|去套话|消除.*(?:ai\s*)?套话|L[123]\s*(?:档|精修)|润色.*(?:草稿|去痕)", re.IGNORECASE)),
    ("conceive", "outline", CONCEIVE_HINT_RE),
    ("write", "chapter", re.compile(r"(?:写|出|生成|续写)第\s*\d+\s*章(?!\s*(?:细纲|大纲|卷纲|规划|因果图|场景合同|章节\s*brief|章末钩子))|出章闭环|write[\s_-]*flow|写下一章|写正文|写草稿", re.IGNORECASE)),
    ("review", "review", re.compile(r"审稿|只审|审第\s*\d+\s*章|先审第\s*\d+\s*章|只出问题清单|检查第\s*\d+\s*章|检查.*草稿|体检|门禁|黄金三章联检|逻辑审计|语言校对|比喻检查|实体检查|只审不改|质检|复盘", re.IGNORECASE)),
    ("plan", "outline", re.compile(r"开新书|开书|定设定|book\s*contract|细纲|大纲|卷纲|规划|场景合同|因果图|实体预算", re.IGNORECASE)),
    ("craft", "reference", re.compile(r"实测(?:数据|指纹|基线|节奏)|节奏指纹|技法参考|查一下.*(?:基准|节奏|钩子|机制)|怎么设计.*钩子|机制包|作者风味对比", re.IGNORECASE)),
]

GENRE_MAP: list[tuple[str, re.Pattern[str]]] = [
    ("cyberpunk-scifi", re.compile(r"赛博|科幻|义体|穹顶|财阀|黑客|仿生|cyberpunk", re.IGNORECASE)),
    ("apocalypse-survival", re.compile(r"末世|废土|求生|囤货|载具|房车|航海|种田|开荒|合成", re.IGNORECASE)),
    ("mystery-rules", re.compile(r"规则怪谈|怪谈|悬疑|刑侦|推理|灵异|民俗|密室|克系", re.IGNORECASE)),
    ("urban-system", re.compile(r"都市脑洞|都市|系统|高武|职场反杀|异能", re.IGNORECASE)),
    ("romance-emotion", re.compile(r"女频|古言|宅斗|现言|甜宠|虐恋|情感", re.IGNORECASE)),
]

CHAPTER_RANGE_EXTRACT_RE = re.compile(r"第\s*(\d+)\s*[-–—~～至到]\s*(?:第\s*)?(\d+)\s*章")
CHAPTER_SINGLE_EXTRACT_RE = re.compile(r"第\s*(\d+)\s*章")
DESLOP_LEVEL_RE = re.compile(r"\b(L[123])\b", re.IGNORECASE)


def _normalize_double_negations(text: str) -> tuple[str, bool]:
    out = text
    hit = False
    for pat, repl in DOUBLE_NEG_PATTERNS:
        new_out, n = pat.subn(repl, out)
        if n > 0:
            hit = True
            out = new_out
    return out, hit


def parse_request(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {
            "should_trigger": False, "selected_skill": "none", "mode": None,
            "pipeline_stages": [], "reason": "empty request", "task": None,
            "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
        }

    # Immediate guard against Tomato food/recipe false triggers.
    if TOMATO_FOOD_RE.search(raw) and not re.search(r"chapterflow|小说|网文|连载|第\s*\d+\s*章|细纲|审稿|门禁", raw, re.IGNORECASE):
        return {
            "should_trigger": False, "selected_skill": "none", "mode": None,
            "pipeline_stages": [], "reason": "culinary/produce '番茄' mention is unrelated to Tomato Novel",
            "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
        }

    # Polish-only handoff to humanizer-zh EVEN when ChapterFlow is explicitly mentioned!
    if PURE_POLISH_NO_PLOT_RE.search(raw) or (HUMANIZER_ONLY_RE.search(raw) and not re.search(r"门禁|因果图|实体|审稿", raw)):
        return {
            "should_trigger": False, "selected_skill": "humanizer-zh", "mode": None,
            "pipeline_stages": [],
            "reason": "polish-only request without plot/structure/ending changes hands off to humanizer-zh (even if ChapterFlow is named)",
            "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
        }

    # Normalize double negations before clause-level scope evaluation.
    normalized, has_double_neg = _normalize_double_negations(raw)
    clauses = [c.strip() for c in re.split(r"[，,；;。！？!\?]+", normalized) if c.strip()]

    # Object-scoped sequential clause evaluation (per chapter & target object!).
    # Keeps global booleans for backward compatibility AND emits `scoped_constraints` + `stage_plan`.
    negate_write_body = False
    negate_obs_read = False
    negate_obs_write = False
    negate_promote = False
    negate_canon_memory = False
    affirm_draft_override = False
    affirm_obs_read = False
    affirm_obs_write = False

    scoped_constraints: list[dict[str, Any]] = []
    stage_plan: list[dict[str, Any]] = []
    clause_records: list[dict[str, Any]] = []

    def _extract_clause_ch_range(text: str) -> list[int] | None:
        rm_c = CHAPTER_RANGE_EXTRACT_RE.search(text)
        if rm_c:
            a_c, b_c = int(rm_c.group(1)), int(rm_c.group(2))
            if a_c >= 1 and b_c >= 1:
                return [min(a_c, b_c), max(a_c, b_c)]
        sm_c = CHAPTER_SINGLE_EXTRACT_RE.search(text)
        if sm_c and int(sm_c.group(1)) >= 1:
            n_c = int(sm_c.group(1))
            return [n_c, n_c]
        return None

    def _record_scope(obj: str, polarity: str, ch_rng: list[int] | None, idx: int) -> None:
        scoped_constraints.append({"clause_index": idx, "object": obj, "polarity": polarity, "chapter_range": ch_rng})

    neg_canon_mem_re = re.compile(r"(?:不要|别|禁止|暂不|不用|绝不|不许|先不)\s*(?:写入|修改|覆盖|更新)\s*(?:正式记忆|canon|记忆库)", re.IGNORECASE)
    neg_ending_re = re.compile(r"(?:不要|别|不|禁止)\s*(?:改|动|替换)(?:章末|结尾|断章)")
    neg_plot_re = re.compile(r"(?:不要|别|不|禁止)\s*(?:改|动)(?:剧情|主线|结构)")

    cleaned_clauses: list[str] = []
    # Track per-chapter draft-write denial so "第3章不要写正文，但第4章可以写草稿" stays scoped!
    chapter_negated_draft: set[tuple[int, int]] = set()
    chapter_affirmed_draft: set[tuple[int, int]] = set()

    for c_idx, c in enumerate(clauses):
        cc = c
        c_ch = _extract_clause_ch_range(c)
        c_neg_actions: list[str] = []
        c_stage_perms = set(load_defaults()["permissions_default_allow"])
        c_stage_perms.discard("draft:write")
        c_affirmed_draft = False

        if NEGATED_WRITE_BODY_RE.search(cc):
            _record_scope("draft", "deny", c_ch, c_idx)
            c_neg_actions.append("draft:write")
            if c_ch is not None:
                chapter_negated_draft.add((c_ch[0], c_ch[1]))
            else:
                negate_write_body = True
            cc = NEGATED_WRITE_BODY_RE.sub("", cc)
        elif re.match(r"^(?:但|不过|改为|改用|允许|可以)", cc) and AFFIRM_DRAFT_WRITE_RE.search(cc):
            _record_scope("draft", "allow", c_ch, c_idx)
            c_affirmed_draft = True
            if c_ch is not None:
                chapter_affirmed_draft.add((c_ch[0], c_ch[1]))
                chapter_negated_draft.discard((c_ch[0], c_ch[1]))
            else:
                negate_write_body = False
                affirm_draft_override = True
            c_stage_perms.add("draft:write")
        elif c_ch is not None and AFFIRM_DRAFT_WRITE_RE.search(cc) and (c_ch[0], c_ch[1]) not in chapter_negated_draft:
            if re.search(r"(?:可以|允许|改为|改用)", cc):
                _record_scope("draft", "allow", c_ch, c_idx)
                c_affirmed_draft = True
                chapter_affirmed_draft.add((c_ch[0], c_ch[1]))
                c_stage_perms.add("draft:write")

        if NEGATED_OBSIDIAN_READ_RE.search(cc):
            negate_obs_read = True
            affirm_obs_read = False
            _record_scope("obsidian_read", "deny", c_ch, c_idx)
            c_neg_actions.append("context:obsidian:read")
            cc = NEGATED_OBSIDIAN_READ_RE.sub("", cc)
        elif AFFIRM_OBSIDIAN_READ_RE.search(cc):
            negate_obs_read = False
            affirm_obs_read = True
            _record_scope("obsidian_read", "allow", c_ch, c_idx)
            c_stage_perms.add("context:obsidian:read")

        if NEGATED_OBSIDIAN_WRITE_RE.search(cc):
            negate_obs_write = True
            affirm_obs_write = False
            _record_scope("obsidian_write", "deny", c_ch, c_idx)
            c_neg_actions.append("obsidian:write")
            cc = NEGATED_OBSIDIAN_WRITE_RE.sub("", cc)
        elif AFFIRM_OBSIDIAN_WRITE_RE.search(cc):
            negate_obs_write = False
            affirm_obs_write = True
            _record_scope("obsidian_write", "allow", c_ch, c_idx)
            c_stage_perms.add("obsidian:write")

        if NEGATED_PROMOTE_RE.search(cc):
            negate_promote = True
            _record_scope("promote", "deny", c_ch, c_idx)
            c_neg_actions.extend(["chapter:promote", "project:memory:write"])
            cc = NEGATED_PROMOTE_RE.sub("", cc)
        if neg_canon_mem_re.search(cc):
            negate_canon_memory = True
            _record_scope("canon_memory", "deny", c_ch, c_idx)
            c_neg_actions.append("project:memory:write")
            cc = neg_canon_mem_re.sub("", cc)
        if neg_ending_re.search(cc):
            _record_scope("ending", "deny", c_ch, c_idx)
            c_neg_actions.append("modify:ending")
        if neg_plot_re.search(cc):
            _record_scope("plot", "deny", c_ch, c_idx)
            c_neg_actions.append("modify:plot")

        if cc.strip():
            cleaned_clauses.append(cc.strip())
            clause_records.append({
                "text": cc.strip(),
                "chapter_range": c_ch,
                "neg_actions": sorted(set(c_neg_actions)),
                "affirmed_draft": c_affirmed_draft,
                "stage_perms": c_stage_perms,
            })

    # If ALL chapter-scoped clauses negated draft write and none affirmed it, reflect global negate_write_body.
    if chapter_negated_draft and not chapter_affirmed_draft:
        negate_write_body = True
    if chapter_affirmed_draft:
        affirm_draft_override = True

    cleaned_for_mode = "，".join(cleaned_clauses)

    has_explicit_cf = bool(EXPLICIT_CHAPTERFLOW_RE.search(normalized)) or bool(TOMATO_NOVEL_CONTEXT_RE.search(normalized))
    has_conceive_cue = bool(CONCEIVE_HINT_RE.search(normalized))
    wants_tomato = bool(re.search(r"(?<!非)番茄", normalized)) and not bool(TOMATO_FOOD_RE.search(normalized))
    wants_obsidian_read = affirm_obs_read or ((not negate_obs_read) and bool(re.search(r"obsidian", cleaned_for_mode, re.IGNORECASE)))
    wants_obsidian_write = affirm_obs_write or (
        (not negate_obs_write) and bool(
            re.search(r"(?:回写|写入|同步|沉淀).{0,8}obsidian|obsidian.{0,8}(?:回写|写入|同步|沉淀)", cleaned_for_mode, re.IGNORECASE)
        )
    )
    wants_promote = (not negate_promote) and bool(
        re.search(r"定稿|转正|入库|promote|晋升.*canon", cleaned_for_mode, re.IGNORECASE)
    )

    if NON_NOVEL_RE.search(raw) and not has_explicit_cf and not re.search(r"小说|网文|第\s*\d+\s*章|细纲|审稿|去\s*ai\s*味", raw, re.IGNORECASE):
        return {
            "should_trigger": False, "selected_skill": "none", "mode": None,
            "pipeline_stages": [], "reason": "unrelated non-novel task", "task": None,
            "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
        }

    if not re.search(r"chapterflow", raw, re.IGNORECASE):
        if MULTI_LINE_CANON_RE.search(raw):
            return {
                "should_trigger": False, "selected_skill": "novel-control-station", "mode": None,
                "pipeline_stages": [], "reason": "complex multi-line Canon governance hands off to novel-control-station",
                "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
            }
        if CHINESE_NOVELIST_RE.search(raw) and not wants_tomato:
            return {
                "should_trigger": False, "selected_skill": "chinese-novelist", "mode": None,
                "pipeline_stages": [], "reason": "general Chinese novel creation from scratch hands off to chinese-novelist",
                "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
            }

    if not has_explicit_cf and not (negate_write_body and has_conceive_cue):
        if GENERIC_MENTION_ONLY_RE.match(raw):
            return {
                "should_trigger": False, "selected_skill": "none", "mode": None,
                "pipeline_stages": [], "reason": "vague generic mention outside narrowed trigger scope",
                "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
            }
        if not re.search(r"chapterflow|门禁|因果图|实体注册|obsidian|webnovel", raw, re.IGNORECASE):
            if re.search(r"(?:写|续写|润色|玩梗|模仿|讲).{0,16}(?:小说|故事|段子|风格|文风|章节|开头)", raw):
                is_novel_write = bool(re.search(r"(?:写|续写).{0,16}(?:小说|故事|章节|开头)", raw)) and not bool(re.search(r"段子|笑话", raw))
                return {
                    "should_trigger": False,
                    "selected_skill": "chinese-novelist" if is_novel_write else "none",
                    "mode": None, "pipeline_stages": [],
                    "reason": "no explicit Tomato/ChapterFlow/gate/Obsidian-hook signal",
                    "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
                }
            return {
                "should_trigger": False, "selected_skill": "none", "mode": None,
                "pipeline_stages": [], "reason": "outside narrowed ChapterFlow trigger scope",
                "task": None, "suggested_permissions": [], "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
            }

    # Build ordered compound multi-stage pipeline with object-scoped per-stage permissions!
    pipeline_stages: list[str] = []
    for cre in clause_records:
        cl = cre["text"]
        c_ch = cre["chapter_range"]
        c_is_draft_blocked = (
            negate_write_body
            or (c_ch is not None and (c_ch[0], c_ch[1]) in chapter_negated_draft)
        ) and not cre["affirmed_draft"]
        for cand_mode, _, pat in MODE_PATTERNS:
            if c_is_draft_blocked and cand_mode == "write":
                continue
            if pat.search(cl):
                perms_for_stage = set(cre["stage_perms"])
                if cand_mode in {"write", "deslop"} and not c_is_draft_blocked:
                    perms_for_stage.add("draft:write")
                if cand_mode in {"plan", "conceive", "review", "craft"} and not cre["affirmed_draft"]:
                    perms_for_stage.discard("draft:write")
                if negate_obs_read:
                    perms_for_stage.discard("context:obsidian:read")
                if negate_obs_write:
                    perms_for_stage.discard("obsidian:write")
                if negate_promote or negate_canon_memory:
                    perms_for_stage.discard("project:memory:write")
                if negate_promote:
                    perms_for_stage.discard("chapter:promote")
                stage_plan.append({
                    "stage": cand_mode,
                    "chapter_range": c_ch,
                    "negated_actions": cre["neg_actions"],
                    "stage_permissions": sorted(perms_for_stage),
                })
                if cand_mode not in pipeline_stages:
                    pipeline_stages.append(cand_mode)
                break

    if re.search(r"先审|只审", cleaned_for_mode):
        mode, deliverable = "review", "review"
    elif negate_write_body and has_conceive_cue:
        mode, deliverable = "conceive", "outline"
    elif chapter_negated_draft and not chapter_affirmed_draft and re.search(r"细纲|大纲|规划", cleaned_for_mode):
        mode, deliverable = "plan", "outline"
    else:
        mode, deliverable = "plan", "idea"
        for cand_mode, cand_deliv, pat in MODE_PATTERNS:
            if negate_write_body and cand_mode == "write":
                continue
            if pat.search(cleaned_for_mode):
                mode = cand_mode
                deliverable = cand_deliv
                break
        else:
            if not negate_write_body and re.search(r"第\s*\d+\s*章", cleaned_for_mode):
                mode = "write"
                deliverable = "chapter"
    if not pipeline_stages:
        pipeline_stages = [mode]
    if not stage_plan:
        stage_plan.append({
            "stage": mode,
            "chapter_range": _extract_clause_ch_range(raw),
            "negated_actions": [],
            "stage_permissions": sorted(load_defaults()["permissions_default_allow"]),
        })

    ch_range: list[int] | None = None
    rm = CHAPTER_RANGE_EXTRACT_RE.search(raw)
    if rm:
        a, b = int(rm.group(1)), int(rm.group(2))
        if a >= 1 and b >= 1:
            ch_range = [min(a, b), max(a, b)]
    else:
        sm = CHAPTER_SINGLE_EXTRACT_RE.search(raw)
        if sm and int(sm.group(1)) >= 1:
            n = int(sm.group(1))
            ch_range = [n, n]

    matched_genres = [g for g, pat in GENRE_MAP if pat.search(raw)]
    genre_pack = matched_genres[0] if matched_genres else "general-tomato"
    secondary_pack = matched_genres[1] if len(matched_genres) > 1 else None

    has_project_ref = bool(re.search(r"项目|本地|memory|drafts|chapters", cleaned_for_mode, re.IGNORECASE))
    if wants_obsidian_read and has_project_ref:
        source = "mixed"
    elif wants_obsidian_read:
        source = "obsidian"
    elif has_project_ref:
        source = "project"
    elif re.search(r"粘贴|以下|这段|对话", raw):
        source = "chat"
    else:
        source = "none"

    # Minimal default permissions (read-only + propose; draft:write suggested ONLY when actually writing!).
    suggested = set(load_defaults()["permissions_default_allow"])
    if (mode in {"write", "deslop"} or affirm_draft_override) and not negate_write_body:
        suggested.add("draft:write")
        write_authority = "draft"
    else:
        suggested.discard("draft:write")
        write_authority = "none"

    if wants_obsidian_read:
        suggested.add("context:obsidian:read")
    if wants_obsidian_write:
        suggested.add("obsidian:write")
        write_authority = "obsidian"
    if wants_promote:
        suggested.add("chapter:promote")
        suggested.add("project:memory:write")
        write_authority = "project"

    # Hard final deny guards.
    if negate_obs_read:
        suggested.discard("context:obsidian:read")
    if negate_obs_write:
        suggested.discard("obsidian:write")
        if write_authority == "obsidian":
            write_authority = "none"
    if negate_promote:
        suggested.discard("chapter:promote")
        suggested.discard("project:memory:write")
        if write_authority == "project":
            write_authority = "none"
    if negate_canon_memory:
        suggested.discard("project:memory:write")
        if write_authority == "project":
            write_authority = "none"

    plot_authority = "ask" if mode in {"plan", "conceive"} else ("auto" if (not negate_write_body and re.search(r"自动|直接写|直通", raw)) else "recommend")
    dl_m = DESLOP_LEVEL_RE.search(raw)
    deslop_level = dl_m.group(1).upper() if dl_m else ("L2" if mode == "deslop" else None)

    explicit_denied: list[str] = []
    if negate_write_body and not affirm_draft_override:
        explicit_denied.append("draft:write")
    if negate_obs_read and not affirm_obs_read:
        explicit_denied.append("context:obsidian:read")
    if negate_obs_write and not affirm_obs_write:
        explicit_denied.append("obsidian:write")
    if negate_promote:
        explicit_denied.extend(["chapter:promote", "project:memory:write"])
    elif negate_canon_memory:
        explicit_denied.append("project:memory:write")
    explicit_denied = sorted(set(explicit_denied))

    task = {
        "deliverable": deliverable,
        "source": source,
        "plot_authority": plot_authority,
        "write_authority": write_authority,
        "chapter_range": ch_range,
        "genre_pack": genre_pack,
        "secondary_pack": secondary_pack,
        "mechanism_packs": [],
        "deslop_level": deslop_level,
    }
    return {
        "should_trigger": True,
        "selected_skill": "chapterflow",
        "mode": mode,
        "pipeline_stages": pipeline_stages,
        "stage_plan": stage_plan,
        "scoped_constraints": scoped_constraints,
        "double_negation_resolved": has_double_neg,
        "reason": "matched ChapterFlow trigger scope (advisory routing only; permissions NOT granted)",
        "task": task,
        "suggested_permissions": sorted(suggested),
        "explicit_denied": explicit_denied,
        "authorization_status": "NOT_GRANTED_ADVISORY_ONLY",
        "negations_detected": {
            "no_write_body": negate_write_body,
            "no_obsidian_read": negate_obs_read,
            "no_obsidian_write": negate_obs_write,
            "no_promote": negate_promote,
            "no_canon_memory": negate_canon_memory,
        },
    }


def build_permissions_from_route(route_result: dict[str, Any], *, extra_grants: tuple[str, ...] | list[str] = ()) -> Any:
    """Bind router `explicit_denied` directly into a runtime PermissionSet (deny-wins)."""
    from .permissions import PermissionSet
    denied = list(route_result.get("explicit_denied") or [])
    return PermissionSet.from_grants(extra_grants, denied_scopes=denied)
