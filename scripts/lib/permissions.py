"""Independent permission scope enforcement for ChapterFlow v0.2."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from .config import load_defaults

ALL_SCOPES: tuple[str, ...] = (
    "context:chat",
    "context:project:read",
    "context:obsidian:read",
    "draft:write",
    "project:memory:propose",
    "project:memory:write",
    "chapter:promote",
    "obsidian:write",
    "external:publish",
)


def default_allowed_scopes() -> frozenset[str]:
    return frozenset(load_defaults()["permissions_default_allow"])


def default_denied_scopes() -> frozenset[str]:
    return frozenset(load_defaults()["permissions_default_deny"])


# Compatibility constants loaded strictly from config/defaults.json (single source of truth).
DEFAULT_ALLOWED_SCOPES: frozenset[str] = default_allowed_scopes()
DEFAULT_DENIED_SCOPES: frozenset[str] = default_denied_scopes()


class ScopeDeniedError(PermissionError):
    """Raised when an operation lacks a required independent permission scope."""

    def __init__(self, scope: str, reason: str = "") -> None:
        self.scope = scope
        msg = f"permission scope denied: {scope}"
        if reason:
            msg = f"{msg} ({reason})"
        super().__init__(msg)


@dataclass
class PermissionSet:
    granted: set[str] = field(default_factory=lambda: set(DEFAULT_ALLOWED_SCOPES))

    def __post_init__(self) -> None:
        unknown = [s for s in self.granted if s not in ALL_SCOPES]
        if unknown:
            raise ValueError(f"unknown permission scope(s): {', '.join(unknown)}")

    @classmethod
    def default(cls) -> "PermissionSet":
        return cls(granted=set(DEFAULT_ALLOWED_SCOPES))

    @classmethod
    def from_grants(cls, extra_scopes: Iterable[str], *, include_defaults: bool = True) -> "PermissionSet":
        base = set(DEFAULT_ALLOWED_SCOPES) if include_defaults else set()
        for scope in extra_scopes:
            s = scope.strip()
            if not s:
                continue
            if s not in ALL_SCOPES:
                raise ValueError(f"unknown permission scope: {s}")
            if s == "external:publish":
                raise ScopeDeniedError("external:publish", "automated publishing is prohibited")
            base.add(s)
        return cls(granted=base)

    def has(self, scope: str) -> bool:
        return scope in self.granted

    def require(self, scope: str, reason: str = "") -> None:
        if scope not in ALL_SCOPES:
            raise ValueError(f"unknown permission scope: {scope}")
        if scope == "external:publish":
            raise ScopeDeniedError(scope, "external publishing is never enabled automatically")
        if scope not in self.granted:
            raise ScopeDeniedError(scope, reason)

    def to_sorted_list(self) -> list[str]:
        return sorted(self.granted)
