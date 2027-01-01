"""Entity registry governance, strict status validation, major-budget accounting,
compound surnames, title-style characters, and collision checks (v0.2.2).

Key fixes:
- Unknown entity `status` (anything outside approved/candidate/retired) triggers BLOCKING `unknown_entity_status`.
- `major` budget now counts BOTH unregistered major candidates AND pre-approved new major entities!
- Supports compound surnames (欧阳/上官/司马/诸葛/南宫/慕容/独孤/东方/端木/夏侯/尉迟/长孙/皇甫/令狐/宇文/司徒) and 4-char names.
- Prevents `顾长夜` -> `顾长` truncation AND prevents `沈砚` + `刚` -> `沈砚刚` adverb swallowing.
- Recognizes distinctive title-style characters (e.g. 黑袍管事/独眼掌柜/灰衣执事) without flagging generic disposable roles.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .config import flat_pollution_terms
from .encoding import read_text_strict

COMMON_SURNAMES = set(
    "王李张刘陈杨黄赵周吴徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
    "楚乔温裴纪傅霍凌燕柳舒宁穆阮池季景颜虞桑岳祁晏萧容孟庞邢葛苗"
)
COMPOUND_SURNAMES = (
    "欧阳", "上官", "司马", "诸葛", "端木", "南宫", "慕容", "独孤",
    "东方", "夏侯", "尉迟", "长孙", "皇甫", "令狐", "宇文", "司徒",
)
_SURNAME_CLASS = "".join(sorted(COMMON_SURNAMES))
_COMPOUND_ALT = "|".join(COMPOUND_SURNAMES)
VALID_STATUSES = frozenset({"approved", "candidate", "retired"})
TRAILING_ADVERB_STOP = frozenset("刚正还都只已曾仍便竟忽猛骤先又再也才就却")

NAME_STOPWORDS = frozenset({
    "因为", "所以", "但是", "然后", "不过", "只是", "已经", "没有", "自己", "他们", "我们", "你们",
    "那个", "这个", "什么", "怎么", "为什么", "如果", "虽然", "还是", "或者", "突然", "立刻",
    "时候", "地方", "东西", "问题", "办法", "样子", "声音", "眼神", "手里", "脸上", "心里",
    "门口", "桌子上", "屋里", "外面", "里面", "前面", "后面", "上面", "下面", "一边", "一下",
    "一个人", "两个人", "三个人", "所有人", "值班员", "卖饼老太", "巡检员", "保安", "服务员",
    "周日", "周一", "周二", "周三", "周四", "周五", "周六", "高阶", "高度", "高原", "陈旧",
    "白色", "白纸", "白天", "黑色", "黄色", "红色", "金光", "金额", "金色", "方才", "方向",
    "方式", "方法", "正好", "正常", "正是", "当然", "当时", "当年", "马上", "林子", "石头",
    "时间", "时刻", "陆地", "海洋", "江边", "河边", "山坡", "高楼", "高墙", "万一", "万分",
    "千万", "孔洞", "田地", "叶子", "程度", "余光", "杜绝", "严密", "严谨", "谢意", "感谢",
    "许久", "也许", "许可", "历史", "史诗", "段子", "段落", "张开", "张嘴", "黄昏", "郭外",
    "何况", "如何", "何时", "何处", "罗列", "罗盘", "胡说", "胡乱", "朱红", "杨树", "柳树",
    "唐突", "宋代", "宋朝", "韩风", "曹魏", "田野", "董理", "于此", "于是", "程控", "苏醒",
    "任凭", "任何", "任务", "沉默", "沉重", "沉声", "卢布", "姜汁", "钟声", "钟表", "范例",
    "范围", "石块", "夏末", "夏日", "夏天", "方块", "方阵", "方便", "熊熊", "江面", "雷声",
    "雷霆", "侯爵", "龙头", "龙鳞", "黎明", "贺喜", "顾及", "顾问", "毛病", "毛发", "严厉",
    "武力", "武器", "戴着", "莫名", "莫非", "向着", "向上", "向下", "汤勺", "王座", "李子",
    "张力", "张灯", "张望", "刘海", "陈列", "陈述", "周遭", "周身", "周围", "周期", "徐徐",
    "孙子", "高声", "高低", "林立", "森林", "金子", "金属", "钱袋", "钱币", "严禁", "严重",
    "严寒", "严实", "林荫", "马路", "余温", "余音", "余热", "余力", "范式", "王牌", "白光",
    "白雾", "白衣", "白大衣", "黑衣", "黄灯", "金山", "石门", "石阶", "高处", "林木", "叶尖",
    "苏打", "温热", "温水", "冷笑", "冷风", "大厅", "走廊", "办公室", "地下室", "卫生间",
    "工作台", "控制室", "值班台", "实验室", "中继站", "档案室", "大门", "房门", "铁门", "柜底",
    "机械表", "纸质底单", "签字板", "复印机", "旧铁柜", "电闸", "表盖", "指针", "系统", "规矩",
    "规定", "协议", "记录", "账本", "凭证", "权限", "工牌", "水压表", "总闸",
    "他没", "她没", "它没", "我没", "你没", "他先", "她先", "他蹲", "他抬", "他低", "他转",
    "他拿", "他看", "他伸", "他接", "他站", "他走", "他笑", "陈旧的", "周边的", "白天的",
    "高处的", "宋明远没有", "宋明远蹲", "白纸", "金块", "铁门", "路人", "柜员", "摊主", "司机",
})

_VERB_OR_ADV_AHEAD = (
    r"(?:说|问|答|笑|骂|道|喊|盯|看|听|递|拿|掏|推|拉|抓|放|蹲|站|坐|走|跑|进|出|抬|低|冷笑|冷声|咬牙|"
    r"皱眉|转身|摆手|叹气|沉默|开口|接过|放下|点|摇|压低|收起|拿出|翻|掀|把|将|被|没|不|也|又|先|才|就|却|"
    r"在|从|往|向|刚|正|还|都|只|已|曾|仍|便|竟|忽|猛|骤|缓缓|轻轻|悄悄|微微|冷冷|淡淡|暗暗|静静|突然|立刻|马上|猛地|忽然|骤然)"
)

# Compound surname + 1-2 given name chars (3-4 char names like 欧阳静岚 / 上官无尘 / 司马青)
COMPOUND_NAME_RE = re.compile(
    rf"(?:^|[。！？\n”」\"，,：:])\s*((?:{_COMPOUND_ALT})[\u4e00-\u9fff]{{1,2}})(?={_VERB_OR_ADV_AHEAD}|[，,。！？])"
)
# Single surname + 1-2 chars (lazy before genuine verb/2-char adverb, NOT bare given-name chars like 微/冷/静/轻!)
SPEAKER_OR_SUBJ_NAME_RE = re.compile(
    rf"(?:^|[。！？\n”」\"，,：:])\s*([{_SURNAME_CLASS}][\u4e00-\u9fff]{{1,2}}?)(?={_VERB_OR_ADV_AHEAD})"
)
# Title-style distinctive character designators (excluding disposable generic roles).
DISTINCTIVE_TITLE_CHAR_RE = re.compile(
    r"((?:黑袍|白发|灰衣|独眼|独臂|铁面|断指|盲眼|青面|红袖|残灯|冷面|无面|紫衣)(?:管事|掌柜|执事|医师|司理|镖头|账房|刀客|船夫|祭酒|导师|教头|书办|门客|看守))"
)
# Only match surname+role-title when NOT followed by another given-name character (prevents '顾长夜' -> '顾长'!).
TITLE_WITH_SURNAME_RE = re.compile(
    rf"([{_SURNAME_CLASS}](?:老[一二三四五六七八九十百]|二狗|麻子|三儿|四爷|五哥|六叔|七婆|姐|哥|爷|叔|姨|伯|工|师|总|长))(?![\u4e00-\u9fff]{_VERB_OR_ADV_AHEAD}|[\u4e00-\u9fff]的|[\u4e00-\u9fff])"
)
# Motion / transfer verb splitters separating subject character name from org/location/item object.
MOTION_VERB_SPLIT_RE = re.compile(
    r"([\u4e00-\u9fff]{2,4}?)(走进|走出|来到|回到|离开|前往|进入|踏入|赶往|走向|奔向|退回|躲进|闯入|穿过)([\u4e00-\u9fff]{2,9})"
)
# General Chinese org/place suffix regex:
# - '部' excludes locative/anatomical/part prefixes (底部/顶部/内部/背部/部分...)
# - '站' excludes verb/role continuations (站在/站务/站岗/站位...)
ORG_OR_PLACE_RE = re.compile(
    r"([\u4e00-\u9fff]{2,10}(?:局|司|署|(?<![底顶内外中上下前后侧左右里局全大少头脸面手脚腿腰背颈肩耳眼嘴咽喉肺胃脑根尾端边角胸腹])部(?!分|位|件|门|落|队|下|属|首|长)|院|所|盟|帮|派|宗|阁|殿|坊|站(?!在|起|住|着|稳|定|直|立|好|到|出|进|务|岗|位|姿|队|成|满|开|近|远|边|错|对)|城|港|堡|基地|中心|集团|公司|财团|协会|学院|医院|实验室|中继站|排污井|大厦|广场|工坊|大厅|总会|商会|码头|驿馆|地窖|矿井|旧塔|渡口|书局))"
)
ABILITY_OR_ITEM_RE = re.compile(
    r"([\u4e00-\u9fff]{2,6}(?:棱晶|熔核|核心|芯片|印记|协议|秘药|药剂|抑制剂|致幻剂|法阵|剑诀|功法|异能|词条|通行证|许可证|徽章|密钥|罗盘|护符|枪械|外骨骼|共振仪|扫描仪|令箭|骨牌|铜灯|算筹|玉简|阵盘|手札|匣子|铁牌))"
)
QUOTED_TERM_RE = re.compile(r"[“「《【]([\u4e00-\u9fffA-Za-z0-9·]{2,12})[”」》】]")

_VERBAL_OR_FUNC_TAIL = frozenset("的了着过在去到从向往回于由把将被给对用看听等查说笑走跑坐蹲站拿递放打开关来")
_POLLUTION_LEFT_BOUND = r"(?:^|[，。！？；：、“”「」『』（）()\s的在到从向往给把将和与及对跟说问笑看听见是有让叫喊找持用拿掏花买卖捡夺丢一两三几块枚个张道])"
_POLLUTION_RIGHT_BOUND = r"(?:$|[，。！？；：、“”「」『』（）()\s的了是在有和与说问笑答道喊盯看听递拿掏推拉抓放蹲站坐走跑进出抬低转身点头摇头冷笑咬牙皱眉沉默开口接过放下把将被没不也又先才就却正刚还都只已曾仍便竟忽猛骤地得们哥姐叔爷伯老总长师])"

NON_NAME_PARTICLES = set("的了是在有不也都要就着过说看去来把被让给从对到向于而和及或呢吗吧啊呀嘛啦咯将往跟")
CONFUSABLE_CHAR_GROUPS = [
    "周洲舟州", "林琳临霖", "陈沉辰晨", "张章彰", "李里理礼", "王汪亡",
    "顾故固雇", "陆路露录", "夏下厦", "苏素速", "衍演掩眼", "知支枝织",
    "霞夏", "野也业夜", "铭明鸣名", "凌灵铃零", "青清轻倾", "寒韩函",
    "锋峰风封", "默墨莫", "夜叶业", "灰辉回", "铁帖", "核合何河",
    "晶精京", "熔融荣", "星兴腥", "穹穷", "序绪续", "源元原圆",
]
_CHAR_TO_GROUP: dict[str, str] = {}
for _idx, _grp in enumerate(CONFUSABLE_CHAR_GROUPS):
    for _ch in _grp:
        _CHAR_TO_GROUP[_ch] = f"#{_idx}"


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
    if not isinstance(data, dict) or "entities" not in data or not isinstance(data["entities"], list):
        raise ValueError("entity registry must be a JSON object with an 'entities' list")
    return data


def _is_probable_person_name(cand: str) -> bool:
    if cand in NAME_STOPWORDS:
        return False
    if any(cand.startswith(cs) for cs in COMPOUND_SURNAMES):
        return 3 <= len(cand) <= 4 and not any(ch in NON_NAME_PARTICLES for ch in cand[2:])
    if len(cand) < 2 or len(cand) > 3:
        return False
    if cand[0] not in COMMON_SURNAMES:
        return any(cand.endswith(suf) for suf in ("老三", "老二", "老大", "老四", "老五", "麻子", "二狗", "狗蛋"))
    if any(ch in NON_NAME_PARTICLES for ch in cand[1:]):
        return False
    if len(cand) == 3 and cand[-1] in TRAILING_ADVERB_STOP:
        return False
    return True


def _collect_protected_spans(line: str, protected_names: set[str]) -> list[tuple[int, int, str]]:
    """Locate exact occurrences of registered/known entities so substrings/tails are never sliced."""
    spans: list[tuple[int, int, str]] = []
    for nm in sorted(protected_names, key=len, reverse=True):
        if len(nm) < 2 or nm not in line:
            continue
        start = 0
        while True:
            pos = line.find(nm, start)
            if pos < 0:
                break
            spans.append((pos, pos + len(nm), nm))
            start = pos + 1
    return spans


def _overlaps_protected_span(ms: int, me: int, spans: list[tuple[int, int, str]], *, allow_exact: bool = False) -> bool:
    for rs, re_end, _ in spans:
        if allow_exact and ms == rs and me == re_end:
            continue
        # Candidate strictly contained inside a registered name (e.g. '程知' inside '程知微')
        if rs <= ms and me <= re_end and (me - ms) < (re_end - rs):
            return True
        # Candidate tail bites into the start of a registered name (e.g. '准备等待站' biting '站务')
        if ms < rs < me < re_end:
            return True
    return False


def _matches_pollution_in_context(term: str, line: str, approved_spans: list[tuple[int, int, str]]) -> bool:
    """Require proper-noun/word boundary context for short (<=2 char) pollution terms;
    long (>=3 char) unique pollution terms match directly.
    """
    if not term or term not in line:
        return False
    if len(term) >= 3:
        return True
    pat = re.compile(rf"{_POLLUTION_LEFT_BOUND}({re.escape(term)}){_POLLUTION_RIGHT_BOUND}")
    for m in pat.finditer(line):
        ms, me = m.start(1), m.end(1)
        # Skip if strictly embedded inside a distinct longer approved entity (e.g. '白沙' inside '白沙糖铺').
        if any(rs <= ms and me <= re_end and (re_end - rs) > len(term) for rs, re_end, _ in approved_spans):
            continue
        return True
    return False


def _clean_phrase_prefix(nm: str) -> str:
    """Iteratively strip closed-class Chinese verbal, aspectual, directional, and coverbal prefixes."""
    prev = None
    cur = nm.strip()
    strip_re = re.compile(
        r"^(?:"
        r"[他她它我你]|"
        r"(?:准备|打算|试图|开始|继续|等待|正在|决定|立刻|随即|重新|刚刚|再次|顺便|专门|特意|偷偷|缓缓|慢慢|悄悄|轻轻)|"
        r"(?:蹲下来|站起来|坐下来|停下来|走进去|走出来|走过去|走过来|扑过去|冲上去|爬起来|弯下腰|转过身|回过头|低下头|抬起头)|"
        r"(?:当着|沿着|顺着|对着|向着|朝着|围着|靠着|跟着|带着|拿着|隔着|通过|为了|因为|所以|然后|不过|只是)|"
        r"(?:走进|走出|来到|回到|离开|前往|进入|踏入|经过|路过|穿过|翻过|跨过|跃过|走向|奔向|赶往|躲进|退回|冲进|闯入|逃出|退到|站到|蹲在|坐在|站在|躺在|趴在|跪在|停在|落在|挂在|藏在|待在|留在|住在|赶到|到达|抵达|去往|开往|飞往)|"
        r"(?:查看|检查|看见|看到|发现|盯着|看着|望向|看向|瞥向|扫向|听见|听到|寻到|找到|拿起|放下|掏出|取出|递出|亮出|收起|握着|抓着|攥着|拎着|抱着|捧着|摸着|打开|开启|关闭|激活|触发|动用|扣下|按住|推开|拉住|掀开|摸出|怀揣|藏着)|"
        r"(?:一|半|这|那)[个块张枚颗把套份只座所处]|(?:他的|她的|它的|我的|你的|旧的|新的|某种|某项|所谓)|"
        r"(?:刚|正|才|又|已|还|先|就|便|都|只|在|去|到|从|向|往|回|于|由|用|拿|递|取|掏|把|将|被|给|对|是|有|着|了|过)"
        r")"
    )
    while cur != prev:
        prev = cur
        cur = strip_re.sub("", cur).strip()
    return cur


def extract_entity_candidates(
    text: str,
    usable_names: set[str],
    status_names: set[str],
    forbidden_variants: dict[str, str],
    pollution_names: set[str],
) -> list[dict[str, Any]]:
    lines = text.splitlines()
    raw_candidates: dict[str, dict[str, Any]] = {}
    protected_all = usable_names | status_names

    def _add(name: str, kind: str, line_no: int, snippet: str, confidence: float) -> None:
        clean = name.strip()
        if len(clean) < 2 or len(clean) > 12:
            return
        if clean in NAME_STOPWORDS or clean in usable_names or clean in status_names:
            return
        if clean in forbidden_variants or clean in pollution_names:
            return
        if kind in {"character", "character_title"} and any(u in clean and len(clean) > len(u) for u in usable_names if len(u) >= 2):
            return
        if clean in raw_candidates:
            if confidence > raw_candidates[clean]["confidence"]:
                raw_candidates[clean]["confidence"] = confidence
                raw_candidates[clean]["type_guess"] = kind
            return
        raw_candidates[clean] = {
            "name": clean,
            "type_guess": kind,
            "first_line": line_no,
            "context": snippet[:80],
            "confidence": round(confidence, 2),
        }

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        protected_spans = _collect_protected_spans(stripped, protected_all)
        char_hits_on_line: list[str] = []

        # 1a. Compound surnames / 4-char names first (欧阳静岚 / 上官无尘).
        for m in COMPOUND_NAME_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            nm = m.group(1)
            if len(nm) == 4 and nm[-1] in TRAILING_ADVERB_STOP:
                nm = nm[:3]
            if _is_probable_person_name(nm):
                _add(nm, "character", idx, stripped, 0.88)
                char_hits_on_line.append(nm)

        # 1b. Single surname 2-3 char names (lazy before verb/2-char adverb, span-protected).
        for m in SPEAKER_OR_SUBJ_NAME_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            nm = m.group(1)
            if any(cn.endswith(nm) or nm in cn for cn in char_hits_on_line):
                continue
            if _is_probable_person_name(nm):
                _add(nm, "character", idx, stripped, 0.85)
                char_hits_on_line.append(nm)

        # 1c. Distinctive title-style characters (黑袍管事 / 独眼掌柜 / 灰衣执事).
        for m in DISTINCTIVE_TITLE_CHAR_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            _add(m.group(1), "character_title", idx, stripped, 0.76)

        # 2. Surname + title nicknames (skip if prefix of full name or overlapping protected span).
        for m in TITLE_WITH_SURNAME_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            nm = m.group(1)
            if any(fn.startswith(nm) and len(fn) > len(nm) for fn in char_hits_on_line):
                continue
            if any(u.startswith(nm) and len(u) > len(nm) for u in protected_all):
                continue
            if nm not in NAME_STOPWORDS and not any(ch in NON_NAME_PARTICLES for ch in nm[1:]):
                _add(nm, "character", idx, stripped, 0.74)

        # 3. Organizations / locations (span-protected + motion-verb splitting + verbal prefix stripping).
        for m in ORG_OR_PLACE_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            raw_nm = m.group(1)
            # Split '裴长青走进南风书局' into person ('裴长青') + org ('南风书局').
            mv = MOTION_VERB_SPLIT_RE.search(raw_nm)
            if mv:
                left_subj = _clean_phrase_prefix(mv.group(1))
                right_loc = mv.group(3).strip()
                if _is_probable_person_name(left_subj) and left_subj not in protected_all:
                    _add(left_subj, "character", idx, stripped, 0.82)
                    char_hits_on_line.append(left_subj)
                nm = right_loc
            else:
                nm = raw_nm
            # Strip known entity prefixes directly adjacent to motion verbs.
            for u in sorted(usable_names, key=len, reverse=True):
                if len(u) >= 2 and u in nm and nm.index(u) <= 3:
                    nm = nm[nm.index(u) + len(u):]
            nm = _clean_phrase_prefix(nm)
            if re.search(r"[在去到从向回于]", nm):
                tail = re.split(r"[在去到从向回于]", nm)[-1].strip()
                if len(tail) >= 3:
                    nm = tail
            # Drop candidates whose stem ends in a verbal/aspectual char right before a weak single-char suffix.
            if len(nm) >= 3 and nm[-2] in _VERBAL_OR_FUNC_TAIL and nm[-1] in {"部", "站", "司", "局", "署", "所", "院", "坊", "门", "城", "港"}:
                continue
            if (
                3 <= len(nm) <= 9
                and nm not in NAME_STOPWORDS
                and not any(sw in nm for sw in ("的时候", "什么地", "的", "了", "就", "也", "但", "而", "是", "着"))
                and not re.search(r"(?:不会|都会|也会|才会|只会|就会|可能会|应该会|会议室|会儿)", nm)
            ):
                _add(nm, "org_or_location", idx, stripped, 0.74)

        # 4. Abilities / items / specialized gear.
        for m in ABILITY_OR_ITEM_RE.finditer(stripped):
            if _overlaps_protected_span(m.start(1), m.end(1), protected_spans):
                continue
            nm = _clean_phrase_prefix(m.group(1))
            if nm.startswith(("一块", "半块", "一枚", "半枚", "一个", "一把")):
                nm = nm[2:]
            if 3 <= len(nm) <= 8 and nm not in NAME_STOPWORDS and not any(sw in nm for sw in ("的", "了", "就", "也", "会", "但", "而", "是", "自己")):
                _add(nm, "ability_or_item", idx, stripped, 0.72)

        # 5. Quoted terms / system names / rule artifacts.
        for m in QUOTED_TERM_RE.finditer(stripped):
            nm = m.group(1).strip()
            if any(p in nm for p in ("，", "。", "？", "！", "：", " ", "的", "了", "吗", "吧", "啊", "呢")):
                continue
            if stripped.startswith(("“", "「")) and m.start() == 0:
                continue
            if 2 <= len(nm) <= 10 and nm not in NAME_STOPWORDS:
                _add(nm, "term_or_item", idx, stripped, 0.78)

    # Deduplicate proper prefixes (e.g. drop '顾长' if '顾长夜' exists; drop '阳静' if '欧阳静岚' exists).
    all_names = list(raw_candidates.keys())
    filtered: list[dict[str, Any]] = []
    for nm, item in raw_candidates.items():
        if item["type_guess"] == "character" and any(
            (other.startswith(nm) or (len(nm) >= 2 and nm in other and len(other) <= 4))
            and len(other) > len(nm)
            and raw_candidates[other]["type_guess"] == "character"
            for other in all_names
        ):
            continue
        filtered.append(item)
    return sorted(filtered, key=lambda x: (-x["confidence"], x["first_line"], x["name"]))


def _broad_entity_category(etype: str | None) -> str:
    if not etype:
        return "unknown"
    t = etype.strip().lower()
    if t in {"character", "character_title"}:
        return "person"
    if t in {"organization", "location", "org_or_location"}:
        return "place_org"
    if t in {"item", "ability", "currency", "term", "ability_or_item", "term_or_item", "event", "species"}:
        return "object_concept"
    return t


def check_name_collisions(
    names_to_check: list[str],
    reference_names: list[str],
    max_edit_dist: int = 1,
    entity_type_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    collisions: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    ref_list = list(dict.fromkeys(reference_names))
    tmap = entity_type_map or {}
    for nm in names_to_check:
        sig_n = confusable_signature(nm)
        cat_n = _broad_entity_category(tmap.get(nm))
        for ref in ref_list:
            if nm == ref:
                continue
            pair = tuple(sorted((nm, ref)))
            if pair in seen_pairs:
                continue
            sig_r = confusable_signature(ref)
            cat_r = _broad_entity_category(tmap.get(ref))
            dist = edit_distance(nm, ref)
            reason = ""
            if sig_n == sig_r and len(nm) >= 2:
                reason = "homophone_or_confusable"
            elif dist <= max_edit_dist and min(len(nm), len(ref)) >= 2:
                # 2-char morpheme overlap (e.g. person '药师' vs currency '药贴') is NOT a collision
                # across distinct broad entity categories!
                if min(len(nm), len(ref)) <= 2 and cat_n != "unknown" and cat_r != "unknown" and cat_n != cat_r:
                    continue
                reason = f"edit_distance_{dist}"
            if reason:
                seen_pairs.add(pair)
                collisions.append({"name": nm, "conflicts_with": ref, "reason": reason, "edit_distance": dist})
    return collisions


def _guess_major_name(name: str, entity_type_map: dict[str, str]) -> bool:
    if name in entity_type_map:
        return entity_type_map[name] in {"character", "organization", "location"}
    # Conservative guess for pre-approved names not yet in registry:
    if re.search(r"(?:局|司|署|部|院|所|盟|帮|派|宗|阁|殿|坊|站|城|港|堡|基地|中心|集团|协会|学院|工坊|渡口|码头)$", name):
        return True
    if any(name.startswith(cs) for cs in COMPOUND_SURNAMES) or (2 <= len(name) <= 3 and name[0] in COMMON_SURNAMES):
        return True
    if DISTINCTIVE_TITLE_CHAR_RE.fullmatch(name):
        return True
    return False


def audit_entities(
    text: str,
    *,
    registry: dict[str, Any] | None = None,
    approved_new_names: list[str] | None = None,
    max_new_named: int = 2,
    max_new_major: int = 1,
    extra_pollution_names: list[str] | None = None,
    near_dup_distance: int = 1,
) -> dict[str, Any]:
    entities = (registry or {}).get("entities", [])
    approved_names: set[str] = set()
    candidate_entities: dict[str, dict[str, Any]] = {}
    retired_entities: dict[str, dict[str, Any]] = {}
    unknown_status_entities: list[dict[str, Any]] = []
    entity_type_map: dict[str, str] = {}
    forbidden_variants: dict[str, str] = {}
    registry_canonical: list[str] = []

    for ent in entities:
        cname = str(ent.get("canonical_name") or "").strip()
        if not cname:
            continue
        raw_status = ent.get("status")
        status = str(raw_status).strip().lower() if raw_status is not None else ""
        entity_type_map[cname] = str(ent.get("type") or "")
        registry_canonical.append(cname)
        all_forms = [cname] + [str(a).strip() for a in ent.get("aliases", []) if isinstance(a, str) and a.strip()]
        if status not in VALID_STATUSES:
            unknown_status_entities.append({
                "severity": "BLOCKING",
                "rule": "unknown_entity_status",
                "line": 0,
                "found": cname,
                "status": raw_status,
                "entity_id": ent.get("entity_id", ""),
                "context": f"entity '{cname}' has invalid status {raw_status!r}",
            })
        elif status == "approved":
            approved_names.update(all_forms)
        elif status == "candidate":
            for form in all_forms:
                candidate_entities[form] = ent
        elif status == "retired":
            for form in all_forms:
                retired_entities[form] = ent
        for bad in ent.get("forbidden_variants", []):
            if isinstance(bad, str) and bad.strip():
                forbidden_variants[bad.strip()] = cname

    brief_approved = {n.strip() for n in (approved_new_names or []) if n.strip()}
    usable_names = approved_names | brief_approved
    status_only_names = (set(candidate_entities.keys()) | set(retired_entities.keys())) - usable_names

    pollution_set = set(flat_pollution_terms())
    if registry and isinstance(registry.get("example_pollution_blocklist"), list):
        pollution_set.update(str(x).strip() for x in registry["example_pollution_blocklist"] if str(x).strip())
    if extra_pollution_names:
        pollution_set.update(x.strip() for x in extra_pollution_names if x.strip())
    # Never silently self-exempt pollution terms; context check handles distinct longer approved entities.

    lines = text.splitlines()
    drift_hits: list[dict[str, Any]] = []
    pollution_hits: list[dict[str, Any]] = []
    status_alerts: list[dict[str, Any]] = list(unknown_status_entities)

    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        for bad, canonical in forbidden_variants.items():
            if bad in stripped:
                drift_hits.append({
                    "severity": "BLOCKING", "rule": "entity_variant_drift",
                    "line": idx, "found": bad, "canonical": canonical, "context": stripped[:80],
                })
        approved_spans = _collect_protected_spans(stripped, approved_names)
        for pname in sorted(pollution_set):
            if _matches_pollution_in_context(pname, stripped, approved_spans):
                pollution_hits.append({
                    "severity": "BLOCKING", "rule": "example_name_pollution",
                    "line": idx, "found": pname, "context": stripped[:80],
                })
        for cname, ent in candidate_entities.items():
            if cname in brief_approved:
                continue
            if cname in stripped:
                status_alerts.append({
                    "severity": "REVIEW_REQUIRED", "rule": "entity_status_candidate_unapproved",
                    "line": idx, "found": cname, "entity_id": ent.get("entity_id", ""), "context": stripped[:80],
                })
        for rname, ent in retired_entities.items():
            if rname in stripped:
                status_alerts.append({
                    "severity": "BLOCKING", "rule": "entity_status_retired_used",
                    "line": idx, "found": rname, "entity_id": ent.get("entity_id", ""), "context": stripped[:80],
                })

    unregistered_candidates = extract_entity_candidates(
        text,
        usable_names=usable_names,
        status_names=status_only_names,
        forbidden_variants=forbidden_variants,
        pollution_names=pollution_set,
    )
    high_conf_unreg = [c for c in unregistered_candidates if c["confidence"] >= 0.72]

    used_brief_new = [n for n in brief_approved if n in text]
    check_pool = list(brief_approved) + [c["name"] for c in high_conf_unreg]
    ref_pool = list(dict.fromkeys(registry_canonical + list(brief_approved)))
    combined_type_map = dict(entity_type_map)
    for c in high_conf_unreg:
        combined_type_map.setdefault(c["name"], str(c.get("type_guess") or ""))
    collisions = check_name_collisions(check_pool, ref_pool, max_edit_dist=near_dup_distance, entity_type_map=combined_type_map)
    registry_collisions = check_name_collisions(registry_canonical, registry_canonical, max_edit_dist=near_dup_distance, entity_type_map=entity_type_map)

    new_entity_count = len(used_brief_new) + len(high_conf_unreg)
    budget_exceeded = new_entity_count > max_new_named

    # v0.2.2 fix: count BOTH unregistered major entities AND pre-approved major new entities!
    major_unreg = [c for c in high_conf_unreg if c["type_guess"] in {"character", "character_title", "org_or_location"}]
    major_brief_used = [n for n in used_brief_new if _guess_major_name(n, entity_type_map)]
    major_entity_count = len(major_unreg) + len(major_brief_used)
    major_budget_exceeded = major_entity_count > max_new_major

    blocking_status_alerts = [a for a in status_alerts if a["severity"] == "BLOCKING"]
    candidate_review = [a for a in status_alerts if a["severity"] == "REVIEW_REQUIRED"]

    blocking_count = len(drift_hits) + len(pollution_hits) + len(blocking_status_alerts)
    review_count = (
        len(high_conf_unreg)
        + len(candidate_review)
        + len(collisions)
        + len(registry_collisions)
        + (1 if budget_exceeded else 0)
        + (1 if major_budget_exceeded else 0)
    )
    status = "BLOCKED" if blocking_count > 0 else ("REVIEW_REQUIRED" if review_count > 0 else "PASS")

    return {
        "status": status,
        "note": "中文专名提取存在误报可能，候选附置信度；仅 approved 与本章 pre-approved 可直接使用；未知 status 阻断。",
        "registered_entity_count": len(registry_canonical),
        "approved_count": len(approved_names),
        "brief_approved_new_count": len(brief_approved),
        "max_new_named_budget": max_new_named,
        "max_new_major_budget": max_new_major,
        "estimated_new_entity_count": new_entity_count,
        "estimated_new_major_count": major_entity_count,
        "budget_exceeded": budget_exceeded,
        "major_budget_exceeded": major_budget_exceeded,
        "blocking_count": blocking_count,
        "review_required_count": review_count,
        "drift_hits": drift_hits,
        "pollution_hits": pollution_hits,
        "status_alerts": status_alerts,
        "unregistered_candidates": unregistered_candidates,
        "collisions": collisions,
        "registry_collisions": registry_collisions,
    }


def format_entity_report(report: dict[str, Any]) -> list[str]:
    lines = [
        f"[{report['status']}] 实体治理检查 | 已登记:{report['registered_entity_count']} | "
        f"估算新增:{report['estimated_new_entity_count']}/{report['max_new_named_budget']} "
        f"(重要:{report.get('estimated_new_major_count', 0)}/{report.get('max_new_major_budget', 1)}) | "
        f"阻断:{report['blocking_count']} | 复核:{report['review_required_count']}",
    ]
    for h in report["drift_hits"]:
        lines.append(f"  [BLOCKING] L{h['line']} 名称漂移: '{h['found']}' -> '{h['canonical']}'")
    for h in report["pollution_hits"]:
        lines.append(f"  [BLOCKING] L{h['line']} 污染词汇: '{h['found']}'")
    for a in report.get("status_alerts", []):
        lines.append(f"  [{a['severity']}] L{a['line']} ({a['rule']}): '{a['found']}'")
    if report["budget_exceeded"]:
        lines.append(f"  [REVIEW] 新增实体超预算: {report['estimated_new_entity_count']} > {report['max_new_named_budget']}")
    if report.get("major_budget_exceeded"):
        lines.append(f"  [REVIEW] 新增重要实体超预算: {report['estimated_new_major_count']} > {report['max_new_major_budget']}")
    for c in report["unregistered_candidates"][:10]:
        lines.append(f"  [CANDIDATE {c['confidence']}] L{c['first_line']} {c['name']} ({c['type_guess']})")
    for col in (report["collisions"] + report["registry_collisions"])[:8]:
        lines.append(f"  [COLLISION] '{col['name']}' vs '{col['conflicts_with']}' ({col['reason']})")
    return lines
