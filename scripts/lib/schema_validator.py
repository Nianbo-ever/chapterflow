"""Zero-dependency JSON Schema validator supporting the Draft 2020-12 subset used by ChapterFlow."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .encoding import read_text_strict


def _is_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_instance(instance: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Return a list of validation error strings (empty list means valid)."""
    errors: list[str] = []

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
        return errors

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value {instance!r} not in enum {schema['enum']!r}")

    expected_type = schema.get("type")
    if expected_type is not None:
        if isinstance(expected_type, list):
            if not any(_is_type(instance, t) for t in expected_type):
                errors.append(f"{path}: expected type in {expected_type}, got {type(instance).__name__}")
                return errors
        elif isinstance(expected_type, str):
            if not _is_type(instance, expected_type):
                errors.append(f"{path}: expected type {expected_type}, got {type(instance).__name__}")
                return errors

    if isinstance(instance, str):
        min_len = schema.get("minLength")
        max_len = schema.get("maxLength")
        if min_len is not None and len(instance) < min_len:
            errors.append(f"{path}: string length {len(instance)} < minLength {min_len}")
        if max_len is not None and len(instance) > max_len:
            errors.append(f"{path}: string length {len(instance)} > maxLength {max_len}")
        pattern = schema.get("pattern")
        if pattern is not None and not re.search(pattern, instance):
            errors.append(f"{path}: string does not match pattern {pattern!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        minimum = schema.get("minimum")
        maximum = schema.get("maximum")
        if minimum is not None and instance < minimum:
            errors.append(f"{path}: value {instance} < minimum {minimum}")
        if maximum is not None and instance > maximum:
            errors.append(f"{path}: value {instance} > maximum {maximum}")

    if isinstance(instance, list):
        min_items = schema.get("minItems")
        max_items = schema.get("maxItems")
        if min_items is not None and len(instance) < min_items:
            errors.append(f"{path}: array length {len(instance)} < minItems {min_items}")
        if max_items is not None and len(instance) > max_items:
            errors.append(f"{path}: array length {len(instance)} > maxItems {max_items}")
        if schema.get("uniqueItems"):
            seen: list[str] = []
            for idx, item in enumerate(instance):
                key = json.dumps(item, ensure_ascii=False, sort_keys=True)
                if key in seen:
                    errors.append(f"{path}[{idx}]: duplicate item violates uniqueItems")
                else:
                    seen.append(key)
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(instance):
                errors.extend(validate_instance(item, item_schema, f"{path}[{idx}]"))

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for req_key in required:
            if req_key not in instance:
                errors.append(f"{path}: missing required property '{req_key}'")
        props = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, val in instance.items():
            if key in props and isinstance(props[key], dict):
                errors.extend(validate_instance(val, props[key], f"{path}.{key}"))
            elif additional is False:
                errors.append(f"{path}: unexpected additional property '{key}'")
            elif isinstance(additional, dict):
                errors.extend(validate_instance(val, additional, f"{path}.{key}"))

    return errors


def load_and_validate_file(instance_path: Path, schema_path: Path) -> list[str]:
    instance = json.loads(read_text_strict(instance_path))
    schema = json.loads(read_text_strict(schema_path))
    if not isinstance(schema, dict):
        raise ValueError("schema root must be a JSON object")
    return validate_instance(instance, schema)
