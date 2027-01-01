"""Entity registry governance, drift detection, candidate extraction, and collision checks."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .encoding import read_text_strict

COMMON_SURNAMES = set(
    "王李张刘陈杨黄赵周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
)

# Stopwords / common non-entity bigrams/trigrams that look like surname+chars or titles.
NAME_STOPWORDS = {
    "因为", "所以", "但是", "然后", "不过", "只是", "已经", "没有", "自己", "他们", "我们", "你们",
    "那个", "这个", "什么", "怎么", "为什么", "如果", "虽然", "还是", "或者", "突然", "立刻",
    "时候", "地方", "东西", "问题", "办法", "样子", "声音", "眼神", "手里", "脸上", "心里",
    "门口", "桌子上", "屋里", "外面", "里面", "前面", "后面", "上面", "下面", "一边", "一下",
    "一个人", "两个人", "三个人", "所有人", "值班员", "卖饼老太", "巡检员", "保安", "服务员",
    "周日", "周一", "周二", "周三", "周四", "周五", "周六", "高阶", "高度", "高原", "陈旧",
    "白色", "白纸", "白天", "黑色", "黄色", "红色", "金光", "金额", "金色", "方才", "方向",
    "方式", "方法", "正好", "正常", "正是", "当然", "当时", "当年", "马上", "林子", "石头",
    "时间", "时候", "时刻", "陆地", "海洋", "江边", "河边", "山坡", "高楼", "高墙",
    "万一", "万分", "千万", "孔洞", "田地", "叶子", "程度", "余光", "杜绝", "严密", "严谨",
    "潘多拉", "谢意", "感谢", "许久", "也许", "许可", "历史", "史诗", "段子", "段落",
    "张开", "张嘴", "黄昏", "郭外", "何况", "如何", "何时", "何处", "吕布", "罗列", "罗盘",
    "胡说", "胡乱", "朱红", "杨树", "柳树", "唐突", "宋代", "宋朝", "韩风", "曹魏", "曾几何时",
    "田野", "董理", "蒋介石", "于此", "于是", "程控", "苏醒", "魏晋", "任凭", "任何", "任务",
    "沉默", "沉重", "沉声", "卢布", "姜汁", "崔促", "钟声", "钟表", "谭笑", "范例", "范围",
    "石块", "夏末", "夏日", "夏天", "方块", "方阵", "方便", "熊熊", "邱壑", "江面", "尹始",
    "雷声", "雷霆", "侯爵", "龙头", "龙鳞", "黎明", "贺喜", "顾及", "顾问", "毛病", "毛发",
    "万象", "严厉", "武力", "武器", "戴着", "莫名", "莫非", "向着", "向上", "向下", "汤勺",
    "赵旧", "王座", "李子", "张力", "张灯", "张望", "刘海", "陈列", "陈述", "周遭", "周身",
    "周围", "周期", "吴语", "徐徐", "孙子", "高声", "高低", "林立", "森林", "金子", "金属",
    "钱袋", "钱币", "顾不", "顾着", "严禁", "严重", "严寒", "严实", "林荫", "马路", "立刻",
    "马上", "韩冷", "余温", "余音", "余热", "余力", "范式", "方才", "方向", "张开", "王牌",
    "白光", "白雾", "白衣", "白大衣", "黑衣", "黄灯", "金山", "石门", "石阶", "高处", "高处",
    "林木", "叶尖", "叶子", "程控", "苏打", "温热", "温水", "冷笑", "冷风",
}

ROLE_TITLE_SUFFIXES = (
    "主管", "队长", "教授", "博士", "局长", "司长", "处长", "署长", "站长", "主任", "院长",
    "老太", "老汉", "老头", "老板", "师傅", "医生", "大夫", "掌柜", "经理", "顾问", "特派员",
)

ORG_OR_PLACE_RE = re.compile(
    r"([\u4e00-\u9fff]{2,7}(?:局|司|署|部|院|所|盟|帮|派|宗|阁|殿|坊|站|城|港|堡|基地|中心|集团|公司|财团|协会|学院|医院|实验室|中继站|排污井))"
)
QUOTED_TERM_RE = re.compile(r"[“「《【]([\u4e00-\u9fffA-Za-z0-9·]{2,10})[”」》】]")
SPEAKER_NAME_RE = re.compile(r"(?:^|[。！？\n”」\"])\s*([\u4e00-\u9fff]{2,3})(?:说|问|答|笑|骂|道|喊|盯|递|抬头|低头|冷笑|咬牙|皱眉|转身|摆手|叹气|沉默|开口)")
TITLE_WITH_SURNAME_RE = re.compile(r"([王李张刘陈杨黄赵周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤](?:老[一二三四五六七八九十百]|二狗|麻子|三儿|四爷|五哥|六叔|七婆|姐|哥|爷|叔|姨|伯|工|师|总|长))")

# Minimal homophone/confusable normalization table for common Chinese surname/character collisions.
CONFUSABLE_CHAR_GROUPS = [
    "周洲舟州", "林琳临霖", "陈沉辰晨", "张章彰", "李里理礼", "王汪亡",
    "顾故固雇", "陆路露录", "夏下厦", "苏素速", "衍演掩眼", "知支枝织",
    "夏霞", "野也业夜", "铭明鸣名", "凌灵铃零", "青清轻倾", "寒韩函",
    "锋峰风封", "默墨莫", "夜叶业", "灰辉回", "铁帖", "核合何河",
    "晶精京", "熔融荣", "星兴腥", "穹穷", "序绪续", "源元原圆",
]
_CHAR_TO_GROUP: dict[str, str] = {}
for _idx, _grp in enumerate(CONFUSABLE_CHAR_GROUPS):
    for _ch in _grp:
        _CHAR_TO_GROUP[_ch] = f"#{_idx}"

# Default contamination list from v0.1 genre/author example files.
DEFAULT_EXAMPLE_POLLUTION_NAMES: frozenset[str] = frozenset({
    "周衍", "林知夏", "陈野", "顾舟", "陈书", "陈汉升",
    "楚子航", "恺撒", "芬格尔", "李火旺", "吕树", "许七安",
    "克莱恩", "杨间", "陈伶", "林七夜", "齐夏",
    "14号排污井", "404呼叫台", "尿素袋", "锈币",
})


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def confusable_signature(name: str) -> str:
    return "".join(_CHAR_TO_GROUP.get(ch, ch) for ch in name)


def load_registry(registry_path: Path) -> dict[str, Any]:
    data = json.loads(read_text_strict(registry_path))
    if not isinstance(data, dict) or "entities" not in data:
        raise ValueError("entity registry must be a JSON object with 'entities' list")
    return data


def _is_probable_person_name(cand: str) -> bool:
    if len(cand) < 2 or len(cand) > 3:
        return False
    if cand in NAME_STOPWORDS:
        return False
    if cand[0] in COMMON_SURNAMES:
        # Reject pronoun/function second chars common in prose verbs.
        if cand[1] in "的了是在有不也都要就着过说看去来把被让给从对到把向于而和及或":
            return False
        if len(cand) == 3 and cand[2] in "的了是在有不也都要就着过说看去来":
            return False
        return True
    if any(cand.endswith(suf) for suf in ("老三", "老二", "老大", "老四", "老五", "麻子", "二狗", "狗蛋")):
        return True
    return False


def extract_entity_candidates(
    text: str,
    known_names: set[str],
    approved_new_names: set[str],
    forbidden_variants: dict[str, str],
    pollution_names: set[str],
) -> list[dict[str, Any]]:
    """Extract candidate new proper nouns with heuristic confidence scores."""
    lines = text.splitlines()
    candidates: dict[str, dict[str, Any]] = {}

    def _add(name: str, kind: str, line_no: int, snippet: str, confidence: float) -> None:
        clean = name.strip()
        if len(clean) < 2 or len(clean) > 10:
            return
        if clean in NAME_STOPWORDS or clean in known_names or clean in approved_new_names:
            return
        if clean in forbidden_variants:
            return
        if clean in candidates:
            if confidence > candidates[clean]["confidence"]:
                candidates[clean]["confidence"] = confidence
                candidates[clean]["type_guess"] = kind
            return
        candidates[clean] = {
            "name": clean,
            "type_guess": kind,
            "first_line": line_no,
            "context": snippet[:70],
            "confidence": round(confidence, 2),
            "pollution_match": clean in pollution_names,
        }

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for m in SPEAKER_NAME_RE.finditer(stripped):
            nm = m.group(1)
            if _is_probable_person_name(nm):
                _add(nm, "character", idx, stripped, 0.82)
        for m in TITLE_WITH_SURNAME_RE.finditer(stripped):
            nm = m.group(1)
            if nm not in NAME_STOPWORDS and not nm.startswith(("一个", "这个", "那个", "什么", "有人", "没看", "还是", "但是")):
                _add(nm, "character", idx, stripped, 0.72)
        for m in ORG_OR_PLACE_RE.finditer(stripped):
            nm = m.group(1)
            # Trim leading common pronoun/verb/preposition glue.
            nm = re.sub(r"^(?:[他她它我你]?(?:在|去|到|从|向|回|进了|走进|走出|出了|来到|回到|穿过|站在|蹲在|离开|前往))", "", nm)
            nm = re.sub(r"^(?:在|去|到|从|向|回)", "", nm)
            if 3 <= len(nm) <= 8 and not any(sw in nm for sw in ("的时候", "什么地", "一个", "这个", "那个", "的", "了", "就", "也", "会", "但", "而", "是")):
                _add(nm, "org_or_location", idx, stripped, 0.60)
        for m in QUOTED_TERM_RE.finditer(stripped):
            nm = m.group(1)
            # Skip obvious dialogue sentences or pure UI prompts.
            if any(p in nm for p in ("，", "。", "？", "！", "：", " ", "的", "了", "吗", "吧", "啊", "呢")):
                continue
            if 3 <= len(nm) <= 8:
                _add(nm, "term_or_item", idx, stripped, 0.75)

    return sorted(candidates.values(), key=lambda x: (-x["confidence"], x["first_line"], x["name"]))


def check_name_collisions(names_to_check: list[str], reference_names: list[str], max_edit_dist: int = 1) -> list[dict[str, Any]]:
    collisions: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    ref_list = list(dict.fromkeys(reference_names))
    for nm in names_to_check:
        sig_n = confusable_signature(nm)
        for ref in ref_list:
            if nm == ref:
                continue
            pair = tuple(sorted((nm, ref)))
            if pair in seen_pairs:
                continue
            sig_r = confusable_signature(ref)
            dist = edit_distance(nm, ref)
            reason = ""
            if sig_n == sig_r and len(nm) >= 2:
                reason = "homophone_or_confusable"
            elif dist <= max_edit_dist and min(len(nm), len(ref)) >= 2:
                reason = f"edit_distance_{dist}"
            if reason:
                seen_pairs.add(pair)
                collisions.append({
                    "name": nm,
                    "conflicts_with": ref,
                    "reason": reason,
                    "edit_distance": dist,
                })
    return collisions


def audit_entities(
    text: str,
    *,
    registry: dict[str, Any] | None = None,
    approved_new_names: list[str] | None = None,
    max_new_named: int = 2,
    extra_pollution_names: list[str] | None = None,
    near_dup_distance: int = 1,
) -> dict[str, Any]:
    entities = (registry or {}).get("entities", [])
    known_names: set[str] = set()
    forbidden_variants: dict[str, str] = {}
    registry_canonical: list[str] = []

    for ent in entities:
        cname = str(ent.get("canonical_name") or "").strip()
        if not cname:
            continue
        known_names.add(cname)
        registry_canonical.append(cname)
        for alias in ent.get("aliases", []):
            if isinstance(alias, str) and alias.strip():
                known_names.add(alias.strip())
        for bad in ent.get("forbidden_variants", []):
            if isinstance(bad, str) and bad.strip():
                forbidden_variants[bad.strip()] = cname

    approved_set = {n.strip() for n in (approved_new_names or []) if n.strip()}
    pollution_set = set(DEFAULT_EXAMPLE_POLLUTION_NAMES)
    if registry and isinstance(registry.get("example_pollution_blocklist"), list):
        pollution_set.update(str(x).strip() for x in registry["example_pollution_blocklist"] if str(x).strip())
    if extra_pollution_names:
        pollution_set.update(x.strip() for x in extra_pollution_names if x.strip())
    # Explicitly registered canonical names in THIS book override default example blocklist.
    pollution_set -= known_names
    pollution_set -= approved_set

    lines = text.splitlines()
    drift_hits: list[dict[str, Any]] = []
    pollution_hits: list[dict[str, Any]] = []
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for bad, canonical in forbidden_variants.items():
            if bad in stripped:
                drift_hits.append({
                    "severity": "BLOCKING",
                    "rule": "entity_variant_drift",
                    "line": idx,
                    "found": bad,
                    "canonical": canonical,
                    "context": stripped[:70],
                })
        for pname in sorted(pollution_set):
            if pname and pname in stripped:
                pollution_hits.append({
                    "severity": "BLOCKING",
                    "rule": "example_name_pollution",
                    "line": idx,
                    "found": pname,
                    "context": stripped[:70],
                })

    # Detect unregistered candidates (heuristic with explicit confidence scores).
    unregistered_candidates = extract_entity_candidates(
        text,
        known_names=known_names,
        approved_new_names=approved_set,
        forbidden_variants=forbidden_variants,
        pollution_names=pollution_set,
    )
    high_conf_unreg = [c for c in unregistered_candidates if c["confidence"] >= 0.72]

    # Check collisions among registered canonical names + approved new + high-confidence candidates.
    check_pool = list(approved_set) + [c["name"] for c in high_conf_unreg]
    ref_pool = list(dict.fromkeys(registry_canonical + list(approved_set)))
    collisions = check_name_collisions(check_pool, ref_pool, max_edit_dist=near_dup_distance)
    # Also check collisions inside the existing registry itself.
    registry_collisions = check_name_collisions(registry_canonical, registry_canonical, max_edit_dist=near_dup_distance)

    new_entity_count = len(approved_set) + len(high_conf_unreg)
    budget_exceeded = new_entity_count > max_new_named

    blocking_count = len(drift_hits) + len(pollution_hits)
    review_count = len(high_conf_unreg) + len(collisions) + len(registry_collisions) + (1 if budget_exceeded else 0)
    status = "BLOCKED" if blocking_count > 0 else ("REVIEW_REQUIRED" if review_count > 0 else "PASS")

    return {
        "status": status,
        "note": "中文专名自动提取存在误报可能，候选均附置信度，阻断前须由 Continuity Auditor 或人工复核确认。",
        "registered_entity_count": len(registry_canonical),
        "approved_new_count": len(approved_set),
        "max_new_named_budget": max_new_named,
        "estimated_new_entity_count": new_entity_count,
        "budget_exceeded": budget_exceeded,
        "blocking_count": blocking_count,
        "review_required_count": review_count,
        "drift_hits": drift_hits,
        "pollution_hits": pollution_hits,
        "unregistered_candidates": unregistered_candidates,
        "collisions": collisions,
        "registry_collisions": registry_collisions,
    }


def format_entity_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 实体治理检查 | 已登记:{report['registered_entity_count']} | "
        f"估算本章新增:{report['estimated_new_entity_count']}/{report['max_new_named_budget']} | "
        f"阻断:{report['blocking_count']} | 复核项:{report['review_required_count']}",
        f"  说明: {report['note']}",
    ]
    for h in report["drift_hits"]:
        lines.append(f"  [BLOCKING] L{h['line']} 名称漂移: '{h['found']}' -> 应为 '{h['canonical']}'")
    for h in report["pollution_hits"]:
        lines.append(f"  [BLOCKING] L{h['line']} 示例污染名称: '{h['found']}' -> {h['context']}")
    if report["budget_exceeded"]:
        lines.append(
            f"  [REVIEW] 本章新增实体估算 {report['estimated_new_entity_count']} 个，超过预算 {report['max_new_named_budget']} 个"
        )
    for c in report["unregistered_candidates"][:10]:
        tag = "高置信" if c["confidence"] >= 0.72 else "中低置信"
        lines.append(f"  [CANDIDATE/{tag} {c['confidence']}] L{c['first_line']} {c['name']} ({c['type_guess']}) -> {c['context']}")
    for col in (report["collisions"] + report["registry_collisions"])[:8]:
        lines.append(f"  [COLLISION] '{col['name']}' vs '{col['conflicts_with']}' ({col['reason']})")
    return lines
