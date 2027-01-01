"""HMAC-signed chapter state machine, full hash+evidence binding, and privacy-safe run manifest (v0.2.3).

Security guarantees:
- Initial persisted state MUST be `idea`.
- `approved`/`promoted`/`published` transitions REQUIRE a host approval secret (`approval_key` arg or
  `CHAPTERFLOW_APPROVAL_SECRET` env var — NEVER hardcoded in repo) and write HMAC-SHA256 `state_signature`.
- `verify_approved_chapter` validates:
  1) HMAC-SHA256 signature over full state payload
  2) `schema_version == "2.3.0"`
  3) `chapter_number` matches expected chapter
  4) full `history` chain (`None -> idea -> ... -> current`)
  5) `promote_count` == exact count of `promoted` transitions in `history`
  6) `packet_hash` is a full 64-hex SHA-256 matching actual Packet file (when provided)
  7) `approvals[-1]` binds `draft_hash`, `packet_hash`, `review_evidence`, `review_evidence_hash`
     (verified against file on disk when provided!), `approver`, and UTC timestamp.
- Library write function requires explicit `PermissionSet` (`permissions=None` raises ScopeDeniedError!).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .atomic_io import atomic_write_text, ensure_within_base
from .chapter_utils import validate_chapter_num
from .config import anonymize_label, get_local_cache_dir
from .encoding import read_text_strict
from .permissions import PermissionSet, ScopeDeniedError

MAIN_STATES: tuple[str, ...] = (
    "idea", "outlined", "brief_ready", "drafting", "draft_ready",
    "in_review", "revision_needed", "approved", "promoted", "published",
)
SIDE_STATES: tuple[str, ...] = ("rejected", "superseded", "archived")
ALL_STATES: tuple[str, ...] = MAIN_STATES + SIDE_STATES
STATE_SCHEMA_VERSION = "2.3.0"
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")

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
    """Raised on an illegal chapter state transition, missing HMAC signature, or hash-lock failure."""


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


WEAK_APPROVAL_KEYS = frozenset({
    "test", "secret", "password", "12345678", "87654321", "00000000", "default", "changeme", "chapterflow",
})


def _resolve_approval_secret(approval_key: str | None, *, project_root: Path | None = None) -> tuple[str, str]:
    """Resolve host-isolated approval secret and binding mode.

    Precedence:
    1) explicit `approval_key` argument
    2) `CHAPTERFLOW_APPROVAL_KEY_FILE` (strictly OUTSIDE project_root and SKILL_DIR!)
    3) `CHAPTERFLOW_APPROVAL_SECRET` env var
    Never hardcoded in repository; weak/placeholder keys are rejected.
    """
    from .config import SKILL_DIR
    from .atomic_io import reject_symlink_path

    mode = "explicit_arg"
    key = ""
    # v0.2.7: CHAPTERFLOW_REQUIRE_KEY_FILE defaults ON ("1"); only explicit "0" opts out.
    require_key_file = os.environ.get("CHAPTERFLOW_REQUIRE_KEY_FILE", "1").strip() != "0"
    if approval_key is not None:
        if require_key_file:
            raise InvalidStateTransitionError("CHAPTERFLOW_REQUIRE_KEY_FILE is ON by default and forbids inline approval_key argument")
        key = approval_key.strip()
        mode = "explicit_arg"
    else:
        key_file_env = os.environ.get("CHAPTERFLOW_APPROVAL_KEY_FILE", "").strip()
        if key_file_env:
            kf_raw = Path(key_file_env).expanduser()
            reject_symlink_path(kf_raw)
            kf = kf_raw.resolve()
            if kf == SKILL_DIR.resolve() or SKILL_DIR.resolve() in kf.parents:
                raise InvalidStateTransitionError("host approval key file MUST reside outside SKILL_DIR")
            if project_root is not None:
                pr = project_root.resolve()
                if kf == pr or pr in kf.parents:
                    raise InvalidStateTransitionError("host approval key file MUST reside outside project_root")
            if not kf.is_file():
                raise InvalidStateTransitionError("CHAPTERFLOW_APPROVAL_KEY_FILE does not exist")
            if os.name == "posix":
                fmode = kf.stat().st_mode
                if fmode & 0o044:
                    raise InvalidStateTransitionError("host approval key file must not be group/world-readable (chmod 600)")
            key = read_text_strict(kf).strip()
            mode = "key_file"
        else:
            if require_key_file:
                raise InvalidStateTransitionError(
                    "CHAPTERFLOW_REQUIRE_KEY_FILE is ON by default and requires isolated CHAPTERFLOW_APPROVAL_KEY_FILE"
                )
            key = os.environ.get("CHAPTERFLOW_APPROVAL_SECRET", "").strip()
            mode = "env"

    if len(key) < 24:
        raise InvalidStateTransitionError(
            "host approval binding secret required (>=24 chars via isolated CHAPTERFLOW_APPROVAL_KEY_FILE)"
        )
    if key.lower() in WEAK_APPROVAL_KEYS or len(set(key)) < 6:
        raise InvalidStateTransitionError("host approval secret rejected: weak or low-entropy placeholder key")
    return key, mode


def _key_fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def sign_state_record(rec: dict[str, Any], approval_key: str) -> str:
    payload = {k: v for k, v in rec.items() if k != "state_signature"}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hmac.new(approval_key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def verify_state_signature(rec: dict[str, Any], approval_key: str) -> bool:
    stored = rec.get("state_signature")
    if not isinstance(stored, str) or not HEX64_RE.fullmatch(stored):
        return False
    expected = sign_state_record(rec, approval_key)
    return hmac.compare_digest(stored, expected)


def _validate_history_and_promote_count(rec: dict[str, Any], expected_chapter: int) -> None:
    if rec.get("schema_version") != STATE_SCHEMA_VERSION:
        raise InvalidStateTransitionError(
            f"state schema_version mismatch: got {rec.get('schema_version')!r}, expected {STATE_SCHEMA_VERSION!r}"
        )
    if rec.get("chapter_number") != expected_chapter:
        raise InvalidStateTransitionError(
            f"state chapter_number mismatch: file says {rec.get('chapter_number')!r}, expected {expected_chapter}"
        )
    history = rec.get("history")
    if not isinstance(history, list) or not history:
        raise InvalidStateTransitionError("state history is missing or empty")
    if history[0].get("from") is not None or history[0].get("to") != "idea":
        raise InvalidStateTransitionError("state history MUST start with null -> 'idea'")
    prev = "idea"
    promoted_transitions = 0
    for step in history[1:]:
        if not isinstance(step, dict):
            raise InvalidStateTransitionError("malformed history entry")
        if step.get("from") != prev:
            raise InvalidStateTransitionError(f"broken history chain: expected from={prev!r}, got {step.get('from')!r}")
        nxt = step.get("to")
        if not isinstance(nxt, str) or not can_transition(prev, nxt):
            raise InvalidStateTransitionError(f"illegal transition in history: {prev} -> {nxt}")
        if nxt == "promoted":
            promoted_transitions += 1
        prev = nxt
    if prev != rec.get("status"):
        raise InvalidStateTransitionError(f"state status '{rec.get('status')}' does not match history tail '{prev}'")
    if rec.get("promote_count") != promoted_transitions:
        raise InvalidStateTransitionError(
            f"state promote_count ({rec.get('promote_count')}) does not match history promoted count ({promoted_transitions})"
        )


def assert_not_state_dir(target: Path, project_root: Path) -> None:
    resolved = target.resolve()
    state_root = (project_root.resolve() / "drafts" / ".state").resolve()
    if resolved == state_root or state_root in resolved.parents:
        raise PermissionError(f"refusing write inside protected state directory: {target.name}")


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


def build_next_chapter_state(
    project_root: Path,
    *,
    chapter_number: int,
    new_status: str,
    packet_hash: str | None = None,
    packet_path: Path | None = None,
    draft_path: Path | None = None,
    approver: str | None = None,
    review_evidence: str | None = None,
    evidence_path: Path | None = None,
    note: str = "",
    permissions: PermissionSet | None = None,
    approval_key: str | None = None,
) -> dict[str, Any]:
    """Compute and HMAC-sign the next chapter state object WITHOUT writing (enables transactional promote!)."""
    if permissions is None:
        raise ScopeDeniedError("draft:write", "explicit PermissionSet is required (permissions=None never auto-grants)")
    permissions.require("draft:write", "updating chapter state requires draft:write")
    if new_status in {"promoted", "published"}:
        permissions.require("chapter:promote", f"transitioning to '{new_status}' requires chapter:promote")

    existing = load_chapter_state(project_root, chapter_number)
    clean_packet_hash = (packet_hash or "").strip() or None
    if packet_path is not None:
        pkt_obj = json.loads(read_text_strict(packet_path))
        real_pkt_hash = str(pkt_obj.get("packet_hash") or "").strip()
        from .writer_packet import verify_packet_hash
        if not isinstance(pkt_obj, dict) or not verify_packet_hash(pkt_obj):
            raise InvalidStateTransitionError("supplied packet_path fails full 64-hex SHA-256 packet_hash verification")
        if clean_packet_hash is not None and clean_packet_hash != real_pkt_hash:
            raise InvalidStateTransitionError("supplied packet_hash disagrees with actual packet_path packet_hash")
        clean_packet_hash = real_pkt_hash

    if existing is None:
        if new_status != "idea":
            raise InvalidStateTransitionError(
                f"initial chapter state MUST be 'idea', cannot initialize directly as '{new_status}'"
            )
        rec: dict[str, Any] = {
            "schema_version": STATE_SCHEMA_VERSION,
            "chapter_number": chapter_number,
            "status": "idea",
            "packet_hash": clean_packet_hash,
            "draft_hash": compute_file_sha256(draft_path) if draft_path else None,
            "promote_count": 0,
            "approvals": [],
            "history": [{"from": None, "to": "idea", "at": _utc_now(), "note": note}],
        }
    else:
        _validate_history_and_promote_count(existing, chapter_number)
        cur = str(existing["status"])
        transition_state(cur, new_status)
        rec = dict(existing)
        rec.pop("state_signature", None)
        rec["status"] = new_status
        if clean_packet_hash is not None:
            rec["packet_hash"] = clean_packet_hash
        if draft_path is not None:
            rec["draft_hash"] = compute_file_sha256(draft_path)
        rec["history"] = list(existing["history"]) + [{"from": cur, "to": new_status, "at": _utc_now(), "note": note}]
        rec["approvals"] = list(existing.get("approvals", []))

    if new_status == "approved":
        clean_approver = (approver or "").strip()
        clean_evidence = (review_evidence or "").strip()
        ph = str(rec.get("packet_hash") or "").strip()
        if not rec.get("draft_hash"):
            raise InvalidStateTransitionError("cannot approve chapter without draft_hash")
        if not HEX64_RE.fullmatch(ph):
            raise InvalidStateTransitionError("cannot approve chapter without valid full 64-hex SHA-256 packet_hash")
        if not clean_evidence:
            raise InvalidStateTransitionError("cannot approve chapter without non-empty review_evidence")
        if not clean_approver:
            raise InvalidStateTransitionError("cannot approve chapter without explicit approver")
        ev_hash = compute_file_sha256(evidence_path) if evidence_path is not None else None
        if ev_hash is None:
            raise InvalidStateTransitionError("cannot approve chapter without evidence_path bound by SHA-256 hash")
        rec["approvals"].append({
            "approver": clean_approver,
            "review_evidence": clean_evidence,
            "review_evidence_hash": ev_hash,
            "at": _utc_now(),
            "draft_hash": rec["draft_hash"],
            "packet_hash": ph,
        })

    if new_status == "promoted":
        rec["promote_count"] = int(rec.get("promote_count", 0)) + 1

    # Always sign state records for approved/promoted/published (and whenever approval secret is supplied).
    has_env_secret = bool(
        (approval_key or "").strip()
        or os.environ.get("CHAPTERFLOW_APPROVAL_KEY_FILE", "").strip()
        or os.environ.get("CHAPTERFLOW_APPROVAL_SECRET", "").strip()
    )
    if new_status in {"approved", "promoted", "published"} or has_env_secret:
        secret, bind_mode = _resolve_approval_secret(approval_key, project_root=project_root)
        rec["host_approval_binding"] = {"mode": bind_mode, "key_id": _key_fingerprint(secret)}
        rec["state_signature"] = sign_state_record(rec, secret)

    return rec


def save_chapter_state(
    project_root: Path,
    *,
    chapter_number: int,
    new_status: str,
    packet_hash: str | None = None,
    packet_path: Path | None = None,
    draft_path: Path | None = None,
    approver: str | None = None,
    review_evidence: str | None = None,
    evidence_path: Path | None = None,
    note: str = "",
    permissions: PermissionSet | None = None,
    approval_key: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    rec = build_next_chapter_state(
        project_root,
        chapter_number=chapter_number,
        new_status=new_status,
        packet_hash=packet_hash,
        packet_path=packet_path,
        draft_path=draft_path,
        approver=approver,
        review_evidence=review_evidence,
        evidence_path=evidence_path,
        note=note,
        permissions=permissions,
        approval_key=approval_key,
    )
    target = state_file_path(project_root, chapter_number)
    atomic_write_text(
        target,
        json.dumps(rec, ensure_ascii=False, indent=2) + "\n",
        base_dir=project_root,
        backup=False,
        dry_run=dry_run,
    )
    return rec


def verify_approved_chapter(
    project_root: Path,
    chapter_number: int,
    draft_path: Path,
    *,
    expected_packet_hash: str | None = None,
    packet_path: Path | None = None,
    evidence_path: Path | None = None,
    approval_key: str | None = None,
) -> dict[str, Any]:
    """Strictly verify signed state, full history, promote_count, draft/packet/evidence SHA-256."""
    rec = load_chapter_state(project_root, chapter_number)
    if rec is None:
        raise InvalidStateTransitionError(
            f"no persisted state record found for chapter {chapter_number}; must start at 'idea', be reviewed, and approved"
        )
    secret, _ = _resolve_approval_secret(approval_key, project_root=project_root)
    if not verify_state_signature(rec, secret):
        raise InvalidStateTransitionError(
            f"state file HMAC signature missing or invalid for chapter {chapter_number} (tampered or unsigned)"
        )
    binding = rec.get("host_approval_binding")
    if isinstance(binding, dict) and binding.get("key_id") and binding["key_id"] != _key_fingerprint(secret):
        raise InvalidStateTransitionError(
            f"host approval key fingerprint mismatch for chapter {chapter_number}"
        )
    _validate_history_and_promote_count(rec, chapter_number)

    status = rec.get("status")
    if status not in {"approved", "promoted"}:
        raise InvalidStateTransitionError(f"chapter {chapter_number} status is '{status}', must be 'approved' (or 'promoted')")
    approvals = rec.get("approvals")
    if not isinstance(approvals, list) or not approvals:
        raise InvalidStateTransitionError(f"chapter {chapter_number} has no recorded approval entry")
    latest = approvals[-1]
    if not isinstance(latest, dict):
        raise InvalidStateTransitionError(f"chapter {chapter_number} latest approval entry is malformed")

    latest_draft_hash = str(latest.get("draft_hash") or "").strip()
    latest_packet_hash = str(latest.get("packet_hash") or "").strip()
    latest_approver = str(latest.get("approver") or "").strip()
    latest_evidence = str(latest.get("review_evidence") or "").strip()
    latest_ev_hash = str(latest.get("review_evidence_hash") or "").strip()
    if not (HEX64_RE.fullmatch(latest_draft_hash) and HEX64_RE.fullmatch(latest_packet_hash) and HEX64_RE.fullmatch(latest_ev_hash) and latest_approver and latest_evidence):
        raise InvalidStateTransitionError(
            f"chapter {chapter_number} latest approval missing required 64-hex hash or binding fields"
        )

    cur_hash = compute_file_sha256(draft_path)
    if cur_hash != latest_draft_hash:
        raise InvalidStateTransitionError(
            f"draft content hash changed since latest approval for chapter {chapter_number}"
        )

    rec_pkt_hash = str(rec.get("packet_hash") or "").strip()
    if not HEX64_RE.fullmatch(rec_pkt_hash) or rec_pkt_hash != latest_packet_hash:
        raise InvalidStateTransitionError(
            f"recorded packet_hash missing/invalid or diverged from latest approval for chapter {chapter_number}"
        )
    if packet_path is not None:
        from .writer_packet import verify_packet_hash
        pkt_obj = json.loads(read_text_strict(packet_path))
        if not isinstance(pkt_obj, dict) or not verify_packet_hash(pkt_obj):
            raise InvalidStateTransitionError("real packet file fails full 64-hex SHA-256 verification")
        if pkt_obj["packet_hash"] != latest_packet_hash:
            raise InvalidStateTransitionError("real packet_hash does not match latest approval binding")
    if expected_packet_hash is not None:
        exp_clean = expected_packet_hash.strip()
        if not HEX64_RE.fullmatch(exp_clean) or exp_clean != latest_packet_hash:
            raise InvalidStateTransitionError(f"supplied packet_hash invalid or does not match latest approval for chapter {chapter_number}")
    if evidence_path is not None:
        if compute_file_sha256(evidence_path) != latest_ev_hash:
            raise InvalidStateTransitionError("review evidence file hash changed since approval")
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
