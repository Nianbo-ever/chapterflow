#!/usr/bin/env python3
"""ChapterFlow 52 部真实长篇（1.59 亿字）文风指纹查询与草稿体检对比脚本 (v3).

升级点：
1. 复用 count_words.py 的非正文清理逻辑（统一剥离 frontmatter、HTML 注释、代码块、标题与分隔线）。
2. 在 `--compare` 体检中新增【自动偏差预警】，支持番茄竖屏移植适配（如佛前献花/张小花原著段均偏厚，在番茄模式自动按竖屏 24–35 字标尺校核）。
3. 支持 `--strict`：当存在严重风格或竖屏排版偏离时返回非零退出码。

用法：
  python scripts/query_benchmarks.py
  python scripts/query_benchmarks.py --group 末世收集开荒
  python scripts/query_benchmarks.py --author 张小花
  python scripts/query_benchmarks.py --book 神级选择
  python scripts/query_benchmarks.py --compare drafts/ch01.md --group 末世收集开荒
  python scripts/query_benchmarks.py --compare drafts/ch01.md --author 佛前献花 --platform tomato --strict
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from count_words import CJK_RE, count_segment_words, extract_paragraphs, read_text_auto, strip_non_prose  # noqa: E402

DEFAULT_DATA = SCRIPTS_DIR.parent / "data" / "metrics_52_novels.json"
DEFAULT_ASSETS = SCRIPTS_DIR.parent / "data" / "author_assets.json"

CATEGORY_ALIASES = {
    "hook": "hook",
    "hooks": "hook",
    "钩子": "hook",
    "断章": "hook",
    "卡点": "hook",
    "gag": "gag",
    "gags": "gag",
    "梗": "gag",
    "吐槽": "gag",
    "幽默": "gag",
    "俏皮话": "gag",
    "dialogue": "dialogue",
    "对话": "dialogue",
    "机锋": "dialogue",
    "engine": "engine",
    "引擎": "engine",
    "构思": "engine",
    "剧情": "engine",
    "style": "style",
    "文风": "style",
    "节奏": "style",
    "画面": "style",
}
CATEGORY_LABELS = {
    "hook": "章末钩子",
    "gag": "梗与吐槽",
    "dialogue": "对话机锋",
    "engine": "构思引擎",
    "style": "文风节奏",
}

SENT_SPLIT_RE = re.compile(r"[。！？…]+")
QUOTE_RE = re.compile(r"“[^”\n]{1,400}”|「[^」\n]{1,400}」|\"[^\"\n]{1,400}\"")

STYLE_MARKERS = {
    "exclam": re.compile(r"！"),
    "quest": re.compile(r"？"),
    "ellipsis": re.compile(r"……|\.\.\."),
    "em_dash": re.compile(r"——"),
    "bushi_ershi": re.compile(r"不是[^，。！？\n]{1,18}[，,]?而是"),
    "buyoude": re.compile(r"不由得|禁不住|情不自禁"),
    "yisi_combo": re.compile(r"(?:闪过|掠过|浮现|泛起|透出|带着)一丝(?:难以察觉|不易察觉|复杂|冰冷|苦涩|诡异|异样|莫名|冷笑|嘲讽|狠厉)"),
    "direct_inner": re.compile(r"心里|心想|暗骂|腹诽|吐槽|无语|卧槽|我擦|妈的|气笑了|心里一沉|心里咯噔"),
}

GROUPS = {
    "番茄巅峰王牌": {"十日终焉", "我在精神病院学斩神", "我不是戏神", "异兽迷城", "诡舍", "天渊", "冒姓琅琊", "游戏入侵：抢男女主机缘会上瘾诶", "北派盗墓笔记", "序列：吃神者", "没钱修什么仙？", "神级选择：这个御兽师有亿点生猛"},
    "末世收集开荒": {"废土黑作坊：从造一级弹开始", "我合成了全世界", "全民公路求生：我的房车无限进化", "全民大航海，我开局一条幽灵船", "冰河末世，我囤积了百亿物资"},
    "赛博科幻专线": {"夜的命名术", "第一序列", "赛博英雄传", "故障乌托邦", "不可名状的赛博朋克", "仿生纪元", "夜行骇客", "赛博魔术师的日常"},
    "肘子全集": {"大王饶命", "第一序列", "夜的命名术", "青山"},
    "悬疑克系规则": {"诡秘之主", "宿命之环", "道诡异仙", "神秘复苏", "盗墓笔记", "藏地密码", "十日终焉", "诡舍", "异兽迷城"},
    "幽默反套路派": {"大王饶命", "大奉打更人", "灵境行者", "修真聊天群", "我师兄实在太稳健了", "谁让他修仙的！", "一念永恒", "请勿高考时渡劫", "苟在初圣魔门当人材", "没钱修什么仙？", "史上第一混乱", "神级选择：这个御兽师有亿点生猛"},
    "传统史诗升级": {"凡人修仙传", "遮天", "完美世界", "斗破苍穹", "武动乾坤", "吞噬星空", "神墓", "诛仙", "蛊真人", "玄鉴仙族"},
}

AUTHORS = {
    "会说话的肘子": {"大王饶命", "第一序列", "夜的命名术", "青山"},
    "三九音域": {"我在精神病院学斩神", "我不是戏神"},
    "卖报小郎君": {"大奉打更人", "灵境行者"},
    "爱潜水的乌贼": {"诡秘之主", "宿命之环"},
    "狐尾的笔": {"道诡异仙", "故障乌托邦"},
    "杀虫队队员": {"十日终焉"},
    "佛前献花": {"神秘复苏"},
    "张小花": {"史上第一混乱"},
    "三风11": {"神级选择：这个御兽师有亿点生猛"},
    "江南": {"龙族1·火之晨曦", "龙族2·悼亡者之瞳", "龙族3·黑月之潮"},
    "柳岸花又明": {"我真没想重生啊"},
}

AUTHOR_ALIASES = {
    "肘子": "会说话的肘子",
    "zhouzi": "会说话的肘子",
    "三九": "三九音域",
    "sanjiu": "三九音域",
    "卖报": "卖报小郎君",
    "maibao": "卖报小郎君",
    "乌贼": "爱潜水的乌贼",
    "wuzei": "爱潜水的乌贼",
    "狐尾": "狐尾的笔",
    "huwei": "狐尾的笔",
    "杀虫队": "杀虫队队员",
    "shachong": "杀虫队队员",
    "十日终焉": "杀虫队队员",
    "佛前": "佛前献花",
    "foqian": "佛前献花",
    "神秘复苏": "佛前献花",
    "小花": "张小花",
    "张小花": "张小花",
    "zhangxiaohua": "张小花",
    "史上第一混乱": "张小花",
    "三风": "三风11",
    "三风11": "三风11",
    "sanfeng": "三风11",
    "神级选择": "三风11",
    "御兽": "三风11",
    "南江悍匪": "三风11",
    "江南": "江南",
    "jiangnan": "江南",
    "龙族": "江南",
    "柳岸": "柳岸花又明",
    "柳岸花又明": "柳岸花又明",
    "liuan": "柳岸花又明",
    "liuanhuayouming": "柳岸花又明",
    "我真没想重生啊": "柳岸花又明",
    "重生": "柳岸花又明",
    "陈汉升": "柳岸花又明",
}

# 原著成书于 PC/实体端段均偏厚的作者，在番茄竖屏模式下的推荐段均上限
TOMATO_PARA_ADAPT = {
    "佛前献花": (28, 35),
    "张小花": (24, 32),
    "狐尾的笔": (28, 34),
    "江南": (24, 34),
}


def configure_utf8_io() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def resolve_author(name: str) -> str | None:
    key = name.strip()
    if key in AUTHORS:
        return key
    low = key.lower()
    if low in AUTHOR_ALIASES:
        return AUTHOR_ALIASES[low]
    for full in AUTHORS:
        if key in full:
            return full
    return None


def resolve_authors_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for part in re.split(r"[,，+/|、]+", raw):
        part = part.strip()
        if not part:
            continue
        full = resolve_author(part)
        if full is None:
            raise ValueError(part)
        if full not in out:
            out.append(full)
    return out


def group_mean(grp: list[dict]) -> dict:
    mean = lambda fn: round(statistics.mean(fn(x) for x in grp), 1)
    return {
        "count": len(grp),
        "ch_median_words": int(mean(lambda x: x["ch_median_words"])),
        "avg_para_words": mean(lambda x: x["avg_para_words"]),
        "short_para_le40_pct": mean(lambda x: x["short_para_le40_pct"]),
        "long_para_gt200_pct": mean(lambda x: x["long_para_gt200_pct"]),
        "avg_sent_words": mean(lambda x: x["avg_sent_words"]),
        "dialogue_char_pct": mean(lambda x: x["dialogue_char_pct"]),
        "end_short_punch_pct": mean(lambda x: x["hook_stats"].get("end_short_punch_pct", 0)),
        "end_dialogue_pct": mean(lambda x: x["hook_stats"].get("end_dialogue_pct", 0)),
        "exclam": mean(lambda x: x["per_10k"]["exclam"]),
        "quest": mean(lambda x: x["per_10k"]["quest"]),
        "ellipsis": mean(lambda x: x["per_10k"]["ellipsis"]),
        "em_dash": mean(lambda x: x["per_10k"]["em_dash"]),
        "direct_inner": mean(lambda x: x["per_10k"]["direct_inner"]),
        "bushi_ershi": mean(lambda x: x["per_10k"]["bushi_ershi"]),
        "buyoude": mean(lambda x: x["per_10k"]["buyoude"]),
        "yisi_combo": mean(lambda x: x["per_10k"]["yisi_combo"]),
    }


def measure_draft(draft_path: Path) -> dict:
    raw = read_text_auto(draft_path)
    body = strip_non_prose(raw)
    cjk_n = max(1, len(CJK_RE.findall(body)))
    paras = extract_paragraphs(body)
    para_pure_lens = [count_segment_words(p) for p in paras if count_segment_words(p) > 0]
    para_cjk_lens = [len(CJK_RE.findall(p)) for p in paras if len(CJK_RE.findall(p)) > 0]
    sents = [s.strip() for s in SENT_SPLIT_RE.split(body) if len(CJK_RE.findall(s)) >= 2]
    sent_lens = [len(CJK_RE.findall(s)) for s in sents]
    quote_chars = sum(len(CJK_RE.findall(m.group(0))) for m in QUOTE_RE.finditer(body))
    last_para = paras[-1] if paras else ""

    res = {
        "cjk_words": cjk_n,
        "pure_words": sum(para_pure_lens),
        "para_count": len(para_pure_lens),
        "avg_para_words": round(statistics.mean(para_cjk_lens), 1) if para_cjk_lens else 0,
        "short_para_le40_pct": round(sum(1 for x in para_cjk_lens if x <= 40) / max(1, len(para_cjk_lens)) * 100, 1),
        "long_para_gt200_pct": round(sum(1 for x in para_pure_lens if x > 200) / max(1, len(para_pure_lens)) * 100, 1),
        "avg_sent_words": round(statistics.mean(sent_lens), 1) if sent_lens else 0,
        "dialogue_char_pct": round(quote_chars / cjk_n * 100, 1),
        "last_para_words": count_segment_words(last_para),
        "last_para_is_dialogue": bool(re.search(r'[”」"]$', last_para)),
    }
    for k, pat in STYLE_MARKERS.items():
        res[k] = round(len(pat.findall(body)) / (cjk_n / 10000), 1)
    return res


def evaluate_deviations(
    draft: dict,
    bench: dict,
    author_name: str | None = None,
    platform: str = "tomato",
) -> list[str]:
    """给出可落地的风格与竖屏排版显著偏差提醒（避免过度吹毛求疵）。"""
    warnings: list[str] = []

    if platform == "tomato":
        if draft["long_para_gt200_pct"] > 0:
            warnings.append(f"存在 >200 字文字墙（占比 {draft['long_para_gt200_pct']}%），番茄竖屏要求 0%")

        if author_name in TOMATO_PARA_ADAPT:
            low, high = TOMATO_PARA_ADAPT[author_name]
            if draft["avg_para_words"] > high + 8:
                warnings.append(
                    f"均段 {draft['avg_para_words']} 字偏厚（{author_name}原著段均 {bench['avg_para_words']} 字，"
                    f"番茄移植建议压至 {low}–{high} 字）"
                )
        elif draft["avg_para_words"] > max(45.0, bench["avg_para_words"] * 1.6):
            warnings.append(
                f"均段 {draft['avg_para_words']} 字显著高于目标标杆（{bench['avg_para_words']} 字），建议拆短段落增强竖屏呼吸感"
            )

        if draft["last_para_words"] > 45:
            warnings.append(
                f"章末最后一段长达 {draft['last_para_words']} 字，偏离短句卡点节奏（头部超半数章节末段 ≤25 字）"
            )

    if author_name == "佛前献花":
        if draft["exclam"] > 12.0:
            warnings.append(f"感叹号密度 {draft['exclam']}/万字 过高（佛前献花极冷白描标杆仅 {bench['exclam']}/万字）")
        if draft["em_dash"] > 2.0:
            warnings.append(f"破折号密度 {draft['em_dash']}/万字 偏高（佛前献花标杆为 0.0）")
    elif author_name == "会说话的肘子":
        if draft["em_dash"] > 5.0:
            warnings.append(f"破折号密度 {draft['em_dash']}/万字 偏高（肘子前 3 部为 0.0、全集均值 0.5）")
    elif author_name == "杀虫队队员":
        if draft["avg_sent_words"] > 30.0:
            warnings.append(f"均句 {draft['avg_sent_words']} 字偏长（杀虫队极短句标杆为 {bench['avg_sent_words']} 字）")
        if draft["quest"] < 20.0:
            warnings.append(f"问号密度 {draft['quest']}/万字 偏低（杀虫队悬疑反问标杆高达 {bench['quest']}/万字）")
    elif author_name == "三风11":
        if draft["avg_para_words"] > 30.0:
            warnings.append(f"均段 {draft['avg_para_words']} 字偏厚（三风11极脆短段标杆仅 {bench['avg_para_words']} 字）")
    elif author_name == "三九音域":
        if draft["ellipsis"] < 15.0:
            warnings.append(f"省略号停顿密度 {draft['ellipsis']}/万字 偏低（三九剧场蓄势标杆为 {bench['ellipsis']}/万字）")
        if draft["avg_para_words"] > 42.0:
            warnings.append(f"均段 {draft['avg_para_words']} 字偏厚（三九竖屏燃向标杆为 {bench['avg_para_words']} 字）")
    elif author_name == "卖报小郎君":
        if draft["direct_inner"] < 2.0:
            warnings.append(f"口语直写内心/吐槽密度 {draft['direct_inner']}/万字 偏低（卖报招牌吐槽标杆为 {bench['direct_inner']}/万字）")
        if draft["em_dash"] > 10.0:
            warnings.append(f"破折号密度 {draft['em_dash']}/万字 偏高（卖报标杆仅 {bench['em_dash']}/万字）")
    elif author_name == "爱潜水的乌贼":
        if draft["exclam"] > 65.0:
            warnings.append(f"感叹号密度 {draft['exclam']}/万字 偏高，易破坏克制英式冷讽气质（乌贼标杆仅 {bench['exclam']}/万字）")
        if draft["em_dash"] > 12.0:
            warnings.append(f"破折号密度 {draft['em_dash']}/万字 偏高（乌贼标杆仅 {bench['em_dash']}/万字）")
    elif author_name == "狐尾的笔":
        if draft["em_dash"] > 8.0:
            warnings.append(f"破折号密度 {draft['em_dash']}/万字 偏高（狐尾直拍感官标杆仅 {bench['em_dash']}/万字）")
        if draft["ellipsis"] > 55.0:
            warnings.append(f"省略号密度 {draft['ellipsis']}/万字 偏高，易削弱生猛冲击感（狐尾标杆仅 {bench['ellipsis']}/万字）")
    elif author_name == "张小花":
        if draft["exclam"] > 60.0:
            warnings.append(f"感叹号密度 {draft['exclam']}/万字 过高，会冲淡冷面脱口秀质感（张小花标杆仅 {bench['exclam']}/万字）")
        if draft["dialogue_char_pct"] < 12.0:
            warnings.append(f"对话占比 {draft['dialogue_char_pct']}% 偏低（张小花抖包袱对话标杆为 {bench['dialogue_char_pct']}%）")

    return warnings


def print_comparison(
    dp: Path,
    label_name: str,
    bench: dict,
    author_name: str | None = None,
    platform: str = "tomato",
) -> list[str]:
    draft = measure_draft(dp)
    para_bench_display = f"{bench['avg_para_words']} 字"
    if platform == "tomato" and author_name in TOMATO_PARA_ADAPT:
        low, high = TOMATO_PARA_ADAPT[author_name]
        para_bench_display = f"{low}–{high} 字（番茄移植；原著 {bench['avg_para_words']} 字）"

    print(f"=== 草稿文风指纹体检：{dp.name} vs [{label_name}] ({bench['count']}本真实均值 | 平台:{platform}) ===")
    print(
        f"正文字数: {draft['pure_words']} 纯字（汉字 {draft['cjk_words']}，基准章中位 {bench['ch_median_words']} 汉字）"
        f" | 段落数: {draft['para_count']}"
    )
    rows = [
        ("均段字数", f"{draft['avg_para_words']} 字", para_bench_display),
        ("短段(≤40字)占比", f"{draft['short_para_le40_pct']}%", f"{bench['short_para_le40_pct']}%"),
        ("文字墙(>200字)", f"{draft['long_para_gt200_pct']}%", "0.0%（番茄红线）" if platform == "tomato" else f"{bench['long_para_gt200_pct']}%"),
        ("均句长度", f"{draft['avg_sent_words']} 字", f"{bench['avg_sent_words']} 字"),
        ("对话字数占比", f"{draft['dialogue_char_pct']}%", f"{bench['dialogue_char_pct']}%"),
        ("感叹号 / 万字", f"{draft['exclam']}", f"{bench['exclam']}"),
        ("问号 / 万字", f"{draft['quest']}", f"{bench['quest']}"),
        ("省略号 / 万字", f"{draft['ellipsis']}", f"{bench['ellipsis']}"),
        ("破折号 / 万字", f"{draft['em_dash']}", f"{bench['em_dash']}"),
        ("口语直写内心 / 万字", f"{draft['direct_inner']}", f"{bench['direct_inner']}"),
        ("不是而是 / 万字", f"{draft['bushi_ershi']}", f"{bench['bushi_ershi']}"),
        ("不由得 / 万字", f"{draft['buyoude']}", f"{bench['buyoude']}"),
        ("一丝套话 / 万字", f"{draft['yisi_combo']}", f"{bench['yisi_combo']}"),
    ]
    for label, dv, bv in rows:
        print(f"  - {label:<16}: 草稿 {dv:<10} | 标杆 {bv}")
    print(
        f"  - 末段钩子形态     : 末段 {draft['last_para_words']} 字"
        f"({'对话收尾' if draft['last_para_is_dialogue'] else '叙述收尾'}) "
        f"| 标杆短句收尾占比 {bench['end_short_punch_pct']}%, 对话收尾占比 {bench['end_dialogue_pct']}%"
    )

    warnings = evaluate_deviations(draft, bench, author_name=author_name, platform=platform)
    if warnings:
        print("  [STYLE WARN] 检测到明显风格/节奏偏离:")
        for w in warnings:
            print(f"    * {w}")
    else:
        print("  [STYLE OK] 关键文风与竖屏节奏指标均落在合理区间。")
    return warnings


def query_asset_library(
    assets_path: Path,
    categories_raw: str | None = None,
    tags_raw: str | None = None,
    scene_raw: str | None = None,
    authors_raw: str | None = None,
    limit: int = 6,
    as_json: bool = False,
) -> int:
    if not assets_path.exists():
        print(f"[ERROR] 资产索引文件不存在: {assets_path}", file=sys.stderr)
        return 2

    items = json.loads(assets_path.read_text(encoding="utf-8"))

    cat_filter: set[str] = set()
    if categories_raw:
        for part in re.split(r"[,，+/|、]+", categories_raw):
            p = part.strip().lower()
            if not p:
                continue
            mapped = CATEGORY_ALIASES.get(p)
            if not mapped:
                print(f"[ERROR] 未知资产分类: {part}，可选: hook/钩子, gag/梗, dialogue/对话, engine/引擎, style/文风", file=sys.stderr)
                return 2
            cat_filter.add(mapped)

    author_filter: list[str] = []
    if authors_raw:
        try:
            author_filter = resolve_authors_list(authors_raw)
        except ValueError as exc:
            print(f"[ERROR] 未知作者: {exc}，可选: {', '.join(AUTHORS.keys())}", file=sys.stderr)
            return 2

    tag_kws = [t.strip().lower() for t in re.split(r"[,，+/|、]+", tags_raw or "") if t.strip()]
    scene_kws = [s.strip().lower() for s in re.split(r"[,，+/|、]+", scene_raw or "") if s.strip()]

    # 若未指定任何筛选条件，输出轻量总览（分类统计 + 高频标签）
    if not cat_filter and not author_filter and not tag_kws and not scene_kws:
        cat_counts: dict[str, int] = {}
        tag_counts: dict[str, int] = {}
        for it in items:
            c = it["category"]
            cat_counts[c] = cat_counts.get(c, 0) + 1
            for tg in it.get("tags", []):
                tag_counts[tg] = tag_counts.get(tg, 0) + 1
        top_tags = [k for k, _ in sorted(tag_counts.items(), key=lambda x: (-x[1], x[0]))[:20]]
        if as_json:
            print(json.dumps({"total": len(items), "categories": cat_counts, "top_tags": top_tags}, ensure_ascii=False, indent=2))
            return 0
        print(f"=== ChapterFlow 跨作者轻量化资产索引（共 {len(items)} 条，覆盖 11 位大神） ===")
        for ck, clabel in CATEGORY_LABELS.items():
            print(f"  - {ck:<8} ({clabel}): {cat_counts.get(ck, 0)} 条")
        print(f"  高频标签: {', '.join(top_tags)}")
        print("  用法示例: --assets --tag 吐槽,反转 --limit 5 | --assets --author 江南,柳岸花又明,肘子 --category hook,gag")
        return 0

    scored: list[tuple[int, dict]] = []
    for it in items:
        if cat_filter and it["category"] not in cat_filter:
            continue
        if author_filter and it["author"] not in author_filter:
            continue

        tags_l = [t.lower() for t in it.get("tags", [])]
        scenes_l = [s.lower() for s in it.get("scenes", [])]
        title_l = it["title"].lower()
        mech_l = it["mechanic"].lower()

        score = 1
        if tag_kws:
            hit = 0
            for kw in tag_kws:
                if kw in tags_l:
                    hit += 6
                elif any(kw in t for t in tags_l):
                    hit += 4
                elif kw in title_l or any(kw in sc for sc in scenes_l):
                    hit += 3
                elif kw in mech_l:
                    hit += 2
            if hit == 0:
                continue
            score += hit

        if scene_kws:
            s_hit = 0
            for kw in scene_kws:
                if any(kw in sc for sc in scenes_l):
                    s_hit += 6
                elif any(kw in t for t in tags_l) or kw in title_l or kw in mech_l:
                    s_hit += 2
            if s_hit == 0:
                continue
            score += s_hit

        scored.append((score, it))

    # 多作者或跨标签组合时尽量按作者轮换多样化排序，避免同一作者刷屏
    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    picked: list[dict] = []
    if len(scored) > limit and not author_filter:
        used_authors: dict[str, int] = {}
        remaining = list(scored)
        while remaining and len(picked) < limit:
            remaining.sort(key=lambda x: (used_authors.get(x[1]["author"], 0), -x[0], x[1]["id"]))
            _, best = remaining.pop(0)
            picked.append(best)
            used_authors[best["author"]] = used_authors.get(best["author"], 0) + 1
    else:
        picked = [it for _, it in scored[: max(1, limit)]]

    if as_json:
        print(json.dumps({"matched": len(scored), "returned": len(picked), "assets": picked}, ensure_ascii=False, indent=2))
        return 0

    if not picked:
        print("未命中匹配的跨作者资产，建议放宽 --tag / --scene 或先运行 --assets 查看可用标签。")
        return 0

    print(f"=== 轻量化资产切片（命中 {len(scored)} 条，精选展示 {len(picked)} 条） ===")
    for it in picked:
        clabel = CATEGORY_LABELS.get(it["category"], it["category"])
        tags_str = "/".join(it.get("tags", [])[:4])
        print(f"- [{it['id']} · {clabel} · {it['author']}] **{it['title']}**（{tags_str}）")
        print(f"  招式：{it['mechanic']}")
        print(f"  避坑：{it['caution']}")
    return 0


def main() -> int:
    configure_utf8_io()
    parser = argparse.ArgumentParser(description="56 部真实长篇（1.63 亿字）文风指纹查询、跨作者资产切片与草稿体检工具 (v4)")
    parser.add_argument("--data", default=str(DEFAULT_DATA), help="实测指标 JSON 路径")
    parser.add_argument("--assets", action="store_true", help="启用轻量化跨作者梗/钩子/对话/引擎资产切片检索（免全量读多份作者文档）")
    parser.add_argument("--category", default=None, help="配合 --assets：筛选分类（hook/钩子, gag/梗, dialogue/对话, engine/引擎, style/文风，支持逗号分隔）")
    parser.add_argument("--tag", default=None, help="配合 --assets：按标签/关键词筛选（如 吐槽,反转,修罗场,阳谋，支持逗号分隔）")
    parser.add_argument("--scene", default=None, help="配合 --assets：按当前场景配招（如 章末卡点,密室对质,饭局谈判,日常互怼）")
    parser.add_argument("--limit", type=int, default=6, help="配合 --assets：最多返回条数（默认 6，防撑爆上下文）")
    parser.add_argument("--json", action="store_true", help="配合 --assets：以 JSON 格式输出切片")
    parser.add_argument("--group", default=None, help="赛道分组（如：番茄巅峰王牌、末世收集开荒、赛博科幻专线、悬疑克系规则）")
    parser.add_argument("--author", default=None, help="大神作者（支持逗号分隔多作者：肘子/三九/卖报/乌贼/狐尾/杀虫队/佛前献花/张小花/三风11/江南/柳岸花又明）")
    parser.add_argument("--book", default=None, help="按书名关键词查询单本实测指纹")
    parser.add_argument("--compare", default=None, help="输入章节草稿路径，与赛道或指定作者实测均值横向体检对比")
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato", help="发布平台（默认 tomato，用于校准 PC 原著作者的竖屏移植段长）")
    parser.add_argument("--strict", action="store_true", help="严格模式：存在明显风格/排版偏离时返回非零退出码")
    args = parser.parse_args()

    if args.assets or args.category or args.tag or args.scene:
        return query_asset_library(
            assets_path=DEFAULT_ASSETS,
            categories_raw=args.category,
            tags_raw=args.tag,
            scene_raw=args.scene,
            authors_raw=args.author,
            limit=max(1, args.limit),
            as_json=args.json,
        )

    data_path = Path(args.data)
    if not data_path.exists():
        print(f"[ERROR] 实测数据文件不存在: {data_path}", file=sys.stderr)
        return 2

    books = json.loads(data_path.read_text(encoding="utf-8"))
    by_title = {b["title"]: b for b in books}

    if args.compare:
        dp = Path(args.compare)
        if not dp.exists():
            print(f"[ERROR] 草稿文件不存在: {dp}", file=sys.stderr)
            return 2
        if args.author:
            try:
                author_list = resolve_authors_list(args.author)
            except ValueError as exc:
                print(f"[ERROR] 未知作者: {exc}，可选: {', '.join(AUTHORS.keys())}", file=sys.stderr)
                return 2
            merged_titles = [t for a in author_list for t in AUTHORS[a] if t in by_title]
            bench = group_mean([by_title[t] for t in dict.fromkeys(merged_titles)])
            single_a = author_list[0] if len(author_list) == 1 else None
            label = f"作者:{'+'.join(author_list)}"
            warnings = print_comparison(dp, label, bench, author_name=single_a, platform=args.platform)
            return 1 if (args.strict and warnings) else 0
        gname = args.group or "番茄巅峰王牌"
        if gname not in GROUPS:
            print(f"[ERROR] 未知分组: {gname}，可选: {', '.join(GROUPS.keys())}", file=sys.stderr)
            return 2
        bench = group_mean([by_title[t] for t in GROUPS[gname] if t in by_title])
        warnings = print_comparison(dp, gname, bench, author_name=None, platform=args.platform)
        return 1 if (args.strict and warnings) else 0

    if args.author:
        try:
            author_list = resolve_authors_list(args.author)
        except ValueError as exc:
            print(f"[ERROR] 未知作者: {exc}，可选: {', '.join(AUTHORS.keys())}", file=sys.stderr)
            return 2
        merged_titles = [t for a in author_list for t in AUTHORS[a] if t in by_title]
        grp = [by_title[t] for t in dict.fromkeys(merged_titles)]
        m = group_mean(grp)
        display_names = " + ".join(author_list)
        print(f"=== 大神作者实测指纹：{display_names}（{m['count']}部实测均值） ===")
        print(
            f"  均章中位:{m['ch_median_words']}字 | 段均:{m['avg_para_words']}字(短段:{m['short_para_le40_pct']}%) | "
            f"句均:{m['avg_sent_words']}字 | 对话:{m['dialogue_char_pct']}% | 内心/万字:{m['direct_inner']}\n"
            f"  标点/万字: ！={m['exclam']}  ？={m['quest']}  ……={m['ellipsis']}  ——={m['em_dash']}\n"
            f"  章末钩子: 短句(≤25字)={m['end_short_punch_pct']}% | 对话收尾={m['end_dialogue_pct']}%"
        )
        for a in author_list:
            if a in TOMATO_PARA_ADAPT:
                low, high = TOMATO_PARA_ADAPT[a]
                print(f"  番茄竖屏移植建议({a}): 压短均段至 {low}–{high} 字，文字墙严格 0%")
        print("  包含作品明细:")
        for r in grp:
            p = r["per_10k"]
            print(
                f"    《{r['title']}》 {r['total_cjk_chars']//10000}万字 | 章中位:{r['ch_median_words']} | "
                f"段均:{r['avg_para_words']} | 对话:{r['dialogue_char_pct']}% | ！={p['exclam']} ？={p['quest']} ……={p['ellipsis']} ——={p['em_dash']}"
            )
        return 0

    if args.book:
        kw = args.book.strip()
        hits = [b for b in books if kw in b["title"]]
        if not hits:
            print(f"未找到包含 [{kw}] 的书籍。")
            return 1
        for r in hits:
            p = r["per_10k"]
            h = r["hook_stats"]
            print(
                f"《{r['title']}》 总字:{r['total_cjk_chars']//10000}万 | 章数:{r['chapter_count']} | 章中位:{r['ch_median_words']}字\n"
                f"  段均:{r['avg_para_words']}字 (短段≤40字:{r['short_para_le40_pct']}%, >200字:{r['long_para_gt200_pct']}%) | 句均:{r['avg_sent_words']}字\n"
                f"  对话:{r['dialogue_char_pct']}% | 3+轮连续对话/万字:{r['dial_runs_3plus_per_10k']} | 直写内心/万字:{p['direct_inner']}\n"
                f"  标点/万字: ！={p['exclam']}  ？={p['quest']}  ……={p['ellipsis']}  ——={p['em_dash']}\n"
                f"  章末钩子: 短句(≤25字)={h.get('end_short_punch_pct',0)}% | 对话收尾={h.get('end_dialogue_pct',0)}% | 问/叹={h.get('end_question_pct',0)}%/{h.get('end_exclam_pct',0)}%"
            )
        return 0

    if args.group:
        if args.group not in GROUPS:
            print(f"[ERROR] 未知分组: {args.group}，可选: {', '.join(GROUPS.keys())}", file=sys.stderr)
            return 2
        print(f"=== 分组明细：{args.group} ===")
        for t in sorted(GROUPS[args.group]):
            if t in by_title:
                r = by_title[t]
                h = r["hook_stats"]
                print(
                    f"  《{t}》 章中位:{r['ch_median_words']}字 | 段均:{r['avg_para_words']}字(短段:{r['short_para_le40_pct']}%) | "
                    f"句均:{r['avg_sent_words']}字 | 对话:{r['dialogue_char_pct']}% | 章末短句:{h.get('end_short_punch_pct',0)}% | "
                    f"！={r['per_10k']['exclam']} ——={r['per_10k']['em_dash']}"
                )
        return 0

    total_chars = sum(b["total_cjk_chars"] for b in books)
    total_chs = sum(b["chapter_count"] for b in books)
    print(f"=== {len(books)} 部真实长篇网文全量实测指纹总览（{total_chars:,} 汉字 / {total_chs:,} 章）===")
    print(f"-- {len(GROUPS)} 大赛道标杆 --")
    for gname, titles in GROUPS.items():
        m = group_mean([by_title[t] for t in titles if t in by_title])
        print(
            f"  [{gname} ({m['count']}本)] 章中位:{m['ch_median_words']}字 | 段均:{m['avg_para_words']}字(短段:{m['short_para_le40_pct']}%) | "
            f"句均:{m['avg_sent_words']}字 | 对话:{m['dialogue_char_pct']}% | 章末短句:{m['end_short_punch_pct']}%"
        )
    print(f"-- {len(AUTHORS)} 位大神作者风味标杆 --")
    for aname, titles in AUTHORS.items():
        m = group_mean([by_title[t] for t in titles if t in by_title])
        print(
            f"  [{aname} ({m['count']}本)] 段均:{m['avg_para_words']}字 | 句均:{m['avg_sent_words']}字 | 对话:{m['dialogue_char_pct']}% | "
            f"内心:{m['direct_inner']} | ！={m['exclam']} ？={m['quest']} ……={m['ellipsis']} ——={m['em_dash']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
