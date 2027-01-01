"""Single-source Writer Packet builder with strict nested pollution audit,
full JSON + Markdown budget checks, FULL 64-hex SHA-256 packet_hash, and transactional writes (v0.2.3).

Security guarantees:
- Pollution blocklist terms are NEVER self-exempted via `registered_entities`!
- `packet_hash` is full 64-character SHA-256 hex covering all final fields.
- `write_packet_pair` requires an EXPLICIT `PermissionSet` (`permissions=None` raises ScopeDeniedError!).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .atomic_io import MultiFileTransaction, ensure_within_base
from .chapter_utils import is_structured_future, validate_chapter_num
from .config import flat_pollution_terms, load_defaults
from .permissions import PermissionSet, ScopeDeniedError
from .state import assert_not_state_dir

FORBIDDEN_KEYS = frozenset({
    "unselected_plans", "alternative_plans", "review_checklist",
    "raw_obsidian_notes", "raw_notes", "future_facts",
    "example_quotes", "audit_findings",
})

FORBIDDEN_CONTENT_PATTERNS = (
    re.compile(r"\[\[[^\]\n]+\]\]"),
    re.compile(r"%%[^%\n]+%%"),
    re.compile(r"审稿清单|REVIEW_REQUIRED|BLOCKING|未选方案|备选方案\s*[BC]"),
)


def compute_canonical_sha256(obj: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _walk_check_forbidden(node: Any, path: str, pollution_terms: set[str]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            if k in FORBIDDEN_KEYS:
                raise ValueError(f"writer packet rejects forbidden key '{k}' at {path}.{k}")
            _walk_check_forbidden(v, f"{path}.{k}", pollution_terms)
    elif isinstance(node, list):
        for i, item in enumerate(node):
            _walk_check_forbidden(item, f"{path}[{i}]", pollution_terms)
    elif isinstance(node, str):
        for pat in FORBIDDEN_CONTENT_PATTERNS:
            m = pat.search(node)
            if m:
                raise ValueError(f"writer packet contains forbidden leaked content {m.group(0)!r} at {path}")
        for term in pollution_terms:
            if term and term in node:
                raise ValueError(f"writer packet contains legacy example pollution term {term!r} at {path}")


def build_writer_packet(
    *,
    chapter_number: int,
    chapter_function: str,
    platform: str,
    target_words: int,
    count_mode: str,
    scene_contracts: list[dict[str, Any]],
    causal_edges: list[dict[str, Any]],
    characters: list[dict[str, Any]],
    world_state: dict[str, Any],
    registered_entities: list[str],
    new_entity_budget: dict[str, Any],
    metaphor_budget: dict[str, Any],
    language_integrity_rules: list[str],
    source_refs: list[dict[str, Any]],
    write_permissions: list[str],
    extra_check_payload: dict[str, Any] | None = None,
    markdown_budget_chars: int | None = None,
    json_budget_chars: int | None = None,
) -> dict[str, Any]:
    validate_chapter_num(chapter_number)
    cfg = load_defaults()
    budgets = cfg["context_budgets_chars"]
    md_budget = markdown_budget_chars if markdown_budget_chars is not None else int(budgets["write_draft_markdown"])
    js_budget = json_budget_chars if json_budget_chars is not None else int(budgets["write_draft_json"])

    if not isinstance(new_entity_budget, dict) or not {"max_total", "max_major", "approved_names"} <= set(new_entity_budget.keys()):
        raise ValueError("new_entity_budget must contain max_total, max_major, and approved_names")
    if not isinstance(metaphor_budget, dict) or not {"max_explicit", "forbidden_domains"} <= set(metaphor_budget.keys()):
        raise ValueError("metaphor_budget must contain max_explicit and forbidden_domains")

    reg_list = list(dict.fromkeys(registered_entities))
    pollution_terms = set(flat_pollution_terms())

    if extra_check_payload is not None:
        _walk_check_forbidden(extra_check_payload, "$.extra", pollution_terms)

    packet: dict[str, Any] = {
        "schema_version": "2.2.0",
        "chapter_number": chapter_number,
        "chapter_function": chapter_function,
        "platform": platform,
        "target_words": target_words,
        "draft_headroom_words": int(round(target_words * (1.0 + float(cfg["platforms"][platform]["draft_headroom_ratio"])))),
        "count_mode": count_mode,
        "scene_contracts": scene_contracts,
        "causal_edges": causal_edges,
        "characters": characters,
        "world_state": world_state,
        "registered_entities": reg_list,
        "new_entity_budget": new_entity_budget,
        "metaphor_budget": metaphor_budget,
        "language_integrity_rules": language_integrity_rules,
        "source_refs": source_refs,
        "write_permissions": write_permissions,
        "isolation_note": "If host supports isolated subagents, pass ONLY this packet + modes/write.md. Otherwise treat as soft isolation.",
    }

    # Strict recursive check across ALL nested fields (pollution terms NEVER self-exempted!).
    _walk_check_forbidden(packet, "$", pollution_terms)

    for ref in source_refs:
        if isinstance(ref, dict) and is_structured_future(ref, chapter_number, allow_target_itself=True):
            raise ValueError(f"writer packet source_ref leaks future chapter range: {ref.get('chapter_range')}")

    md_preview = render_writer_packet_markdown({**packet, "packet_hash": "0" * 64})
    packet["rendered_markdown_chars"] = len(md_preview)
    if len(md_preview) > md_budget:
        raise ValueError(f"writer packet markdown exceeds budget: {len(md_preview)} > {md_budget} chars")

    final_serialized = json.dumps(packet, ensure_ascii=False, sort_keys=True)
    if len(final_serialized) > js_budget:
        raise ValueError(f"writer packet full JSON exceeds budget: {len(final_serialized)} > {js_budget} chars")

    packet["packet_hash"] = hashlib.sha256(final_serialized.encode("utf-8")).hexdigest()
    return packet


def verify_packet_hash(packet: dict[str, Any]) -> bool:
    stored = packet.get("packet_hash")
    if not isinstance(stored, str) or not re.fullmatch(r"[0-9a-f]{64}", stored):
        return False
    without_hash = {k: v for k, v in packet.items() if k != "packet_hash"}
    recomputed = compute_canonical_sha256(without_hash)
    return stored == recomputed


def render_writer_packet_markdown(packet: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# Writer Packet · 第 {packet['chapter_number']} 章（{packet['chapter_function']}）",
        "",
        f"- **Packet Hash**：`{packet.get('packet_hash', '0' * 64)}`",
        f"- **平台与字数口径**：`{packet['platform']}` / 目标 `{packet['target_words']}`（`{packet['count_mode']}`；初稿允许至 `{packet.get('draft_headroom_words', packet['target_words'])}`）",
        f"- **写入权限**：`{', '.join(packet.get('write_permissions', []))}`",
        f"- **隔离说明**：{packet.get('isolation_note', '')}",
        "",
        "## 1. 场景合同与因果图",
    ]
    for sc in packet.get("scene_contracts", []):
        lines.append(f"### {sc.get('scene_id', 'scene')} · {sc.get('time', '')} @ {sc.get('location', '')}")
        lines.append(f"- 目标：{sc.get('goal', '')}")
        lines.append(f"- 阻力：{sc.get('obstacle', '')}")
        lines.append(f"- 关键选择：{sc.get('choice', '')}")
        lines.append(f"- 代价：{sc.get('cost', '')}")
        lines.append(f"- 状态变化：{sc.get('state_change', '')}")
        if sc.get("end_hook"):
            lines.append(f"- 章末钩子：{sc.get('end_hook')}")
    if packet.get("causal_edges"):
        lines.append("")
        lines.append("**因果边**：")
        for e in packet["causal_edges"]:
            lines.append(f"- `{e.get('from')}` --{e.get('type')}--> `{e.get('to')}`：{e.get('reason', '')}")

    lines.append("")
    lines.append("## 2. 人物状态与知识边界")
    for ch in packet.get("characters", []):
        unk = "、".join(ch.get("does_not_know", [])) or "无"
        lines.append(f"- **{ch['name']}**（声纹：{ch.get('voice', '')}）：欲求={ch.get('desire', '')}；误判={ch.get('misjudgment', '无')}；不知情={unk}")

    ws = packet.get("world_state", {})
    lines.append("")
    lines.append("## 3. 硬状态")
    lines.append(f"- 时间/地点：{ws.get('time', '')} @ {ws.get('location', '')}")
    lines.append(f"- 资源：{json.dumps(ws.get('resources', {}), ensure_ascii=False)}")
    lines.append(f"- 道具：{', '.join(ws.get('props', [])) or '无'} | 伤势：{ws.get('injuries', '无')}")

    eb = packet.get("new_entity_budget", {})
    lines.append("")
    lines.append("## 4. 实体白名单与预算")
    lines.append(f"- 已登记：{', '.join(packet.get('registered_entities', [])) or '无'}")
    lines.append(f"- 本章新增预算：总计 ≤ {eb.get('max_total', 2)}，重要 ≤ {eb.get('max_major', 1)}，预批准：{', '.join(eb.get('approved_names', [])) or '无'}")

    mb = packet.get("metaphor_budget", {})
    lines.append("")
    lines.append("## 5. 比喻预算")
    lines.append(f"- 显性比喻上限：{mb.get('max_explicit', 2)} / 禁用来源域：{', '.join(mb.get('forbidden_domains', [])) or '无'}")

    lines.append("")
    lines.append("## 6. 语言完整性硬要求")
    for rule in packet.get("language_integrity_rules", []):
        lines.append(f"- {rule}")

    lines.append("")
    lines.append("## 7. 来源引用")
    for ref in packet.get("source_refs", []):
        lines.append(f"- `{ref.get('id', '')}` (范围: {ref.get('chapter_range', [])}, hash: `{ref.get('hash', '')}`)")

    return "\n".join(lines).rstrip() + "\n"


def write_packet_pair(
    packet: dict[str, Any],
    out_dir: Path,
    base_dir: Path,
    *,
    project_root: Path | None = None,
    permissions: PermissionSet | None = None,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Transactionally write BOTH JSON and Markdown packet files inside base_dir.

    v0.2.3 security: permissions MUST be explicitly passed (None raises ScopeDeniedError!).
    """
    if permissions is None:
        raise ScopeDeniedError("draft:write", "explicit PermissionSet is required (permissions=None never auto-grants)")
    permissions.require("draft:write", "writing writer packet requires draft:write")
    if not verify_packet_hash(packet):
        raise ValueError("refusing to write writer packet with invalid/truncated packet_hash")
    safe_dir = ensure_within_base(out_dir, base_dir, reject_symlinks=True)
    if project_root is not None:
        assert_not_state_dir(safe_dir, project_root)
    ch_num = packet["chapter_number"]
    j_path = ensure_within_base(safe_dir / f"ch{ch_num:02d}_writer_packet.json", base_dir, reject_symlinks=True)
    m_path = ensure_within_base(safe_dir / f"ch{ch_num:02d}_writer_packet.md", base_dir, reject_symlinks=True)
    if not force:
        for p in (j_path, m_path):
            if p.exists():
                raise FileExistsError(f"refusing to overwrite existing writer packet without --force: {p.name}")
    tx = MultiFileTransaction(dry_run=dry_run)
    tx.add_text(j_path, json.dumps(packet, ensure_ascii=False, indent=2) + "\n", base_dir=base_dir)
    tx.add_text(m_path, render_writer_packet_markdown(packet), base_dir=base_dir)
    res = tx.commit(keep_backups=False)
    return {
        "status": res.status,
        "written_files": res.written_files,
        "unwritten_files": res.unwritten_files,
        "failed": res.failed,
        "rollback_errors": res.rollback_errors,
        "recovery_paths": res.recovery_paths,
    }
