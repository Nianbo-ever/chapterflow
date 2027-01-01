"""Deterministic Skill/mode/permission router for ChapterFlow v0.2."""

from __future__ import annotations

import re
from typing import Any

from .permissions import DEFAULT_ALLOWED_SCOPES

EXPLICIT_CHAPTERFLOW_RE = re.compile(
    r"chapterflow|(?<!非)番茄(?:小说|连载|节奏|题材|快节奏|门禁|后台字数)?|题材微包|章节门禁|check_chapter|build_context|"
    r"writer[\s_-]*packet|因果图|实体注册表|obsidian\s*(?:钩子|断章|伏笔|资产|自动沉淀)|webnovel\s*assistant",
    re.IGNORECASE,
)

# Competing specialized skills (narrow ChapterFlow trigger scope).
HUMANIZER_ONLY_RE = re.compile(
    r"(?:humanizer[\s_-]*zh|text[\s_-]*humanizer|只润色|仅润色|只去\s*ai\s*味|纯去\s*ai\s*味)"
    r".*(?:不改剧情|不改结构|不改章末|不动剧情)?",
    re.IGNORECASE,
)
PURE_POLISH_NO_PLOT_RE = re.compile(
    r"(?:不改剧情|不动剧情|不要动剧情|不改结构|不改章末|不要改结尾|保留原结构).*(?:润色|去\s*ai\s*味|降\s*ai)|"
    r"(?:润色|去\s*ai\s*味).*(?:不改剧情|不动剧情|不要动剧情|不改结构|不改章末|不要改结尾)",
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
    r"(?:写代码|修\s*bug|sql|docker|kubernetes|部署|财报|周报|ppt|邮件|翻译|雅思|简历|食谱|旅游攻略|股票|健身计划|数学题)",
    re.IGNORECASE,
)

GENERIC_MENTION_ONLY_RE = re.compile(
    r"^(?:给我)?(?:讲个|聊点|随便写点|续写一段|润色一下|玩个梗|模仿某作者)?(?:小说|故事|段子|笑话|文章)?[。！?？]?$"
)

