"""Configuration single source of truth, local cache path (outside Skill dir), and privacy helpers.

v0.2.1 policy: config/defaults.json is the ONLY source of default values.
Missing, unreadable, corrupt, or schema-incomplete config MUST hard-fail — NEVER fall back silently.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from .encoding import ChapterFlowIOError, read_text_strict

SKILL_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = SKILL_DIR / "config"
SCHEMAS_DIR = SKILL_DIR / "schemas"
PACKS_DIR = SKILL_DIR / "packs"
DATA_DIR = SKILL_DIR / "data"
TEMPLATES_DIR = SKILL_DIR / "templates"
DEFAULT_CONFIG_PATH = CONFIG_DIR / "defaults.json"
POLLUTION_BLOCKLIST_PATH = CONFIG_DIR / "example_pollution_blocklist.json"

REQUIRED_CONFIG_KEYS: tuple[str, ...] = (
    "schema_version",
    "platforms",
    "context_budgets_chars",
    "entity_budget",
    "metaphor_policy",
    "repair_policy",
    "chapter_validation",
    "permissions_default_allow",
    "permissions_default_deny",
)

REQUIRED_PLATFORMS: tuple[str, ...] = ("tomato", "qidian", "jjwxc")


class ConfigError(ValueError):
    """Raised when config/defaults.json or blocklist config is corrupt or incomplete."""


def load_defaults(config_path: Path | None = None) -> dict[str, Any]:
    """Load config/defaults.json strictly as the single source of truth."""
    target = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    raw = read_text_strict(target)
    try:
        loaded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"corrupt JSON in config file {target.name}: {exc}") from exc
    if not isinstance(loaded, dict):
        raise ConfigError(f"config root must be a JSON object: {target.name}")
    missing = [k for k in REQUIRED_CONFIG_KEYS if k not in loaded]
    if missing:
        raise ConfigError(f"config {target.name} missing required key(s): {', '.join(missing)}")
    platforms = loaded.get("platforms")
    if not isinstance(platforms, dict) or not all(p in platforms for p in REQUIRED_PLATFORMS):
        raise ConfigError(f"config {target.name} must define platforms: {', '.join(REQUIRED_PLATFORMS)}")
    return loaded


def load_pollution_blocklist(path: Path | None = None) -> dict[str, list[str]]:
    """Load systematic example contamination blocklist strictly."""
    target = Path(path) if path is not None else POLLUTION_BLOCKLIST_PATH
    raw = read_text_strict(target)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ConfigError(f"corrupt JSON in pollution blocklist {target.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"pollution blocklist root must be an object: {target.name}")
    out: dict[str, list[str]] = {}
    for bucket in ("names", "organizations_and_locations", "props_and_currencies", "catchphrases_and_beats", "iconic_imagery"):
        vals = data.get(bucket, [])
        if not isinstance(vals, list):
            raise ConfigError(f"pollution blocklist field '{bucket}' must be a list")
        out[bucket] = [str(v).strip() for v in vals if str(v).strip()]
    return out


def flat_pollution_terms(path: Path | None = None) -> list[str]:
    bl = load_pollution_blocklist(path)
    terms: list[str] = []
    for vals in bl.values():
        terms.extend(vals)
    return list(dict.fromkeys(terms))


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
    digest = hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:12]
    return f"ref:{digest}"


def safe_rel_label(path: Path, base_dir: Path | None = None) -> str:
    if base_dir is not None:
        try:
            return path.resolve().relative_to(base_dir.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


__all__ = [
    "SKILL_DIR", "CONFIG_DIR", "SCHEMAS_DIR", "PACKS_DIR", "DATA_DIR", "TEMPLATES_DIR",
    "DEFAULT_CONFIG_PATH", "POLLUTION_BLOCKLIST_PATH", "ConfigError", "ChapterFlowIOError",
    "load_defaults", "load_pollution_blocklist", "flat_pollution_terms",
    "get_local_cache_dir", "anonymize_label", "safe_rel_label",
]
