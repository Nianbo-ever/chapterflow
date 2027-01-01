"""Configuration paths, local cache location (outside Skill dir), and privacy-safe logging."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = SKILL_DIR / "config"
SCHEMAS_DIR = SKILL_DIR / "schemas"
PACKS_DIR = SKILL_DIR / "packs"
DATA_DIR = SKILL_DIR / "data"
TEMPLATES_DIR = SKILL_DIR / "templates"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "defaults.json"

BUILTIN_DEFAULTS: dict[str, Any] = {
    "schema_version": "2.0.0",
    "platforms": {
        "tomato": {
            "target_pure_words": 2000,
            "target_platform_chars": 2300,
            "draft_headroom_ratio": 0.15,
            "tolerance_ratio": 0.10,
            "wall_of_text_limit": 0,
        },
        "qidian": {
            "target_pure_words": 3000,
            "target_platform_chars": 3450,
            "draft_headroom_ratio": 0.15,
            "tolerance_ratio": 0.10,
            "wall_of_text_limit": 1,
        },
        "jjwxc": {
            "target_pure_words": 3000,
            "target_platform_chars": 3450,
            "draft_headroom_ratio": 0.15,
            "tolerance_ratio": 0.10,
            "wall_of_text_limit": 1,
        },
    },
    "context_budgets_chars": {
        "craft": 3000,
        "plan": 8000,
        "conceive": 14000,
        "write_plan": 14000,
        "write_draft": 6500,
        "review": 10000,
        "deslop_l1_rules": 3000,
    },
    "entity_budget": {
        "max_new_named_per_chapter": 2,
        "max_new_major_per_chapter": 1,
        "near_duplicate_edit_distance": 1,
    },
    "metaphor_policy": {
        "max_explicit_per_2000_words": 2,
        "max_per_1000_words": 1.0,
        "forbid_adjacent_paragraphs": True,
        "max_per_paragraph": 1,
        "max_dominant_systems_per_scene": 1,
    },
    "repair_policy": {
        "order": ["logic", "continuity", "comprehension", "language_integrity", "style"],
        "max_rounds_per_issue": 3,
    },
    "chapter_validation": {
        "min_chapter": 1,
        "max_chapter": 20000,
    },
    "permissions_default_allow": [
        "context:chat",
        "context:project:read",
        "draft:write",
        "project:memory:propose",
    ],
    "permissions_default_deny": [
        "context:obsidian:read",
        "project:memory:write",
        "chapter:promote",
        "obsidian:write",
        "external:publish",
    ],
}


def load_defaults() -> dict[str, Any]:
    if DEFAULT_CONFIG_PATH.is_file():
        try:
            loaded = json.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                return loaded
        except (OSError, json.JSONDecodeError):
            pass
    return dict(BUILTIN_DEFAULTS)


def get_local_cache_dir() -> Path:
    """Return OS-standard local cache directory strictly outside SKILL_DIR."""
    override = os.environ.get("CHAPTERFLOW_CACHE_DIR", "").strip()
    if override:
        cand = Path(override).expanduser().resolve()
        if cand != SKILL_DIR.resolve() and SKILL_DIR.resolve() not in cand.parents:
            return cand
    if os.name == "nt":
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            return Path(local_appdata) / "ChapterFlow" / "cache"
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg) / "chapterflow"
    return Path.home() / ".cache" / "chapterflow"


def anonymize_label(raw: str) -> str:
    """Return short SHA-256 tag so logs/manifests never expose real paths, titles, or notes."""
    digest = hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:12]
    return f"ref:{digest}"


def safe_rel_label(path: Path, base_dir: Path | None = None) -> str:
    """Return basename or relative POSIX path inside base_dir; never leak full user path."""
    if base_dir is not None:
        try:
            return path.resolve().relative_to(base_dir.resolve()).as_posix()
        except ValueError:
            pass
    return path.name
