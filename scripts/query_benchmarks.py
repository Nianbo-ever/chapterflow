#!/usr/bin/env python3
"""ChapterFlow v0.2 benchmark fingerprint query & mechanism asset slicing tool.

Reconciles exact dataset counts dynamically from data/metrics_52_novels.json
(currently 60 entries / 179,512,438 CJK chars / 71,389 chapters) and reports:
  - sample_count, missing_count
  - equal_weight_median + IQR
  - char_weighted_mean
  - chapter_pooled_median (explicitly marked unavailable when per-chapter arrays are absent)
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from lib import exit_codes  # noqa: E402
from lib.config import DATA_DIR  # noqa: E402
from lib.encoding import configure_utf8_io, read_text_strict  # noqa: E402
from lib.metrics import (  # noqa: E402
    CJK_RE,
    QUOTE_RE,
    SENT_SPLIT_RE,
    aggregate_metric,
    count_segment_words,
    extract_paragraphs,
    strip_non_prose,
)
from lib.reporting import JsonFriendlyParser, emit_error, map_exception_to_exit_code  # noqa: E402

DEFAULT_DATA = DATA_DIR / "metrics_52_novels.json"
DEFAULT_ASSETS = DATA_DIR / "mechanism_assets.json"
LEGACY_ASSETS = DATA_DIR / "author_assets.json"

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
    "肘子": "会说话的肘子", "三九": "三九音域", "卖报": "卖报小郎君", "乌贼": "爱潜水的乌贼",
    "狐尾": "狐尾的笔", "杀虫队": "杀虫队队员", "佛前": "佛前献花", "小花": "张小花",
    "三风": "三风11", "柳岸": "柳岸花又明",
}

CATEGORY_ALIASES = {
    "hook": "hook", "钩子": "hook", "断章": "hook",
    "gag": "gag", "梗": "gag", "吐槽": "gag",
    "dialogue": "dialogue", "对话": "dialogue",
    "engine": "engine", "引擎": "engine",
    "style": "style", "文风": "style",
}


def resolve_authors_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    out: list[str] = []
    for part in re.split(r"[,，+/|、]+", raw):
        k = part.strip()
        if not k:
            continue
        full = k if k in AUTHORS else AUTHOR_ALIASES.get(k)
        if not full:
            for a in AUTHORS:
                if k in a:
                    full = a
                    break
        if not full:
            raise ValueError(f"unknown author: {k}")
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
    }


def measure_draft(draft_path: Path) -> dict:
    body = strip_non_prose(read_text_strict(draft_path))
    cjk_n = max(1, len(CJK_RE.findall(body)))
    paras = extract_paragraphs(body)
    para_pure = [count_segment_words(p) for p in paras if count_segment_words(p) > 0]
    para_cjk = [len(CJK_RE.findall(p)) for p in paras if len(CJK_RE.findall(p)) > 0]
    sents = [s.strip() for s in SENT_SPLIT_RE.split(body) if len(CJK_RE.findall(s)) >= 2]
    sent_lens = [len(CJK_RE.findall(s)) for s in sents]
    q_chars = sum(len(CJK_RE.findall(m.group(0))) for m in QUOTE_RE.finditer(body))
    res = {
        "cjk_words": cjk_n,
        "pure_words": sum(para_pure),
        "para_count": len(para_pure),
        "avg_para_words": round(statistics.mean(para_cjk), 1) if para_cjk else 0,
        "short_para_le40_pct": round(sum(1 for x in para_cjk if x <= 40) / max(1, len(para_cjk)) * 100, 1),
        "long_para_gt200_pct": round(sum(1 for x in para_pure if x > 200) / max(1, len(para_pure)) * 100, 1),
        "avg_sent_words": round(statistics.mean(sent_lens), 1) if sent_lens else 0,
        "dialogue_char_pct": round(q_chars / cjk_n * 100, 1),
        "last_para_words": count_segment_words(paras[-1]) if paras else 0,
    }
    for k, pat in STYLE_MARKERS.items():
        res[k] = round(len(pat.findall(body)) / (cjk_n / 10000), 1)
    return res


def main() -> int:
    configure_utf8_io()
    as_json = "--json" in sys.argv
    parser = JsonFriendlyParser(description="ChapterFlow v0.2.2 动态复算基准与机制切片查询")
    parser.add_argument("--data", default=str(DEFAULT_DATA))
    parser.add_argument("--assets", action="store_true")
    parser.add_argument("--legacy-assets", action="store_true", help="显式读取已归档/弃用的旧版 author_assets.json")
    parser.add_argument("--category", default=None)
    parser.add_argument("--tag", default=None)
    parser.add_argument("--scene", default=None)
    parser.add_argument("--group", default=None)
    parser.add_argument("--author", default=None)
    parser.add_argument("--compare", default=None)
    parser.add_argument("--platform", choices=["tomato", "qidian", "jjwxc"], default="tomato")
    parser.add_argument("--stats", action="store_true", help="输出等权中位数/IQR/字数加权均值汇总口径")
    parser.add_argument("--limit", type=int, default=6)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")

    try:
        args = parser.parse_args()
        as_json = args.json
        if args.assets or args.category or args.tag or args.scene:
            assets_file = LEGACY_ASSETS if args.legacy_assets else DEFAULT_ASSETS
            if args.legacy_assets and not assets_file.is_file():
                raise ValueError(
                    "legacy data/author_assets.json has been archived out of the loadable Skill package "
                    "(to local backup legacy-v01-examples-20270101); use default desensitized mechanism_assets.json"
                )
            items = json.loads(read_text_strict(assets_file))
            cat_set = {CATEGORY_ALIASES[x.strip().lower()] for x in (args.category or "").split(",") if x.strip() and x.strip().lower() in CATEGORY_ALIASES}
            tag_kws = [t.strip().lower() for t in (args.tag or "").split(",") if t.strip()]
            scene_kws = [s.strip().lower() for s in (args.scene or "").split(",") if s.strip()]
            auth_filter = resolve_authors_list(args.author) if args.author else []
            picked = []
            for it in items:
                if cat_set and it.get("category") not in cat_set:
                    continue
                if auth_filter and it.get("author") not in auth_filter:
                    continue
                hay_all = " ".join([
                    " ".join(it.get("tags", [])),
                    str(it.get("title", "")),
                    str(it.get("mechanic", "")),
                    str(it.get("when_to_use", "")),
                ]).lower()
                hay_s = " ".join(it.get("scenes", [])).lower() or hay_all
                if tag_kws and not any(k in hay_all for k in tag_kws):
                    continue
                if scene_kws and not any(k in hay_s for k in scene_kws):
                    continue
                picked.append(it)
            picked = picked[: max(1, args.limit)]
            if args.json:
                print(json.dumps({"source": assets_file.name, "returned": len(picked), "assets": picked}, ensure_ascii=False, indent=2))
            else:
                for it in picked:
                    print(f"- [{it['id']} · {it['category']}] {it['title']}: {it['mechanic']}")
            return exit_codes.OK

        books = json.loads(read_text_strict(Path(args.data)))
        by_title = {b["title"]: b for b in books}
        total_chars = sum(b["total_cjk_chars"] for b in books)
        total_chs = sum(b["chapter_count"] for b in books)

        if args.stats:
            summary = {
                "entry_count": len(books),
                "total_cjk_chars": total_chars,
                "total_chapters": total_chs,
                "metrics": {
                    k: aggregate_metric(books, lambda r, fld=k: r.get(fld))
                    for k in ("ch_median_words", "avg_para_words", "short_para_le40_pct", "long_para_gt200_pct", "avg_sent_words", "dialogue_char_pct")
                },
            }
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return exit_codes.OK

        if args.compare:
            dp = Path(args.compare)
            draft = measure_draft(dp)
            if args.author:
                alist = resolve_authors_list(args.author)
                titles = [t for a in alist for t in AUTHORS[a] if t in by_title]
                label = "+".join(alist)
            else:
                gname = args.group or "番茄巅峰王牌"
                if gname not in GROUPS:
                    raise ValueError(f"unknown group: {gname}")
                titles = [t for t in GROUPS[gname] if t in by_title]
                label = gname
            bench = group_mean([by_title[t] for t in dict.fromkeys(titles)])
            warnings: list[str] = []
            if args.platform == "tomato" and draft["long_para_gt200_pct"] > 0:
                warnings.append(f"存在 >200 字文字墙 ({draft['long_para_gt200_pct']}%)")
            if args.platform == "tomato" and draft["avg_para_words"] > max(48.0, bench["avg_para_words"] * 1.7):
                warnings.append(f"均段 {draft['avg_para_words']} 字显著偏厚（标杆 {bench['avg_para_words']} 字）")
            payload = {"target_label": label, "platform": args.platform, "draft": draft, "benchmark": bench, "warnings": warnings}
            if args.json:
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"=== 文风指纹对比: {dp.name} vs [{label}] ({bench['count']}条目 | 平台:{args.platform}) ===")
                print(f"  纯字:{draft['pure_words']} | 均段:{draft['avg_para_words']}(标杆{bench['avg_para_words']}) | 均句:{draft['avg_sent_words']}(标杆{bench['avg_sent_words']}) | 对话:{draft['dialogue_char_pct']}%")
                for w in warnings:
                    print(f"  [STYLE WARN] {w}")
            return exit_codes.CHECK_FAILED if (args.strict and warnings) else exit_codes.OK

        # Default overview with exact reconciled counts.
        overview = {
            "dataset_entries": len(books),
            "total_cjk_chars": total_chars,
            "total_chapters": total_chs,
            "groups": list(GROUPS.keys()),
            "author_count": len(AUTHORS),
            "note": "实时复算口径（详见 DATA.md）；节奏指纹仅作辅助参考，优先于逻辑与语言完整性之后。",
        }
        if args.json:
            print(json.dumps(overview, ensure_ascii=False, indent=2))
        else:
            print(f"=== ChapterFlow 数据基准实时总览：{len(books)} 条目 / {total_chars:,} 汉字 / {total_chs:,} 章 / {len(AUTHORS)} 位作者 ===")
            print(f"  说明: {overview['note']}")
        return exit_codes.OK
    except Exception as exc:
        code, msg = map_exception_to_exit_code(exc)
        return emit_error(code, msg, as_json=as_json)


if __name__ == "__main__":
    sys.exit(main())
