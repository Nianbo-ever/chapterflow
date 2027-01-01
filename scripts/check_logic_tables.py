#!/usr/bin/env python3
"""Strict deterministic validator for ChapterFlow v0.2.7 pre-writing 3 tables.

Hard-stops `write` mode unless all three files exist and pass structural checks:
1. `beat-sheet.md`
   - >= 3 beats (parsed via `### 拍 ...` headings OR markdown table rows with `拍 1`...)
   - EVERY beat contains all 6 required non-empty fields: 目标, 动机, 知识边界, 对方反制, 代价, 状态变化
   - All 4 emotion phases present: 压抑, 侥幸, 恐惧/爆发, 钩子
2. `antagonist-plan.md`
   - All 5 required sections/fields non-empty: 目标, 资源, 底线, 失败条件, 每步算计 (or 步骤)
3. `information-ledger.md`
   - Contains structured knowledge columns (`谁` / `知道` / `何时` / `读者`)
   - Explicitly records `揭` 1 mystery & `留` 2 mysteries (`揭 1` / `揭开` and `留 2` / `保留`)
4. Zero unfilled placeholders (`{...}`, `TODO`, `TBD`, `待填`, `待补`, `待写`).

Exit codes: 0 PASS | 1 CHECK_FAILED | 2 BAD_ARGS | 3 IO_ERROR
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.reporting import JsonFriendlyParser, emit_error, emit_output, map_exception_to_exit_code  # noqa: E402

PLACEHOLDER_RE = re.compile(r"\{[^{}\n]{1,40}\}|\bTODO\b|\bTBD\b|待填|待补|待写", re.IGNORECASE)
BEAT_FIELDS = ("目标", "动机", "知识边界", "对方反制", "代价", "状态变化")
ANTAG_FIELDS = (
    ("目标", r"目标"),
    ("资源", r"资源"),
    ("底线", r"底线"),
    ("失败条件", r"失败条件"),
    ("每步算计", r"每步算计|算计步骤|行动步骤|步骤"),
)
EMOTION_PHASES = (
    ("压抑", r"压抑"),
    ("侥幸", r"侥幸"),
    ("恐惧/爆发", r"恐惧|爆发"),
    ("钩子", r"钩子"),
)


def _strip_code_fences(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.S)


def _find_placeholders(text: str) -> list[str]:
    clean = _strip_code_fences(text)
    hits: list[str] = []
    for m in PLACEHOLDER_RE.finditer(clean):
        tok = m.group(0).strip()
        if tok not in hits:
            hits.append(tok)
    return hits


def _field_has_value(block: str, field_name: str) -> bool:
    pat = re.compile(rf"(?:\*\*|__)?{re.escape(field_name)}(?:（[^）]*）|\([^)]*\))?(?:\*\*|__)?\s*[：:]\s*(.+)")
    for ln in block.splitlines():
        m = pat.search(ln)
        if m:
            val = m.group(1).strip().strip("`*_ ")
            if len(val) >= 2 and not PLACEHOLDER_RE.fullmatch(val) and val not in {"无", "暂无", "-", "—"}:
                return True
    return False


def _validate_beat_sheet(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"missing required file: {path.name}"]
    raw = _strip_code_fences(read_text_strict(path))
    phs = _find_placeholders(raw)
    if phs:
        errors.append(f"{path.name}: unfilled placeholder(s): {', '.join(phs[:6])}")

    # Strategy A: heading-based beats (`### 拍 1` / `## 拍 1` / `### 拍1`)
    parts = re.split(r"(?m)^#{2,4}\s*拍\s*([0-9一二三四五六七八九十]+).*$", raw)
    beats_checked = 0
    if len(parts) >= 3:
        for i in range(1, len(parts), 2):
            bnum = parts[i]
            body = parts[i + 1]
            beats_checked += 1
            missing = [f for f in BEAT_FIELDS if not _field_has_value(body, f)]
            if missing:
                errors.append(f"{path.name}: 拍 {bnum} missing/empty field(s): {', '.join(missing)}")
    else:
        # Strategy B: markdown table rows (`| 拍 1 | 目标 | 动机 | ... |`)
        header_idx = None
        col_map: dict[str, int] = {}
        lines = raw.splitlines()
        for idx, ln in enumerate(lines):
            if ln.strip().startswith("|") and "目标" in ln and "动机" in ln:
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                for f in BEAT_FIELDS:
                    for ci, c in enumerate(cells):
                        if f in c:
                            col_map[f] = ci
                            break
                header_idx = idx
                break
        if header_idx is not None:
            missing_cols = [f for f in BEAT_FIELDS if f not in col_map]
            if missing_cols:
                errors.append(f"{path.name}: beat table missing column(s): {', '.join(missing_cols)}")
            for ln in lines[header_idx + 2:]:
                if not ln.strip().startswith("|"):
                    break
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if len(cells) < 3 or all(re.fullmatch(r"[-:\s]*", c) for c in cells):
                    continue
                beats_checked += 1
                missing_cells = [
                    f for f, ci in col_map.items()
                    if ci >= len(cells) or len(cells[ci].strip("`*_ ")) < 2 or PLACEHOLDER_RE.search(cells[ci])
                ]
                if missing_cells:
                    errors.append(f"{path.name}: table row #{beats_checked} missing/empty field(s): {', '.join(missing_cells)}")

    if beats_checked < 3:
        errors.append(f"{path.name}: requires at least 3 structured beats (found {beats_checked})")

    for label, pat in EMOTION_PHASES:
        if not re.search(pat, raw):
            errors.append(f"{path.name}: missing emotion curve phase '{label}'")
    return errors


def _validate_antagonist_plan(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"missing required file: {path.name}"]
    raw = _strip_code_fences(read_text_strict(path))
    phs = _find_placeholders(raw)
    if phs:
        errors.append(f"{path.name}: unfilled placeholder(s): {', '.join(phs[:6])}")
    for label, pat in ANTAG_FIELDS:
        m = re.search(rf"(?m)^(?:[#\-*\d.\s]*)(?:\*\*)?(?:{pat})(?:（[^）]*）|\([^)]*\))?(?:\*\*)?\s*(?:[：:]\s*(.+)|\n+(.+))", raw)
        if not m:
            errors.append(f"{path.name}: missing required antagonist section/field '{label}'")
            continue
        content = (m.group(1) or m.group(2) or "").strip()
        if len(content) < 2 or content in {"无", "暂无", "-", "—"}:
            errors.append(f"{path.name}: empty antagonist field '{label}'")
    return errors


def _validate_information_ledger(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"missing required file: {path.name}"]
    raw = _strip_code_fences(read_text_strict(path))
    phs = _find_placeholders(raw)
    if phs:
        errors.append(f"{path.name}: unfilled placeholder(s): {', '.join(phs[:6])}")
    for kw in ("谁", "何时", "读者"):
        if kw not in raw:
            errors.append(f"{path.name}: missing information ledger element '{kw}' (谁知/何时知/读者知)")
    if not re.search(r"揭\s*(?:1|一)|揭开", raw):
        errors.append(f"{path.name}: missing explicit '揭 1 谜' reveal plan")
    if not re.search(r"留\s*(?:2|二|两)|留谜|保留", raw):
        errors.append(f"{path.name}: missing explicit '留 2 谜' withheld-mystery plan")
    # Ensure at least 2 real data rows exist in the ledger (markdown table non-separator rows)
    table_rows = [
        ln for ln in raw.splitlines()
        if ln.strip().startswith("|") and not re.fullmatch(r"[\|\s:\-]+", ln.strip())
    ]
    if len(table_rows) < 3:
        errors.append(f"{path.name}: ledger table requires header + at least 2 populated entries (found {max(0, len(table_rows) - 1)} rows)")
    return errors


def validate_tables_dir(tables_dir: Path) -> dict[str, Any]:
    beat_path = tables_dir / "beat-sheet.md"
    antag_path = tables_dir / "antagonist-plan.md"
    info_path = tables_dir / "information-ledger.md"

    by_file = {
        "beat-sheet.md": _validate_beat_sheet(beat_path),
        "antagonist-plan.md": _validate_antagonist_plan(antag_path),
        "information-ledger.md": _validate_information_ledger(info_path),
    }
    all_errors = [e for errs in by_file.values() for e in errs]
    return {
        "status": "PASS" if not all_errors else "FAIL",
        "tables_dir": str(tables_dir),
        "error_count": len(all_errors),
        "errors_by_file": by_file,
        "errors": all_errors,
    }


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.7 写前三表硬校验（缺表/占位符/缺六项直接 exit=1）")
    parser.add_argument("tables_dir", help="包含 beat-sheet.md / antagonist-plan.md / information-ledger.md 的目录")
    parser.add_argument("--json", action="store_true")
    try:
        args = parser.parse_args()
        as_json = args.json
        target = Path(args.tables_dir)
        if not target.is_dir():
            return emit_error(exit_codes.IO_ERROR, f"tables_dir does not exist or is not a directory: {target}", as_json=as_json)
        rep = validate_tables_dir(target)
        lines = [f"[{rep['status']}] 三表校验: errors={rep['error_count']}"] + [f"  - {e}" for e in rep["errors"]]
        emit_output(rep, as_json=as_json, text_lines=lines)
        return exit_codes.OK if rep["status"] == "PASS" else exit_codes.CHECK_FAILED
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
