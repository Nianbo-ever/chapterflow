"""Persistent chapter state machine, hash-locked approvals, and privacy-safe run manifest (v0.2.1)."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .atomic_io import atomic_write_text, ensure_within_base
from .chapter_utils import validate_chapter_num
from .config import anonymize_label, get_local_cache_dir
from .encoding import read_text_strict

MAIN_STATES: tuple[str, ...] = (
    "idea", "outlined", "brief_ready", "drafting", "draft_ready",
    "in_review", "revision_needed", "approved", "promoted", "published",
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
    """Raised on an illegal chapter state transition or hash-locked approval violation."""


def can_transition(current: str, target: str) -> bool:
    return current in ALLOWED_TRANSITIONS and target in ALL_STATES and target in ALLOWED_TRANSITIONS[current]


def transition_state(current: str, target: str) -> str:
    if current not in ALL_STATES:
        raise InvalidStateTransitionError(f"unknown current state: {current}")
    if target not in ALL_STATES:
        raise InvalidStateTransitionError(f"unknown target state: {target}")
    if target not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStateTransitionError(f"illegal transition: {current} -> {target}")
    return target


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(read_text_strict(path).encode("utf-8")).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def state_file_path(project_root: Path, chapter_number: int) -> Path:
    validate_chapter_num(chapter_number)
    drafts_dir = ensure_within_base(project_root / "drafts", project_root, reject_symlinks=True)
    return ensure_within_base(drafts_dir / ".state" / f"ch{chapter_number:02d}_state.json", project_root, reject_symlinks=True)


def load_chapter_state(project_root: Path, chapter_number: int) -> dict[str, Any] | None:
    p = state_file_path(project_root, chapter_number)
    if not p.exists():
        return None
    data = json.loads(read_text_strict(p))
    if not isinstance(data, dict):
        raise ValueError("chapter state record must be a JSON object")
    return data


def save_chapter_state(
    project_root: Path,
    *,
    chapter_number: int,
    new_status: str,
    packet_hash: str | None = None,
    draft_path: Path | None = None,
    approver: str | None = None,
    note: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    """Persist chapter state transition with draft/packet hashes and approval audit trail."""
    existing = load_chapter_state(project_root, chapter_number)
    if existing is None:
        if new_status not in ALL_STATES:
            raise InvalidStateTransitionError(f"unknown state: {new_status}")
        rec: dict[str, Any] = {
            "schema_version": "2.1.0",
            "chapter_number": chapter_number,
            "status": new_status,
            "packet_hash": packet_hash,
            "draft_hash": compute_file_sha256(draft_path) if draft_path else None,
            "approvals": [],
            "history": [{"from": None, "to": new_status, "at": _utc_now(), "note": note}],
        }
    else:
        cur = str(existing["status"])
        transition_state(cur, new_status)
        rec = dict(existing)
        rec["status"] = new_status
        if packet_hash is not None:
            rec["packet_hash"] = packet_hash
        if draft_path is not None:
            rec["draft_hash"] = compute_file_sha256(draft_path)
        rec.setdefault("history", []).append({"from": cur, "to": new_status, "at": _utc_now(), "note": note})

    if new_status == "approved":
        if not rec.get("draft_hash"):
            raise InvalidStateTransitionError("cannot approve chapter without draft_hash")
        rec.setdefault("approvals", []).append({
            "approver": approver or "author",
            "at": _utc_now(),
            "draft_hash": rec["draft_hash"],
            "packet_hash": rec.get("packet_hash"),
        })

    target = state_file_path(project_root, chapter_number)
    atomic_write_text(target, json.dumps(rec, ensure_ascii=False, indent=2) + "\n", base_dir=project_root, backup=False, dry_run=dry_run)
    return rec


def verify_approved_chapter(project_root: Path, chapter_number: int, draft_path: Path, *, expected_packet_hash: str | None = None) -> dict[str, Any]:
    """Verify persisted approval state AND unchanged draft/packet hashes before promote or approved sync."""
    rec = load_chapter_state(project_root, chapter_number)
    if rec is None:
        raise InvalidStateTransitionError(f"no persisted state record found for chapter {chapter_number}; must be reviewed and approved first")
    status = rec.get("status")
    if status not in {"approved", "promoted"}:
        raise InvalidStateTransitionError(f"chapter {chapter_number} status is '{status}', must be 'approved' (or 'promoted')")
    if not rec.get("approvals"):
        raise InvalidStateTransitionError(f"chapter {chapter_number} has no recorded approval entry")
    cur_hash = compute_file_sha256(draft_path)
    recorded_hash = rec.get("draft_hash")
    if not recorded_hash or cur_hash != recorded_hash:
        raise InvalidStateTransitionError(f"draft content hash changed since approval for chapter {chapter_number}; re-review and re-approve required")
    if expected_packet_hash is not None and rec.get("packet_hash") and rec["packet_hash"] != expected_packet_hash:
        raise InvalidStateTransitionError(f"packet_hash mismatch for chapter {chapter_number}")
    return rec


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
        self.context_files.append({"ref": anonymize_label(label), "chars": char_count, "hash": sha256_prefix})

    def record_step(self, name: str, status: str, duration_ms: float = 0.0, detail: str = "") -> None:
        self.steps.append({"name": name, "status": status, "duration_ms": round(duration_ms, 2), "detail": detail})

    def record_output(self, label: str, action: str, bytes_written: int = 0) -> None:
        self.outputs.append({"ref": anonymize_label(label), "action": action, "bytes": bytes_written})

    def finish(self, status: str) -> None:
        self.status = status
        self.finished_at = _utc_now()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def write(self, path: Path, *, base_dir: Path | None = None, dry_run: bool = False) -> dict[str, Any]:
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"
        return atomic_write_text(path, payload, base_dir=base_dir, backup=False, dry_run=dry_run)

    def persist_default(self, *, dry_run: bool = False) -> str | None:
        if dry_run:
            return None
        mdir = get_local_cache_dir() / "manifests"
        target = mdir / f"run_{self.run_id}.json"
        self.write(target, base_dir=mdir, dry_run=False)
        return anonymize_label(target.name)
