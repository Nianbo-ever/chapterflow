#!/usr/bin/env python3
"""ChapterFlow v0.6.1 — A/B/C 三组分离归因盲测一键组装与客观指标汇总工具（零外部依赖）。

三组定义：
  - Group A（裸场景卡）：仅单页场景卡 + 题材卡（不带模式卡、锚段、台账、上章原文、正向清单）；
  - Group B（+模式卡）：场景卡 + 题材卡 + 稀疏 BM25 检索模式卡；
  - Group C（完整正向包）：完整 assemble_pack 正向包（场景卡 + 上章结尾 + 台账投影 + 模式卡 + MMR 锚段 + 题材卡 + 正向清单）。

盲化原则：
  - 支持单/多场景卡文件 + --repeats（如 3 题材 × 3 卡 × 3 组 × 2 稿 = 54 稿）；
  - 输出目录 blind_packs/ 中仅使用随机代号 blind_01.md..，包内绝不泄露组别；
  - 真实映射单独存 mapping_secret.json；
  - 客观指标表含四项客观数据（纯字数 / 段均字数 / Lint 状态 / 指纹偏差），主观评分栏强制留空 TBD，严禁 AI 代填。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import tempfile
from pathlib import Path

from assemble_pack import assemble_write_pack
from branch_constraint import format_for_scene_card, load_pool
from collect_context import read_text_strict
from count_words import count_prose
from lint_prose import lint_text
from style_fingerprint import compare_against_baseline

SKILL_ROOT = Path(__file__).resolve().parents[1]

AUTO_PACK_MAP = {
    "apocalypse": "apocalypse-survival.md",
    "cyberpunk": "cyberpunk-scifi.md",
    "urban-ability": "urban-ability.md",
}


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def split_scenario_cards(scenario_file: Path) -> list[tuple[str, str]]:
    raw = read_text_strict(scenario_file).replace("\r\n", "\n")
    matches = list(re.finditer(r"(?m)^##\s+(卡\s*[A-Za-z0-9\-]+[^\n]*)$", raw))
    if not matches:
        return [(scenario_file.stem, raw.strip())]
    cards: list[tuple[str, str]] = []
    for idx, m in enumerate(matches):
        title = m.group(1).strip()
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        cards.append((title, raw[start:end].strip()))
    return cards


def _strip_group_hints(pack_text: str, blind_id: str) -> str:
    """移除可能暴露实验组别的包头元信息，仅保留盲测编号与正文材料。"""
    parts = pack_text.split("---\n\n", 1)
    body = parts[1] if len(parts) == 2 else pack_text
    return f"# 盲测执笔包（代号：{blind_id}）\n\n{body.strip()}\n"


def _resolve_genre_pack(scenario_file: Path, explicit_pack: Path | None) -> Path | None:
    if explicit_pack is not None:
        return explicit_pack
    stem = scenario_file.stem.lower()
    mapped = AUTO_PACK_MAP.get(stem)
    if mapped:
        cand = SKILL_ROOT / "packs" / mapped
        if cand.exists():
            return cand
    return None


def prepare_eval_packs(
    project_dir: Path,
    scenario_files: Path | list[Path],
    out_dir: Path,
    genre_pack: Path | None = None,
    chapter: int = 2,
    repeats: int = 1,
    seed: int = 42,
) -> dict:
    files_list = [scenario_files] if isinstance(scenario_files, Path) else list(scenario_files)
    if repeats <= 0:
        raise ValueError(f"repeats 必须 >= 1: {repeats}")

    out_dir.mkdir(parents=True, exist_ok=True)
    blind_dir = out_dir / "blind_packs"
    blind_dir.mkdir(parents=True, exist_ok=True)

    raw_items: list[dict] = []
    total_cards = 0
    with tempfile.TemporaryDirectory() as td:
        for f_idx, sf_path in enumerate(files_list, start=1):
            cards = split_scenario_cards(sf_path)
            total_cards += len(cards)
            eff_pack = _resolve_genre_pack(sf_path, genre_pack)
            for idx, (card_title, card_body) in enumerate(cards, start=1):
                sc_path = Path(td) / f"sc_{f_idx:02d}_{idx:02d}.md"
                sc_path.write_text(card_body, encoding="utf-8")

                configs = [
                    ("A", dict(include_patterns=False, include_anchors=False, include_ledger=False, include_tail=False, include_positive=False)),
                    ("B", dict(include_patterns=True, include_anchors=False, include_ledger=False, include_tail=False, include_positive=False)),
                    ("C", dict(include_patterns=True, include_anchors=True, include_ledger=True, include_tail=True, include_positive=True)),
                ]
                for grp, flags in configs:
                    for rep in range(1, repeats + 1):
                        pack_seed = seed + f_idx * 1000 + idx * 100 + rep * 17 + (0 if grp == "A" else (1 if grp == "B" else 2))
                        assembled = assemble_write_pack(
                            project_dir,
                            chapter=chapter,
                            scene_card_path=sc_path,
                            genre_pack_path=eff_pack,
                            seed=pack_seed,
                            **flags,
                        )
                        raw_items.append({
                            "genre_file": sf_path.stem,
                            "scenario_card": card_title,
                            "group": grp,
                            "repeat": rep,
                            "pack_seed": pack_seed,
                            "pack_chars": assembled["char_count"],
                            "pack_text": assembled["pack_text"],
                        })

    rng = random.Random(seed)
    rng.shuffle(raw_items)

    mapping: list[dict] = []
    score_rows: list[str] = [
        "# 盲读打分与客观指标表（严禁 AI 代填主观分，由作者本人盲读填写）",
        "",
        "| 盲化代号 | 题材 | 对应场景卡 | 纯字数(客观) | 段均字数(客观) | 对话占比(客观) | Lint状态(客观) | 指纹偏差(客观) | 硬伤数(作者填) | 钩子强度1-5(作者填) | 声音一致性1-5(作者填) | 改稿耗时/分(作者填) |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, item in enumerate(raw_items, start=1):
        bid = f"blind_{i:02d}"
        out_f = blind_dir / f"{bid}.md"
        out_f.write_text(_strip_group_hints(item["pack_text"], bid), encoding="utf-8")
        mapping.append({
            "blind_id": bid,
            "genre_file": item["genre_file"],
            "scenario_card": item["scenario_card"],
            "group": item["group"],
            "repeat": item["repeat"],
            "pack_seed": item["pack_seed"],
            "pack_chars": item["pack_chars"],
            "file": out_f.relative_to(out_dir).as_posix(),
        })
        score_rows.append(
            f"| {bid} | {item['genre_file']} | {item['scenario_card']} | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |"
        )

    (out_dir / "mapping_secret.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "blind_scorecard.md").write_text("\n".join(score_rows) + "\n", encoding="utf-8")

    return {
        "scenario_files": [p.name for p in files_list],
        "scenario_count": total_cards,
        "repeats": repeats,
        "total_blind_packs": len(mapping),
        "groups": ["A", "B", "C"],
        "blind_dir": blind_dir.as_posix(),
        "scorecard": (out_dir / "blind_scorecard.md").as_posix(),
        "mapping_secret": (out_dir / "mapping_secret.json").as_posix(),
    }


def score_drafts(drafts_dir: Path, baseline_fp: Path | None = None, out_md: Path | None = None) -> dict:
    fp_data = json.loads(read_text_strict(baseline_fp)) if baseline_fp else None
    rows: list[dict] = []
    for p in sorted(drafts_dir.glob("*.md")):
        txt = read_text_strict(p)
        cw = count_prose(txt)
        lt = lint_text(txt)
        drift_n = len(compare_against_baseline(fp_data, p)["out_of_band"]) if fp_data else None
        rows.append({
            "blind_id": p.stem,
            "pure_words": cw["pure_words"],
            "avg_words_per_paragraph": cw["avg_words_per_paragraph"],
            "dialogue_ratio": lt["metrics"]["dialogue_ratio"],
            "paragraphs": cw["paragraph_count"],
            "lint_status": lt["status"],
            "soft_warnings": len(lt["soft_warnings"]),
            "fingerprint_out_of_band": drift_n,
            "hard_flaws_author": "TBD",
            "hook_strength_author": "TBD",
            "voice_consistency_author": "TBD",
            "edit_minutes_author": "TBD",
        })

    if out_md is not None:
        lines = [
            "# 盲测客观指标汇总（主观分列由作者盲读填写，严禁 AI 代填）",
            "",
            "| 盲化代号 | 纯字数 | 段均字数 | 对话占比 | Lint状态 | 软警告数 | 指纹偏差项 | 硬伤数(作者) | 钩子1-5(作者) | 声音1-5(作者) | 改稿分钟(作者) |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in rows:
            fp_cell = str(r["fingerprint_out_of_band"]) if r["fingerprint_out_of_band"] is not None else "N/A"
            lines.append(
                f"| {r['blind_id']} | {r['pure_words']} | {r['avg_words_per_paragraph']} | {r['dialogue_ratio']:.1%} | {r['lint_status']} | "
                f"{r['soft_warnings']} | {fp_cell} | TBD | TBD | TBD | TBD |"
            )
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"draft_count": len(rows), "metrics": rows}


def prepare_diversity_packs(
    project_dir: Path,
    scenario_file: Path,
    out_dir: Path,
    constraint_ids: list[str],
    card_index: int = 1,
    repeats: int = 2,
    genre_pack: Path | None = None,
    seed: int = 99,
) -> dict:
    """为同一场景卡注入 3 条不同分叉约束 × repeats 稿，单独盲化编号（div_01..），用于检验骨架分叉度。"""
    cards = split_scenario_cards(scenario_file)
    if not (1 <= card_index <= len(cards)):
        raise ValueError(f"card_index 越界: {card_index} (共 {len(cards)} 张卡)")
    card_title, card_body = cards[card_index - 1]
    pool_map = {c["id"]: c for c in load_pool().get("constraints", [])}
    chosen_constraints = []
    for cid in constraint_ids:
        if cid not in pool_map:
            raise ValueError(f"未知分叉约束 ID: {cid}")
        chosen_constraints.append(pool_map[cid])

    eff_pack = _resolve_genre_pack(scenario_file, genre_pack)
    out_dir.mkdir(parents=True, exist_ok=True)
    div_dir = out_dir / "diversity_packs"
    div_dir.mkdir(parents=True, exist_ok=True)

    anti_cliche_block = (
        "\n- **避开走向（反套路先验，严禁撞车）**：\n"
        "  1. 恶邻借热水探底 → 摸锁眼试探 → 主角喷雾逼退 → 楼上传来同伙声音反转\n"
        "  2. 壮汉暴力砸门 → 主角隔门放狠话 → 对方撂狠话撤退\n"
        "  3. 门外人苦苦哀求 → 主角心软开门 → 立刻被背刺\n"
    )

    raw_items: list[dict] = []
    with tempfile.TemporaryDirectory() as td:
        for c_idx, c_obj in enumerate(chosen_constraints, start=1):
            for rep in range(1, repeats + 1):
                pack_seed = seed + c_idx * 100 + rep * 13
                sc_p = Path(td) / f"div_sc_{c_idx}_{rep}.md"
                sc_text = card_body + "\n" + format_for_scene_card([c_obj], pack_seed) + anti_cliche_block
                sc_p.write_text(sc_text, encoding="utf-8")
                assembled = assemble_write_pack(
                    project_dir,
                    chapter=2,
                    scene_card_path=sc_p,
                    genre_pack_path=eff_pack,
                    seed=pack_seed,
                )
                raw_items.append({
                    "scenario_card": card_title,
                    "constraint_id": c_obj["id"],
                    "constraint_title": c_obj["title"],
                    "repeat": rep,
                    "pack_seed": pack_seed,
                    "patterns": assembled["sources"].get("patterns"),
                    "pack_text": assembled["pack_text"],
                })

    rng = random.Random(seed)
    rng.shuffle(raw_items)
    mapping = []
    rows = [
        "# 多样性分叉盲测表（同场景 3 约束 × 2 稿 — 严禁 AI 代填，由作者判骨架差异）",
        "",
        "| 盲化代号 | 纯字数 | 段均字数 | 对话占比 | 来者身份(作者填) | 主角策略(作者填) | 结尾钩子(作者填) | 是否撞避开走向(作者填) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, item in enumerate(raw_items, start=1):
        did = f"div_{i:02d}"
        out_f = div_dir / f"{did}.md"
        out_f.write_text(_strip_group_hints(item["pack_text"], did), encoding="utf-8")
        mapping.append({
            "div_id": did,
            "scenario_card": item["scenario_card"],
            "constraint_id": item["constraint_id"],
            "constraint_title": item["constraint_title"],
            "repeat": item["repeat"],
            "pack_seed": item["pack_seed"],
            "patterns": item["patterns"],
            "file": out_f.relative_to(out_dir).as_posix(),
        })
        rows.append(f"| {did} | TBD | TBD | TBD | TBD | TBD | TBD | TBD |")

    (out_dir / "diversity_mapping_secret.json").write_text(json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "diversity_scorecard.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    return {
        "scenario_card": card_title,
        "constraints": constraint_ids,
        "repeats": repeats,
        "total_diversity_packs": len(mapping),
        "diversity_dir": div_dir.as_posix(),
        "scorecard": (out_dir / "diversity_scorecard.md").as_posix(),
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow 评测一键化脚本（A/B/C 三组盲测 + 多样性分叉盲测）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare", help="按场景卡自动组装 A/B/C 三组盲化执笔包")
    p_prep.add_argument("project_dir", help="示例或目标作品根目录")
    p_prep.add_argument("--scenario-file", action="append", required=True, help="eval/scenarios/*.md 路径（可多次传入）")
    p_prep.add_argument("--out-dir", required=True, help="盲化评测包输出目录")
    p_prep.add_argument("--pack", help="可选题材风味卡路径（省略时按场景文件名自动匹配）")
    p_prep.add_argument("--chapter", type=int, default=2, help="模拟章号（默认 2）")
    p_prep.add_argument("--repeats", type=int, default=1, help="每组每卡重复生成稿数（默认 1；54 稿传 2）")
    p_prep.add_argument("--seed", type=int, default=42, help="盲化打乱随机种子（默认 42）")

    p_div = sub.add_parser("diversity", help="为同一场景注入多条不同分叉约束生成多样性盲测包")
    p_div.add_argument("project_dir", help="作品根目录")
    p_div.add_argument("--scenario-file", required=True, help="目标场景卡文件")
    p_div.add_argument("--card-index", type=int, default=1, help="选用第几张场景卡（默认 1）")
    p_div.add_argument("--constraints", default="BC-C01,BC-S02,BC-E01", help="逗号分隔的 3 个约束 ID")
    p_div.add_argument("--repeats", type=int, default=2, help="每条约束生成稿数（默认 2）")
    p_div.add_argument("--pack", help="可选题材风味卡路径")
    p_div.add_argument("--out-dir", required=True, help="多样性盲测包输出目录")
    p_div.add_argument("--seed", type=int, default=99, help="随机种子")

    p_sc = sub.add_parser("score", help="对盲化产出稿件一键计算客观指标表（含段均/对话占比，主观分强制留空）")
    p_sc.add_argument("drafts_dir", help="盲化稿件目录")
    p_sc.add_argument("--baseline-fp", help="可选作者基线指纹 JSON")
    p_sc.add_argument("--out", help="输出客观指标 Markdown 路径")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "prepare":
            res = prepare_eval_packs(
                Path(args.project_dir),
                [Path(p) for p in args.scenario_file],
                Path(args.out_dir),
                genre_pack=Path(args.pack) if args.pack else None,
                chapter=args.chapter,
                repeats=args.repeats,
                seed=args.seed,
            )
        elif args.cmd == "diversity":
            c_ids = [x.strip() for x in args.constraints.split(",") if x.strip()]
            res = prepare_diversity_packs(
                Path(args.project_dir),
                Path(args.scenario_file),
                Path(args.out_dir),
                constraint_ids=c_ids,
                card_index=args.card_index,
                repeats=args.repeats,
                genre_pack=Path(args.pack) if args.pack else None,
                seed=args.seed,
            )
        else:
            res = score_drafts(
                Path(args.drafts_dir),
                baseline_fp=Path(args.baseline_fp) if args.baseline_fp else None,
                out_md=Path(args.out) if args.out else None,
            )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
