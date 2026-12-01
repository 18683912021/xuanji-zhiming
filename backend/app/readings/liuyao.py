from datetime import UTC, datetime
from importlib.metadata import version
from typing import Literal
from zoneinfo import ZoneInfo

from lunar_python.util import LunarUtil

from app.readings.bazi import TERM_ZONE, eight_char
from app.readings.rules import TRIGRAMS, YAO_NAMES, cast_liuyao, changed_yao, hexagram

VERSION = "liuyao-najia-1"
LUNAR_VERSION = version("lunar-python")
TEXT_SOURCE = "《增删卜易》野鹤老人原本、李文辉增删（识典古籍 SDZJ0627）"
TEXT_URL = "https://www.shidianguji.com/book/SDZJ0627/chapter/1lctz64upgl55"
STEMS_SOURCE = "《卜筮正宗》王维德《纳甲装卦歌》（识典古籍 AMNL0060）"
STEMS_URL = "https://www.shidianguji.com/zh/book/AMNL0060/chapter/1ma05ajjiaa7z"
type Topic = Literal["general", "career", "money", "documents", "peers", "children"]

# Each tuple gives the palace element and the inner and outer stem/branch sequences.
TRIGRAM_TABLE = {
    "乾": ("金", "甲", "子寅辰", "壬", "午申戌"),
    "兑": ("金", "丁", "巳卯丑", "丁", "亥酉未"),
    "离": ("火", "己", "卯丑亥", "己", "酉未巳"),
    "震": ("木", "庚", "子寅辰", "庚", "午申戌"),
    "巽": ("木", "辛", "丑亥酉", "辛", "未巳卯"),
    "坎": ("水", "戊", "寅辰午", "戊", "申戌子"),
    "艮": ("土", "丙", "辰午申", "丙", "戌子寅"),
    "坤": ("土", "乙", "未巳卯", "癸", "丑亥酉"),
}
TRIGRAM_NAMES = dict(zip(TRIGRAMS, TRIGRAM_TABLE, strict=True))
# Masks are bottom first. 游魂 restores line 4 of 五世, then 归魂 restores the lower trigram.
STAGES = (
    ("本宫", 0b000000, 6), ("一世", 0b000001, 1), ("二世", 0b000011, 2), ("三世", 0b000111, 3),
    ("四世", 0b001111, 4), ("五世", 0b011111, 5), ("游魂", 0b010111, 4), ("归魂", 0b010000, 3),
)
PALACES = {
    tuple(int(positive) ^ ((mask >> i) & 1) for i, positive in enumerate(pattern * 2)): (name, step)
    for pattern, name in TRIGRAM_NAMES.items()
    for step, (_, mask, _) in enumerate(STAGES)
}
ELEMENTS = "木火土金水"
KIN_BY_DISTANCE = ("兄弟", "子孙", "妻财", "官鬼", "父母")
KIN_BASIS = ("同宫五行", "宫五行生爻", "宫五行克爻", "爻五行克宫", "爻五行生宫")
BRANCHES = "子丑寅卯辰巳午未申酉戌亥"
BRANCH_ELEMENTS = dict(zip(BRANCHES, "水土木木土火火土金金土水", strict=True))
JOINS = dict(zip(BRANCHES, "丑子亥戌酉申未午巳辰卯寅", strict=True))
TOPICS = {
    "general": ("一般问题", None, "先核对世、应与本次动爻，再按具体事项选择用神类别。"),
    "career": ("职位与任用", "官鬼", "职位、任用归为传统功名类别，先查看本卦的官鬼爻。"),
    "money": ("财物与资源", "妻财", "交易、财物归为财类，先查看本卦的妻财爻。"),
    "documents": ("文书与凭证", "父母", "文书、凭证归为庇护与承载类别，先查看本卦的父母爻。"),
    "peers": ("手足与同辈", "兄弟", "手足与同辈归为同类关系，先查看本卦的兄弟爻。"),
    "children": ("子女与后辈", "子孙", "子女与后辈归为子息类别，先查看本卦的子孙爻。"),
}


def palace_for(values: list[int]) -> dict:
    name, step = PALACES[tuple(value % 2 for value in values)]
    stage, _, shi = STAGES[step]
    return {
        "name": name, "element": TRIGRAM_TABLE[name][0], "stage": stage,
        "order": step + 1, "shi": shi, "ying": (shi + 2) % 6 + 1,
    }


