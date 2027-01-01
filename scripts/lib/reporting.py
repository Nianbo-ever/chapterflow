"""Uniform CLI output formatting (text & JSON) and exception-to-exit-code mapping."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import exit_codes
from .config import ConfigError
from .encoding import ChapterFlowIOError
from .permissions import ScopeDeniedError
from .state import InvalidStateTransitionError


class JsonFriendlyParser(argparse.ArgumentParser):
    """Shared argparse subclass that raises ValueError instead of exiting with raw stderr text."""

    def error(self, message: str) -> None:
        raise ValueError(message)


def emit_output(payload: dict[str, Any], *, as_json: bool = False, text_lines: list[str] | None = None) -> None:
    if as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if text_lines is not None:
        for line in text_lines:
            print(line)
        return
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def map_exception_to_exit_code(exc: BaseException) -> tuple[int, str]:
    if isinstance(exc, ScopeDeniedError):
        return exit_codes.PERMISSION_DENIED, str(exc)
    if isinstance(exc, ConfigError):
        return exit_codes.BAD_ARGS, f"CONFIG_ERROR: {exc}"
    if isinstance(exc, ChapterFlowIOError):
        if exc.category == "PERMISSION_DENIED":
            return exit_codes.PERMISSION_DENIED, str(exc)
        return exit_codes.IO_ERROR, f"{exc.category}: {exc}"
    if isinstance(exc, (ValueError, InvalidStateTransitionError)):
        return exit_codes.BAD_ARGS, str(exc)
    if isinstance(exc, PermissionError):
        return exit_codes.PERMISSION_DENIED, str(exc)
    if isinstance(exc, OSError):
        return exit_codes.IO_ERROR, str(exc)
    return exit_codes.INTERNAL_ERROR, f"{type(exc).__name__}: {exc}"


def emit_error(code: int, message: str, *, as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({
            "status": "error",
            "exit_code": code,
            "exit_name": exit_codes.EXIT_CODE_NAMES.get(code, "ERROR"),
            "error": message,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"[ERROR:{exit_codes.EXIT_CODE_NAMES.get(code, code)}] {message}", file=sys.stderr)
    return code
