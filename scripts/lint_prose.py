#!/usr/bin/env python3
"""ChapterFlow 正文纯净度、AI 味与半章防缩水静态预检脚本 (v3).

设计原则：
1. BLOCKING（硬阻断，必须清零）：
   - 内部工作流/工程术语泄漏（含脚本名、模板名、目录名与流程词）
   - 核对表、HTML 注释、字数自检报告、占位符、代码块与正文 Markdown 粗体残留
2. REVIEW_REQUIRED（真 AI 味、节奏塌陷与排版/风控风险信号，最小改动复核）：
   - 老派 + 新派大模型高频 AI 套话（放过正常汉语“一丝风/一丝血迹”与合理对话打断）
   - 联动 `--author` 与 `--platform` 动态调整破折号、感叹号与竖屏文字墙阈值（番茄模式文字墙严格 0 容忍）
   - 后半章防偷懒缩水/电报化检测（对比前半章与后半章均段与对话密度）
   - 轻量级番茄机审高危词预警（低误杀）

退出码：
- 0: 无 BLOCKING（非 --strict）；或无 BLOCKING 且无 REVIEW_REQUIRED（--strict）
- 1: 存在 BLOCKING，或在 --strict 模式下存在 REVIEW_REQUIRED
- 2: 文件读取错误
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from count_words import read_text_auto  # noqa: E402

CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
WORD_RE = re.compile(r"[A-Za-z0-9]+")
QUOTE_RE = re.compile(r"“[^”\n]{1,400}”|「[^」\n]{1,400}」|\"[^\"\n]{1,400}\"")
FRONTMATTER_RE = re.compile(r"\A---\s*\n.*?\n---\s*(?:\n|\Z)", re.DOTALL)

AUTHOR_CANONICAL_ALIASES = {
    "肘子": "会说话的肘子",
    "会说话的肘子": "会说话的肘子",
    "zhouzi": "会说话的肘子",
    "三九": "三九音域",
    "三九音域": "三九音域",
    "sanjiu": "三九音域",
    "卖报": "卖报小郎君",
    "卖报小郎君": "卖报小郎君",
    "maibao": "卖报小郎君",
    "乌贼": "爱潜水的乌贼",
    "爱潜水的乌贼": "爱潜水的乌贼",
    "wuzei": "爱潜水的乌贼",
    "狐尾": "狐尾的笔",
    "狐尾的笔": "狐尾的笔",
    "huwei": "狐尾的笔",
    "杀虫队": "杀虫队队员",
    "杀虫队队员": "杀虫队队员",
    "shachong": "杀虫队队员",
    "十日终焉": "杀虫队队员",
    "佛前": "佛前献花",
    "佛前献花": "佛前献花",
    "foqian": "佛前献花",
    "神秘复苏": "佛前献花",
    "小花": "张小花",
    "张小花": "张小花",
    "zhangxiaohua": "张小花",
    "史上第一混乱": "张小花",
    "三风": "三风11",
    "三风11": "三风11",
    "sanfeng": "三风11",
    "江南": "江南",
    "jiangnan": "江南",
    "龙族": "江南",
    "柳岸": "柳岸花又明",
    "柳岸花又明": "柳岸花又明",
    "liuan": "柳岸花又明",
    "liuanhuayouming": "柳岸花又明",
    "我真没想重生啊": "柳岸花又明",
}

BLOCKING_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "workflow_jargon_leak",
        re.compile(
            r"(?:\b(?:chapterflow|novel-architect|novel-writer|novel-critic|novel-polisher|"
            r"Auto-Flow|Write-Flow|Logic Gate|Reader Gate|Comprehension Gate|"
            r"NEED_REVISION|STOP_FOR_AUTHOR|REVIEW_REQUIRED|PASS_WITH_NOTES|"
            r"FileReference|WorkflowContext|ArtifactRecord|WAITING_AUTHOR|"
            r"check_chapter\.py|count_words\.py|lint_prose\.py|query_benchmarks\.py|init_memory\.py|"
            r"build_context\.py|promote_chapter\.py|sync_obsidian\.py|"
            r"chapter-brief|chapter-report|arc-conception|sidecar|drafts/)\b|"
            r"一级背景|二级剧情设定|三级核心规则|信息四分|上下文构思采集包|上下文衔接速览)"
        ),
    ),
    (
        "meta_report_leak",
        re.compile(
            r"(?:设定一致性核对表|红线核对|自检报告|字数统计|本章新创名词|"
            r"未升格为\s*Canon|候选细节|审查结果|记忆更新建议|质检与记忆增量卡|<!--|-->)"
        ),
    ),
    (
        "placeholder_or_code_leak",
        re.compile(r"(?:\[待补充\]|\{待填\}|TODO:|FIXME:|```)"),
    ),
    (
        "markdown_bold_in_prose",
        re.compile(r"\*\*[^*\n]{1,100}\*\*"),
    ),
    (
        "obsidian_syntax_leak",
        re.compile(
            r"(?:!?\[\[[^\]\n]{1,120}\]\]|%%[^%\n]{0,200}%%|^\s*%%\s*$|^\s*>\s*\[![a-zA-Z0-9_-]+\]|==[^=\n]{1,120}==)"
        ),
    ),
]

AI_SLOP_PATTERNS: list[tuple[str, re.Pattern[str], int]] = [
    ("cliche_buyoude", re.compile(r"不由得|禁不住|情不自禁"), 1),
    (
        "cliche_yisi_combo",
        re.compile(
            r"(?:闪过|掠过|浮现|泛起|透出|带着)一丝(?:难以察觉|不易察觉|复杂|冰冷|苦涩|诡异|异样|莫名|冷笑|嘲讽|狠厉)|"
            r"一丝(?:难以察觉|不易察觉|不易发现)的"
        ),
        0,
    ),
    ("cliche_kongqi", re.compile(r"空气(?:仿佛|似乎|瞬间)?凝固|时间(?:仿佛|似乎)静止"), 0),
    ("cliche_zuijiao", re.compile(r"嘴角(?:微微)?(?:勾起|扬起|浮现|扯出)一抹"), 0),
    ("cliche_shenxi", re.compile(r"深吸(?:了)?一口气"), 1),
    ("cliche_yanshen", re.compile(r"眼神(?:中|里)?闪过|眸中闪过|瞳孔(?:骤然|猛地)一缩"), 1),
    ("cliche_xinzhong", re.compile(r"心中暗道|心里暗想|暗自思忖|不禁感叹"), 0),
    ("cliche_fangfu", re.compile(r"仿佛在诉说|宛如一头|犹如实质"), 0),
    # 新派大模型高频机械微动作与虚浮修饰
    (
        "cliche_body_ticks",
        re.compile(r"指节(?:发白|泛白|捏得发白)|垂下眼眸|垂眸|顿了半拍|喉结(?:微微)?滚动|骨节分明"),
        1,
    ),
    (
        "cliche_vague_modifiers",
        re.compile(r"说不清道不明|莫名地感到|仿佛某种|意味深长地|若有所思地"),
        1,
    ),
    ("cliche_bushi_ershi", re.compile(r"不是[^，。！？\n]{1,18}[，,]?而是"), 1),
    ("cliche_bujin_gengshi", re.compile(r"不仅仅?是?[^，。！？\n]{1,20}[，,]?更是"), 0),
    (
        "cliche_essay_tone",
        re.compile(r"值得注意的是|不可否认的是|换句话说|总而言之|归根结底|从某种意义上"),
        0,
    ),
    (
        "cliche_weak_ending",
        re.compile(
            r"这一切(?:才)?刚刚开始|"
            r"更大的(?:风暴|危机|麻烦|阴谋)(?:正在|即将)?(?:酝酿|到来|等待)|"
            r"真正的(?:较量|战斗|考验)(?:才)?(?:刚刚|正式)?(?:开始|拉开帷幕)"
        ),
        0,
    ),
    (
        "meta_narration_leak",
        re.compile(r"正如前文所述|正如上章所说|读者可能会"),
        0,
    ),
    # 抓僵硬高频的“死”字口癖词组（放过正常剧情词“死了/死亡/生死/死线”）
    (
        "overused_si_cliche",
        re.compile(
            r"死死(?:盯着|扣住|咬住|贴着|攥着|拉着|按住|护着|抓着)|"
            r"死寂|焊死|锁死|堵死|钉死|卡死|压死|踩死|死守|死磕|死局|死地|死穴|死命|死咬|死撑|死扛|死活"
        ),
        1,
    ),
    # 轻量级番茄机审风控高危词提醒（仅高置信度词，防锁章）
    (
        "tomato_compliance_alert",
        re.compile(r"海洛因|冰毒|摇头丸|鸦片|开膛破肚|肠穿肚烂|脑浆迸裂"),
        0,
    ),
]

EM_DASH_NON_INTERRUPT_RE = re.compile(r"——(?![”」』\"])")
EXCLAM_RE = re.compile(r"！")


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def normalize_authors(name: str | None) -> list[str]:
    if not name:
        return []
    out: list[str] = []
    for part in re.split(r"[,，+/|、]+", name):
        key = part.strip()
        if not key:
            continue
        if key in AUTHOR_CANONICAL_ALIASES:
            val = AUTHOR_CANONICAL_ALIASES[key]
        elif key.lower() in AUTHOR_CANONICAL_ALIASES:
            val = AUTHOR_CANONICAL_ALIASES[key.lower()]
        else:
            val = key
            for alias, full in AUTHOR_CANONICAL_ALIASES.items():
                if key in full:
                    val = full
                    break
        if val not in out:
            out.append(val)
    return out


def strip_frontmatter_preserve_lines(raw: str) -> tuple[str, int]:
    """剥离顶部 YAML frontmatter 并返回被剥离的行数，保持行号精准。"""
    cleaned = raw.lstrip("\ufeff")
    match = FRONTMATTER_RE.match(cleaned)
    if not match:
        return cleaned, 0
    prefix = match.group(0)
    offset = prefix.count("\n")
    return cleaned[match.end() :], offset


def count_segment_words(segment: str) -> int:
    return len(CJK_RE.findall(segment)) + len(WORD_RE.findall(segment))


def check_tail_compression(prose_paras: list[tuple[int, str, int]]) -> dict | None:
    """检查长章后半段是否存在明显“偷懒缩水/电报概述化”。"""
    total_words = sum(w for _, _, w in prose_paras)
    if total_words < 1200 or len(prose_paras) < 12:
        return None

    half_target = total_words / 2.0
    first_half: list[tuple[int, str, int]] = []
    second_half: list[tuple[int, str, int]] = []
    acc = 0
    for item in prose_paras:
        if acc < half_target:
            first_half.append(item)
            acc += item[2]
        else:
            second_half.append(item)

    if len(first_half) < 4 or len(second_half) < 4:
        return None

    def half_stats(items: list[tuple[int, str, int]]) -> tuple[float, float]:
        words = sum(w for _, _, w in items)
        avg_para = words / max(1, len(items))
        dial_words = sum(
            count_segment_words(m.group(0))
            for _, text, _ in items
            for m in QUOTE_RE.finditer(text)
        )
        dial_pct = dial_words / max(1, words) * 100.0
        return round(avg_para, 1), round(dial_pct, 1)

    f_avg, f_dial = half_stats(first_half)
    s_avg, s_dial = half_stats(second_half)

    bloat_summary = (s_avg >= f_avg * 1.65) and (s_avg >= 55.0)
    dial_collapse = (f_dial >= 22.0) and (s_dial <= 6.0) and (s_avg >= f_avg * 1.35)
    if bloat_summary or dial_collapse:
        return {
            "severity": "REVIEW_REQUIRED",
            "rule": "tail_compression_risk",
            "count": 1,
            "max_allowed": 0,
            "examples": [
                {
                    "line": second_half[0][0],
                    "snippet": (
                        f"前半章均段 {f_avg}字/对话 {f_dial}% -> 后半章均段 {s_avg}字/对话 {s_dial}%，"
                        "疑似后半章赶进度压缩为旁白概述"
                    ),
                }
            ],
        }
    return None


def check_structural_rhythm(prose_paras: list[tuple[int, str, int]]) -> list[dict]:
    """检测结构性 AI 味：段落长度机械均匀（低方差节拍器）+ 连续 4+ 叙述段同起句。"""
    hits: list[dict] = []
    if len(prose_paras) >= 20:
        lens = [w for _, _, w in prose_paras if w > 0]
        if len(lens) >= 20:
            mean_len = statistics.mean(lens)
            stdev_len = statistics.pstdev(lens)
            cv = stdev_len / max(1.0, mean_len)
            if mean_len >= 22.0 and cv < 0.28:
                hits.append(
                    {
                        "severity": "REVIEW_REQUIRED",
                        "rule": "monotonous_paragraph_rhythm",
                        "count": 1,
                        "max_allowed": 0,
                        "examples": [
                            {
                                "line": prose_paras[0][0],
                                "snippet": (
                                    f"段落长短过于均匀（均段 {mean_len:.1f}字，标准差 {stdev_len:.1f}，离散系数 {cv:.2f} < 0.28），"
                                    "建议拉开短句重击与中段动作的节奏错落感"
                                ),
                            }
                        ],
                    }
                )

    # 连续 4+ 非对话叙述段以相同起句（同代词或同 2 字主语）开头
    opener_runs: list[dict] = []
    cur_opener = ""
    cur_start_line = 0
    cur_count = 0
    for line_no, text, _ in prose_paras:
        if text.startswith(("“", "「", '"', "【", "[")):
            if cur_count >= 4:
                opener_runs.append(
                    {"line": cur_start_line, "opener": cur_opener, "streak": cur_count, "snippet": f"连续 {cur_count} 个叙述段均以「{cur_opener}」开头"}
                )
            cur_opener, cur_count = "", 0
            continue
        first_cjk = "".join(CJK_RE.findall(text[:4]))
        if not first_cjk:
            cur_opener, cur_count = "", 0
            continue
        opener = first_cjk[0] if first_cjk[0] in {"他", "她", "它", "我", "你"} else first_cjk[:2]
        if opener == cur_opener:
            cur_count += 1
        else:
            if cur_count >= 4:
                opener_runs.append(
                    {"line": cur_start_line, "opener": cur_opener, "streak": cur_count, "snippet": f"连续 {cur_count} 个叙述段均以「{cur_opener}」开头"}
                )
            cur_opener = opener
            cur_start_line = line_no
            cur_count = 1
    if cur_count >= 4:
        opener_runs.append(
            {"line": cur_start_line, "opener": cur_opener, "streak": cur_count, "snippet": f"连续 {cur_count} 个叙述段均以「{cur_opener}」开头"}
        )

    if opener_runs:
        hits.append(
            {
                "severity": "REVIEW_REQUIRED",
                "rule": "repetitive_paragraph_openers",
                "count": len(opener_runs),
                "max_allowed": 0,
                "examples": opener_runs[:4],
            }
        )
    return hits


def resolve_project_dir(file_path: Path, project_dir: str | None, no_memory: bool) -> Path | None:
    if no_memory:
        return None
    if project_dir:
        p = Path(project_dir).resolve()
        return p if p.is_dir() else None
    resolved = file_path.resolve()
    for parent in (resolved.parent, resolved.parent.parent):
        if (parent / "memory").is_dir():
            return parent
    return None


def load_memory_rules(project_root: Path | None) -> tuple[list[tuple[str, str]], list[str]]:
    """从 memory/setting.md 与 memory/ledger.md 加载禁用别名与近 3 章冷却意象。"""
    if project_root is None:
        return [], []

    forbidden_aliases: list[tuple[str, str]] = []
    setting_path = project_root / "memory" / "setting.md"
    if setting_path.is_file():
        in_table = False
        for line in read_text_auto(setting_path).splitlines():
            s = line.strip()
            if "专有名词唯一锁定表" in s or re.match(r"^##\s*3\.", s):
                in_table = True
                continue
            if in_table and s.startswith("## "):
                break
            if not in_table or not s.startswith("|"):
                continue
            cols = [c.strip() for c in s.strip("|").split("|")]
            if len(cols) < 3 or cols[0] in ("类别（货币/机构/能力/地名/道具）", "类别", "---") or set(cols[0]) <= {"-", ":"}:
                continue
            canonical = cols[1]
            aliases_cell = cols[2]
            if not aliases_cell or "{" in aliases_cell or "}" in aliases_cell or aliases_cell in {"无", "暂无", "-"}:
                continue
            for raw_alias in re.split(r"[、，,；;/|]+", aliases_cell):
                alias = raw_alias.strip().strip("“”\"'‘’")
                if len(alias) >= 2 and alias != canonical:
                    forbidden_aliases.append((alias, canonical))

    cooldown_terms: list[str] = []
    ledger_path = project_root / "memory" / "ledger.md"
    if ledger_path.is_file():
        in_cooldown = False
        for line in read_text_auto(ledger_path).splitlines():
            s = line.strip()
            if "冷却表" in s or re.match(r"^##\s*3\.", s):
                in_cooldown = True
                continue
            if in_cooldown and s.startswith("## "):
                break
            if not in_cooldown or not s.startswith("- "):
                continue
            if "{无}" in s or "第 N-" in s or "第 N 章" in s:
                continue
            parts = re.split(r"[：:]", s, maxsplit=1)
            if len(parts) < 2:
                continue
            vals = parts[1].strip()
            if not vals or vals in {"无", "暂无", "None"}:
                continue
            for raw_term in re.split(r"[、，,；;/|]+", vals):
                term = raw_term.strip().strip("“”\"'‘’")
                if len(term) >= 2 and term not in cooldown_terms:
                    cooldown_terms.append(term)

    return forbidden_aliases, cooldown_terms


def lint_file(
    file_path: Path,
    author: str | None = None,
    platform: str = "tomato",
    project_dir: str | None = None,
    no_memory: bool = False,
) -> tuple[dict, int]:
    if not file_path.exists():
        return {"error": f"文件不存在: {file_path}"}, 2

    canonical_authors = normalize_authors(author)
    author_set = set(canonical_authors)
    raw = read_text_auto(file_path)
    body, line_offset = strip_frontmatter_preserve_lines(raw)
    lines = body.splitlines()

    # 识别文档顶部章节标题行（首个非空且为 Markdown 标题）
    title_line_idx: int | None = None
    for idx, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r"^\s*#{1,3}\s+", line):
            title_line_idx = idx
        break

    blocking_hits: list[dict] = []
    prose_lines: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        real_line_no = idx + 1 + line_offset
        if idx == title_line_idx:
            continue
        prose_lines.append((real_line_no, line))
        for rule_id, pattern in BLOCKING_PATTERNS:
            for match in pattern.finditer(line):
                blocking_hits.append(
                    {
                        "severity": "BLOCKING",
                        "rule": rule_id,
                        "line": real_line_no,
                        "match": match.group(0),
                        "snippet": line.strip()[:80],
                    }
                )

    # 动态构造联动作者风味的规则集（支持多作者融合取宽松交集）
    active_patterns = list(AI_SLOP_PATTERNS)
    if author_set and author_set.issubset({"会说话的肘子", "佛前献花"}):
        em_dash_limit = 0
    elif "张小花" in author_set:
        em_dash_limit = 14
    else:
        em_dash_limit = 8
    active_patterns.append(("overused_em_dash", EM_DASH_NON_INTERRUPT_RE, em_dash_limit))

    if author_set == {"佛前献花"}:
        active_patterns.append(("author_foqian_exclam_overload", EXCLAM_RE, 2))

    review_hits: list[dict] = []
    for rule_id, pattern, max_allowed in active_patterns:
        matches: list[dict] = []
        for real_line_no, line in prose_lines:
            for m in pattern.finditer(line):
                matches.append(
                    {
                        "line": real_line_no,
                        "match": m.group(0),
                        "snippet": line.strip()[:60],
                    }
                )
        if len(matches) > max_allowed:
            review_hits.append(
                {
                    "severity": "REVIEW_REQUIRED",
                    "rule": rule_id,
                    "count": len(matches),
                    "max_allowed": max_allowed,
                    "examples": matches[:5],
                }
            )

    # 竖屏长段检测（番茄平台严格 0 容忍 >200 字文字墙；起点/晋江最多允许 1 处）
    long_paras: list[dict] = []
    prose_paras: list[tuple[int, str, int]] = []
    para_idx = 0
    for real_line_no, line in prose_lines:
        stripped = line.strip()
        if not stripped or re.match(r"^(?:#{1,6}\s+|[-*_]{3,}\s*)$", stripped):
            continue
        para_idx += 1
        word_len = count_segment_words(stripped)
        prose_paras.append((real_line_no, stripped, word_len))
        if word_len > 200:
            long_paras.append(
                {
                    "paragraph_index": para_idx,
                    "line": real_line_no,
                    "words": word_len,
                    "preview": stripped[:40] + "...",
                }
            )

    wall_max_allowed = 0 if platform == "tomato" else 1
    if len(long_paras) > wall_max_allowed:
        review_hits.append(
            {
                "severity": "REVIEW_REQUIRED",
                "rule": "wall_of_text_paragraphs",
                "count": len(long_paras),
                "max_allowed": wall_max_allowed,
                "examples": long_paras[:4],
            }
        )

    # 文本内容逻辑校对（吸收自 WebNovel Assistant：中英文标点混用 + 中文引号/括号配对）
    punct_mix_examples: list[dict] = []
    ascii_punct_re = re.compile(r"([\u4e00-\u9fff])([,.?!:;()])([\u4e00-\u9fff])")
    punct_map = {",": "，", ".": "。", "?": "？", "!": "！", ":": "：", ";": "；", "(": "（", ")": "）"}
    for real_line_no, line in prose_lines:
        stripped = line.strip()
        if not stripped or re.match(r"^(?:#{1,6}\s+|[-*_]{3,}\s*)$", stripped):
            continue
        cleaned_line = re.sub(r"https?://\S+|www\.\S+|[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+", "", line)
        cleaned_line = re.sub(r"`[^`]*`", "", cleaned_line)
        for m in ascii_punct_re.finditer(cleaned_line):
            ch = m.group(2)
            punct_mix_examples.append(
                {
                    "line": real_line_no,
                    "match": m.group(0),
                    "suggestion": f"{m.group(1)}{punct_map[ch]}{m.group(3)}",
                    "snippet": stripped[:60],
                }
            )
    if punct_mix_examples:
        review_hits.append(
            {
                "severity": "REVIEW_REQUIRED",
                "rule": "cn_ascii_punctuation_mix",
                "count": len(punct_mix_examples),
                "max_allowed": 0,
                "examples": punct_mix_examples[:5],
            }
        )

    strict_bracket_pairs = [("（", "）"), ("【", "】"), ("《", "》")]
    full_prose_text = "\n".join(line for _, line in prose_lines)
    unpaired_examples: list[dict] = []
    for open_ch, close_ch in strict_bracket_pairs:
        open_cnt = full_prose_text.count(open_ch)
        close_cnt = full_prose_text.count(close_ch)
        if open_cnt != close_cnt:
            unpaired_examples.append(
                {
                    "pair": f"{open_ch}{close_ch}",
                    "open_count": open_cnt,
                    "close_count": close_cnt,
                }
            )
    # 中文引号支持合法的“同一人跨段长对话（上段段首开引号无收引号，下段段首续开引号）”
    non_empty_paras = [line.strip() for _, line in prose_lines if line.strip()]
    for open_ch, close_ch in [("“", "”"), ("‘", "’")]:
        open_cnt = full_prose_text.count(open_ch)
        close_cnt = full_prose_text.count(close_ch)
        if open_cnt == close_cnt:
            continue
        allowed_multi_para = 0
        if open_cnt > close_cnt:
            for idx_p in range(len(non_empty_paras) - 1):
                cur_p = non_empty_paras[idx_p]
                nxt_p = non_empty_paras[idx_p + 1]
                if (
                    cur_p.startswith(open_ch)
                    and not cur_p.endswith(close_ch)
                    and cur_p.count(open_ch) == cur_p.count(close_ch) + 1
                    and nxt_p.startswith(open_ch)
                ):
                    allowed_multi_para += 1
        if close_cnt > open_cnt or (open_cnt - close_cnt) > allowed_multi_para:
            unpaired_examples.append(
                {
                    "pair": f"{open_ch}{close_ch}",
                    "open_count": open_cnt,
                    "close_count": close_cnt,
                }
            )
    if unpaired_examples:
        review_hits.append(
            {
                "severity": "REVIEW_REQUIRED",
                "rule": "unpaired_quote_or_bracket",
                "count": len(unpaired_examples),
                "max_allowed": 0,
                "examples": unpaired_examples,
            }
        )

    # 后半章防偷懒缩水检查 + 结构性节奏方差/同构起句检查
    tail_hit = check_tail_compression(prose_paras)
    if tail_hit:
        review_hits.append(tail_hit)
    review_hits.extend(check_structural_rhythm(prose_paras))

    # 连载记忆联动校验（禁用别名漂移 -> BLOCKING；近 3 章意象冷却复读 -> REVIEW_REQUIRED）
    linked_project = resolve_project_dir(file_path, project_dir, no_memory)
    forbidden_aliases, cooldown_terms = load_memory_rules(linked_project)
    for alias, canonical in forbidden_aliases:
        for real_line_no, line in prose_lines:
            if alias in line:
                blocking_hits.append(
                    {
                        "severity": "BLOCKING",
                        "rule": "proper_noun_drift",
                        "line": real_line_no,
                        "match": f"{alias}（应统一为：{canonical}）",
                        "snippet": line.strip()[:80],
                    }
                )
    for term in cooldown_terms:
        hits: list[dict] = []
        for real_line_no, line in prose_lines:
            if term in line:
                hits.append({"line": real_line_no, "match": term, "snippet": line.strip()[:60]})
        if hits:
            review_hits.append(
                {
                    "severity": "REVIEW_REQUIRED",
                    "rule": f"cooldown_imagery_repeat({term})",
                    "count": len(hits),
                    "max_allowed": 0,
                    "examples": hits[:5],
                }
            )

    status = "PASS"
    if blocking_hits:
        status = "BLOCKED"
    elif review_hits:
        status = "REVIEW_REQUIRED"

    result = {
        "file": str(file_path),
        "platform": platform,
        "author": "+".join(canonical_authors) if canonical_authors else None,
        "linked_memory": str(linked_project) if linked_project else None,
        "status": status,
        "blocking_count": len(blocking_hits),
        "review_required_count": len(review_hits),
        "blocking": blocking_hits,
        "review_required": review_hits,
    }
    return result, 0


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="ChapterFlow 正文纯净度、记忆防漂移与 AI 味静态预检脚本 (v4)")
    parser.add_argument("file", help="待检测的章节正文路径")
    parser.add_argument("--author", default=None, help="可选：联动指定大神作者的标点/风味门禁")
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato", help="发布平台（默认 tomato）")
    parser.add_argument("--project", default=None, help="可选：显式指定作品根目录以联动 memory/ 禁词与冷却表校验（默认自动探测上级 memory/）")
    parser.add_argument("--no-memory", action="store_true", help="禁用自动探测并联动 memory/ 校验")
    parser.add_argument("--strict", action="store_true", help="存在 REVIEW_REQUIRED 时也返回退出码 1")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出")
    args = parser.parse_args()

    result, err = lint_file(
        Path(args.file),
        author=args.author,
        platform=args.platform,
        project_dir=args.project,
        no_memory=args.no_memory,
    )
    if err:
        print(f"[ERROR] {result['error']}", file=sys.stderr)
        return err

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        meta = f"平台:{result['platform']}"
        if result["author"]:
            meta += f" | 作者:{result['author']}"
        if result.get("linked_memory"):
            meta += " | 已联动memory防漂移/冷却"
        print(
            f"[{result['status']}] ({meta}) 阻断项(BLOCKING): {result['blocking_count']} | "
            f"AI味/节奏预警(REVIEW_REQUIRED): {result['review_required_count']}"
        )
        for item in result["blocking"]:
            print(f"  [BLOCKING] L{item['line']} ({item['rule']}): {item['match']} -> {item['snippet']}")
        for item in result["review_required"]:
            print(f"  [REVIEW] {item['rule']}: 命中 {item['count']} 次 (上限 {item['max_allowed']})")
            for ex in item["examples"][:3]:
                if "snippet" in ex:
                    print(f"    - L{ex['line']}: {ex['snippet']}")
                else:
                    print(f"    - L{ex['line']} 第{ex['paragraph_index']}段 ({ex['words']}字): {ex['preview']}")

    if result["blocking_count"] > 0:
        return 1
    if args.strict and result["review_required_count"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
