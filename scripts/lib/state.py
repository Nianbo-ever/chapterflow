"""Chapter lifecycle state machine and privacy-safe run manifest."""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .atomic_io import atomic_write_text
from .config import anonymize_label

MAIN_STATES: tuple[str, ...] = (
    "idea",
    "outlined",
    "brief_ready",
    "drafting",
    "draft_ready",
    "in_review",
    "revision_needed",
    "approved",
    "promoted",
    "published",
)

SIDE_STATES: tuple[str, ...] = ("rejected", "superseded", "archived")
ALL_STATES: tuple[str, ...] = MAIN_STATES + SIDE_STATES

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "idea": frozenset({"outlined", "rejected", "superseded", "archived"}),
    "outlined": frozenset({"brief_ready", "revision_needed", "rejected", "superseded", "archived"}),
    "brief_ready": frozenset({"drafting", "outlined", "rejected", "superseded", "archived"}),
    "drafting": frozenset({"draft_ready", "brief_ready", "rejected", "superseded", "archived"}),
    "draft_ready": frozenset({"in_review", "revision_needed", "rejected", "superseded", "archived"}),
    "in_review": frozenset({"approved", "revision_needed", "rejected", "superseded", "archived"}),
    "revision_needed": frozenset({"brief_ready", "drafting", "draft_ready", "in_review", "rejected", "superseded", "archived"}),
    "approved": frozenset({"promoted", "revision_needed", "superseded", "archived"}),
    "promoted": frozenset({"published", "superseded", "archived"}),
    "published": frozenset({"archived"}),
    "rejected": frozenset({"archived", "idea"}),
    "superseded": frozenset({"archived"}),
    "archived": frozenset(),
}


class InvalidStateTransitionError(ValueError):
    """Raised on an illegal chapter state transition."""


def can_transition(current: str, target: str) -> bool:
    if current not in ALLOWED_TRANSITIONS or target not in ALL_STATES:
        return False
    return target in ALLOWED_TRANSITIONS[current]


def transition_state(current: str, target: str) -> str:
    if current not in ALL_STATES:
        raise InvalidStateTransitionError(f"unknown current state: {current}")
    if target not in ALL_STATES:
        raise InvalidStateTransitionError(f"unknown target state: {target}")
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStateTransitionError(f"illegal transition: {current} -> {target}")
    return target


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class RunManifest:
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    mode: str = ""
    chapter_range: list[int] = field(default_factory=list)
    permissions: list[str] = field(default_factory=list)
    state_before: str | None = None
    state_after: str | None = None
    context_files: list[dict[str, Any]] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)
    outputs: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    started_at: str = field(default_factory=_utc_now)
    finished_at: str | None = None
    status: str = "running"

    def record_context_file(self, label: str, char_count: int, sha256_prefix: str = "") -> None:
        self.context_files.append({
            "ref": anonymize_label(label),
            "chars": char_count,
            "hash": sha256_prefix,
        })

    def record_step(self, name: str, status: str, duration_ms: float = 0.0, detail: str = "") -> None:
        self.steps.append({
            "name": name,
            "status": status,
            "duration_ms": round(duration_ms, 2),
            "detail": detail,
        })

    def record_output(self, label: str, action: str, bytes_written: int = 0) -> None:
        self.outputs.append({
            "ref": anonymize_label(label),
            "action": action,
            "bytes": bytes_written,
        })

    def finish(self, status: str) -> None:
        self.status = status
        self.finished_at = _utc_now()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, path: Path, *, base_dir: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"
        return atomic_write_text(path, payload, base_dir=base_dir, backup=False, dry_run=dry_run)
