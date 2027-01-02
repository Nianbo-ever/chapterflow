#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 章节切分骨架生成与抽取 JSONL 强校验工具（只读输入、零外部依赖）。

职责边界：
  - 语义抽取由模型按 distill/EXTRACT_PROTOCOL.md 执行；
  - 本脚本负责按章切分生成 JSONL 骨架，并对填好的 JSONL 做必填字段与枚举合法性校验。

Exit codes:
  0 OK | 1 VALIDATION_FAIL | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from collect_context import extract_chapter_number, read_text_strict
from count_words import count_prose

VALID_POSITIONINGS = ("入局", "推进", "兑现", "喘息", "反转", "高潮")
VALID_HOOK_TYPES = ("crisis_hook", "anomaly_hook", "reversal_hook", "benefit_hook", "relation_hook", "none")

REQUIRED_FIELDS = (
    "book_id",
    "chapter",
    "positioning",
    "opening_hook_type",
    "cliffhanger_hook_type",
    "emotion_intensity",
    "has_payoff",
    "info_revealed",
    "new_questions",
    "character_state_changes",
    "pattern_mechanism",
)

CHAPTER_SPLIT_RE = re.compile(
    r"(?m)^(?:#{1,3}\s*)?(?:第\s*[0-9０-９零〇一二两三四五六七八九十百千万]+\s*[章回节]|Chapter\s+\d+)[^\r\n]*$"
)


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _make_skeleton_record(book_id: str, chapter_no: int, title: str, text: str) -> dict:
    stats = count_prose(text)
    return {
        "book_id": book_id,
        "chapter": chapter_no,
        "title": title,
        "pure_words": stats["pure_words"],
        "positioning": "",
        "opening_hook_type": "",
        "cliffhanger_hook_type": "",
        "emotion_intensity": 0,
        "emotion_arc": "",
        "has_payoff": False,
        "payoff_summary": "",
        "info_revealed": [],
        "new_questions": [],
        "character_state_changes": [],
        "pattern_mechanism": {
            "name": "",
            "trigger_condition": "",
            "action_sequence": [],
            "emotion_effect": "",
        },
    }


def build_skeletons(input_path: Path, book_id: str) -> list[dict]:
    records: list[dict] = []
    if input_path.is_dir():
        files = sorted(p for p in input_path.iterdir() if p.is_file() and p.suffix.lower() in (".md", ".txt"))
        auto_idx = 1
        for f in files:
            ch_no = extract_chapter_number(f) or auto_idx
            auto_idx += 1
            records.append(_make_skeleton_record(book_id, ch_no, f.stem, read_text_strict(f)))
        records.sort(key=lambda r: r["chapter"])
        return records

    raw = read_text_strict(input_path).replace("\r\n", "\n")
    matches = list(CHAPTER_SPLIT_RE.finditer(raw))
    if not matches:
        records.append(_make_skeleton_record(book_id, 1, input_path.stem, raw))
        return records

    for idx, m in enumerate(matches):
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        heading = m.group(0).strip().lstrip("#").strip()
        body = raw[start:end].strip()
        records.append(_make_skeleton_record(book_id, idx + 1, heading, body))
    return records


