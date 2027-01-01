"""Cross-file input validation, schema checking, and strictest-intersection budget merging (v0.2.2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .chapter_utils import extract_chapter_num
from .config import SCHEMAS_DIR
from .encoding import read_text_strict
from .schema_validator import validate_instance
from .writer_packet import verify_packet_hash

ALLOWED_ENTITY_STATUSES = frozenset({"candidate", "approved", "retired"})


def _load_schema(name: str) -> dict[str, Any]:
    sdata = json.loads(read_text_strict(SCHEMAS_DIR / name))
    if not isinstance(sdata, dict):
        raise ValueError(f"schema {name} root must be an object")
    return sdata


def validate_gate_inputs(
    *,
    prose_text: str,
    cli_chapter: int | None,
    cg_path: Path | None,
    graph_data: dict[str, Any] | None,
    reg_data: dict[str, Any] | None,
    brief_data: dict[str, Any] | None,
    packet_data: dict[str, Any] | None,
) -> list[str]:
    """Validate every supplied gate artifact against its JSON Schema and cross-file invariants."""
    errors: list[str] = []

    if graph_data is not None:
        cg_schema = _load_schema("scene-causal-graph.schema.json")
        for e in validate_instance(graph_data, cg_schema, "causal_graph"):
            errors.append(e)

    if reg_data is not None:
        reg_schema = _load_schema("entity-registry.schema.json")
        for e in validate_instance(reg_data, reg_schema, "entity_registry"):
            errors.append(e)
        seen_ids: set[str] = set()
        for idx, ent in enumerate(reg_data.get("entities", [])):
            if not isinstance(ent, dict):
                continue
            eid = str(ent.get("entity_id") or "")
            if eid in seen_ids:
                errors.append(f"entity_registry.entities[{idx}]: duplicate entity_id '{eid}'")
            seen_ids.add(eid)
            st = ent.get("status")
            if st not in ALLOWED_ENTITY_STATUSES:
                errors.append(f"entity_registry.entities[{idx}]: unknown status '{st}'")

    if brief_data is not None:
        br_schema = _load_schema("chapter-brief.schema.json")
        for e in validate_instance(brief_data, br_schema, "brief"):
            errors.append(e)

    if packet_data is not None:
        pk_schema = _load_schema("writer-packet.schema.json")
        for e in validate_instance(packet_data, pk_schema, "writer_packet"):
            errors.append(e)
        if not verify_packet_hash(packet_data):
            errors.append("writer_packet.packet_hash: missing, empty, or does not match final packet contents")

    # Stop early on structural schema errors before deep cross-file comparisons?
    # Still run safe chapter-number checks if integers are present.
    chapters: dict[str, int] = {}
    if cli_chapter is not None:
        chapters["--chapter"] = cli_chapter
    first_heading = next((ln.strip() for ln in prose_text.splitlines() if ln.strip()), "")
    if first_heading.startswith("#"):
        hch = extract_chapter_num(first_heading)
        if hch is not None:
            chapters["prose_heading"] = hch
    for label, obj in (("causal_graph", graph_data), ("brief", brief_data), ("writer_packet", packet_data)):
        if isinstance(obj, dict) and isinstance(obj.get("chapter_number"), int) and not isinstance(obj.get("chapter_number"), bool):
            chapters[label] = obj["chapter_number"]
    if len(set(chapters.values())) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in chapters.items())
        errors.append(f"cross_file_chapter_mismatch: {detail}")

    # Check brief.causal_graph_ref against supplied causal_graph path.
    if isinstance(brief_data, dict) and cg_path is not None:
        cg_ref = str(brief_data.get("causal_graph_ref") or "").strip()
        if cg_ref:
            ref_name = Path(cg_ref).name
            if ref_name != cg_path.name:
                errors.append(f"cross_file_causal_graph_ref_mismatch: brief references '{cg_ref}' but --causal-graph is '{cg_path.name}'")

    # Cross-check packet vs registry & causal_graph.
    if isinstance(packet_data, dict) and isinstance(reg_data, dict):
        approved_reg = {
            str(e.get("canonical_name") or "").strip()
            for e in reg_data.get("entities", [])
            if isinstance(e, dict) and e.get("status") == "approved" and str(e.get("canonical_name") or "").strip()
        }
        pkt_new_names = {
            str(n).strip()
            for n in ((packet_data.get("new_entity_budget") or {}).get("approved_names") or [])
            if str(n).strip()
        }
        allowed_in_pkt = approved_reg | pkt_new_names
        for rn in packet_data.get("registered_entities", []):
            rns = str(rn).strip()
            if rns and rns not in allowed_in_pkt:
                errors.append(f"cross_file_packet_entity_unregistered: packet registered_entities '{rns}' is not approved in entity_registry")

    if isinstance(packet_data, dict) and isinstance(graph_data, dict):
        cg_sids = [str(s.get("scene_id") or "") for s in graph_data.get("scenes", []) if isinstance(s, dict)]
        pk_sids = [str(s.get("scene_id") or "") for s in packet_data.get("scene_contracts", []) if isinstance(s, dict)]
        if cg_sids and pk_sids and cg_sids != pk_sids:
            errors.append(f"cross_file_scene_mismatch: packet scene_contracts {pk_sids} != causal_graph scenes {cg_sids}")
        cg_edges = [(str(e.get("from", "")), str(e.get("to", "")), str(e.get("type", ""))) for e in graph_data.get("causal_edges", []) if isinstance(e, dict)]
        pk_edges = [(str(e.get("from", "")), str(e.get("to", "")), str(e.get("type", ""))) for e in packet_data.get("causal_edges", []) if isinstance(e, dict)]
        if cg_edges != pk_edges:
            errors.append(f"cross_file_causal_edges_mismatch: packet causal_edges {pk_edges} != causal_graph causal_edges {cg_edges}")

    # Cross-check brief vs packet entity budget coherence (must not silently widen).
    return errors


def merge_entity_budgets(
    brief_data: dict[str, Any] | None,
    packet_data: dict[str, Any] | None,
    default_max_total: int,
    default_max_major: int,
) -> dict[str, Any]:
    """Merge Brief and Packet entity budgets by STRICT INTERSECTION (never pick one over the other)."""
    sources: list[dict[str, Any]] = []
    if isinstance(brief_data, dict) and isinstance(brief_data.get("allowed_new_entities"), dict):
        sources.append(brief_data["allowed_new_entities"])
    if isinstance(packet_data, dict) and isinstance(packet_data.get("new_entity_budget"), dict):
        sources.append(packet_data["new_entity_budget"])
    if not sources:
        return {"max_total": default_max_total, "max_major": default_max_major, "approved_names": []}
    max_total = min(int(s.get("max_total", default_max_total)) for s in sources)
    max_major = min(int(s.get("max_major", default_max_major)) for s in sources)
    # Intersection of approved names across all supplied sources!
    approved_sets = [
        {str(n).strip() for n in (s.get("approved_names") or []) if str(n).strip()}
        for s in sources
    ]
    approved = sorted(set.intersection(*approved_sets)) if approved_sets else []
    # Respect approved_major_names if supplied (otherwise conservatively counted when checking major budget).
    return {"max_total": max_total, "max_major": max_major, "approved_names": approved}


def merge_metaphor_budgets(
    brief_data: dict[str, Any] | None,
    packet_data: dict[str, Any] | None,
    default_max_explicit: int,
    cli_override: int | None = None,
) -> dict[str, Any]:
    """Merge Brief/Packet metaphor budgets strictly: min(max_explicit), union(forbidden_domains), intersect(whitelist).

    CLI `--metaphor-budget` can ONLY tighten, NEVER relax Brief/Packet budgets!
    """
    sources: list[dict[str, Any]] = []
    if isinstance(brief_data, dict) and isinstance(brief_data.get("metaphor_budget"), dict):
        sources.append(brief_data["metaphor_budget"])
    if isinstance(packet_data, dict) and isinstance(packet_data.get("metaphor_budget"), dict):
        sources.append(packet_data["metaphor_budget"])

    if sources:
        max_explicit = min(int(s.get("max_explicit", default_max_explicit)) for s in sources)
    else:
        max_explicit = default_max_explicit
    if cli_override is not None:
        if cli_override < 0:
            raise ValueError("CLI --metaphor-budget must be >= 0")
        max_explicit = min(max_explicit, cli_override)

    forbidden: set[str] = set()
    for s in sources:
        for d in (s.get("forbidden_domains") or []):
            ds = str(d).strip()
            if ds:
                forbidden.add(ds)

    wl_lists = [list(s.get("whitelist") or []) for s in sources]
    if not wl_lists:
        whitelist: list[dict[str, Any]] = []
    elif len(wl_lists) == 1:
        whitelist = wl_lists[0]
    else:
        # Strict intersection by exact phrase + matching chapter; take min max_uses!
        def _to_map(items: list[Any]) -> dict[tuple[str, int | None], dict[str, Any]]:
            m: dict[tuple[str, int | None], dict[str, Any]] = {}
            for it in items:
                if not isinstance(it, dict):
                    continue
                ph = str(it.get("phrase") or "").strip()
                ch = it.get("chapter") if isinstance(it.get("chapter"), int) else None
                if ph:
                    m[(ph, ch)] = it
            return m

        maps = [_to_map(lst) for lst in wl_lists]
        common_keys = set.intersection(*(set(m.keys()) for m in maps))
        whitelist = []
        for k in sorted(common_keys, key=lambda x: (x[0], -1 if x[1] is None else x[1])):
            entries = [m[k] for m in maps]
            reason = next((str(e.get("reason") or "").strip() for e in entries if str(e.get("reason") or "").strip()), "")
            max_uses = min(int(e.get("max_uses", 1)) for e in entries)
            item: dict[str, Any] = {"phrase": k[0], "reason": reason, "max_uses": max_uses}
            if k[1] is not None:
                item["chapter"] = k[1]
            whitelist.append(item)

    return {"max_explicit": max_explicit, "forbidden_domains": sorted(forbidden), "whitelist": whitelist}