def calendar_basis(instant: datetime, zone: ZoneInfo, day_boundary: str = "midnight") -> dict:
    utc = instant.astimezone(UTC).replace(microsecond=0)
    local = utc.astimezone(zone)
    # Astronomical terms are shared instants. Civil-day change is local to the chosen zone.
    term_clock = utc.astimezone(TERM_ZONE)
    term_chart = eight_char(term_clock)
    lunar = term_chart.getLunar()
    day = eight_char(local, late_zi=day_boundary == "late_zi").getDay()
    return {
        "utc": utc.isoformat(),
        "local": local.isoformat(),
        "timezone": zone.key,
        "day_boundary": day_boundary,
        "day_pillar": day,
        "month_pillar": term_chart.getMonth(),
        "void_branches": list(LunarUtil.getXunKong(day)),
        "terms": [
            {"name": term.getName(), "time": term.getSolar().toYmdHms().replace(" ", "T") + "+08:00"}
            for term in (lunar.getPrevJie(), lunar.getNextJie())
        ],
    }


def branch_marks(branch: str, clock: dict) -> list[dict]:
    marks = []
    for field, equal, combine, oppose, chapter in (
        ("month_pillar", "值月", "月合", "月破", "月将章、月破章"),
        ("day_pillar", "值日", "日合", "日冲", "日辰章"),
    ):
        other = clock[field][1]
        checks = (
            (branch == other, equal, "同支", chapter),
            (JOINS[other] == branch, combine, "六合", "六合章、" + chapter),
            (BRANCHES[(BRANCHES.index(other) + 6) % 12] == branch,
             oppose, "六冲", "六冲章、" + chapter),
        )
        for matches, label, relation, source in checks:
            if matches:
                marks.append({"label": label, "detail": f"{other}与{branch}{relation}", "field": field, "source": source})
    if branch in clock["void_branches"]:
        marks.append({
            "label": "旬空", "field": "void_branches", "source": "旬空章",
            "detail": f"{clock['day_pillar']}日所属旬的空支为{'、'.join(clock['void_branches'])}，此爻为{branch}。",
        })
    return marks


def line_table(values: list[int], original: dict, moving: list[int], clock: dict) -> dict:
    bits = "".join(str(value % 2) for value in values)
    lower, upper = TRIGRAM_NAMES[bits[:3]], TRIGRAM_NAMES[bits[3:]]
    _, inner_stem, inner_branches, _, _ = TRIGRAM_TABLE[lower]
    _, _, _, outer_stem, outer_branches = TRIGRAM_TABLE[upper]
    branches = inner_branches + outer_branches
    palace_element = original["element"]
    rows = []
    for pos, (name, value, branch) in enumerate(zip(YAO_NAMES, values, branches, strict=True), start=1):
        inner = pos <= 3
        element = BRANCH_ELEMENTS[branch]
        distance = (ELEMENTS.index(element) - ELEMENTS.index(palace_element)) % 5
        rows.append({
            "position": pos, "name": name, "yin": value % 2 == 0, "moving": pos in moving,
            "stem": inner_stem if inner else outer_stem, "branch": branch, "element": element,
            "kin": KIN_BY_DISTANCE[distance], "kin_basis": KIN_BASIS[distance],
            "role": "世" if pos == original["shi"] else "应" if pos == original["ying"] else None,
            "trigram": lower if inner else upper, "inner": inner,
            "marks": branch_marks(branch, clock),
        })
    return {"name": hexagram(values), "palace": palace_for(values), "lower": lower, "upper": upper, "lines": rows}


def focus_for(topic: Topic, rows: list[dict]) -> dict:
    label, kin, reason = TOPICS[topic]
    positions = [row["position"] for row in rows if row["kin"] == kin or (kin is None and row["role"])]
    if kin is not None:
        if len(positions) > 1:
            reason += "本卦有多个同类爻，全部列作候选。"
        if not positions:
            reason += "本卦未见该类六亲。"
    return {"topic": topic, "label": label, "kin": kin, "reason": reason, "positions": positions}


def build_liuyao(
    lines: list[int] | None, instant: datetime, zone: ZoneInfo,
    *, day_boundary: str = "midnight", topic: Topic = "general", coins: list[list[int] | None] | None = None,
) -> dict:
    result = cast_liuyao(lines)
    if coins is not None:
        result["coins"] = coins
    values = [row["value"] for row in result["lines"]]
    original = palace_for(values)
    clock = calendar_basis(instant, zone, day_boundary)
    moving = result["moving_lines"]
    base = line_table(values, original, moving, clock)
    transformed = line_table(changed_yao(values), original, moving, clock) if moving else None
    return {**result, "analysis": {
        "version": VERSION, "calendar_version": LUNAR_VERSION, "time": clock,
        "base": base, "changed": transformed,
        "focus": focus_for(topic, base["lines"]),
        "sources": [
            {"title": TEXT_SOURCE, "url": TEXT_URL, "sections": "八宫、浑天甲子、六亲、世应、动变、用神、月将、日辰、六合、六冲、旬空、月破"},
            {"title": STEMS_SOURCE, "url": STEMS_URL, "sections": "卷一 · 内外卦天干补充对照"},
        ],
    }}
