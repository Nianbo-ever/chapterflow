#!/usr/bin/env python3
"""ChapterFlow v0.6.2 — 场景卡分叉约束抽样工具（支持 --seed 可复现与 --exclude 防重复，零外部依赖）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from collect_context import read_text_strict

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_POOL = SKILL_ROOT / "templates" / "branch-constraints.json"


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def load_pool(pool_path: Path = DEFAULT_POOL) -> dict:
    return json.loads(read_text_strict(pool_path))


def draw_constraints(
    count: int = 1,
    category: str | None = None,
    exclude_ids: list[str] | None = None,
    seed: int | None = None,
    pool_path: Path = DEFAULT_POOL,
) -> dict:
    if count <= 0:
        raise ValueError(f"count 必须 >= 1: {count}")
    data = load_pool(pool_path)
    excluded = set(exclude_ids or [])
    candidates = [
        c for c in data.get("constraints", [])
        if c["id"] not in excluded and (category is None or c["category"] == category)
    ]
    if len(candidates) < count:
        raise ValueError(f"可用约束不足：需要 {count} 条，过滤后仅剩 {len(candidates)} 条")

    eff_seed = seed if seed is not None else random.randint(1, 999999)
    rng = random.Random(eff_seed)
    chosen = rng.sample(candidates, count)
    return {
        "seed": eff_seed,
        "category_filter": category,
        "excluded_ids": sorted(excluded),
        "chosen": chosen,
    }


def format_for_scene_card(chosen: list[dict], seed: int) -> str:
    lines = [f"- **分叉约束（seed={seed}，执笔必须遵守）**："]
    for c in chosen:
        lines.append(f"  - `[{c['id']}]`（{c['category']}｜{c['title']}）：{c['rule']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.2 场景卡分叉约束抽样工具")
    parser.add_argument("--count", type=int, default=1, help="抽取条数（默认 1）")
    parser.add_argument("--category", choices=("character", "strategy", "situation", "ending"), help="按类别过滤")
    parser.add_argument("--exclude", action="append", default=[], help="排除已使用过的约束 ID（可多次传入）")
    parser.add_argument("--seed", type=int, help="随机种子（传入可完全复现）")
    parser.add_argument("--inject-scene-card", help="可选：直接将抽中约束追加到指定场景卡文件（严禁写 chapters/）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        res = draw_constraints(count=args.count, category=args.category, exclude_ids=args.exclude, seed=args.seed)
        if args.inject_scene_card:
            sc_p = Path(args.inject_scene_card)
            if "chapters" in sc_p.parts:
                raise PermissionError(f"安全底线：禁止写入 chapters/: {sc_p}")
            existing = read_text_strict(sc_p) if sc_p.exists() else ""
            block = "\n" + format_for_scene_card(res["chosen"], res["seed"]) + "\n"
            sc_p.write_text(existing.rstrip() + block, encoding="utf-8")
            res["injected_to"] = sc_p.as_posix()
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(format_for_scene_card(res["chosen"], res["seed"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
