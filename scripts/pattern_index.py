#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 零依赖 BM25 模式卡与锚段检索工具（支持过滤与相关度阈值，无关查询绝不凑数）。

自动排除 status == "observe" 的降级模式卡。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from collections import Counter
from pathlib import Path

from collect_context import read_text_strict

TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")
CONFIDENCE_WEIGHTS = {"high": 1.5, "medium": 1.0, "low": 0.6}


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def tokenize(text: str) -> list[str]:
    """中文双字 bigram + 单字 + 英文/数字小写词元，零外部依赖。"""
    tokens: list[str] = []
    for seg in TOKEN_SPLIT_RE.findall(text.lower()):
        if re.match(r"^[a-z0-9_]+$", seg):
            tokens.append(seg)
        else:
            # 中文既保留 2-gram（高区分度）也保留单字（防短词漏检）
            if len(seg) == 1:
                tokens.append(seg)
            else:
                for i in range(len(seg) - 1):
                    tokens.append(seg[i:i + 2])
                for ch in seg:
                    tokens.append(ch)
    return tokens


def _doc_text(doc: dict) -> str:
    parts = [
        str(doc.get("title", "")),
        str(doc.get("trigger_condition", "")),
        " ".join(doc.get("action_sequence", []) if isinstance(doc.get("action_sequence"), list) else []),
        str(doc.get("emotion_effect", "")),
        str(doc.get("positioning", "")),
        str(doc.get("function", "")),
        " ".join(doc.get("tags", []) if isinstance(doc.get("tags"), list) else []),
        str(doc.get("text", "")),
    ]
    return " ".join(p for p in parts if p)


def load_items(source_path: Path, include_observe: bool = False) -> list[dict]:
    items: list[dict] = []
    if source_path.is_dir():
        for p in sorted(source_path.glob("*.json")):
            obj = json.loads(read_text_strict(p))
            if isinstance(obj, list):
                for sub in obj:
                    if isinstance(sub, dict):
                        sub.setdefault("_source", p.name)
                        items.append(sub)
            elif isinstance(obj, dict):
                obj.setdefault("_source", p.name)
                items.append(obj)
    elif source_path.is_file():
        obj = json.loads(read_text_strict(source_path))
        if isinstance(obj, list):
            items = [x for x in obj if isinstance(x, dict)]
        elif isinstance(obj, dict):
            items = obj.get("anchors") or obj.get("patterns") or [obj]
    else:
        raise FileNotFoundError(f"索引路径不存在: {source_path}")

    if not include_observe:
        items = [it for it in items if it.get("status", "active") != "observe"]
    return items


def weighted_sample_results(
    scored_results: list[dict],
    top_k: int = 3,
    seed: int | None = None,
) -> tuple[list[dict], int]:
    """按 BM25得分 × 置信度权重 做不放回加权随机抽样，支持 --seed 可复现，打破永远只取第一名的同构。"""
    hard_cap = max(1, min(int(top_k), 5))
    eff_seed = seed if seed is not None else random.randint(1, 999999)
    if not scored_results:
        return [], eff_seed

    pool: list[tuple[dict, float]] = []
    for item in scored_results:
        base_score = max(float(item.get("_score", 0.5)), 0.1)
        conf_w = CONFIDENCE_WEIGHTS.get(str(item.get("confidence", "medium")), 1.0)
        w = round(base_score * conf_w, 4)
        pool.append((item, w))

    rng = random.Random(eff_seed)
    chosen: list[dict] = []
    while pool and len(chosen) < hard_cap:
        total_w = sum(w for _, w in pool)
        pick = rng.uniform(0.0, total_w)
        acc = 0.0
        sel_idx = 0
        for i, (_, w) in enumerate(pool):
            acc += w
            if acc >= pick:
                sel_idx = i
                break
        it, w = pool.pop(sel_idx)
        entry = dict(it)
        entry["_sample_weight"] = w
        chosen.append(entry)
    return chosen, eff_seed


