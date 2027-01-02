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

DIALOGUE_RE = re.compile(r"“[^”]*”|「[^」]*」")
CN_PHRASE_RE = re.compile(r"[\u4e00-\u9fff]{4,6}")
CTRL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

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

    # 对话占比
    dialogue_chars = sum(count_segment_words(m.group(0)) for m in DIALOGUE_RE.finditer(cleaned))
    dialogue_ratio = round(dialogue_chars / total_words, 3) if total_words > 0 else 0.0
    if total_words >= 400 and (dialogue_ratio < 0.08 or dialogue_ratio > 0.72):
        soft_warnings.append({
            "code": "DIALOGUE_RATIO_NOTICE",
            "message": f"对话占比 {dialogue_ratio:.1%}（仅作节奏提示，不限制文体）",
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
            "ai_cliche_count": cliche_total,
            "ai_cliche_per_1k": cliche_per_1k,
            "structural_hits": {
                "synonym_triad": len(triad_hits),
                "officialese_dialectic": len(dialectic_hits),
                "emotion_telling": len(telling_hits),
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
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if not (0.0 < args.max_delete_ratio <= 0.8):
        msg = f"max-delete-ratio 须在 (0, 0.8] 之间: {args.max_delete_ratio}"
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 2

    try:
        text = read_text_strict(Path(args.file))
        orig_text = read_text_strict(Path(args.compare_original)) if args.compare_original else None
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[IO_ERROR] {msg}", file=sys.stderr)
        return 3

    res = lint_text(text, original_text=orig_text, max_delete_ratio=args.max_delete_ratio)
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
