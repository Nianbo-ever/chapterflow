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
                    assembled = assemble_write_pack(
                        project_dir,
                        chapter=chapter,
                        scene_card_path=sc_path,
                        genre_pack_path=eff_pack,
                        **flags,
                    )
                    for rep in range(1, repeats + 1):
                        raw_items.append({
                            "genre_file": sf_path.stem,
                            "scenario_card": card_title,
                            "group": grp,
                            "repeat": rep,
                            "pack_chars": assembled["char_count"],
                            "pack_text": assembled["pack_text"],
                        })

    rng = random.Random(seed)
    rng.shuffle(raw_items)

    mapping: list[dict] = []
    score_rows: list[str] = [
        "# 盲读打分与客观指标表（严禁 AI 代填主观分，由作者本人盲读填写）",
        "",
        "| 盲化代号 | 题材 | 对应场景卡 | 纯字数(客观) | 段均字数(客观) | Lint状态(客观) | 指纹偏差(客观) | 硬伤数(作者填) | 钩子强度1-5(作者填) | 声音一致性1-5(作者填) | 改稿耗时/分(作者填) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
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
            "pack_chars": item["pack_chars"],
            "file": out_f.relative_to(out_dir).as_posix(),
        })
        score_rows.append(
            f"| {bid} | {item['genre_file']} | {item['scenario_card']} | TBD | TBD | TBD | TBD | TBD | TBD | TBD | TBD |"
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
            "| 盲化代号 | 纯字数 | 段均字数 | Lint状态 | 软警告数 | 指纹偏差项 | 硬伤数(作者) | 钩子1-5(作者) | 声音1-5(作者) | 改稿分钟(作者) |",
            "|---|---|---|---|---|---|---|---|---|---|",
        ]
        for r in rows:
            fp_cell = str(r["fingerprint_out_of_band"]) if r["fingerprint_out_of_band"] is not None else "N/A"
            lines.append(
                f"| {r['blind_id']} | {r['pure_words']} | {r['avg_words_per_paragraph']} | {r['lint_status']} | "
                f"{r['soft_warnings']} | {fp_cell} | TBD | TBD | TBD | TBD |"
            )
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"draft_count": len(rows), "metrics": rows}


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow 评测一键化脚本（A/B/C 三组盲测）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare", help="按场景卡自动组装 A/B/C 三组盲化执笔包")
    p_prep.add_argument("project_dir", help="示例或目标作品根目录")
    p_prep.add_argument("--scenario-file", action="append", required=True, help="eval/scenarios/*.md 路径（可多次传入）")
    p_prep.add_argument("--out-dir", required=True, help="盲化评测包输出目录")
    p_prep.add_argument("--pack", help="可选题材风味卡路径（省略时按场景文件名自动匹配）")
    p_prep.add_argument("--chapter", type=int, default=2, help="模拟章号（默认 2）")
    p_prep.add_argument("--repeats", type=int, default=1, help="每组每卡重复生成稿数（默认 1；54 稿基线传 2）")
    p_prep.add_argument("--seed", type=int, default=42, help="盲化打乱随机种子（默认 42）")

    p_sc = sub.add_parser("score", help="对盲化产出稿件一键计算四项客观指标表（主观分强制留空）")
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
