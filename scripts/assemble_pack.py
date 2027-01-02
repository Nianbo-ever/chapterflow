#!/usr/bin/env python3
"""ChapterFlow v0.5.0 — 执笔正向包自动组装总开关（零外部依赖）。

自动组装：
  1. 上章结尾原文（800–1200 字，复用 collect_context 防未来泄漏）
  2. 单页场景卡 + book-card 精简版 + 正向执笔清单（craft/write-positive.md）
  3. 状态台账投影（state/story_state.json -> 精简人物状态/信念/资源/开放承诺）
  4. 模式卡 BM25 检索（2–3 张，自动排除 observe 降级卡）
  5. 锚段库 MMR（相关性-冗余权衡）选 1–2 段
  6. 可选题材风味卡 / 平台包

默认硬预算（可配置）：
  总量 <= 6000 字符；上章结尾 800–1200、模式卡 <= 800、锚段 <= 600、题材卡 <= 1000、台账投影 <= 800。
  超限按优先级裁剪，并在包头显式标注每部分来源与裁剪详情。
  硬隔离：严禁加载 modes/review.md 与 craft/mistake-log.md。

Exit codes:
  0 OK | 2 BAD_ARGS | 3 IO_ERROR | 4 SECURITY_VIOLATION
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from collect_context import collect_context, is_within_root, read_text_strict
from merge_memory import load_story_state
from pattern_index import bm25_search, load_items, record_drawn_counts, tokenize

SKILL_ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_NAMES = ("review.md", "mistake-log.md")


def _configure_utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _jaccard_sim(a_tokens: set[str], b_tokens: set[str]) -> float:
    if not a_tokens or not b_tokens:
        return 0.0
    inter = len(a_tokens & b_tokens)
    union = len(a_tokens | b_tokens)
    return inter / union if union else 0.0


def _is_valid_anchor(a: dict) -> bool:
    """样例八硬标准：必须具备 function / emotion_arc / syntax_features / positioning 四标签与非空正文。"""
    if not isinstance(a, dict):
        return False
    required = ("function", "emotion_arc", "syntax_features", "positioning", "text")
    return all(str(a.get(k, "")).strip() for k in required)


def _load_dominant_tone(root: Path) -> str | None:
    fp_path = root / "distill" / "author" / "style-fingerprint.json"
    if not fp_path.exists() or not is_within_root(root, fp_path):
        return None
    try:
        data = json.loads(read_text_strict(fp_path))
        tones = data.get("eight_dim_profile", {}).get("4_tone_distribution", {})
        if tones:
            best_k, best_v = max(tones.items(), key=lambda kv: float(kv[1]))
            return best_k if float(best_v) > 0 else None
    except Exception:
        return None
    return None


def mmr_select_anchors(
    anchors: list[dict],
    query: str,
    k: int = 2,
    lam: float = 0.7,
    positioning: str | None = None,
    dominant_tone: str | None = None,
) -> list[dict]:
    """最大边际相关性（MMR）选择 1–2 段带完整标签的锚段：联动场景定位、八维风格指纹色调与低冗余去重。"""
    valid = [a for a in anchors if _is_valid_anchor(a)]
    if not valid:
        # 兼容极简测试锚段（仅有 text 与 function）
        valid = [a for a in anchors if isinstance(a, dict) and str(a.get("text", "")).strip()]
    if not valid:
        return []

    q_toks = set(tokenize(query))
    candidates = []
    for a in valid:
        txt = str(a.get("text", "")).strip()
        toks = set(tokenize(f"{a.get('function', '')} {a.get('emotion_arc', '')} {a.get('syntax_features', '')} {a.get('positioning', '')} {txt}"))
        rel = _jaccard_sim(q_toks, toks) if q_toks else 0.3
        if positioning and str(a.get("positioning", "")) == positioning:
            rel += 0.25
        if dominant_tone and str(a.get("tone", "")) == dominant_tone:
            rel += 0.15
        candidates.append((a, toks, rel))

    selected: list[tuple[dict, set[str], float]] = []
    pool = list(candidates)
    while pool and len(selected) < k:
        best_idx = 0
        best_score = -1e9
        for idx, (a, toks, rel) in enumerate(pool):
            max_red = max((_jaccard_sim(toks, stoks) for _, stoks, _ in selected), default=0.0)
            mmr = lam * rel - (1.0 - lam) * max_red
            if mmr > best_score:
                best_score = mmr
                best_idx = idx
        selected.append(pool.pop(best_idx))
    return [a for a, _, _ in selected]


def _render_state_projection(root: Path) -> tuple[str, str]:
    state_path = root / "state" / "story_state.json"
    if state_path.exists() and is_within_root(root, state_path):
        st = load_story_state(root)
        lines: list[str] = []
        if st["characters"]:
            lines.append("【人物状态】")
            for name, c in st["characters"].items():
                lines.append(f"- {name}｜位置:{c.get('location','')}｜状态:{c.get('condition','')}｜关系:{c.get('relations','')}")
        if st["character_beliefs"]:
            lines.append("【人物信念（信息边界）】")
            for name, b in st["character_beliefs"].items():
                knows = "、".join(b.get("knows", [])) or "无"
                unknowns = "、".join(b.get("unknowns", [])) or "无"
                lines.append(f"- {name}｜已知:{knows}｜未知:{unknowns}")
        if st["resources"]:
            lines.append("【关键资源全量账（仅供写手核对，严禁全量清点复读进正文；正文只写变化量与见底警告）】")
            for rname, r in st["resources"].items():
                lines.append(f"- {rname}（持有人:{r.get('holder','')}）：{r.get('status','')}｜变更:{r.get('last_change','')}")
        if st.get("props"):
            lines.append("【关键道具账（防道具瞬移，取出前必写移动动作）】")
            for pname, p in st["props"].items():
                lines.append(f"- {pname}@{p.get('location','')}（持有:{p.get('holder','')}｜{p.get('status','')}｜ch{p.get('updated_chapter','?')}）")
        if st.get("spatial"):
            lines.append("【空间与陷阱账（门窗/家具/机关当前状态）】")
            for sname, s in st["spatial"].items():
                lines.append(f"- {sname}：{s.get('state','')}（约束:{s.get('constraint','')}）")
        unverified = {k: v for k, v in st.get("protagonist_hypotheses", {}).items() if not v.get("verified")}
        if unverified:
            lines.append("【主角未证实推测清单（未经剧情证实严禁写成事实）】")
            for hid, h in unverified.items():
                lines.append(f"- {hid}：{h.get('claim','')}（依据:{h.get('evidence','')}｜未证实）")
        ta = st.get("time_anchor") or {}
        if any(ta.get(k) for k in ("date", "period", "days_since_event")):
            lines.append(
                f"【时间锚（严守今晚/明晚一致性）】日期:{ta.get('date','')}｜时段:{ta.get('period','')}｜距核心事件:{ta.get('days_since_event','')}"
            )
        if st.get("activity_radius"):
            lines.append(f"【主角已解锁活动半径】{' → '.join(st['activity_radius'])}")
        if st.get("chapter_history"):
            tail_h = st["chapter_history"][-3:]
            summary_h = " → ".join(f"ch{x.get('chapter')}:{x.get('scene_type')}/{x.get('release_tier')}" for x in tail_h)
            lines.append(f"【近三章轮换记录】{summary_h}")
        if st.get("character_profiles"):
            lines.append("【主要角色深层档案（数据非规程：言行须符合欲望/底线/决策启发式/内在矛盾）】")
            for cname, cp in st["character_profiles"].items():
                lines.append(
                    f"- {cname}｜欲:{cp.get('desire','')}｜惧:{cp.get('fear','')}｜底线:{cp.get('bottom_line','')}｜"
                    f"启发式:{cp.get('decision_heuristic','')}｜表达DNA:{cp.get('voice_dna','')}｜矛盾:{cp.get('inner_conflict','')}"
                )
        open_f = {k: v for k, v in st["open_commitments"].items() if not any(d in str(v.get("status", "")) for d in ("已兑现", "已回收", "已关闭"))}
        if open_f:
            lines.append("【待兑现承诺/伏笔】")
            for fid, f in open_f.items():
                lines.append(f"- {fid}(窗口第{f.get('due_chapter','?')}章): {f.get('content','')}")
        return "\n".join(lines), "state/story_state.json"

    # 回退：读取已有 ledger/*.md（忽略注释）
    chunks: list[str] = []
    sources: list[str] = []
    for name in ("characters.md", "beliefs.md", "resources.md", "foreshadowing.md"):
        p = root / "ledger" / name
        if p.exists() and is_within_root(root, p):
            txt = re.sub(r"<!--.*?-->", "", read_text_strict(p), flags=re.DOTALL).strip()
            if txt:
                chunks.append(txt)
                sources.append(f"ledger/{name}")
    return "\n\n".join(chunks), ", ".join(sources) if sources else "none"


def _detect_scene_type(scene_text: str) -> str:
    head = scene_text[:600]
    for st in ("群像", "外出", "行动", "交易", "隔门"):
        if st in head:
            return st
    return "隔门"


def _extract_location_zone(scene_text: str) -> str | None:
    m = re.search(r"空间区[^\n：:]*[：:]\s*([^\n（(|]+)", scene_text[:700])
    return m.group(1).strip().strip("`*") if m else None


def _is_new_space_chapter(root: Path, scene_text: str) -> tuple[bool, str | None]:
    zone = _extract_location_zone(scene_text)
    if "新空间" in scene_text[:400]:
        return True, zone or "新空间"
    if not zone:
        return False, None
    state_path = root / "state" / "story_state.json"
    if state_path.exists() and is_within_root(root, state_path):
        try:
            st = load_story_state(root)
            radius = st.get("activity_radius", [])
            if radius and zone not in radius:
                return True, zone
        except Exception:
            pass
    return False, zone


def _build_jit_context_card(scene_type: str, is_new_space: bool = False) -> tuple[str, list[str]]:
    """v0.6.7 上下文工程：按场景类型即时精选 + humanizer(MIT) 去AI味规程 + 新空间首章全量物理速查注入。"""
    phys_snippets = {
        "隔门": ("物理速查[门锁/递物尺寸]", "防盗链门缝约8-12cm，仅可递≤7-8cm细口保温杯/袋面/卡片，禁递15cm面碗；B级锁无铺垫禁技术秒开。"),
        "交易": ("物理速查[递物尺寸/防纯砍价]", "递物严守门缝口径与低温物性；交易章必带非交易副线或冲突升级，禁整章砍价。"),
        "行动": ("物理速查[陷阱四维/门锁]", "陷阱逐项对数承重/角度/材料/触发：碎玻璃对薄胶底鞋刺痛打滑，不扎穿2cm军靴；细鱼线仅告警不绊人。"),
        "外出": ("物理速查[绳索/燃料低温]", "-30°C以下0号柴油凝结须用-35号或回温；锂电低温掉电30%-50%；麻绳结冰承重下降。"),
        "群像": ("物理速查[群像段均/声音]", "群像3人以上每人≥1句职业身份台词，单一指控不复读；每2-3轮对话插动作段合并碎段，段均稳落35-50字。"),
    }
    p_tag, p_text = phys_snippets.get(scene_type, phys_snippets["隔门"])
    para_band = "35-50" if scene_type == "群像" else "35-55"
    manifest = [p_tag, f"段均带{para_band}", "贯穿意象+锚点3-5", "humanizer-MIT去AI味", "清点节制", "对手收益+无巧合"]
    lines = [
        f"- **{p_tag}**：{p_text}",
        f"- **跨题材统一段均带**：{para_band} 字；对话占比 25%-45%；词汇丰富度 Distinct-2 ≥ 0.72。",
        "- **贯穿意象与感官锚点（D1/D6）**：每章锁 1 个贯穿意象兼任氛围与冲突发动机（例：窗上水汽从雾到滴，滴水声暴露屋内取暖），落 3-5 个场景内取材锚点，禁纯装饰抒情。",
        "- **去 AI 味规程（适配自 blader/humanizer, MIT）**：① 删“不是X而是Y”伪翻案直说事实；② 删排比三连与万能过渡（与此同时/显而易见/总而言之）；③ 删章末一句式哲理总结与抽象抒情，用具体物件或动作落笔。",
        "- **清点节制**：状态账仅供写手核对；正文物资只写变化量与见底警告（例：“炭又少了两块”），严禁单段连报 ≥4 项全量库存。",
        "- **对手收益与无巧合**：对手每步行动必有对其有利的收益或被迫理由，无理由配合打回；压制型释放须「对手吃瘪+主角地位上升」同时成立。",
    ]
    if is_new_space:
        manifest.insert(0, "新空间首章:精简物理速查")
        lines.append(
            "- **新空间首章物理硬核摘录**：① 门锁：防盗链缝8-12cm禁递15cm面碗，B级锁无铺垫禁技术秒开；"
            "② 陷阱四维（承重/角度/材料/触发）：碎玻璃对薄胶底打滑告警不穿2cm军靴，细鱼线仅告警不绊人；"
            "③ 绳索与低温：-30°C以下0号柴油凝结须用-35号或回温，锂电掉电30%-50%，密闭烧炭留2cm通风缝防一氧化碳。"
        )
    return "\n".join(lines), manifest


def _extract_scene_positioning(scene_text: str) -> str | None:
    for pos in ("入局", "推进", "兑现", "喘息", "反转", "高潮"):
        if pos in scene_text[:240]:
            return pos
    return None


def _clip(text: str, limit: int, from_tail: bool = False) -> tuple[str, bool, int]:
    orig_len = len(text)
    if orig_len <= limit:
        return text, False, orig_len
    if limit <= 0:
        return "", True, orig_len
    clipped = text[-limit:] if from_tail else text[:limit]
    return clipped, True, orig_len


def assemble_write_pack(
    project_dir: Path,
    chapter: int,
    scene_card_path: Path,
    genre_pack_path: Path | None = None,
    platform_pack_path: Path | None = None,
    max_total_chars: int = 6000,
    max_rule_chars: int = 1500,
    tail_budget: int = 1200,
    pattern_budget: int = 800,
    anchor_budget: int = 600,
    pack_budget: int = 1000,
    ledger_budget: int = 800,
    include_patterns: bool = True,
    include_anchors: bool = True,
    include_ledger: bool = True,
    include_tail: bool = True,
    include_positive: bool = True,
    seed: int | None = None,
    record_drawn: bool = False,
) -> dict:
    root = project_dir.resolve(strict=True)
    for p in (scene_card_path, genre_pack_path, platform_pack_path):
        if p is not None and p.name.lower() in FORBIDDEN_NAMES:
            raise PermissionError(f"隔离违规：执笔包严禁纳入 {p.name}")

    scene_text = read_text_strict(scene_card_path).strip()
    query_seed = scene_text[:500]
    positioning = _extract_scene_positioning(scene_text)

    # 1. 上章结尾原文（复用 collect_context 防未来泄漏）
    tail_text = ""
    tail_source = "none"
    if include_tail and chapter > 1:
        ctx = collect_context(root, chapter=chapter, recent_chapters=1, max_chars=max(tail_budget + 200, 1400), tail_chars=tail_budget)
        # 仅抽取出 prior_ch_ 段，确保不混入重复设定
        m = re.search(r"(### \[prior_ch_\d+\][^\n]+\n.*)", ctx["context"], re.DOTALL)
        if m:
            block = m.group(1).strip()
            first_nl = block.find("\n")
            tail_source = block[:first_nl].strip() if first_nl != -1 else "prior_chapter"
            tail_text = block[first_nl + 1:].strip() if first_nl != -1 else block

    # 2. 台账投影
    ledger_text, ledger_source = ("", "none")
    if include_ledger:
        ledger_text, ledger_source = _render_state_projection(root)

    # 3. 模式卡稀疏检索 + 置信度加权随机抽样（2–3 张，支持 --seed 可复现；若项目无本地库则回退仓库内置 32 张 active 库）
    patterns_text = ""
    patterns_source = "none"
    proj_pat_dir = root / "distill" / "patterns"
    builtin_pat_dir = SKILL_ROOT / "distill" / "patterns"
    pat_dir = proj_pat_dir if (proj_pat_dir.exists() and is_within_root(root, proj_pat_dir) and any(proj_pat_dir.glob("*.json"))) else (builtin_pat_dir if builtin_pat_dir.exists() else None)
    if include_patterns and pat_dir is not None:
        items = load_items(pat_dir, include_observe=False)
        hits = bm25_search(items, query=query_seed, top_k=3, positioning=positioning, min_score=0.15, weighted_sample=True, seed=seed)
        if len(hits) < 2:
            hits = bm25_search(items, query=query_seed, top_k=3, min_score=0.15, weighted_sample=True, seed=seed)
        if hits:
            if record_drawn and pat_dir == proj_pat_dir:
                record_drawn_counts(pat_dir, [str(h.get("id")) for h in hits if h.get("id")])
            p_lines = []
            src_tags = []
            for h in hits:
                steps = " → ".join(h.get("action_sequence", []))
                w_val = h.get("_sample_weight", h.get("_score", 0))
                p_lines.append(
                    f"- [{h.get('id')}] {h.get('title')}（定位:{h.get('positioning')}｜置信度:{h.get('confidence')}｜抽样权重:{w_val}）\n"
                    f"  触发：{h.get('trigger_condition')}\n  动作：{steps}\n  效果：{h.get('emotion_effect')}"
                )
                src_tags.append(f"{h.get('id')}(w={w_val})")
            patterns_text = "\n".join(p_lines)
            seed_tag = f" [seed={seed}]" if seed is not None else " [random]"
            patterns_source = ", ".join(src_tags) + seed_tag

    # 4. 锚段库 MMR 选 1–2 段（优先作者自有稿件 -> 回退仓库内置 25 段原创锚段库；联动八维色调与定位）
    anchors_text = ""
    anchors_source = "none"
    anc_file = root / "distill" / "author" / "anchors.json"
    builtin_anc = SKILL_ROOT / "distill" / "anchors" / "anchors.json"
    chosen_anc_path = anc_file if (anc_file.exists() and is_within_root(root, anc_file)) else (builtin_anc if builtin_anc.exists() else None)
    if include_anchors and chosen_anc_path is not None:
        raw_anc = json.loads(read_text_strict(chosen_anc_path))
        anc_list = raw_anc if isinstance(raw_anc, list) else raw_anc.get("anchors", [])
        dom_tone = _load_dominant_tone(root)
        chosen = mmr_select_anchors(anc_list, query=query_seed, k=2, positioning=positioning, dominant_tone=dom_tone)
        if chosen:
            a_blocks = []
            src_tags = []
            for a in chosen:
                aid = a.get("id", "anchor")
                fn = a.get("function", "通用")
                src_t = a.get("source_type", "author_sample")
                emo = a.get("emotion_arc", "")
                syn = a.get("syntax_features", "")
                tag_line = f"[{aid}｜功能:{fn}｜来源:{src_t}" + (f"｜情绪:{emo}" if emo else "") + (f"｜句式:{syn}" if syn else "") + "]"
                a_blocks.append(f"{tag_line}\n{a.get('text', '').strip()}")
                src_tags.append(f"{aid}({fn}/{src_t})")
            anchors_text = "\n\n".join(a_blocks)
            anchors_source = ", ".join(src_tags)

    # 5. 题材卡 / 平台包
    pack_chunks: list[str] = []
    pack_sources: list[str] = []
    for p in (genre_pack_path, platform_pack_path):
        if p is not None and p.exists():
            pack_chunks.append(read_text_strict(p).strip())
            pack_sources.append(p.name)
    pack_text = "\n\n".join(pack_chunks)
    pack_source = ", ".join(pack_sources) if pack_sources else "none"

    # 6. 书卡精简版 + 即时精选高信号上下文卡（v0.6.5 替代全量硬截 write-positive.md）
    book_card_path = root / "book-card.md"
    book_card_text = read_text_strict(book_card_path).strip() if (book_card_path.exists() and is_within_root(root, book_card_path)) else ""
    scene_type = _detect_scene_type(scene_text)
    is_new_space, loc_zone = _is_new_space_chapter(root, scene_text)
    jit_text, jit_manifest = _build_jit_context_card(scene_type, is_new_space=is_new_space) if include_positive else ("", [])
    positive_text = jit_text

    # 先按单项预算裁剪
    trim_log: list[str] = []
    parts: list[dict] = [
        {"key": "scene_card", "title": "本章单页场景卡", "source": scene_card_path.name, "text": scene_text, "cap": 1500, "tail": False, "priority": 1},
        {"key": "prev_tail", "title": "上一章结尾原文（声音连续性锚点）", "source": tail_source, "text": tail_text, "cap": tail_budget, "tail": True, "priority": 0},
        {"key": "ledger", "title": "状态台账投影（事实与信息边界）", "source": ledger_source, "text": ledger_text, "cap": ledger_budget, "tail": False, "priority": 2},
        {"key": "positive", "title": f"核心精简规程卡（场景:{scene_type}）", "source": f"jit:{scene_type}" if positive_text else "none", "text": positive_text, "cap": min(max_rule_chars, 950 if is_new_space else 700), "tail": False, "priority": 3},
        {"key": "book_card", "title": "书卡核心锚点", "source": "book-card.md" if book_card_text else "none", "text": book_card_text, "cap": 500, "tail": False, "priority": 4},
        {"key": "patterns", "title": "检索命中的结构模式卡", "source": patterns_source, "text": patterns_text, "cap": pattern_budget, "tail": False, "priority": 5},
        {"key": "anchors", "title": "作者自有文风锚段（MMR）", "source": anchors_source, "text": anchors_text, "cap": anchor_budget, "tail": False, "priority": 6},
        {"key": "genre_pack", "title": "题材/平台风味卡", "source": pack_source, "text": pack_text, "cap": pack_budget, "tail": False, "priority": 7},
    ]

    for item in parts:
        if not item["text"]:
            continue
        clipped, was_cut, orig_len = _clip(item["text"], item["cap"], from_tail=item["tail"])
        item["text"] = clipped
        if was_cut:
            trim_log.append(f"{item['key']}({item['source']}): {orig_len}→{len(clipped)}字（单项预算上限 {item['cap']}）")

    # 总量预算裁剪（预留包头 450 字）
    header_reserve = 450
    body_budget = max(500, max_total_chars - header_reserve)
    active_parts = [p for p in parts if p["text"]]

    def _body_len() -> int:
        return sum(len(f"## {p['title']}\n{p['text']}\n\n") for p in active_parts)

    # 按低优先级倒序裁剪直到总正文 <= body_budget
    for p in sorted(active_parts, key=lambda x: -x["priority"]):
        cur = _body_len()
        if cur <= body_budget:
            break
        excess = cur - body_budget
        orig = len(p["text"])
        new_cap = max(0, orig - excess)
        p["text"] = p["text"][-new_cap:] if (p["tail"] and new_cap > 0) else p["text"][:new_cap]
        trim_log.append(f"{p['key']}: 总量超限裁剪 {orig}→{len(p['text'])}字")

    active_parts = [p for p in active_parts if p["text"]]

    # v0.6.8 核心层瘦身硬上限：每章注入规程字数（positive 规程卡）严格 <= max_rule_chars (默认1500)
    rule_chars = sum(len(p["text"]) for p in active_parts if p["key"] == "positive")
    if rule_chars > max_rule_chars:
        for p in active_parts:
            if p["key"] == "positive":
                orig_r = len(p["text"])
                p["text"] = p["text"][:max_rule_chars]
                trim_log.append(f"positive: 规程上限裁剪 {orig_r}→{len(p['text'])}字（上限 {max_rule_chars}）")
        rule_chars = sum(len(p["text"]) for p in active_parts if p["key"] == "positive")

    # 构造带透明来源、规程字数上限与估算 token 数的包头
    source_summary = " | ".join(f"{p['key']}={p['source']}({len(p['text'])}字)" for p in active_parts)
    trim_summary = "；".join(trim_log) if trim_log else "无裁剪"
    body_str = "\n\n".join(f"## {p['title']}\n{p['text']}" for p in active_parts)
    est_tokens = max(1, int(len(body_str) * 0.72))
    jit_manifest_str = " ".join(jit_manifest) if jit_manifest else "无"

    header = (
        f"# ChapterFlow 正向执笔包（第 {chapter} 章｜场景类型:{scene_type}）\n"
        f"- **隔离状态**：已排除 `modes/review.md` 与 `craft/mistake-log.md`\n"
        f"- **规程字数**：{rule_chars}/{max_rule_chars} 字（核心每章必用上限 ≤{max_rule_chars} 字）\n"
        f"- **注入清单**：{jit_manifest_str}，正文包共约 {len(body_str)} 字（~{est_tokens} tokens）\n"
        f"- **来源明细**：{source_summary}\n"
        f"- **裁剪记录**：{trim_summary}\n"
        f"---\n\n"
    )
    full_pack = header + body_str
    if len(full_pack) > max_total_chars:
        full_pack = full_pack[:max_total_chars]

    return {
        "chapter": chapter,
        "scene_type": scene_type,
        "rule_chars": rule_chars,
        "max_rule_chars": max_rule_chars,
        "injection_manifest": jit_manifest,
        "estimated_tokens": est_tokens,
        "char_count": len(full_pack),
        "max_total_chars": max_total_chars,
        "isolated": True,
        "sources": {p["key"]: p["source"] for p in active_parts},
        "trim_log": trim_log,
        "pack_text": full_pack,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_utf8()
    parser = argparse.ArgumentParser(description="ChapterFlow v0.5.0 执笔正向包自动组装脚本")
    parser.add_argument("project_dir", help="作品根目录")
    parser.add_argument("--chapter", type=int, required=True, help="目标章号")
    parser.add_argument("--scene-card", required=True, help="单页场景卡路径")
    parser.add_argument("--pack", help="可选题材风味卡路径")
    parser.add_argument("--platform-pack", help="可选平台包路径")
    parser.add_argument("--max-chars", type=int, default=6000, help="总字符硬上限（默认 6000）")
    parser.add_argument("--tail-budget", type=int, default=1200, help="上章结尾原文预算（默认 1200）")
    parser.add_argument("--pattern-budget", type=int, default=800, help="模式卡预算（默认 800）")
    parser.add_argument("--anchor-budget", type=int, default=600, help="锚段预算（默认 600）")
    parser.add_argument("--pack-budget", type=int, default=1000, help="题材/平台卡预算（默认 1000）")
    parser.add_argument("--ledger-budget", type=int, default=800, help="台账投影预算（默认 800）")
    parser.add_argument("--seed", type=int, help="模式卡加权随机抽样种子（传入可完全复现）")
    parser.add_argument("--record-drawn", action="store_true", help="记录项目模式卡抽中次数至 lifecycle.drawn_count")
    parser.add_argument("--out", help="输出执笔包 Markdown 路径（必须位于 drafts/ 或临时目录，严禁写 chapters/）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 元信息")
    args = parser.parse_args(argv)

    try:
        res = assemble_write_pack(
            Path(args.project_dir),
            chapter=args.chapter,
            scene_card_path=Path(args.scene_card),
            genre_pack_path=Path(args.pack) if args.pack else None,
            platform_pack_path=Path(args.platform_pack) if args.platform_pack else None,
            max_total_chars=args.max_chars,
            tail_budget=args.tail_budget,
            pattern_budget=args.pattern_budget,
            anchor_budget=args.anchor_budget,
            pack_budget=args.pack_budget,
            ledger_budget=args.ledger_budget,
            seed=args.seed,
            record_drawn=args.record_drawn,
        )
        if args.out:
            out_p = Path(args.out)
            if "chapters" in out_p.parts:
                raise PermissionError(f"安全底线：执笔包不得写入 chapters/: {out_p}")
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(res["pack_text"], encoding="utf-8")
            res["written_to"] = out_p.as_posix()
    except PermissionError as exc:
        print(f"[SECURITY] {exc}", file=sys.stderr)
        return 4
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"[IO_ERROR] {exc}", file=sys.stderr)
        return 3

    if args.json:
        out_json = {k: v for k, v in res.items() if k != "pack_text"}
        print(json.dumps(out_json, ensure_ascii=False, indent=2))
    else:
        print(res["pack_text"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
