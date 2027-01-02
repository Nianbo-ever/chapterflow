#!/usr/bin/env python3
"""ChapterFlow v0.6.3 — 场景卡分叉约束抽样工具（支持单抽、--combo 组合抽样、互斥检测、--seed 可复现与 --exclude 防重复，零外部依赖）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from itertools import combinations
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


def _build_mutex_map(data: dict) -> dict[frozenset[str], str]:
    mutex_map: dict[frozenset[str], str] = {}
    for item in data.get("mutex_pairs", []):
        pair = item.get("pair", [])
        if len(pair) == 2:
            mutex_map[frozenset(pair)] = str(item.get("reason", "规则互斥"))
    return mutex_map


def check_mutex(chosen: list[dict], mutex_map: dict[frozenset[str], str]) -> list[dict]:
    conflicts: list[dict] = []
    ids = [c["id"] for c in chosen]
    for a, b in combinations(ids, 2):
        key = frozenset((a, b))
        if key in mutex_map:
            conflicts.append({"pair": sorted((a, b)), "reason": mutex_map[key]})
    return conflicts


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
        "mode": "single",
        "seed": eff_seed,
        "category_filter": category,
        "excluded_ids": sorted(excluded),
        "chosen": chosen,
        "conflicts": [],
        "retried_conflicts": [],
    }


def draw_combo_constraints(
    exclude_ids: list[str] | None = None,
    seed: int | None = None,
    pool_path: Path = DEFAULT_POOL,
    max_retries: int = 60,
) -> dict:
    """组合抽样：人物(character) + 策略(strategy) + 结尾(ending) 各抽 1 条，内置互斥检测，冲突则重抽并记录原因。"""
    data = load_pool(pool_path)
    mutex_map = _build_mutex_map(data)
    excluded = set(exclude_ids or [])

    by_cat: dict[str, list[dict]] = {"character": [], "strategy": [], "ending": []}
    for c in data.get("constraints", []):
        cat = c.get("category")
        if cat in by_cat and c["id"] not in excluded:
            by_cat[cat].append(c)

    for cat, items in by_cat.items():
        if not items:
            raise ValueError(f"组合抽样失败：类别 {cat} 过滤后无可用约束")

    eff_seed = seed if seed is not None else random.randint(1, 999999)
    rng = random.Random(eff_seed)
    retried_conflicts: list[dict] = []

    for attempt in range(1, max_retries + 1):
        picked = [
            rng.choice(by_cat["character"]),
            rng.choice(by_cat["strategy"]),
            rng.choice(by_cat["ending"]),
        ]
        conflicts = check_mutex(picked, mutex_map)
        if not conflicts:
            return {
                "mode": "combo",
                "seed": eff_seed,
                "excluded_ids": sorted(excluded),
                "chosen": picked,
                "conflicts": [],
                "attempts": attempt,
                "retried_conflicts": retried_conflicts,
            }
        retried_conflicts.append({
            "attempt": attempt,
            "picked_ids": [p["id"] for p in picked],
            "conflicts": conflicts,
        })

    raise ValueError(f"组合抽样超过最大重试次数({max_retries})仍存在互斥冲突，请放宽 --exclude")


def format_combo_summary(res: dict) -> str:
    parts = [f"{c['id']} {c['title']}" for c in res["chosen"]]
    status = "无冲突" if not res.get("conflicts") else "存在冲突"
    line = " + ".join(parts) + f"（{status}，seed={res['seed']}）"
    if res.get("retried_conflicts"):
        notes = "; ".join(
            f"第{r['attempt']}次{'+'.join(r['picked_ids'])}互斥重抽({r['conflicts'][0]['reason']})"
            for r in res["retried_conflicts"]
        )
        line += f"\n  [互斥重抽记录] {notes}"
    return line


def format_for_scene_card(chosen: list[dict], seed: int, mode: str = "single") -> str:
    ids = ", ".join(c["id"] for c in chosen)
    tag = f"组合抽样[{ids}]" if mode == "combo" else f"单抽[{ids}]"
    lines = [f"- **分叉约束（{tag}｜seed={seed}｜互斥检查通过｜执笔必须遵守）**："]
    for c in chosen:
        lines.append(f"  - `[{c['id']}]`（{c['category']}｜{c['title']}）：{c['rule']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.6.3 场景卡分叉约束抽样工具")
    parser.add_argument("--combo", action="store_true", help="组合抽样：人物 + 策略 + 结尾各抽 1 条并自动做互斥检测")
    parser.add_argument("--count", type=int, default=1, help="单抽模式下的抽取条数（默认 1）")
    parser.add_argument("--category", choices=("character", "strategy", "situation", "ending"), help="单抽模式下按类别过滤")
    parser.add_argument("--exclude", action="append", default=[], help="排除已使用过的约束 ID（可多次传入）")
    parser.add_argument("--seed", type=int, help="随机种子（传入可完全复现）")
    parser.add_argument("--inject-scene-card", help="可选：直接将抽中约束（含全部 ID 与种子）追加到指定场景卡文件（严禁写 chapters/）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        if args.combo:
            res = draw_combo_constraints(exclude_ids=args.exclude, seed=args.seed)
        else:
            res = draw_constraints(count=args.count, category=args.category, exclude_ids=args.exclude, seed=args.seed)
        if args.inject_scene_card:
            sc_p = Path(args.inject_scene_card)
            if "chapters" in sc_p.parts:
                raise PermissionError(f"安全底线：禁止写入 chapters/: {sc_p}")
            existing = read_text_strict(sc_p) if sc_p.exists() else ""
            block = "\n" + format_for_scene_card(res["chosen"], res["seed"], mode=res.get("mode", "single")) + "\n"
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
        if args.combo:
            print(format_combo_summary(res))
        else:
            print(format_for_scene_card(res["chosen"], res["seed"], mode="single"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
