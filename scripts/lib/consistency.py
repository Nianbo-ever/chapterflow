"""Cross-file input validation, causal_graph content hash binding, full scene/edge-reason
reconciliation, Packet anti-self-approval checks, and strict-intersection budget merging (v0.2.3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .chapter_utils import extract_chapter_num
from .config import SCHEMAS_DIR, flat_pollution_terms
from .encoding import read_text_strict
from .schema_validator import validate_instance
from .writer_packet import compute_canonical_sha256, verify_packet_hash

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
        errors.extend(validate_instance(graph_data, cg_schema, "causal_graph"))

    if reg_data is not None:
        reg_schema = _load_schema("entity-registry.schema.json")
        errors.extend(validate_instance(reg_data, reg_schema, "entity_registry"))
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
        errors.extend(validate_instance(brief_data, br_schema, "brief"))

    if packet_data is not None:
        pk_schema = _load_schema("writer-packet.schema.json")
        errors.extend(validate_instance(packet_data, pk_schema, "writer_packet"))
        if not verify_packet_hash(packet_data):
            errors.append("writer_packet.packet_hash: missing, truncated, or does not match final packet SHA-256")

    # Cross-file chapter number alignment.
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

    # Verify brief.causal_graph_ref AND brief.causal_graph_sha256 content hash!
    if isinstance(brief_data, dict) and cg_path is not None and isinstance(graph_data, dict):
        cg_ref = str(brief_data.get("causal_graph_ref") or "").strip()
        if cg_ref and Path(cg_ref).name != cg_path.name:
            errors.append(f"cross_file_causal_graph_ref_mismatch: brief references '{cg_ref}' but --causal-graph is '{cg_path.name}'")
        expected_cg_hash = str(brief_data.get("causal_graph_sha256") or "").strip()
        actual_cg_hash = compute_canonical_sha256(graph_data)
        if expected_cg_hash and expected_cg_hash != actual_cg_hash:
            errors.append(
                f"cross_file_causal_graph_hash_mismatch: brief expects {expected_cg_hash[:16]}... "
                f"but causal_graph content hash is {actual_cg_hash[:16]}..."
            )

    # Brief & Packet MUST NOT self-approve candidate/retired entities OR pollution blocklist terms!
    pollution = set(flat_pollution_terms())

    def _hits_pollution(term: str, bad: str) -> bool:
        if not bad or not term:
            return False
        if len(bad) >= 3 or term == bad:
            return bad in term
        # For 2-char pollution terms, block exact match or standalone boundary (not unrelated longer compound like 白沙糖铺).
        import re as _re
        return bool(_re.search(rf"(?:^|[\s，。！？；：、“”「」（）\-_/]){_re.escape(bad)}(?:$|[\s，。！？；：、“”「」（）\-_/])", term))

    approved_reg: set[str] = set()
    non_approved_reg: dict[str, str] = {}
    all_forbidden_variants: dict[str, str] = {}
    if isinstance(reg_data, dict):
        # First pass: collect canonical statuses & forbidden variants.
        for e in reg_data.get("entities", []):
            if not isinstance(e, dict):
                continue
            cn = str(e.get("canonical_name") or "").strip()
            st = str(e.get("status") or "").strip()
            for fv in (e.get("forbidden_variants") or []):
                fvs = str(fv).strip()
                if fvs:
                    all_forbidden_variants[fvs] = cn
            if not cn:
                continue
            if st == "approved":
                approved_reg.add(cn)
            else:
                non_approved_reg[cn] = st
        # Second pass: alias anti-self-approval! Aliases MUST NOT sneak in pollution terms,
        # forbidden_variants, or canonical names/aliases of candidate/retired entities.
        for idx, e in enumerate(reg_data.get("entities", [])):
            if not isinstance(e, dict):
                continue
            cn = str(e.get("canonical_name") or "").strip()
            st = str(e.get("status") or "").strip()
            for al in (e.get("aliases") or []):
                als = str(al).strip()
                if not als:
                    continue
                for bad in pollution:
                    if _hits_pollution(als, bad):
                        errors.append(f"entity_alias_self_approves_pollution_term({cn}): alias '{als}' matches blocklist '{bad}'")
                if als in all_forbidden_variants:
                    errors.append(f"entity_alias_conflicts_forbidden_variant({cn}): alias '{als}' is a forbidden_variant of '{all_forbidden_variants[als]}'")
                if st == "approved" and als in non_approved_reg:
                    errors.append(f"entity_alias_launders_non_approved({cn}): alias '{als}' belongs to non-approved entity (status='{non_approved_reg[als]}')")
                if st != "approved":
                    non_approved_reg.setdefault(als, st)

    if isinstance(brief_data, dict):
        br_ent = brief_data.get("allowed_new_entities") or {}
        if isinstance(br_ent, dict):
            b_tot = br_ent.get("max_total")
            b_maj = br_ent.get("max_major")
            if isinstance(b_tot, int) and isinstance(b_maj, int) and b_maj > b_tot:
                errors.append(f"brief.allowed_new_entities: max_major ({b_maj}) exceeds max_total ({b_tot})")
            br_new = [str(x).strip() for x in (br_ent.get("approved_names") or []) if str(x).strip()]
            for term in br_new:
                for bad in pollution:
                    if _hits_pollution(term, bad):
                        errors.append(f"brief_self_approves_pollution_term: '{term}' matches blocklist '{bad}'")
                if term in non_approved_reg:
                    errors.append(f"brief_self_approves_non_approved_entity: allowed_new_entities '{term}' has registry status '{non_approved_reg[term]}'")
        br_mb = brief_data.get("metaphor_budget") or {}
        if isinstance(br_mb, dict):
            for wl_it in (br_mb.get("whitelist") or []):
                if isinstance(wl_it, dict):
                    ph = str(wl_it.get("phrase") or "").strip()
                    for bad in pollution:
                        if _hits_pollution(ph, bad):
                            errors.append(f"brief_metaphor_whitelist_pollution_term: '{ph}' matches blocklist '{bad}'")

    if isinstance(packet_data, dict):
        pkt_reg = [str(x).strip() for x in (packet_data.get("registered_entities") or []) if str(x).strip()]
        pkt_eb = packet_data.get("new_entity_budget") or {}
        pkt_new = [str(x).strip() for x in (pkt_eb.get("approved_names") or []) if str(x).strip()]
        if isinstance(pkt_eb, dict):
            p_tot = pkt_eb.get("max_total")
            p_maj = pkt_eb.get("max_major")
            if isinstance(p_tot, int) and isinstance(p_maj, int) and p_maj > p_tot:
                errors.append(f"writer_packet.new_entity_budget: max_major ({p_maj}) exceeds max_total ({p_tot})")

        for term in pkt_reg + pkt_new:
            for bad in pollution:
                if _hits_pollution(term, bad):
                    errors.append(f"packet_self_approves_pollution_term: '{term}' matches blocklist '{bad}'")

        if isinstance(reg_data, dict):
            for rn in pkt_reg:
                if rn in non_approved_reg:
                    errors.append(f"packet_self_approves_non_approved_entity: '{rn}' has registry status '{non_approved_reg[rn]}'")
                elif rn not in approved_reg:
                    errors.append(f"cross_file_packet_entity_unregistered: packet registered_entities '{rn}' is not approved in entity_registry")
            for nn in pkt_new:
                if nn in non_approved_reg:
                    errors.append(f"packet_self_approves_non_approved_entity: approved_names '{nn}' has registry status '{non_approved_reg[nn]}'")

    # Full scene contract field + causal_edges (INCLUDING reason!) reconciliation against causal_graph.
    if isinstance(packet_data, dict) and isinstance(graph_data, dict):
        cg_scenes = [s for s in graph_data.get("scenes", []) if isinstance(s, dict)]
        pk_scenes = [s for s in packet_data.get("scene_contracts", []) if isinstance(s, dict)]
        cg_sids = [str(s.get("scene_id") or "") for s in cg_scenes]
        pk_sids = [str(s.get("scene_id") or "") for s in pk_scenes]
        if cg_sids and pk_sids and cg_sids != pk_sids:
            errors.append(f"cross_file_scene_mismatch: packet scene_contracts {pk_sids} != causal_graph scenes {cg_sids}")
        else:
            for gs, ps in zip(cg_scenes, pk_scenes):
                sid = gs.get("scene_id", "scene")
                for fld in ("time", "location"):
                    if str(gs.get(fld) or "").strip() != str(ps.get(fld) or "").strip():
                        errors.append(
                            f"cross_file_scene_field_mismatch({sid}.{fld}): "
                            f"packet={ps.get(fld)!r} != causal_graph={gs.get(fld)!r}"
                        )
                # Ensure goal/obstacle/choice/cost are non-empty and match if causal_graph supplies comparable fields.
                cg_goal = str(((gs.get("participants") or [{}])[0] or {}).get("goal") or "").strip()
                if cg_goal and str(ps.get("goal") or "").strip() != cg_goal:
                    errors.append(f"cross_file_scene_field_mismatch({sid}.goal): packet={ps.get('goal')!r} != causal_graph={cg_goal!r}")
                for pk_f, cg_f in (("obstacle", "resistance"), ("choice", "key_choice"), ("cost", "cost_paid")):
                    cg_val = str(gs.get(cg_f) or "").strip()
                    pk_val = str(ps.get(pk_f) or "").strip()
                    if cg_val and pk_val != cg_val:
                        errors.append(f"cross_file_scene_field_mismatch({sid}.{pk_f}): packet={pk_val!r} != causal_graph.{cg_f}={cg_val!r}")

        cg_edges = [
            (str(e.get("from", "")), str(e.get("to", "")), str(e.get("type", "")), str(e.get("reason", "")))
            for e in graph_data.get("causal_edges", []) if isinstance(e, dict)
        ]
        pk_edges = [
            (str(e.get("from", "")), str(e.get("to", "")), str(e.get("type", "")), str(e.get("reason", "")))
            for e in packet_data.get("causal_edges", []) if isinstance(e, dict)
        ]
        if cg_edges != pk_edges:
            errors.append(f"cross_file_causal_edges_mismatch: packet causal_edges (incl. reason) != causal_graph causal_edges")

    return errors


def merge_entity_budgets(
    brief_data: dict[str, Any] | None,
    packet_data: dict[str, Any] | None,
    default_max_total: int,
    default_max_major: int,
) -> dict[str, Any]:
    """Merge Brief and Packet entity budgets by STRICT INTERSECTION."""
    sources: list[dict[str, Any]] = []
    if isinstance(brief_data, dict) and isinstance(brief_data.get("allowed_new_entities"), dict):
        sources.append(brief_data["allowed_new_entities"])
    if isinstance(packet_data, dict) and isinstance(packet_data.get("new_entity_budget"), dict):
        sources.append(packet_data["new_entity_budget"])
    if not sources:
        return {"max_total": default_max_total, "max_major": default_max_major, "approved_names": []}
    max_total = min(int(s.get("max_total", default_max_total)) for s in sources)
    max_major = min(int(s.get("max_major", default_max_major)) for s in sources)
    approved_sets = [
        {str(n).strip() for n in (s.get("approved_names") or []) if str(n).strip()}
        for s in sources
    ]
    approved = sorted(set.intersection(*approved_sets)) if approved_sets else []
    return {"max_total": max_total, "max_major": max_major, "approved_names": approved}


def merge_metaphor_budgets(
    brief_data: dict[str, Any] | None,
    packet_data: dict[str, Any] | None,
    default_max_explicit: int,
    cli_override: int | None = None,
) -> dict[str, Any]:
    """Merge Brief/Packet metaphor budgets strictly: min(max_explicit), union(forbidden_domains), intersect(whitelist)."""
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
