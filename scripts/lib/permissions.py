"""Independent permission scope enforcement with deny-wins & minimal defaults (v0.2.3).

Security guarantees:
- Zero import-time config reads.
- Explicit `denied` set ALWAYS overrides `granted` (deny-wins).
- `external:publish` is ALWAYS denied automatically.
- Minimal defaults in config/defaults.json: read-only + propose only (draft:write is NOT default-allowed).
- Library write/protected functions reject `permissions=None` (no silent auto-grant).
"""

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


def __getattr__(name: str):
    if name == "DEFAULT_ALLOWED_SCOPES":
        return default_allowed_scopes()
    if name == "DEFAULT_DENIED_SCOPES":
        return default_denied_scopes()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


class ScopeDeniedError(PermissionError):
    """Raised when an operation lacks a required scope or hits an explicit deny."""

    def __init__(self, scope: str, reason: str = "") -> None:
        self.scope = scope
        msg = f"permission scope denied: {scope}"
        if reason:
            msg = f"{msg} ({reason})"
        super().__init__(msg)


@dataclass
class PermissionSet:
    granted: set[str] = field(default_factory=lambda: set(default_allowed_scopes()))
    denied: set[str] = field(default_factory=lambda: set(default_denied_scopes()))
    explicit_denied: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        unknown = [s for s in (self.granted | self.denied | self.explicit_denied) if s not in ALL_SCOPES]
        if unknown:
            raise ValueError(f"unknown permission scope(s): {', '.join(unknown)}")
        # Enforce deny-wins invariant immediately: `external:publish` and any scope in `denied`
        # or `explicit_denied` can NEVER remain in `granted`.
        self.explicit_denied.add("external:publish")
        self.denied |= self.explicit_denied
        self.granted -= self.denied

    @classmethod
    def default(cls) -> "PermissionSet":
        return cls(
            granted=set(default_allowed_scopes()),
            denied=set(default_denied_scopes()),
            explicit_denied=set(),
        )

    @classmethod
    def read_only(cls) -> "PermissionSet":
        ro = {"context:chat", "context:project:read"}
        return cls(
            granted=ro,
            denied=set(ALL_SCOPES) - ro,
            explicit_denied=set(),
        )

    @classmethod
    def from_grants(
        cls,
        extra_scopes: Iterable[str],
        *,
        denied_scopes: Iterable[str] = (),
        include_defaults: bool = True,
    ) -> "PermissionSet":
        exp_denied = {s.strip() for s in denied_scopes if s and s.strip()}
        for s in exp_denied:
            if s not in ALL_SCOPES:
                raise ValueError(f"unknown denied permission scope: {s}")
        base_granted = set(default_allowed_scopes()) if include_defaults else set()
        base_denied = set(default_denied_scopes()) if include_defaults else (set(ALL_SCOPES) - base_granted)
        for scope in extra_scopes:
            s = scope.strip()
            if not s:
                continue
            if s not in ALL_SCOPES:
                raise ValueError(f"unknown permission scope: {s}")
            if s == "external:publish":
                raise ScopeDeniedError("external:publish", "automated publishing is prohibited")
            if s in exp_denied:
                raise ScopeDeniedError(s, "explicitly denied (deny overrides grant)")
            base_granted.add(s)
            # An explicit grant lifts ONLY the config default deny (never explicit_denied / external:publish).
            base_denied.discard(s)
        base_denied |= exp_denied
        return cls(granted=base_granted, denied=base_denied, explicit_denied=exp_denied)

    def has(self, scope: str) -> bool:
        return scope in self.granted and scope not in self.denied and scope not in self.explicit_denied

    def require(self, scope: str, reason: str = "") -> None:
        if scope not in ALL_SCOPES:
            raise ValueError(f"unknown permission scope: {scope}")
        if scope == "external:publish":
            raise ScopeDeniedError(scope, "external publishing is never enabled automatically")
        if scope in self.denied or scope in self.explicit_denied:
            raise ScopeDeniedError(scope, reason or "explicitly denied")
        if scope not in self.granted:
            raise ScopeDeniedError(scope, reason)

    def to_sorted_list(self) -> list[str]:
        return sorted(self.granted - self.denied - self.explicit_denied)