MODE_PATTERNS: list[tuple[str, str, re.Pattern[str]]] = [
    ("deslop", "rewrite", re.compile(r"去\s*ai\s*味|deslop|精修|洗稿去痕|去痕|去套话|消除.*(?:ai\s*)?套话|L[123]\s*(?:档|精修)|润色.*(?:草稿|去痕)", re.IGNORECASE)),
    ("write", "chapter", re.compile(r"(?:写|出|生成|续写)第\s*\d+\s*章(?!\s*(?:细纲|大纲|卷纲|规划|因果图|场景合同|章节\s*brief|章末钩子))|出章闭环|write[\s_-]*flow|写下一章|(?<!别)(?<!不)(?<!要)(?<!勿)写正文", re.IGNORECASE)),
    ("review", "review", re.compile(r"审稿|只审|审第\s*\d+\s*章|只出问题清单|检查第\s*\d+\s*章|检查.*草稿|体检|门禁|黄金三章联检|逻辑审计|语言校对|比喻检查|实体检查|只审不改|质检|复盘", re.IGNORECASE)),
    ("conceive", "outline", re.compile(r"联系上下文|构思下一章|怎么接|连推.*章|后续\s*\d+\s*[-–~至到]\s*\d+\s*章|几套走向|下一章怎么写", re.IGNORECASE)),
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


def parse_request(text: str) -> dict[str, Any]:
    """Route a user request deterministically and return a structured task decision."""
    raw = (text or "").strip()
    if not raw:
        return {
            "should_trigger": False,
            "selected_skill": "none",
            "mode": None,
            "reason": "empty request",
            "task": None,
            "permissions": [],
        }

    has_explicit_cf = bool(EXPLICIT_CHAPTERFLOW_RE.search(raw))
    wants_tomato = bool(re.search(r"(?<!非)番茄", raw))
    wants_obsidian = bool(re.search(r"obsidian", raw, re.IGNORECASE))
    wants_obsidian_write = bool(re.search(r"(?:回写|写入|同步|沉淀).{0,8}obsidian|obsidian.{0,8}(?:回写|写入|同步|沉淀)", raw, re.IGNORECASE))
    wants_promote = bool(re.search(r"定稿|转正|入库|promote|晋升.*canon", raw, re.IGNORECASE))

    # Non-novel unrelated requests never trigger ChapterFlow.
    if NON_NOVEL_RE.search(raw) and not has_explicit_cf and not re.search(r"小说|网文|第\s*\d+\s*章|细纲|审稿|去\s*ai\s*味", raw, re.IGNORECASE):
        return {
            "should_trigger": False,
            "selected_skill": "none",
            "mode": None,
            "reason": "unrelated non-novel task",
            "task": None,
            "permissions": [],
        }

    # Explicit handoff precedence rules (unless user explicitly names chapterflow).
    if not re.search(r"chapterflow", raw, re.IGNORECASE):
        if HUMANIZER_ONLY_RE.search(raw) or PURE_POLISH_NO_PLOT_RE.search(raw):
            return {
                "should_trigger": False,
                "selected_skill": "humanizer-zh",
                "mode": None,
                "reason": "polish-only request without plot/structure/ending changes routes to humanizer-zh",
                "task": None,
                "permissions": [],
            }
        if MULTI_LINE_CANON_RE.search(raw):
            return {
                "should_trigger": False,
                "selected_skill": "novel-control-station",
                "mode": None,
                "reason": "complex multi-line Canon governance routes to novel-control-station",
                "task": None,
                "permissions": [],
            }
        if CHINESE_NOVELIST_RE.search(raw) and not wants_tomato:
            return {
                "should_trigger": False,
                "selected_skill": "chinese-novelist",
                "mode": None,
                "reason": "general Chinese novel creation from scratch routes to chinese-novelist",
                "task": None,
                "permissions": [],
            }

    # Narrow trigger rule: do NOT trigger on vague mentions of novel/continuation/polish/gag/author style alone.
    if not has_explicit_cf:
        if GENERIC_MENTION_ONLY_RE.match(raw):
            return {
                "should_trigger": False,
                "selected_skill": "none",
                "mode": None,
                "reason": "vague generic mention without ChapterFlow/Tomato/gate/Obsidian-hook signal",
                "task": None,
                "permissions": [],
            }
        # Also block generic standalone asks like "帮我润色这段小说", "模仿某作者写个梗", "续写这个故事"
        if not re.search(r"(?<!非)番茄|chapterflow|门禁|因果图|实体注册|obsidian|webnovel", raw, re.IGNORECASE):
            if re.search(r"(?:写|续写|润色|玩梗|模仿|讲).{0,16}(?:小说|故事|段子|风格|文风|章节|开头)", raw):
                is_novel_write = bool(re.search(r"(?:写|续写).{0,16}(?:小说|故事|章节|开头)", raw)) and not bool(re.search(r"段子|笑话", raw))
                return {
                    "should_trigger": False,
                    "selected_skill": "chinese-novelist" if is_novel_write else "none",
                    "mode": None,
                    "reason": "no explicit Tomato/ChapterFlow/gate/Obsidian-hook signal",
                    "task": None,
                    "permissions": [],
                }
            return {
                "should_trigger": False,
                "selected_skill": "none",
                "mode": None,
                "reason": "outside narrowed ChapterFlow trigger scope",
                "task": None,
                "permissions": [],
            }

    # Determine mode and deliverable.
    mode = "plan"
    deliverable = "idea"
    for cand_mode, cand_deliv, pat in MODE_PATTERNS:
        if pat.search(raw):
            mode = cand_mode
            deliverable = cand_deliv
            break
    else:
        if re.search(r"第\s*\d+\s*章", raw):
            mode = "write"
            deliverable = "chapter"

    # Extract chapter range.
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

    # Genre packs.
    matched_genres = [g for g, pat in GENRE_MAP if pat.search(raw)]
    genre_pack = matched_genres[0] if matched_genres else "general-tomato"
    secondary_pack = matched_genres[1] if len(matched_genres) > 1 else None

    # Source & permissions (Obsidian OFF by default unless explicitly requested).
    if wants_obsidian and re.search(r"项目|本地|memory|drafts", raw, re.IGNORECASE):
        source = "mixed"
    elif wants_obsidian:
        source = "obsidian"
    elif re.search(r"项目|本地|memory|drafts|chapters", raw, re.IGNORECASE):
        source = "project"
    elif re.search(r"粘贴|以下|这段|对话", raw):
        source = "chat"
    else:
        source = "none"

    permissions = set(DEFAULT_ALLOWED_SCOPES)
    write_authority = "draft" if mode in {"write", "deslop"} else "none"
    if wants_obsidian:
        permissions.add("context:obsidian:read")
    if wants_obsidian_write:
        permissions.add("obsidian:write")
        write_authority = "obsidian"
    if wants_promote:
        permissions.add("chapter:promote")
        permissions.add("project:memory:write")
        write_authority = "project"

    if mode in {"plan", "conceive", "review", "craft"}:
        plot_authority = "ask" if mode in {"plan", "conceive"} else "recommend"
    else:
        plot_authority = "auto" if re.search(r"自动|直接写|直通", raw) else "recommend"

    dl_m = DESLOP_LEVEL_RE.search(raw)
    deslop_level = dl_m.group(1).upper() if dl_m else ("L2" if mode == "deslop" else None)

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
        "reason": "matched ChapterFlow explicit/Tomato/gate/Obsidian-hook trigger scope",
        "task": task,
        "permissions": sorted(permissions),
    }
