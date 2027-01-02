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
import re
import sys
from collections import Counter
from pathlib import Path

from collect_context import read_text_strict

TOKEN_SPLIT_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")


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
    p_s.add_argument("--include-observe", action="store_true", help="是否包含已降级为 observe 的观察项")

    args = parser.parse_args(argv)
    try:
        items = load_items(Path(args.source), include_observe=args.include_observe)
        results = bm25_search(
            items,
            query=args.query,
            top_k=args.top_k,
            positioning=args.positioning,
            emotion=args.emotion,
            function=args.function,
            min_score=args.min_score,
        )
        print(json.dumps({"query": args.query, "hit_count": len(results), "results": results}, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
