#!/usr/bin/env python3
"""ChapterFlow v0.4.0 — 轻量网文体检与去 AI 味保护脚本（只读、零外部依赖）。

分级输出：
  - hard_errors（硬失败，exit 1）：未闭合中文引号、异常控制字符、空正文、或精修对比时触发删除比例超限/整段删除保护。
  - soft_warnings（软警告，exit 0）：AI 套话密度、高频重复短语、超长段、对话占比提示（绝不替作者决定文体）。

Exit codes:
  0 OK（允许含 soft_warnings） | 1 HARD_FAIL | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from count_words import count_segment_words, read_text_strict, split_semantic_paragraphs, strip_non_prose

AI_CLICHES = (
    "空气仿佛凝固",
    "空气骤然凝固",
    "死一般的寂静",
    "嘴角勾起一抹",
    "嘴角微微上扬",
    "眸光微闪",
    "眼神骤冷",
    "一股寒意直冲天灵盖",
    "不由得",
    "情不自禁",
    "心头猛地一震",
    "宛如实质",
    "仿佛时间在这一刻静止",
    "与此同时",
    "值得一提的是",
    "显而易见",
    "深吸一口气",
    "瞳孔骤缩",
    "浑身一僵",
    "莫名的情绪",
)

# v0.6.3 套话比喻词表（可扩展：支持 --cliche-metaphors-file 或传参扩展，仅软警告）
CLICHE_METAPHORS = (
    "刀子一样",
    "像刀子",
    "如刀割",
    "破风箱",
    "心跳如擂鼓",
    "如坠冰窖",
    "如遭雷击",
    "五雷轰顶",
    "像一座大山",
    "目光如炬",
    "眼神像刀",
    "面如死灰",
    "血色尽失",
    "热锅上的蚂蚁",
    "断了线的风筝",
    "像一头受伤的野兽",
    "像被抽干了力气",
    "冷汗如雨",
)

DIALOGUE_RE = re.compile(r"“[^”]*”|「[^」]*」")
CN_PHRASE_RE = re.compile(r"[\u4e00-\u9fff]{4,6}")
CN_ONLY_RE = re.compile(r"[\u4e00-\u9fff]+")
TOKEN_CHAR_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9]")
CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
MIN_DISTINCT_2 = 0.72

# 结构招式类软警告正则（从单点禁词升级为招式检测，原创规则，仅作软警告不替代作者决定文体）
SYNONYM_TRIAD_RE = re.compile(
    r"(?:既[^，。！？\n]{2,12}，又[^，。！？\n]{2,12}，(?:更|还)[^，。！？\n]{2,12}|"
    r"[\u4e00-\u9fff]{2,4}的[\u4e00-\u9fff]{2,4}[、，][\u4e00-\u9fff]{2,4}的[\u4e00-\u9fff]{2,4}[、，][\u4e00-\u9fff]{2,4}的[\u4e00-\u9fff]{2,4}|"
    r"(?:仿佛|宛如|犹如)[^，。！？\n]{2,14}[，；](?:仿佛|宛如|犹如)[^，。！？\n]{2,14}[，；](?:仿佛|宛如|犹如)[^，。！？\n]{2,14})"
)
OFFICIALESE_DIALECTIC_RE = re.compile(
    r"(?:(?:不是|并非)[^，。！？\n]{2,18}[，,]而是[^，。！？\n]{2,20}|"
    r"与其说[^，。！？\n]{2,18}[，,]不如说[^，。！？\n]{2,20}|"
    r"不仅[^，。！？\n]{2,16}[，,](?:而且|更是|甚至)[^，。！？\n]{2,20}|"
    r"(?:从某种意义上(?:来说|讲)|归根结底|总而言之|不可否认的是))"
)
EMOTION_TELLING_RE = re.compile(
    r"(?:(?:他|她|主角|心里|心中|内心)(?:感到|觉得|涌起|充满了|泛起)(?:一阵|一股|无比|极其|莫名的|强烈的|深深的)?[\u4e00-\u9fff]{0,4}"
    r"(?:愤怒|绝望|恐惧|震惊|悲伤|委屈|得意|欣喜|安心|无力|焦虑|紧张)|"
    r"(?:一种|一股)难以言喻的[\u4e00-\u9fff]{2,6}(?:涌上心头|席卷全身|蔓延开来))"
)
# v0.6.0 新增 7 类结构招式软警告（全部原创规则，不替作者决定文体）
PARALLEL_TRIAD_RE = re.compile(
    r"(?:(?:没有[^，。！？\n]{1,10}[，、]){2}没有[^，。！？\n]{1,10}|"
    r"(?:只有[^，。！？\n]{1,10}[，、]){2}只有[^，。！？\n]{1,10}|"
    r"(?:不再[^，。！？\n]{1,10}[，、]){2}不再[^，。！？\n]{1,10}|"
    r"一是为了[^，。！？\n]{2,12}[，；]二是为了[^，。！？\n]{2,12}[，；]三是为了[^，。！？\n]{2,12})"
)
ADJECTIVE_STACKING_RE = re.compile(
    r"(?:[\u4e00-\u9fff]{2,4}的){3,}[\u4e00-\u9fff]{1,4}"
)
PSYCH_TELLING_RE = re.compile(
    r"(?:(?:他|她)(?:心里|心中|内心)(?:暗暗|默默)?(?:想道|盘算着|明白|清楚|知道|暗道)[，：:]|"
    r"(?:他|她)深知(?:如果|只要|一旦|这|此刻)[^，。！？\n]{3,20})"
)
ENV_CLICHE_RE = re.compile(
    r"(?:月光如水|夜幕悄然降临|微风拂过脸庞|夕阳西下染红|乌云密布压得人喘不过气|寒风呼啸着刮过|灯光昏暗摇曳)"
)
DIALOGUE_TAG_BLOAT_RE = re.compile(
    r"(?:冷笑着|愤怒地|轻声地|缓缓地|淡淡地|冰冷地|不屑地|焦急地|沉声地)(?:开口)?(?:说道|回答道|大喊道|质问道|反问道)"
)
# 门缝递物尺寸物理软警告（v0.6.5：窄门缝与大口径物件同段/邻段出现提醒）
NARROW_GAP_RE = re.compile(r"(?:十厘米|几厘米|一道窄缝|窄门缝|防盗链(?:扣死|拉紧|挂着))")
WIDE_OBJECT_RE = re.compile(r"(?:面碗|大碗|瓷碗|搪瓷碗|汤锅|大锅|大盆|整箱)")
GAP_NEGATION_RE = re.compile(r"(?:避开|没端|没拿|改递|放不下|过不去|递不出)")
DEFAULT_CROSS_GENRE_MIN_PARA = 35.0
# 清点式段落软警告（v0.6.6：单段连续 >=4 个物资数量组合，如“炭十六块，罐头二十一听，水三桶，药四片”）
_CN_NUM = r"(?:[0-9]+|[零一二两三四五六七八九十百千半]+)"
_INV_ITEM = r"(?:机制炭|炭块|木炭|炭|蜂窝煤|煤球|煤|午餐肉|肉罐头|罐头|矿泉水|桶装水|水|挂面|方便面|泡面|大米|米|面粉|冻肉|饺子|布洛芬|退烧药|药|柴油|汽油|电池|蜡烛|螺丝|铁钉|钉子|子弹|干粮)"
_INV_UNIT = r"(?:块|听|罐|桶|瓶|箱|包|袋|斤|两|片|板|盒|颗|节|升|根|把|支|份)"
INVENTORY_QTY_RE = re.compile(rf"(?:{_INV_ITEM}[^\n，。；、]{{0,3}}{_CN_NUM}{_INV_UNIT}|{_CN_NUM}{_INV_UNIT}{_INV_ITEM})")
# 平台节奏参数带（v0.6.4 校准：番茄 35-55、群像场景 35-50，仅作软警告不阻断）
PLATFORM_BANDS = {
    "tomato": {"avg_para": (35.0, 55.0), "dialogue_ratio": (0.28, 0.52)},
    "qidian": {"avg_para": (50.0, 95.0), "dialogue_ratio": (0.18, 0.45)},
    "jjwxc": {"avg_para": (40.0, 75.0), "dialogue_ratio": (0.25, 0.55)},
}
SCENE_TYPE_BANDS = {
    "ensemble": {"avg_para": (35.0, 50.0), "dialogue_ratio": (0.25, 0.45)},
}
MULTI_EXCLAM_RE = re.compile(r"[！!]{2,}")
SUMMARY_ENDING_RE = re.compile(
    r"(?:一切才刚刚开始|更大的(?:风暴|危机|阴谋|考验)正在(?:逼近|展开|等待)|"
    r"(?:他|她)不知道的是[，,]|这注定是一个不眠之夜|未来的路还很长|真正的(?:较量|考验)才刚刚开始)"
)


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _check_quote_balance(text: str) -> list[dict]:
    errors: list[dict] = []
    for open_q, close_q in (("“", "”"), ("「", "」")):
        c_open = text.count(open_q)
        c_close = text.count(close_q)
        if c_open != c_close:
            errors.append({
                "code": "UNBALANCED_QUOTES",
                "message": f"引号未闭合：{open_q} 出现 {c_open} 次，{close_q} 出现 {c_close} 次",
            })
    return errors


def _detect_repeated_phrases(paragraphs: list[str], min_count: int = 4) -> list[dict]:
    """检测全章高频重复的 4–5 字短语（排除纯高频虚词组合）。"""
    counter: Counter[str] = Counter()
    for p in paragraphs:
        seen_in_para: set[str] = set()
        for tok in CN_PHRASE_RE.findall(p):
            for n in (4, 5):
                if len(tok) >= n:
                    for i in range(0, len(tok) - n + 1):
                        sub = tok[i:i + n]
                        seen_in_para.add(sub)
        for sub in seen_in_para:
            counter[sub] += 1
    repeated = [
        {"phrase": ph, "paragraph_hits": cnt}
        for ph, cnt in counter.most_common(12)
        if cnt >= min_count
    ]
    return repeated[:5]


def _detect_dialogue_4gram_overlap(paragraphs: list[str], min_line_hits: int = 3) -> list[dict]:
    """检测对话行跨句 4-gram 重叠（拦截群像吵架反复换词复读同一指控，返回定位与样本）。"""
    gram_lines: dict[str, list[dict]] = {}
    for p_idx, p in enumerate(paragraphs, start=1):
        for m in DIALOGUE_RE.finditer(p):
            line = m.group(0)[1:-1].strip()
            cn_runs = CN_ONLY_RE.findall(line)
            seen_in_line: set[str] = set()
            for run in cn_runs:
                if len(run) >= 4:
                    for i in range(0, len(run) - 3):
                        seen_in_line.add(run[i:i + 4])
            preview = line[:26] + ("..." if len(line) > 26 else "")
            for g in seen_in_line:
                gram_lines.setdefault(g, []).append({"paragraph": p_idx, "preview": preview})

    # 合并重叠子串，保留命中对话行数 >= min_line_hits 的高频重复 4-gram
    hits: list[dict] = []
    for gram, locs in sorted(gram_lines.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(locs) >= min_line_hits:
            hits.append({
                "ngram": gram,
                "dialogue_hits": len(locs),
                "paragraphs": [x["paragraph"] for x in locs[:6]],
                "samples": [f"P{x['paragraph']}:{x['preview']}" for x in locs[:4]],
            })
    return hits[:6]


def _detect_action_seam_repeat(paragraphs: list[str]) -> list[dict]:
    """v0.6.8 接缝检测：检查相邻或相隔 1 段的叙述段中是否出现相同 4–5 字动作短语复读（如两段连写“扣死防盗链”）。"""
    verb_re = re.compile(r"[推拉扣拧抓摸掏递抬按蹲站走转拍敲擦塞扯砸][^\n，。！？“”「」]{3,6}")

    def _extract_action_grams(text: str) -> set[str]:
        narr = DIALOGUE_RE.sub("", text)
        grams: set[str] = set()
        for m in verb_re.finditer(narr):
            seg = m.group(0)
            if len(seg) >= 4:
                grams.add(seg[:4])
            if len(seg) >= 5:
                grams.add(seg[:5])
        return grams

    hits: list[dict] = []
    seen_pairs: set[tuple[int, str]] = set()
    for i in range(len(paragraphs) - 1):
        acts_a = _extract_action_grams(paragraphs[i])
        if not acts_a:
            continue
        for j in range(i + 1, min(len(paragraphs), i + 3)):
            overlap = sorted(acts_a & _extract_action_grams(paragraphs[j]), key=lambda s: -len(s))
            if overlap:
                phrase = overlap[0]
                key = (j + 1, phrase)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    hits.append({
                        "paragraphs": [i + 1, j + 1],
                        "phrase": phrase,
                    })
    return hits[:5]


def check_skeleton_duplication(skeleton_fps: list[str]) -> list[dict]:
    """检查多章骨架指纹序列是否存在重复（防模式崩塌）。"""
    seen: dict[str, int] = {}
    dups: list[dict] = []
    for idx, fp in enumerate(skeleton_fps, start=1):
        norm = fp.strip()
        if not norm:
            continue
        if norm in seen:
            dups.append({"skeleton_fp": norm, "first_index": seen[norm], "dup_index": idx})
        else:
            seen[norm] = idx
    return dups


def _check_deletion_guard(
    original_text: str,
    polished_text: str,
    max_delete_ratio: float,
) -> tuple[list[dict], dict]:
    orig_clean = strip_non_prose(original_text)
    pol_clean = strip_non_prose(polished_text)
    orig_paras = split_semantic_paragraphs(orig_clean)
    pol_paras = split_semantic_paragraphs(pol_clean)

    orig_words = sum(count_segment_words(p) for p in orig_paras)
    pol_words = sum(count_segment_words(p) for p in pol_paras)
    delete_ratio = max(0.0, (orig_words - pol_words) / orig_words) if orig_words > 0 else 0.0

    # 检查是否有 >= 25 字的原文段落被整体删除（在新稿中找不到相似度 >= 0.35 的对应段）
    dropped_paragraphs: list[dict] = []
    for idx, op in enumerate(orig_paras, start=1):
        if count_segment_words(op) < 25:
            continue
        best = max((SequenceMatcher(None, op, pp).ratio() for pp in pol_paras), default=0.0)
        if best < 0.35:
            dropped_paragraphs.append({
                "orig_paragraph_index": idx,
                "preview": op[:36] + ("..." if len(op) > 36 else ""),
                "best_similarity": round(best, 2),
            })

    errors: list[dict] = []
    if delete_ratio > max_delete_ratio:
        errors.append({
            "code": "EXCESSIVE_DELETION",
            "message": f"精修删除比例 {delete_ratio:.1%} 超过保护阈值 {max_delete_ratio:.1%}（原文 {orig_words} 字 → 精修 {pol_words} 字）",
        })
    if dropped_paragraphs:
        errors.append({
            "code": "WHOLE_PARAGRAPH_DROPPED",
            "message": f"检测到 {len(dropped_paragraphs)} 个正文段落疑似被整段删除，请核对是否误删剧情功能",
            "details": dropped_paragraphs,
        })

    guard_stats = {
        "orig_words": orig_words,
        "polished_words": pol_words,
        "delete_ratio": round(delete_ratio, 4),
        "max_delete_ratio": max_delete_ratio,
        "dropped_paragraphs": dropped_paragraphs,
    }
    return errors, guard_stats


def lint_text(
    text: str,
    original_text: str | None = None,
    max_delete_ratio: float = 0.15,
    platform: str | None = None,
    scene_type: str = "default",
    extra_cliche_metaphors: list[str] | tuple[str, ...] | None = None,
) -> dict:
    cleaned = strip_non_prose(text)
    paragraphs = split_semantic_paragraphs(cleaned)
    para_words = [count_segment_words(p) for p in paragraphs]
    total_words = sum(para_words)

    hard_errors: list[dict] = []
    soft_warnings: list[dict] = []

    if total_words == 0:
        hard_errors.append({"code": "EMPTY_PROSE", "message": "剥离非正文元素后有效正文字数为 0"})
    if CTRL_CHAR_RE.search(cleaned):
        hard_errors.append({"code": "CONTROL_CHARS", "message": "正文包含异常控制字符"})
    hard_errors.extend(_check_quote_balance(cleaned))

    # AI 套话密度（每千字命中数）
    cliche_hits: dict[str, int] = {}
    for phrase in AI_CLICHES:
        cnt = cleaned.count(phrase)
        if cnt > 0:
            cliche_hits[phrase] = cnt
    cliche_total = sum(cliche_hits.values())
    cliche_per_1k = round((cliche_total * 1000.0 / total_words), 2) if total_words > 0 else 0.0
    if cliche_per_1k >= 1.5 or cliche_total >= 3:
        soft_warnings.append({
            "code": "AI_CLICHE_DENSITY",
            "message": f"AI 高频套话命中 {cliche_total} 次（{cliche_per_1k}/千字），建议替换为具体动作与感官细节",
            "hits": cliche_hits,
        })

    # 重复短语
    repeated = _detect_repeated_phrases(paragraphs)
    if repeated:
        soft_warnings.append({
            "code": "REPEATED_PHRASES",
            "message": f"发现 {len(repeated)} 个跨段高频重复短语（提示确认是否为有意强调）",
            "items": repeated,
        })

    # 段落分布
    long_paras = sum(1 for w in para_words if w > 200)
    avg_para = round(total_words / len(paragraphs), 1) if paragraphs else 0.0
    if long_paras > 0:
        soft_warnings.append({
            "code": "LONG_PARAGRAPHS",
            "message": f"有 {long_paras} 个语义段超过 200 字，竖屏阅读可能略闷（若为刻意慢节奏可忽略）",
        })

    # 对话占比与平台/场景参数带检测（软警告，不替作者决定文体）
    dialogue_chars = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_chars / total_words, 3) if total_words > 0 else 0.0
    if scene_type in SCENE_TYPE_BANDS and total_words >= 200:
        p_lo, p_hi = SCENE_TYPE_BANDS[scene_type]["avg_para"]
        d_lo, d_hi = SCENE_TYPE_BANDS[scene_type]["dialogue_ratio"]
        tag = f"{platform}/{scene_type}" if platform else scene_type
        if avg_para < p_lo or avg_para > p_hi:
            soft_warnings.append({
                "code": "AVG_PARA_OUT_OF_BAND",
                "message": f"[{tag}] 群像段均字数 {avg_para} 落在参考带 [{p_lo}, {p_hi}] 之外（建议对话轮次间插入动作段合并碎段）",
            })
        if dialogue_ratio < d_lo or dialogue_ratio > d_hi:
            soft_warnings.append({
                "code": "DIALOGUE_RATIO_OUT_OF_BAND",
                "message": f"[{tag}] 对话占比 {dialogue_ratio:.1%} 落在参考带 [{d_lo:.0%}, {d_hi:.0%}] 之外（仅作节奏提示）",
            })
    elif platform and platform in PLATFORM_BANDS and total_words >= 200:
        p_lo, p_hi = PLATFORM_BANDS[platform]["avg_para"]
        d_lo, d_hi = PLATFORM_BANDS[platform]["dialogue_ratio"]
        if avg_para < p_lo or avg_para > p_hi:
            soft_warnings.append({
                "code": "AVG_PARA_OUT_OF_BAND",
                "message": f"[{platform}] 段均字数 {avg_para} 落在参考带 [{p_lo}, {p_hi}] 之外（仅作节奏提示）",
            })
        if dialogue_ratio < d_lo or dialogue_ratio > d_hi:
            soft_warnings.append({
                "code": "DIALOGUE_RATIO_OUT_OF_BAND",
                "message": f"[{platform}] 对话占比 {dialogue_ratio:.1%} 落在参考带 [{d_lo:.0%}, {d_hi:.0%}] 之外（仅作节奏提示）",
            })
    elif total_words >= 200 and avg_para < DEFAULT_CROSS_GENRE_MIN_PARA:
        soft_warnings.append({
            "code": "AVG_PARA_OUT_OF_BAND",
            "message": f"[cross-genre] 段均字数 {avg_para} 低于通用下限 {DEFAULT_CROSS_GENRE_MIN_PARA}（防跨题材滑向碎电报体，建议合并碎段）",
        })
    if not (scene_type in SCENE_TYPE_BANDS or (platform and platform in PLATFORM_BANDS)) and total_words >= 400 and (dialogue_ratio < 0.08 or dialogue_ratio > 0.72):
        soft_warnings.append({
            "code": "DIALOGUE_RATIO_NOTICE",
            "message": f"对话占比 {dialogue_ratio:.1%}（仅作节奏提示，不限制文体）",
        })

    # v0.6.5 门缝递物尺寸物理检测（软警告）
    door_gap_hits: list[dict] = []
    for idx, p in enumerate(paragraphs):
        window = p + ("\n" + paragraphs[idx + 1] if idx + 1 < len(paragraphs) else "")
        m_gap = NARROW_GAP_RE.search(p)
        m_obj = WIDE_OBJECT_RE.search(window)
        if m_gap and m_obj and not GAP_NEGATION_RE.search(window):
            door_gap_hits.append({
                "paragraph": idx + 1,
                "gap": m_gap.group(0),
                "object": m_obj.group(0),
            })
    if door_gap_hits:
        soft_warnings.append({
            "code": "DOOR_GAP_PHYSICS",
            "message": f"检出 {len(door_gap_hits)} 处疑似窄门缝递送大口径物件（例：P{door_gap_hits[0]['paragraph']} {door_gap_hits[0]['gap']} vs {door_gap_hits[0]['object']}），请对照物理速查表核对尺寸",
            "items": door_gap_hits[:4],
        })

    # v0.6.6 清点式段落检测（单段连续 >=4 个物资数字，仅软警告）
    inventory_dump_hits: list[dict] = []
    for idx, p in enumerate(paragraphs, start=1):
        matches = [m.group(0) for m in INVENTORY_QTY_RE.finditer(p)]
        if len(matches) >= 4:
            inventory_dump_hits.append({
                "paragraph": idx,
                "count": len(matches),
                "samples": matches[:6],
            })
    if inventory_dump_hits:
        soft_warnings.append({
            "code": "INVENTORY_DUMP",
            "message": f"检出 {len(inventory_dump_hits)} 个全量清点式段落（例：P{inventory_dump_hits[0]['paragraph']} 连续出现 {inventory_dump_hits[0]['count']} 个物资数字），建议正文只写变化量与见底警告",
            "items": inventory_dump_hits[:4],
        })

    # v0.6.7 词汇丰富度 Distinct-2 >= 0.72 软警告（同 metrics.py 字符集口径）
    char_stream = TOKEN_CHAR_RE.findall(cleaned)
    if len(char_stream) >= 2:
        g2 = [char_stream[i] + char_stream[i + 1] for i in range(len(char_stream) - 1)]
        distinct_2 = round(len(set(g2)) / len(g2), 3)
    else:
        distinct_2 = 0.0
    if total_words >= 200 and distinct_2 < MIN_DISTINCT_2:
        soft_warnings.append({
            "code": "LOW_DISTINCT_2",
            "message": f"词汇丰富度 Distinct-2={distinct_2:.3f} 低于下限 {MIN_DISTINCT_2:.2f}，建议替换高频复读词并补强具象动作描写",
        })

    # v0.6.8 接缝检测（相邻/近邻段同动作复读，软警告）
    seam_hits = _detect_action_seam_repeat(paragraphs)
    if seam_hits:
        soft_warnings.append({
            "code": "ACTION_SEAM_REPEAT",
            "message": f"检出 {len(seam_hits)} 处近邻段动作接缝复读（例：P{seam_hits[0]['paragraphs'][0]}/P{seam_hits[0]['paragraphs'][1]} 重复「{seam_hits[0]['phrase']}」）",
            "items": seam_hits,
        })

    # 结构招式类软警告（仅检出具体命中样本，不替作者决定文体）
    triad_hits = [m.group(0) for m in SYNONYM_TRIAD_RE.finditer(cleaned)]
    if triad_hits:
        soft_warnings.append({
            "code": "SYNONYM_TRIAD",
            "message": f"检出 {len(triad_hits)} 处同义三层复述/机械排比招式，建议保留最有画面的一层",
            "samples": triad_hits[:3],
        })

    dialectic_hits = [m.group(0) for m in OFFICIALESE_DIALECTIC_RE.finditer(cleaned)]
    if dialectic_hits:
        soft_warnings.append({
            "code": "OFFICIALESE_DIALECTIC",
            "message": f"检出 {len(dialectic_hits)} 处公文翻案辩证腔，建议改为人物直觉判断或具体动作",
            "samples": dialectic_hits[:3],
        })

    telling_hits = [m.group(0) for m in EMOTION_TELLING_RE.finditer(cleaned)]
    if telling_hits:
        soft_warnings.append({
            "code": "EMOTION_TELLING",
            "message": f"检出 {len(telling_hits)} 处情绪总结贴标签句，建议替换为生理反应或微动作现场",
            "samples": telling_hits[:3],
        })

    # v0.6.0 新增 7 类结构招式软警告
    parallel_hits = [m.group(0) for m in PARALLEL_TRIAD_RE.finditer(cleaned)]
    if parallel_hits:
        soft_warnings.append({
            "code": "PARALLEL_TRIAD",
            "message": f"检出 {len(parallel_hits)} 处排比三连招式，建议拆为具体动作递进",
            "samples": parallel_hits[:3],
        })

    adj_hits = [m.group(0) for m in ADJECTIVE_STACKING_RE.finditer(cleaned)]
    if adj_hits:
        soft_warnings.append({
            "code": "ADJECTIVE_STACKING",
            "message": f"检出 {len(adj_hits)} 处连续形容词堆砌，建议精简为单一精准物理特征",
            "samples": adj_hits[:3],
        })

    psych_hits = [m.group(0) for m in PSYCH_TELLING_RE.finditer(cleaned)]
    if psych_hits:
        soft_warnings.append({
            "code": "PSYCH_TELLING",
            "message": f"检出 {len(psych_hits)} 处心理直述句，建议改用视线、停顿或微动作带出判断",
            "samples": psych_hits[:3],
        })

    env_hits = [m.group(0) for m in ENV_CLICHE_RE.finditer(cleaned)]
    if env_hits:
        soft_warnings.append({
            "code": "ENV_CLICHE",
            "message": f"检出 {len(env_hits)} 处环境描写套话，建议替换为服务当下冲突的局部感官细节",
            "samples": env_hits[:3],
        })

    tag_hits = [m.group(0) for m in DIALOGUE_TAG_BLOAT_RE.finditer(cleaned)]
    if tag_hits:
        soft_warnings.append({
            "code": "DIALOGUE_TAG_BLOAT",
            "message": f"检出 {len(tag_hits)} 处冗余对话副词标签，建议删去副词改用动作衔接台词",
            "samples": tag_hits[:3],
        })

    exclam_count = cleaned.count("！") + cleaned.count("!")
    multi_exclam = MULTI_EXCLAM_RE.findall(cleaned)
    exclam_overuse = bool(multi_exclam) or (total_words >= 300 and (exclam_count * 1000.0 / total_words) > 15.0)
    if exclam_overuse:
        soft_warnings.append({
            "code": "EXCLAMATION_OVERUSE",
            "message": f"感叹号偏密或连用（总计 {exclam_count} 个，连用 {len(multi_exclam)} 处），建议用短句与动词替代感叹号撑情绪",
        })

    tail_window = "\n".join(paragraphs[-2:]) if paragraphs else ""
    summary_end_hits = [m.group(0) for m in SUMMARY_ENDING_RE.finditer(tail_window)]
    if summary_end_hits:
        soft_warnings.append({
            "code": "SUMMARY_ENDING",
            "message": f"章末检出 {len(summary_end_hits)} 处总结/预告式泄气收尾，建议改落具体画面或异常细节",
            "samples": summary_end_hits[:3],
        })

    # v0.6.3 套话比喻词表检测（可扩展，软警告）
    metaphor_vocab = list(CLICHE_METAPHORS)
    if extra_cliche_metaphors:
        metaphor_vocab.extend(w.strip() for w in extra_cliche_metaphors if w and w.strip())
    cliche_metaphor_hits: dict[str, int] = {}
    for mp in metaphor_vocab:
        cnt = cleaned.count(mp)
        if cnt > 0:
            cliche_metaphor_hits[mp] = cnt
    cliche_metaphor_total = sum(cliche_metaphor_hits.values())
    if cliche_metaphor_total > 0:
        soft_warnings.append({
            "code": "CLICHE_METAPHOR",
            "message": f"检出 {cliche_metaphor_total} 处套话比喻，建议替换为取材场景内已有物件的感官锚点",
            "hits": cliche_metaphor_hits,
        })

    # v0.6.3 对话行 4-gram 重叠检测（软警告 + 段落定位）
    dialogue_4gram_hits = _detect_dialogue_4gram_overlap(paragraphs)
    if dialogue_4gram_hits:
        soft_warnings.append({
            "code": "DIALOGUE_4GRAM_REPEAT",
            "message": f"检出 {len(dialogue_4gram_hits)} 组对话 4-gram 跨轮重复，建议每轮推进新信息或新立场",
            "items": dialogue_4gram_hits,
        })

    guard_stats = None
    if original_text is not None:
        g_errs, guard_stats = _check_deletion_guard(original_text, text, max_delete_ratio=max_delete_ratio)
        hard_errors.extend(g_errs)

    return {
        "status": "HARD_FAIL" if hard_errors else ("WARN" if soft_warnings else "PASS"),
        "metrics": {
            "pure_words": total_words,
            "paragraph_count": len(paragraphs),
            "avg_words_per_paragraph": avg_para,
            "long_paragraphs_over_200": long_paras,
            "dialogue_ratio": dialogue_ratio,
            "distinct_2": distinct_2,
            "ai_cliche_count": cliche_total,
            "ai_cliche_per_1k": cliche_per_1k,
            "structural_hits": {
                "synonym_triad": len(triad_hits),
                "officialese_dialectic": len(dialectic_hits),
                "emotion_telling": len(telling_hits),
                "parallel_triad": len(parallel_hits),
                "adjective_stacking": len(adj_hits),
                "psych_telling": len(psych_hits),
                "env_cliche": len(env_hits),
                "dialogue_tag_bloat": len(tag_hits),
                "exclamation_overuse": int(exclam_overuse),
                "summary_ending": len(summary_end_hits),
                "cliche_metaphor": cliche_metaphor_total,
                "dialogue_4gram_repeat": len(dialogue_4gram_hits),
            },
        },
        "deletion_guard": guard_stats,
        "hard_errors": hard_errors,
        "soft_warnings": soft_warnings,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.4.0 轻量网文体检与去 AI 味保护脚本")
    parser.add_argument("file", help="待体检的正文文件路径")
    parser.add_argument("--compare-original", help="精修前的初稿路径（启用删除比例与整段删除保护）")
    parser.add_argument("--max-delete-ratio", type=float, default=0.15, help="允许最大删减比例（默认 0.15）")
    parser.add_argument("--platform", choices=("tomato", "qidian", "jjwxc"), help="可选平台节奏参数带检查（软警告）")
    parser.add_argument("--scene-type", choices=("default", "ensemble"), default="default", help="可选场景类型分带检查（ensemble=群像段均35-50）")
    parser.add_argument("--cliche-metaphors-file", help="可选自定义扩展套话比喻词表（每行一条）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if not (0.0 < args.max_delete_ratio <= 0.8):
        msg = f"max-delete-ratio 须在 (0, 0.8] 之间: {args.max_delete_ratio}"
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 2

    try:
        text = read_text_strict(Path(args.file))
        orig_text = read_text_strict(Path(args.compare_original)) if args.compare_original else None
        extra_mp = (
            [ln.strip() for ln in read_text_strict(Path(args.cliche_metaphors_file)).splitlines() if ln.strip()]
            if args.cliche_metaphors_file
            else None
        )
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[IO_ERROR] {msg}", file=sys.stderr)
        return 3

    res = lint_text(
        text,
        original_text=orig_text,
        max_delete_ratio=args.max_delete_ratio,
        platform=args.platform,
        scene_type=args.scene_type,
        extra_cliche_metaphors=extra_mp,
    )
    res["file"] = Path(args.file).name

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        m = res["metrics"]
        print(
            f"[LINT:{res['status']}] {res['file']} | 字数: {m['pure_words']} | 语义段: {m['paragraph_count']} "
            f"(均 {m['avg_words_per_paragraph']}) | 对话: {m['dialogue_ratio']:.1%} | "
            f"AI套话: {m['ai_cliche_count']} ({m['ai_cliche_per_1k']}/千字)"
        )
        for e in res["hard_errors"]:
            print(f"  [HARD] {e['code']}: {e['message']}")
        for w in res["soft_warnings"]:
            print(f"  [WARN] {w['code']}: {w['message']}")

    return 1 if res["hard_errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
