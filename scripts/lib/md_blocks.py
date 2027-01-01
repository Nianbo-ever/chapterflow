"""Tamper-evident Markdown section block upsert (never overwrites user-written content)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass


class BlockConflictError(RuntimeError):
    """Raised when a target sync block lacks a valid digest or was edited manually."""


def _compute_digest(entry_key: str, body: str) -> str:
    normalized = f"{entry_key}\n{body.strip().replace(chr(13) + chr(10), chr(10))}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


@dataclass
class UpsertResult:
    action: str  # appended | updated | unchanged
    content: str
    digest: str


def upsert_verified_block(
    existing_text: str,
    header_block: str,
    entry_key: str,
    section_body: str,
) -> UpsertResult:
    """Insert or update a SHA-256 verified block.

    Protects user notes against forged markers and manual edits:
    - If a legacy marker without `:sha256=...` is encountered -> raises BlockConflictError.
    - If a signed marker's current body digest does not match its header digest -> raises BlockConflictError.
    """
    clean_body = section_body.strip().replace("\r\n", "\n")
    if "%% cf-sync:" in clean_body:
        raise ValueError("section body must not contain sync markers")

    new_digest = _compute_digest(entry_key, clean_body)
    start_marker = f"%% cf-sync:start:{entry_key}:sha256={new_digest} %%"
    end_marker = f"%% cf-sync:end:{entry_key} %%"
    wrapped = f"{start_marker}\n{clean_body}\n{end_marker}"

    base = existing_text if existing_text else (header_block.rstrip() + "\n")

    # Detect ANY existing block for entry_key (signed or legacy unsigned/forged).
    signed_re = re.compile(
        rf"%% cf-sync:start:{re.escape(entry_key)}(?::sha256=([0-9a-f]{{16}}))? %%\r?\n(.*?)\r?\n%% cf-sync:end:{re.escape(entry_key)} %%",
        re.DOTALL,
    )
    matches = list(signed_re.finditer(base))
    if not matches:
        # Also refuse if an orphaned start or end marker exists for this key (partial/tampered).
        orphan_re = re.compile(rf"%% cf-sync:(?:start|end):{re.escape(entry_key)}(?::| %%)")
        if orphan_re.search(base):
            raise BlockConflictError(
                f"orphaned or malformed sync marker found for '{entry_key}'; refusing destructive write"
            )
        updated = base.rstrip() + "\n\n" + wrapped + "\n"
        return UpsertResult(action="appended", content=updated, digest=new_digest)

    if len(matches) > 1:
        raise BlockConflictError(
            f"multiple sync blocks found for '{entry_key}'; refusing ambiguous overwrite"
        )

    m = matches[0]
    stored_digest = m.group(1)
    current_body = m.group(2).strip().replace("\r\n", "\n")
    if not stored_digest:
        raise BlockConflictError(
            f"unsigned/legacy sync block for '{entry_key}' may contain user-written content; refusing overwrite"
        )
    expected_current_digest = _compute_digest(entry_key, current_body)
    if stored_digest != expected_current_digest:
        raise BlockConflictError(
            f"sync block for '{entry_key}' was modified outside ChapterFlow (digest mismatch); preserving user edits"
        )

    if current_body == clean_body and stored_digest == new_digest:
        return UpsertResult(action="unchanged", content=base, digest=new_digest)

    updated = base[: m.start()] + wrapped + base[m.end() :]
    return UpsertResult(action="updated", content=updated, digest=new_digest)
