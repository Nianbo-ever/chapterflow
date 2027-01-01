"""Strict file reading and UTF-8 stdio configuration.

Never silently swallows read errors or returns empty strings on failure.
"""

from __future__ import annotations

import sys
from pathlib import Path


class ChapterFlowIOError(OSError):
    """Base I/O failure with explicit error category."""

    def __init__(self, category: str, message: str, cause: BaseException | None = None) -> None:
        super().__init__(message)
        self.category = category
        self.__cause__ = cause


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def read_text_strict(path: Path, *, fallback_encoding: str = "gb18030") -> str:
    """Read a text file strictly, distinguishing missing/permission/decode/OS failures.

    Tries UTF-8 first, then strict fallback_encoding (default GB18030) without
    lossy replacement. Raises ChapterFlowIOError on any failure.
    """
    p = Path(path)
    if not p.exists():
        raise ChapterFlowIOError("NOT_FOUND", f"file not found: {p.name}")
    if p.is_dir():
        raise ChapterFlowIOError("IS_DIRECTORY", f"expected file, got directory: {p.name}")
    try:
        raw_bytes = p.read_bytes()
    except PermissionError as exc:
        raise ChapterFlowIOError("PERMISSION_DENIED", f"permission denied reading: {p.name}", exc)
    except OSError as exc:
        raise ChapterFlowIOError("OS_READ_ERROR", f"failed reading {p.name}: {exc}", exc)

    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError as utf8_err:
        if fallback_encoding:
            try:
                return raw_bytes.decode(fallback_encoding)
            except UnicodeDecodeError as fb_err:
                raise ChapterFlowIOError(
                    "DECODE_ERROR",
                    f"unable to decode {p.name} as utf-8 or {fallback_encoding}",
                    fb_err,
                )
        raise ChapterFlowIOError("DECODE_ERROR", f"unable to decode {p.name} as utf-8", utf8_err)


def read_optional_text(path: Path, *, fallback_encoding: str = "gb18030") -> str | None:
    """Return None ONLY when file genuinely does not exist; still raise on other errors."""
    p = Path(path)
    if not p.exists():
        return None
    return read_text_strict(p, fallback_encoding=fallback_encoding)
