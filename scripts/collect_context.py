#!/usr/bin/env python3
"""ChapterFlow v0.3.1 — 轻量安全前情采集工具（严格只读、路径防穿越、全变体未来泄漏拦截、默认不碰 Obsidian）。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY_VIOLATION
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}
CN_NUM_CLASS = r"[零〇一二两三四五六七八九十百千]"

# 匹配阿拉伯数字、中文数字及空格变体：第5章 / 第 5 章 / 第五章 / 第 五 章 / ch05 / ch 5 / chapter 5
CHAPTER_REF_RE = re.compile(
    rf"(?:第\s*(?:0*(\d{{1,4}})|({CN_NUM_CLASS}(?:\s*{CN_NUM_CLASS}){{0,6}}))\s*章|"
    rf"\bch(?:apter)?[_\-\s]*0*(\d{{1,4}})\b)",
    re.I,
)
PURE_NUM_STEM_RE = re.compile(r"^0*(\d{1,4})$")

# 无章号未来真相/剧透行拦截（仅用于写前上下文隔离）
UNNUMBERED_FUTURE_RE = re.compile(
    r"(?:后续反转|未来真相|后期揭晓|后续剧透|未来走向|终局真相|幕后真相|未写章节|后续剧情|后期反转|大结局真相)",
    re.I,
)

STATIC_CANDIDATES = (
    "book-card.md",
    "setting.md",
    "canon.md",
    "series-canon.md",
    "characters.md",
    "outline.md",
    "memory/canon.md",
    "memory/characters.md",
    "memory/world.md",
)

CHAPTER_DIRS = ("chapters", "drafts", ".")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def parse_cn_int(token: str) -> int | None:
    """解析 1–9999 的中文数字（允许内部空格，如 '十 二'）。"""
    s = re.sub(r"\s+", "", token)
    if not s:
        return None
    if all(ch in CN_DIGITS for ch in s):
        val = 0
        for ch in s:
            val = val * 10 + CN_DIGITS[ch]
        return val
    total = 0
    current = 0
    for ch in s:
        if ch in CN_DIGITS:
            current = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            unit = CN_UNITS[ch]
            if current == 0:
                current = 1
            total += current * unit
            current = 0
        else:
            return None
    total += current
    return total if total > 0 else None


def find_chapter_numbers(text: str) -> list[int]:
    nums: list[int] = []
    for arab1, cn_tok, arab2 in CHAPTER_REF_RE.findall(text):
        if arab1:
            nums.append(int(arab1))
        elif arab2:
            nums.append(int(arab2))
        elif cn_tok:
            val = parse_cn_int(cn_tok)
            if val is not None:
                nums.append(val)
    return nums


def is_within_root(root: Path, candidate: Path) -> bool:
    """拒绝符号链接逃逸与 .. 路径穿越。"""
    if candidate.is_symlink():
        return False
    try:
        resolved_root = root.resolve(strict=True)
        resolved_cand = candidate.resolve(strict=True)
    except OSError:
        return False
    try:
        resolved_cand.relative_to(resolved_root)
        return True
    except ValueError:
        return False


def read_text_strict(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("utf-8", raw, 0, min(len(raw), 16), f"无法解码: {path}")


def extract_chapter_number(path: Path) -> int | None:
    stem = path.stem
    nums = find_chapter_numbers(stem)
    if nums:
        return max(nums)
    m2 = PURE_NUM_STEM_RE.match(stem)
    if m2:
        return int(m2.group(1))
    return None


def _is_future_text(text: str, current_chapter: int) -> bool:
    nums = find_chapter_numbers(text)
    if nums and max(nums) >= current_chapter:
        return True
    if UNNUMBERED_FUTURE_RE.search(text):
        return True
    return False


def redact_future_lines(text: str, current_chapter: int) -> tuple[str, int]:
    """过滤包含当前章及未来章号（含中文数字/空格变体）与无章号未来真相的行与小节。"""
    out_lines: list[str] = []
    redacted = 0
    skip_section = False
    skip_level = 0
    skip_unheaded_block = False

    for line in text.splitlines():
        stripped = line.strip()
        heading = re.match(r"^(#{1,6})\s+(.*)$", line)
        if heading:
            level = len(heading.group(1))
            skip_unheaded_block = False
            if skip_section and level <= skip_level:
                skip_section = False
            if _is_future_text(heading.group(2), current_chapter):
                skip_section = True
                skip_level = level
                redacted += 1
                continue

        if skip_section:
            redacted += 1
            continue

        if not stripped:
            skip_unheaded_block = False
            out_lines.append(line)
            continue

        if _is_future_text(line, current_chapter):
            redacted += 1
            # 若是一行以“第 五 章 ...”或“后续反转”开头的无 # 段落标题，连带过滤紧邻同块后续行直到空行
            if re.match(r"^(?:第\s*(?:\d+|" + CN_NUM_CLASS + r"(?:\s*" + CN_NUM_CLASS + r"){0,6})\s*章|ch(?:apter)?\s*\d+)", stripped, re.I):
                skip_unheaded_block = True
            continue

        if skip_unheaded_block:
            redacted += 1
            continue

        out_lines.append(line)

    return "\n".join(out_lines), redacted


def collect_context(
    project_dir: Path,
    chapter: int,
    recent_chapters: int = 2,
    max_chars: int = 3000,
    extra_files: list[str] | None = None,
) -> dict:
    if chapter <= 0:
        raise ValueError(f"chapter 必须 >= 1，收到: {chapter}")
    if recent_chapters < 0 or max_chars <= 0:
        raise ValueError("recent_chapters 必须 >= 0 且 max_chars 必须 > 0")
    if not project_dir.exists() or not project_dir.is_dir():
        raise FileNotFoundError(f"作品目录不存在: {project_dir}")

    root = project_dir.resolve(strict=True)
    sections: list[dict] = []
    skipped_future_files: list[str] = []
    redacted_total = 0
    seen_paths: set[Path] = set()

    def _add_file(path: Path, kind: str) -> None:
        nonlocal redacted_total
        if not path.exists() or not path.is_file():
            return
        if not is_within_root(root, path):
            raise PermissionError(f"拒绝读取目录外或符号链接路径: {path}")
        resolved = path.resolve(strict=True)
        if resolved in seen_paths:
            return
        seen_paths.add(resolved)
        raw = read_text_strict(resolved)
        filtered, n_red = redact_future_lines(raw, chapter)
        redacted_total += n_red
        sections.append({
            "kind": kind,
            "path": resolved.relative_to(root).as_posix(),
            "text": filtered.strip(),
            "redacted_lines": n_red,
        })

    for rel in extra_files or []:
        cand = root / rel
        if cand.is_symlink() or not is_within_root(root, cand):
            raise PermissionError(f"路径越界或非法符号链接: {rel}")
        _add_file(cand, "extra")

    for rel in STATIC_CANDIDATES:
        cand = root / rel
        if cand.exists():
            _add_file(cand, "canon")

    prior_chapters: list[tuple[int, Path]] = []
    for sub in CHAPTER_DIRS:
        cdir = root if sub == "." else (root / sub)
        if not cdir.exists() or not cdir.is_dir():
            continue
        if cdir != root and not is_within_root(root, cdir):
            continue
        for item in sorted(cdir.iterdir()):
            if item.suffix.lower() not in (".md", ".txt") or not item.is_file():
                continue
            ch_no = extract_chapter_number(item)
            if ch_no is None:
                continue
            if not is_within_root(root, item):
                continue
            if ch_no >= chapter:
                skipped_future_files.append(item.relative_to(root).as_posix())
            else:
                prior_chapters.append((ch_no, item))

    by_num: dict[int, Path] = {}
    for ch_no, p in prior_chapters:
        by_num.setdefault(ch_no, p)
    chosen_nums = sorted(by_num.keys())[-recent_chapters:] if recent_chapters > 0 else []
    for ch_no in chosen_nums:
        _add_file(by_num[ch_no], f"prior_ch_{ch_no:02d}")

    assembled_parts: list[str] = []
    used = 0
    truncated = False
    for sec in sections:
        if not sec["text"]:
            continue
        header = f"### [{sec['kind']}] {sec['path']}\n"
        body = sec["text"]
        remaining = max_chars - used - len(header)
        if remaining <= 0:
            truncated = True
            break
        if len(body) > remaining:
            body = body[-remaining:] if sec["kind"].startswith("prior_ch_") else body[:remaining]
            truncated = True
        assembled_parts.append(header + body)
        used += len(header) + len(body) + 2

    context_text = "\n\n".join(assembled_parts)
    return {
        "project_dir": root.as_posix(),
        "target_chapter": chapter,
        "read_only": True,
        "obsidian_enabled": False,
        "files_included": [s["path"] for s in sections],
        "skipped_future_files": sorted(set(skipped_future_files)),
        "redacted_future_lines": redacted_total,
        "char_count": len(context_text),
        "max_chars": max_chars,
        "truncated": truncated,
        "context": context_text,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.3.1 安全前情采集（只读）")
    parser.add_argument("project_dir", help="作品根目录")
    parser.add_argument("--chapter", type=int, required=True, help="当前准备写的章号（严格过滤 >= N 的未来内容）")
    parser.add_argument("--recent-chapters", type=int, default=2, help="附带最近几章已写前情（默认 2）")
    parser.add_argument("--max-chars", type=int, default=3000, help="上下文最大字符预算（默认 3000）")
    parser.add_argument("--file", action="append", default=[], help="额外读取项目内相对路径文件（可多次指定）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    try:
        res = collect_context(
            Path(args.project_dir),
            chapter=args.chapter,
            recent_chapters=args.recent_chapters,
            max_chars=args.max_chars,
            extra_files=args.file,
        )
    except ValueError as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[ERROR] {msg}", file=sys.stderr)
        return 2
    except PermissionError as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[SECURITY] {msg}", file=sys.stderr)
        return 4
    except Exception as exc:
        msg = str(exc)
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else f"[IO_ERROR] {msg}", file=sys.stderr)
        return 3

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(
            f"# 前情上下文（目标第 {res['target_chapter']} 章 | 已纳入 {len(res['files_included'])} 文件 | "
            f"跳过未来文件 {len(res['skipped_future_files'])} | 脱敏未来行 {res['redacted_future_lines']} | "
            f"{res['char_count']}/{res['max_chars']} 字）\n\n{res['context']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
