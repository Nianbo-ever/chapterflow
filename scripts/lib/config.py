"""Configuration single source of truth, full schema validation, local cache path, and privacy helpers.

v0.2.2 policy: config/defaults.json is validated strictly against schemas/defaults-config.schema.json
on load (NEVER at import time!). Corrupt/incomplete config MUST hard-fail with ConfigError.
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

REQUIRED_PLATFORMS: tuple[str, ...] = ("tomato", "qidian", "jjwxc")
MANDATORY_DEFAULT_DENY_SCOPES: frozenset[str] = frozenset({
    "draft:write",
    "context:obsidian:read",
    "project:memory:write",
    "chapter:promote",
    "obsidian:write",
    "external:publish",
})


class ConfigError(ValueError):
    """Raised when config/defaults.json or blocklist config is corrupt or fails schema validation."""


def _validate_defaults_object(loaded: dict[str, Any], name: str) -> None:
    """Validate defaults config strictly against schemas/defaults-config.schema.json
    and enforce mandatory deny scopes + zero overlap between allow and deny lists.
    """
    schema_path = SCHEMAS_DIR / "defaults-config.schema.json"
    schema = json.loads(read_text_strict(schema_path))
    if not isinstance(schema, dict):
        raise ConfigError("defaults-config.schema.json root must be an object")
    from .schema_validator import validate_instance
    schema_flat = dict(schema)
    if "platforms" in schema_flat.get("properties", {}):
        plat_prop = dict(schema_flat["properties"]["platforms"])
        plat_item = {
            "type": "object",
            "required": ["target_pure_words", "target_platform_chars", "draft_headroom_ratio", "tolerance_ratio", "wall_of_text_limit"],
            "properties": {
                "target_pure_words": {"type": "integer", "minimum": 100},
                "target_platform_chars": {"type": "integer", "minimum": 100},
                "draft_headroom_ratio": {"type": "number", "minimum": 0, "maximum": 0.5},
                "tolerance_ratio": {"type": "number", "minimum": 0, "maximum": 0.5},
                "wall_of_text_limit": {"type": "integer", "minimum": 0},
            },
            "additionalProperties": False,
        }
        plat_prop["properties"] = {p: plat_item for p in REQUIRED_PLATFORMS}
        plat_prop["additionalProperties"] = plat_item
        props = dict(schema_flat["properties"])
        props["platforms"] = plat_prop
        schema_flat["properties"] = props
    errs = validate_instance(loaded, schema_flat, name)
    if errs:
        raise ConfigError(f"config schema validation failed: {'; '.join(errs[:6])}")

    allow_list = loaded.get("permissions_default_allow", [])
    deny_list = loaded.get("permissions_default_deny", [])
    allow_set = set(allow_list)
    deny_set = set(deny_list)
    overlap = sorted(allow_set & deny_set)
    if overlap:
        raise ConfigError(f"config permissions overlap between allow and deny: {', '.join(overlap)}")
    missing_deny = sorted(MANDATORY_DEFAULT_DENY_SCOPES - deny_set)
    if missing_deny:
        raise ConfigError(f"config missing mandatory default-deny scope(s): {', '.join(missing_deny)}")
    forbidden_allow = sorted(MANDATORY_DEFAULT_DENY_SCOPES & allow_set)
    if forbidden_allow:
        raise ConfigError(f"config illegally default-allows restricted scope(s): {', '.join(forbidden_allow)}")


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
    _validate_defaults_object(loaded, target.name)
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