def validate_record(rec: dict, lineno: int) -> list[dict]:
    errors: list[dict] = []
    if not isinstance(rec, dict):
        return [{"line": lineno, "field": "$root", "message": "每行必须是 JSON 对象"}]

    for f in REQUIRED_FIELDS:
        if f not in rec:
            errors.append({"line": lineno, "field": f, "message": f"缺少必填字段: {f}"})

    if "book_id" in rec and (not isinstance(rec["book_id"], str) or not rec["book_id"].strip()):
        errors.append({"line": lineno, "field": "book_id", "message": "book_id 必须为非空字符串"})
    if "chapter" in rec and (not isinstance(rec["chapter"], int) or rec["chapter"] <= 0):
        errors.append({"line": lineno, "field": "chapter", "message": "chapter 必须为正整数"})
    if "positioning" in rec and rec["positioning"] not in VALID_POSITIONINGS:
        errors.append({
            "line": lineno,
            "field": "positioning",
            "message": f"非法定位枚举 {rec['positioning']!r}，允许: {VALID_POSITIONINGS}",
        })
    for hk in ("opening_hook_type", "cliffhanger_hook_type"):
        if hk in rec and rec[hk] not in VALID_HOOK_TYPES:
            errors.append({
                "line": lineno,
                "field": hk,
                "message": f"非法钩子枚举 {rec[hk]!r}，允许: {VALID_HOOK_TYPES}",
            })
    if "emotion_intensity" in rec:
        ei = rec["emotion_intensity"]
        if not isinstance(ei, int) or isinstance(ei, bool) or not (1 <= ei <= 5):
            errors.append({"line": lineno, "field": "emotion_intensity", "message": "emotion_intensity 须为 1–5 整数"})
    if "has_payoff" in rec and not isinstance(rec["has_payoff"], bool):
        errors.append({"line": lineno, "field": "has_payoff", "message": "has_payoff 必须为布尔值"})
    for lf in ("info_revealed", "new_questions", "character_state_changes"):
        if lf in rec and not isinstance(rec[lf], list):
            errors.append({"line": lineno, "field": lf, "message": f"{lf} 必须为列表"})

    pm = rec.get("pattern_mechanism")
    if "pattern_mechanism" in rec:
        if not isinstance(pm, dict):
            errors.append({"line": lineno, "field": "pattern_mechanism", "message": "pattern_mechanism 必须为对象"})
        else:
            for pf in ("name", "trigger_condition", "action_sequence", "emotion_effect"):
                if pf not in pm:
                    errors.append({"line": lineno, "field": f"pattern_mechanism.{pf}", "message": f"缺少机制字段: {pf}"})
            if "action_sequence" in pm and not isinstance(pm["action_sequence"], list):
                errors.append({"line": lineno, "field": "pattern_mechanism.action_sequence", "message": "必须为列表"})

    return errors


def validate_jsonl_file(path: Path) -> dict:
    raw = read_text_strict(path)
    errors: list[dict] = []
    record_count = 0
    for lineno, line in enumerate(raw.splitlines(), start=1):
        s = line.strip()
        if not s:
            continue
        record_count += 1
        try:
            obj = json.loads(s)
        except json.JSONDecodeError as exc:
            errors.append({"line": lineno, "field": "$json", "message": f"JSON 语法错误: {exc.msg}"})
            continue
        errors.extend(validate_record(obj, lineno))

    if record_count == 0:
        errors.append({"line": 0, "field": "$file", "message": "JSONL 文件为空"})

    return {
        "file": path.name,
        "valid": len(errors) == 0,
        "record_count": record_count,
        "error_count": len(errors),
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 蒸馏抽取骨架与校验工具")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sk = sub.add_parser("skeleton", help="按章切分输入，输出章级 JSONL 骨架")
    p_sk.add_argument("input_path", help="章节目录或合集文本路径")
    p_sk.add_argument("--book-id", default="book_01", help="书目代号")
    p_sk.add_argument("--out", help="输出 JSONL 文件路径（省略则打印到 stdout）")

    p_val = sub.add_parser("validate", help="校验抽取 JSONL 的字段齐全性与枚举合法性")
    p_val.add_argument("jsonl_file", help="待校验的 JSONL 文件路径")
    p_val.add_argument("--json", action="store_true", help="输出 JSON")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "skeleton":
            recs = build_skeletons(Path(args.input_path), book_id=args.book_id)
            lines = "\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n"
            if args.out:
                out_p = Path(args.out)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(lines, encoding="utf-8")
                print(json.dumps({"written": out_p.as_posix(), "record_count": len(recs)}, ensure_ascii=False))
            else:
                print(lines, end="")
            return 0
        else:
            res = validate_jsonl_file(Path(args.jsonl_file))
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res["valid"] else 1
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