def record_drawn_counts(patterns_dir: Path, chosen_ids: list[str]) -> list[str]:
    """更新被抽中模式卡的 lifecycle.drawn_count，供长期未抽中卡片复测审查。"""
    updated: list[str] = []
    if not patterns_dir.exists() or not patterns_dir.is_dir():
        return updated
    for pid in chosen_ids:
        fp = patterns_dir / f"{pid}.json"
        if not fp.exists():
            continue
        card = json.loads(read_text_strict(fp))
        lc = card.setdefault("lifecycle", {"used_count": 0, "review_cited_count": 0, "author_override_count": 0, "consecutive_pass_rounds": 0})
        lc["drawn_count"] = int(lc.get("drawn_count", 0)) + 1
        fp.write_text(json.dumps(card, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        updated.append(pid)
    return updated


def audit_unused_patterns(patterns_dir: Path) -> list[dict]:
    """列出长期未被抽中（drawn_count == 0）的 active 模式卡，供复测审查是无用还是权重过低。"""
    unused: list[dict] = []
    for fp in sorted(patterns_dir.glob("*.json")):
        card = json.loads(read_text_strict(fp))
        if card.get("status", "active") != "active":
            continue
        dc = int(card.get("lifecycle", {}).get("drawn_count", 0))
        if dc == 0:
            unused.append({"id": card.get("id"), "title": card.get("title"), "positioning": card.get("positioning"), "drawn_count": dc})
    return unused


def bm25_search(
    items: list[dict],
    query: str,
    top_k: int = 3,
    positioning: str | None = None,
    emotion: str | None = None,
    function: str | None = None,
    min_score: float = 0.35,
    k1: float = 1.5,
    b: float = 0.75,
    weighted_sample: bool = False,
    seed: int | None = None,
) -> list[dict]:
    filtered: list[dict] = []
    for it in items:
        if positioning and str(it.get("positioning", "")) != positioning:
            continue
        if emotion and emotion not in str(it.get("emotion_effect", "")) and emotion not in str(it.get("emotion", "")):
            continue
        if function and str(it.get("function", "")) != function:
            continue
        filtered.append(it)

    if not filtered:
        return []

    q_tokens = tokenize(query)
    if not q_tokens:
        return []

    # 为避免极短无关查询靠单个常用单字误命中，优先要求至少匹配一个 2-gram 或完整词，若查询全是单字则允许单字匹配
    q_bigrams = {t for t in q_tokens if len(t) >= 2}
    docs_tokens = [tokenize(_doc_text(it)) for it in filtered]
    n_docs = len(docs_tokens)
    avgdl = sum(len(dt) for dt in docs_tokens) / max(n_docs, 1)

    df: Counter[str] = Counter()
    for dt in docs_tokens:
        for tok in set(dt):
            df[tok] += 1

    scored: list[tuple[float, dict]] = []
    for it, dt in zip(filtered, docs_tokens):
        if not dt:
            continue
        dt_set = set(dt)
        if q_bigrams and not (q_bigrams & dt_set):
            continue
        tf = Counter(dt)
        dl = len(dt)
        score = 0.0
        for qt in set(q_tokens):
            if qt not in tf:
                continue
            # 加权：2-gram / 完整词权重 2.0，单字权重 0.5
            weight = 2.0 if len(qt) >= 2 else 0.5
            idf = math.log((n_docs - df[qt] + 0.5) / (df[qt] + 0.5) + 1.0) if n_docs > 2 else math.log((n_docs + 1.5) / (df[qt] + 0.5) + 1.0)
            freq = tf[qt]
            denom = freq + k1 * (1.0 - b + b * dl / max(avgdl, 1.0))
            score += weight * idf * (freq * (k1 + 1.0)) / denom
        if score >= min_score:
            entry = dict(it)
            entry["_score"] = round(score, 4)
            scored.append((score, entry))

    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("id", ""))))
    hard_cap = max(1, min(int(top_k), 5))
    if weighted_sample:
        # 从前 max(8, hard_cap*3) 个合格候选中做置信度加权随机抽样
        cand_pool = [entry for _, entry in scored[:max(8, hard_cap * 3)]]
        sampled, _ = weighted_sample_results(cand_pool, top_k=hard_cap, seed=seed)
        return sampled
    return [entry for _, entry in scored[:hard_cap]]


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 零依赖 BM25 模式卡/锚段检索")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_s = sub.add_parser("search", help="检索模式卡目录或锚段库 JSON")
    p_s.add_argument("source", help="模式卡目录或锚段库 JSON 路径")
    p_s.add_argument("--query", required=True, help="检索关键词（如 '兑现 打脸'）")
    p_s.add_argument("--top-k", type=int, default=3, help="最多返回条数（默认 3）")
    p_s.add_argument("--positioning", help="按章节定位过滤（入局/推进/兑现/喘息/反转/高潮）")
    p_s.add_argument("--emotion", help="按情绪效果关键词过滤")
    p_s.add_argument("--function", help="按锚段功能过滤（opening/game/payoff/breath/cliffhanger）")
    p_s.add_argument("--min-score", type=float, default=0.35, help="最低相关度得分阈值（默认 0.35）")
    p_s.add_argument("--weighted-sample", action="store_true", help="按置信度加权随机抽样替代永远取前 K")
    p_s.add_argument("--seed", type=int, help="加权随机抽样种子（可复现）")
    p_s.add_argument("--record-drawn", action="store_true", help="将抽中次数写入模式卡 lifecycle.drawn_count")
    p_s.add_argument("--include-observe", action="store_true", help="是否包含已降级为 observe 的观察项")

    p_aud = sub.add_parser("audit-unused", help="审查长期未被抽中（drawn_count==0）的 active 模式卡")
    p_aud.add_argument("source", help="模式卡目录路径")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "audit-unused":
            unused = audit_unused_patterns(Path(args.source))
            print(json.dumps({"unused_count": len(unused), "unused": unused}, ensure_ascii=False, indent=2))
            return 0
        items = load_items(Path(args.source), include_observe=args.include_observe)
        results = bm25_search(
            items,
            query=args.query,
            top_k=args.top_k,
            positioning=args.positioning,
            emotion=args.emotion,
            function=args.function,
            min_score=args.min_score,
            weighted_sample=args.weighted_sample,
            seed=args.seed,
        )
        if args.record_drawn and Path(args.source).is_dir():
            record_drawn_counts(Path(args.source), [str(r.get("id")) for r in results if r.get("id")])
        print(json.dumps({"query": args.query, "seed": args.seed, "hit_count": len(results), "results": results}, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
