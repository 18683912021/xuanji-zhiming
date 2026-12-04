"""Evidence-backed readings under the project's Zi Ping conventions."""

from datetime import date, datetime
from functools import lru_cache
from itertools import combinations

from lunar_python import Solar
from lunar_python.util import LunarUtil

from app.core.errors import ApiError
from app.readings.bazi import (
    ELEMENTS,
    PAIR_RULES,
    PILLAR_LABELS,
    TERM_ZONE,
    birth_day_bounds,
    compare_pillars,
    validate_zone,
)

VERSION = "ziping-study-4"
RELATION_VERSION = "ziping-study-relations-2"
MAX_RELATION_MEMBERS = 6
STEMS = LunarUtil.WU_XING_GAN
BRANCHES = LunarUtil.WU_XING_ZHI
FEEDS = dict(zip("木火土金水", "火土金水木", strict=True))
SOURCE = {
    "五行": "依据 lunar-python 的天干与地支五行表逐项对照，按已知柱位记录是否出现。",
    "历法": "节气定义参照香港天文台《二十四节气》。本产品按子平法取立春年界、十二节月界，交节计算用 lunar-python 1.4.9。",
    "十神": "子平十神 · 以日干为参照，依五行生克与阴阳取十神",
    "藏干": "地支藏干表 · lunar-python 1.4.9",
    "旺衰": "《滴天髓阐微》衰旺 · 分看月令、通根与生扶克泄耗",
    "格局": "《子平真诠》论用神、论用神成败救应 · 月令取格",
    "调候": "《穷通宝鉴》按日干和生月论寒暖燥湿，此处仅核对季节条件。",
    "运": "《三命通会》卷二论大运 · 相邻节距三日折一年，按分钟换算",
    "岁": "《三命通会》卷二总论岁运 · 原局、运柱与年柱合参",
    "关系": "《三命通会》卷二论十干合、论支元六合、论六害、论冲击",
}
SCENES = {
    "日常相处": "选最近的一次共同安排，各自说说希望提前多久商量。",
    "伴侣": "各举一次感到被理解或被催促的经历，约好下一次怎样开口。",
    "家人": "以一项家务或周末安排为例，每个人说清希望得到的配合。",
    "朋友": "下次约见面时，分别说出能调整的部分和需要提前确定的部分。",
    "合作": "各举一次改变交付计划的例子，再约定谁确认、何时反馈。",
}
RELATION_QUESTIONS = {
    "日常相处": "下次有共同安排时，你希望提前多久跟你商量？",
    "伴侣": "那次让你觉得被理解或被催促的经历里，你希望我怎样开口？",
    "家人": "这项家务或周末安排里，你最希望我配合哪一步？",
    "朋友": "下次见面，哪部分你可以调整，哪部分需要先确定？",
    "合作": "交付计划要调整时，我们约好由谁确认、什么时候反馈？",
}
# Editorial questions are distinct from the computed ten-god and pillar relationships.
DOMAINS = {
    "career": ("事业与发展", "接下任务前，先向负责人核实资源、职责和验收条件。"),
    "money": ("财务习惯", "把固定支出和可调整支出分开，核对一项近期承诺的成本。"),
    "love": ("感情与人际", "选最近的一次分歧，说清当时的期待，再听一次对方的理解。"),
    "health": ("生活节律", "记下本周的忙碌与休息时段，留意哪个安排值得调整。"),
}
GOD_THEMES = {
    "比肩": "自主与分工",
    "劫财": "共享资源与边界",
    "食神": "表达与持续产出",
    "伤官": "表达与规则",
    "偏财": "资源调度",
    "正财": "可持续的投入",
    "七杀": "约束与应对",
    "正官": "职责与秩序",
    "偏印": "独立学习",
    "正印": "支持与积累",
}
WORK_QUESTIONS = {
    "比肩": "先约定彼此可以独立决定的事项。",
    "劫财": "先约定共用资源的分配与补位方式。",
    "食神": "把期望交付的成果拆成可持续的小步。",
    "伤官": "提出改进方案时同时写出须遵守的限制。",
    "偏财": "接新项目前核对可以调动的资源与交付期限。",
    "正财": "核对持续投入与固定开支能否配合。",
    "七杀": "列清硬性期限和遇到压力时可以求助的人。",
    "正官": "进入新阶段时，把谁定优先级、谁验收写入分工。",
    "偏印": "留一段独立学习时间，再拿实例检验想法。",
    "正印": "找一位能复核方案的人，提前约好反馈时间。",
}
DAILY_QUESTIONS = {
    "比肩": "回想上次合作，分工提前说清时，手上的任务是不是更容易推进？",
    "劫财": "上次和别人共用预算或时间时，事先约好怎么分配有没有让配合顺一些？",
    "食神": "回想最近交付的一件事，边做边给人看小样，和一次交齐的感受有什么差别？",
    "伤官": "上次想改一个流程时，说明要解决的问题后，别人是不是更容易接住你的建议？",
    "偏财": "上次临时接事时，手边已经有哪些人或材料能帮你推进？",
    "正财": "回想最近坚持下来的一项开支或安排，当时给它留了多少固定时间或预算？",
    "七杀": "遇到临时截止日期时，先弄清最紧的一步有没有让你更容易动手？",
    "正官": "回想最近接新任务时，提前知道谁定优先级，有没有让分工更顺？",
    "偏印": "上次学新东西时，自己先试一遍，有没有更快找到哪里卡住？",
    "正印": "回想最近做完的一件事，有一份范例或一次及时反馈时，哪一步推进得更顺？",
}


def evidence(rule, value, *locations):
    return {
        "rule": rule,
        "value": value,
        "source": SOURCE[rule],
        "refs": [{"member": person, "pillar": key} for person, key in dict.fromkeys(locations)],
    }


def card(key, title, text, advice, facts):
    return {"id": key, "title": title, "text": text, "advice": advice, "evidence": facts}


def god(day, stem):
    return LunarUtil.SHI_SHEN[day + stem]


def interactions(left, right):
    hits = []
    for name, index, pairs in PAIR_RULES:
        pair = left[index] + right[index]
        if pair in pairs or pair[::-1] in pairs:
            hits.append(pair + name)
    return hits


@lru_cache(maxsize=224)
def spring(year):
    lunar = Solar.fromYmd(year, 2, 15).getLunar()
    return datetime.fromisoformat(lunar.getPrevJie().getSolar().toYmdHms())


def term_year(moment):
    return moment.year if moment >= spring(moment.year) else moment.year - 1


def natal_cards(member):
    chart, mid = member["chart"], member["id"]
    known = {k: chart["pillars"][k] for k in PILLAR_LABELS if chart["pillars"][k]}
    day, month = chart["day_master"], known.get("month")
    if not day or not month:
        values = "、".join(PILLAR_LABELS[k] + p["ganzhi"] for k, p in known.items())
        return [
            card(
                "known",
                "可确定的部分",
                values or "出生时间范围内仍有多组候选。",
                "展开候选时段，核实临近交节或换日的出生时刻。",
                [evidence("历法", values or "出生时间跨越历法边界。", *((mid, k) for k in known))],
            )
        ]
    branch, element = month["ganzhi"][1], STEMS[day]
    season = BRANCHES[branch]
    roots = [k for k, p in known.items() if any(STEMS[h] == element for h in p["hidden_stems"])]
    support = [
        k
        for k, p in known.items()
        if k != "day" and (p["elements"][0] == element or FEEDS[p["elements"][0]] == element)
    ]
    restraint = [k for k, p in known.items() if k != "day" and k not in support]
    refday, refmonth = (mid, "day"), (mid, "month")
    seasonal = (
        "得令"
        if season == element
        else "月令生扶"
        if FEEDS[season] == element
        else "月令耗泄或克制日主"
    )
    status = (
        "月令与根气均有扶助"
        if (season == element or FEEDS[season] == element) and roots
        else (
            "月令与透干均少扶助"
            if not roots and not support and season != element and FEEDS[season] != element
            else "扶助与牵制须合看"
        )
    )
    strength = [
        evidence(
            "旺衰", f"{day}{element}日主，月支{branch}属{season}，{seasonal}。", refday, refmonth
        ),
        evidence(
            "藏干",
            "在已确定的地支中，同五行根气出现在"
            + ("、".join(PILLAR_LABELS[k] for k in roots) or "零个柱位")
            + "。",
            *((mid, k) for k in roots or known),
        ),
        evidence(
            "旺衰",
            "已知透干生扶："
            + ("、".join(PILLAR_LABELS[k] for k in support) or "未见")
            + "。克泄耗："
            + ("、".join(PILLAR_LABELS[k] for k in restraint) or "未见")
            + "。",
            *((mid, k) for k in support + restraint),
        ),
    ]
    hidden = month["hidden_stems"]
    visible = {p["ganzhi"][0] for k, p in known.items() if k != "day"}
    revealed = [s for s in hidden if s in visible]
    main_god = god(day, hidden[0])
    pattern_stem = next(iter(revealed), hidden[0])
    pattern = god(day, pattern_stem)
    roots_note = "时柱待定，以下只取已知柱。" if len(known) < 4 else ""
    month_fact = evidence(
        "格局",
        f"月令{branch}藏{'、'.join(hidden)}，本气{hidden[0]}对应{main_god}。其藏干透于其他已知天干的有："
        + ("、".join(revealed) or "未见")
        + "。",
        refmonth,
        refday,
        *((mid, k) for k, p in known.items() if k != "day" and p["ganzhi"][0] in revealed),
    )
    expression = god(day, month["ganzhi"][0])
    cards = [
        card(
            "character", "我的特点", DAILY_QUESTIONS[expression], WORK_QUESTIONS[expression],
            [
                evidence(
                    "十神",
                    f"日主{day}见月干{month['ganzhi'][0]}为{expression}，对应「{GOD_THEMES[expression]}」。",
                    refday, refmonth,
                ),
                month_fact,
                strength[0],
            ],
        ),
        card(
            "strength", "日主与旺衰",
            f"{day}{element}日主，生于{branch}月。{status}。" + roots_note,
            "依次核对月令、地支根气和透干的生扶克泄耗。",
            strength,
        ),
    ]
    # Month command, revealed stems and natal interactions are separate observations.
    lu = dict(zip("甲乙丙丁戊己庚辛壬癸", "寅卯巳午巳午申酉亥子", strict=True))
    blade = dict(zip("甲丙戊庚壬", "卯午午酉子", strict=True))
    pattern_name = (
        "月支临日干之禄，可从建禄看"
        if lu[day] == branch
        else "月支临阳日干之刃，可从月刃看"
        if blade.get(day) == branch
        else f"月令藏干{pattern_stem}{'透出' if revealed else '为本气'}，是{pattern}的取格线索"
    )
    modifiers = []
    for (key_a, a), (key_b, b) in combinations(known.items(), 2):
        hits = interactions(a["ganzhi"], b["ganzhi"])
        if hits:
            modifiers.append(
                evidence(
                    "关系",
                    f"{PILLAR_LABELS[key_a]}{a['ganzhi']}与{PILLAR_LABELS[key_b]}{b['ganzhi']}见{'、'.join(hits)}。合化及其对格局的影响须另辨。",
                    (mid, key_a),
                    (mid, key_b),
                )
            )
    season_note = (
        "寒"
        if branch in "亥子丑"
        else "热"
        if branch in "巳午未"
        else "春生"
        if branch in "寅卯辰"
        else "秋收"
    )
    climate = evidence(
        "调候",
        f"{day}日主生于{branch}月，季节取象为{season_note}。是否需要调候仍要看全局寒暖燥湿及各支藏干。",
        refmonth,
        refday,
    )
    cards.append(
        card(
            "pattern",
            "格局与喜忌",
            pattern_name + "。先辨月令，再察透干和制化。",
            "可分别核对月令取格、日主扶抑和季节调候。用神与成格暂列为待复核。",
            [month_fact, *strength, *modifiers, climate],
        )
    )
    count = "、".join(f"{element}{chart['elements'][element]}" for element in ELEMENTS)
    hidden_facts = [
        evidence(
            "藏干", f"{PILLAR_LABELS[k]}{p['ganzhi']}藏{'、'.join(p['hidden_stems'])}。", (mid, k)
        )
        for k, p in known.items()
    ]
    cards.append(
        card(
            "elements",
            "五行明字与藏干",
            count + "。已知干支每字计一次。",
            "可以对照各支藏干，区分明字计数和全局强弱。",
            hidden_facts,
        )
    )
    for key, (title, advice) in DOMAINS.items():
        focus = {"career": "month", "money": "year", "love": "day", "health": "hour"}[key]
        p = known.get(focus)
        if not p:
            continue
        hidden_god = god(day, p["hidden_stems"][0])
        fact = evidence(
            "十神",
            f"{PILLAR_LABELS[focus]}{p['ganzhi']}，地支本气{p['hidden_stems'][0]}相对{day}为{hidden_god}。",
            refday,
            (mid, focus),
        )
        cards.append(
            card(
                key,
                title,
                f"从{PILLAR_LABELS[focus]}的{hidden_god}入手，观察「{GOD_THEMES[hidden_god]}」在日常中的表现。",
                advice,
                [fact, month_fact],
            )
        )
    return cards


def period_facts(member, column, label):
    mid, chart = member["id"], member["chart"]
    day = chart["day_master"]
    text = f"{label}{column}。" + (
        f"干{column[0]}相对日主{day}为{god(day, column[0])}。" if day else "日主待定。"
    )
    refs = [(mid, "day")] if day else []
    facts = [evidence("岁" if label == "流年" else "运", text, *refs)]
    for k in PILLAR_LABELS:
        p = chart["pillars"][k]
        if p and (hits := interactions(p["ganzhi"], column)):
            facts.append(
                evidence(
                    "关系",
                    f"原局{PILLAR_LABELS[k]}{p['ganzhi']}与{label}{column}见{'、'.join(hits)}。",
                    (mid, k),
                )
            )
    return facts


def cycle_reading(member, selected):
    chart = member["chart"]
    facts = period_facts(member, selected["ganzhi"], "大运")
    c = chart["major_cycles"]
    terms = chart.get("month_terms") or []
    if len(terms) == 2:
        term = terms[1 if c["direction"] == "forward" else 0]
        age = c["age"]
        facts.append(
            evidence(
                "运",
                f"取{term['name']} {term['time']}，折算{age[0]}年{age[1]}月{age[2]}日{age[3]}小时起运。首运始于{c['periods'][0]['start']}。",
                (member["id"], "year"),
                (member["id"], "month"),
            )
        )
    year_stem = chart["pillars"]["year"]["ganzhi"][0]
    polarity = "阳" if year_stem in "甲丙戊庚壬" else "阴"
    gender = {"male": "男", "female": "女"}.get(chart.get("birth_gender"))
    basis = f"年干{year_stem}属{polarity}，起运性别为{gender}，" if gender else ""
    facts.append(
        evidence(
            "运",
            f"{basis}从月柱{'顺' if c['direction'] == 'forward' else '逆'}排。此运自{selected['start']}至{selected['end']}前（北京时间）。",
            (member["id"], "year"),
            (member["id"], "month"),
        )
    )
    g = god(chart["day_master"], selected["ganzhi"][0]) if chart["day_master"] else None
    insight = card(
        "decade",
        "这十年的主题",
        f"{selected['ganzhi']}运"
        + (f"的运干为{g}，可从「{GOD_THEMES[g]}」看阶段变化。" if g else "，日主尚待确定。"),
        WORK_QUESTIONS[g] if g else "先核对出生时刻和起运日期。",
        facts,
    )
    insight["periods"] = [
        {
            "label": "所读大运",
            "value": selected["ganzhi"],
            "range": selected["start"] + " 至 " + selected["end"] + " 前",
        }
    ]
    return insight


def first_birth_instant(chart):
    if chart["birth_utc"]:
        return datetime.fromisoformat(chart["birth_utc"]).astimezone(TERM_ZONE).replace(tzinfo=None)
    first, _ = birth_day_bounds(
        date.fromisoformat(chart["solar_date"]), validate_zone(chart["timezone"])
    )
    return first.astimezone(TERM_ZONE).replace(tzinfo=None)


def annual_segments(member, year):
    chart, mid = member["chart"], member["id"]
    lo, hi = spring(year), spring(year + 1)
    annual = Solar.fromYmd(year, 2, 15).getLunar().getYearInGanZhiExact()
    start = max(lo, first_birth_instant(chart))
    if start >= hi:
        raise ApiError(422, "year_before_birth", "所选流年早于出生，请选择其他年份。")
    periods = chart["major_cycles"].get("periods", [])
    boundaries = {start, hi}
    for p in periods:
        for key in ("start", "end"):
            edge = datetime.fromisoformat(p[key])
            if start < edge < hi:
                boundaries.add(edge)
    ordered = sorted(boundaries)
    result = []
    for index, (a, b) in enumerate(zip(ordered, ordered[1:])):
        when = str(a)
        period = next((p for p in periods if p["start"] <= when < p["end"]), None)
        facts = period_facts(member, annual, "流年")
        facts.insert(0, evidence("历法", f"{year}年立春 {lo}，至次年立春 {hi} 前，流年柱{annual}。"))
        if period:
            col = period["ganzhi"]
            facts += period_facts(member, col, "大运")
            relations = interactions(col, annual)
            phases = (STEMS[col[0]], STEMS[annual[0]])
            connection = (
                "同五行"
                if phases[0] == phases[1]
                else "运干生年干"
                if FEEDS[phases[0]] == phases[1]
                else "年干生运干"
                if FEEDS[phases[1]] == phases[0]
                else "运干克年干"
                if FEEDS[FEEDS[phases[0]]] == phases[1]
                else "年干克运干"
            )
            facts.append(
                evidence(
                    "岁",
                    f"运柱{col}与流年{annual}，{connection}。" + "、".join(relations),
                )
            )
            stage = col + "大运"
        elif periods:
            stage = "未起运" if when < periods[0]["start"] else "超出已排运段"
        else:
            stage = "起运资料待补"
        complete = bool(period or stage == "未起运")
        day = chart["day_master"]
        year_god = god(day, annual[0]) if day else None
        cards = []
        if year_god:
            year_theme = GOD_THEMES[year_god]
            stage_theme = (
                GOD_THEMES[god(day, period["ganzhi"][0])] if period
                else "起运前，先读原局" if complete else stage
            )
            cards.append(
                card(
                    f"{index}-overview",
                    "这段时间的年度重点",
                    DAILY_QUESTIONS[year_god] + f"{annual}年可从「{year_theme}」观察，本段{stage}，{stage_theme}。",
                    WORK_QUESTIONS[year_god] if complete
                    else "先核对年柱和确定的原局，再补资料确认交运。",
                    facts,
                )
            )
        anchors = {
            "career": ("month", "工作中的职责"),
            "money": ("year", "资源的安排"),
            "love": ("day", "亲近关系的沟通"),
            "health": ("hour", "日常作息"),
        }
        for key, (title, advice) in DOMAINS.items():
            pos, subject = anchors[key]
            anchor = chart["pillars"][pos]
            if day and anchor:
                context = GOD_THEMES[god(day, period["ganzhi"][0])] if period else stage
                scoped = []
                base = god(day, anchor["hidden_stems"][0])
                scoped.append(evidence(
                    "十神", f"原局{PILLAR_LABELS[pos]}{anchor['ganzhi']}藏干本气{anchor['hidden_stems'][0]}，相对日主{day}为{base}。",
                    (mid, pos), (mid, "day"),
                ))
                observation = (
                    f"从{subject}看，可对照{annual}年的「{year_theme}」与原局{PILLAR_LABELS[pos]}的{base}。"
                )
                observation += f"本段大运主题为「{context}」。" if period else f"本段{context}。"
                action = (
                    WORK_QUESTIONS[god(day, period["ganzhi"][0])]
                    if key == "career" and period
                    else advice
                )
                cards.append(card(f"{index}-{key}", title, observation, action, [*scoped, *facts]))
        if not cards:
            cards.append(
                card(
                    f"{index}-partial",
                    "可核对的年度资料",
                    f"{annual}年，{stage}。",
                    "补齐出生时刻与起运资料后可对照完整阶段。",
                    facts,
                )
            )
        for insight in cards:
            insight["periods"] = [
                {"label": "流年", "value": annual, "range": f"{lo} 至 {hi} 前"},
                {
                    "label": "本段大运",
                    "value": period["ganzhi"] if period else stage,
                    "range": f"{a} 至 {b} 前",
                },
            ]
        result.append({"start": str(a), "end": str(b), "stage": stage, "cards": cards})
    return annual, result


@lru_cache(maxsize=512)
def paired_columns(first, second):
    def chart(columns):
        return {
            "pillars": {
                k: {"ganzhi": v} if v else None for k, v in zip(PILLAR_LABELS, columns, strict=True)
            }
        }

    return compare_pillars(chart(first), chart(second))


def pair_summary(left, right):
    first, second = (
        tuple((m["chart"]["pillars"][key] or {}).get("ganzhi", "") for key in PILLAR_LABELS)
        for m in (left, right)
    )
    # Store only one orientation of a pair. Restore the observer's column labels on return.
    if first <= second:
        hits = paired_columns(first, second)
    else:
        hits = [
            {"type": h["type"], "left": h["right"], "right": h["left"], "pair": h["pair"][::-1]}
            for h in paired_columns(second, first)
        ]
    types = list(dict.fromkeys(h["type"] for h in hits))
    return {
        "ids": [left["id"], right["id"]],
        "names": [left["name"], right["name"]],
        "types": types,
        "partial": any(None in m["chart"]["pillars"].values() for m in (left, right)),
        "headline": (
            f"{left['name']}{hits[0]['left']}与{right['name']}{hits[0]['right']}见{hits[0]['pair']}{hits[0]['type'][2:]}"
        )
        if hits
        else "已知柱位中未见四类合冲害",
    }, hits


def pair_cards(left, right, hits, scene):
    keys = {label: key for key, label in PILLAR_LABELS.items()}
    facts = [
        evidence(
            "关系",
            f"{left['name']}的{h['left']}与{right['name']}的{h['right']}见{h['pair']}（{h['type']}）。",
            (left["id"], keys[h["left"]]),
            (right["id"], keys[h["right"]]),
        )
        for h in hits
    ]
    if not facts:
        count = [sum(p is not None for p in m["chart"]["pillars"].values()) for m in (left, right)]
        facts.append(
            evidence(
                "关系",
                f"已比较{count[0]} × {count[1]}组确定柱位，查天干五合、地支六合、六冲与六害。",
                *(
                    (m["id"], k)
                    for m in (left, right)
                    for k in PILLAR_LABELS if m["chart"]["pillars"][k]
                ),
            )
        )
    types = list(dict.fromkeys(h["type"] for h in hits))
    cards = [
        card(
            "interaction",
            "双方的相处线索",
            "已知柱位中见" + "、".join(types) + "。" if types else "当前已知柱位未见所查四类组合。",
            SCENES[scene],
            facts,
        )
    ]
    for a, b in ((left, right), (right, left)):
        source, target = a["chart"]["day_master"], b["chart"]["day_master"]
        if source and target:
            g = god(source, target)
            cards.append(
                card(
                    "from-" + a["id"],
                    f"从{a['name']}看{b['name']}",
                    f"{source}日主见对方{target}日干为{g}，可从「{GOD_THEMES[g]}」讨论。",
                    SCENES[scene],
                    [
                        evidence(
                            "十神",
                            f"观察者{a['name']}：{source}{STEMS[source]}。对方{b['name']}：{target}{STEMS[target]}。以{source}为参照得到{g}。",
                            (a["id"], "day"),
                            (b["id"], "day"),
                        )
                    ],
                )
            )
    return cards


def relationship_overview(left, right, hits, scene, interaction):
    def elements(member):
        values = {}
        for key in ("day", "month", "year", "hour"):
            if pillar := member["chart"]["pillars"][key]:
                stem, branch = pillar["ganzhi"]
                values.setdefault(STEMS[stem], (key, stem))
                values.setdefault(BRANCHES[branch], (key, branch))
        return values

    first, second = elements(left), elements(right)
    shared = next((element for element in first if element in second), None)
    if shared:
        a, a_char = first[shared]
        b, b_char = second[shared]
        text = f"两人的已知柱位都见{shared}。可从一件双方都愿意投入的事谈起。"
        facts = [evidence(
            "五行",
            f"{left['name']}{PILLAR_LABELS[a]}的{a_char}和{right['name']}{PILLAR_LABELS[b]}的{b_char}都属{shared}。",
            (left["id"], a), (right["id"], b),
        )]
    else:
        text = "目前的已知柱位没有重叠的干支五行，可以先各自说出对同一件事的期待。"
        refs = [(m["id"], key) for m in (left, right) for key in PILLAR_LABELS if m["chart"]["pillars"][key]]
        facts = [evidence("五行", f"已知干支的五行分别为{'、'.join(first)}和{'、'.join(second)}。", *refs)]
    common = card("shared", "共同点", text, "回想一个双方都认可的安排，核对当时各自重视什么。", facts)
    priority = next((index for kind in ("地支六冲", "地支六害")
                     for index, hit in enumerate(hits) if hit["type"] == kind), None)
    if priority is not None:
        fact = interaction["evidence"][priority]
        text = "已知柱位见" + hits[priority]["type"][2:] + "。遇到临时变动时，可以先确认双方是否期待同样的决定时间。"
    else:
        fact = interaction["evidence"][0]
        text = "可以回看一次共同安排，看看有没有一方以为已定下来，另一方却仍在等确认。"
    return [
        common,
        card("communication", "可能卡住的地方", text, SCENES[scene], [fact]),
        card("ask", "可以这样问", RELATION_QUESTIONS[scene], SCENES[scene], [fact]),
    ]


def build_study(members, chapter, year, cycle, scene, now):
    result = {
        "version": RELATION_VERSION if chapter == "relations" else VERSION,
        "members": members,
        "chapter": chapter,
        "scene": scene,
        "cards": [],
        "segments": [],
        "pairs": [],
        "groups": [],
        "year": year,
        "period": None,
        "current_year": term_year(now),
    }
    if len(members) > 1:
        result["title"] = "双人相处" if len(members) == 2 else "多人关系"
        themes = {}
        theme_facts = {}
        columns = {label: key for key, label in PILLAR_LABELS.items()}
        for left, right in combinations(members, 2):
            summary, hits = pair_summary(left, right)
            cards = pair_cards(left, right, hits, scene)
            if len(members) > 2:
                summary["cards"] = cards
            summary["overview"] = relationship_overview(left, right, hits, scene, cards[0])
            summary["priority"] = "地支六冲" if "地支六冲" in summary["types"] else (
                "地支六害" if "地支六害" in summary["types"] else None
            )
            result["pairs"].append(summary)
            for kind in summary["types"]:
                themes.setdefault(kind, []).append(summary["ids"])
                hit = next(h for h in hits if h["type"] == kind)
                theme_facts.setdefault(kind, []).append(
                    evidence(
                        "关系",
                        f"{left['name']}的{hit['left']}与{right['name']}的{hit['right']}见{hit['pair']}（{kind}）。",
                        (left["id"], columns[hit["left"]]),
                        (right["id"], columns[hit["right"]]),
                    )
                )
            if len(members) == 2:
                result["cards"] = cards
        if len(members) > 2:
            result["group_action"] = SCENES[scene]
            result["groups"] = [
                {
                    "label": kind,
                    "pairs": ids,
                    "insight": card(
                        "group-" + kind,
                        kind,
                        f"{len(result['pairs'])}组配对中，有{len(ids)}组在已知柱位见{kind}。每组仅计一次。",
                        SCENES[scene],
                        theme_facts[kind],
                    ),
                }
                for kind, ids in sorted(themes.items(), key=lambda item: (-len(item[1]), item[0]))
                if len(ids) > 1
            ]
        return result
    member = members[0]
    chart = member["chart"]
    p = chart["major_cycles"].get("periods", [])
    birth = first_birth_instant(chart)
    minimum = term_year(birth)
    last_year = (max(result["current_year"], int(p[-1]["end"][:4])) if p
                 else max(now.year + 10, minimum + 10))
    result["bounds"] = [minimum, min(2199, last_year)]
    if chapter == "natal":
        result.update(title="命盘解读", cards=natal_cards(member))
    elif chapter == "decade":
        current = next((row for row in p if row["start"] <= str(now) < row["end"]), None)
        chosen = next((row for row in p if row["start"] == cycle), None) if cycle else current
        if cycle and chosen is None:
            raise ApiError(422, "unknown_period", "所选运段不在这份档案的时间轴内。")
        following = next((row for row in p if row["start"] > str(now)), None)
        result.update(title="十年大运", period=chosen, current_period=current, next_period=following)
        if following:
            result["next_insight"] = cycle_reading(member, following)
        if chosen:
            result["cards"] = [cycle_reading(member, chosen)]
        elif now < birth:
            result["cards"] = [card(
                "before-birth", "出生之前", "当前时点早于档案的出生日期。",
                "若日期填写有误，可以回档案修改。",
                [evidence("历法", f"出生地日期为{chart['solar_date']}，当前时点更早。")],
            )]
        elif p:
            label = "尚未起运" if following else "当前超出已排运段"
            edge = p[0]["start"] if following else p[-1]["end"]
            detail = f"首运{p[0]['ganzhi']}起于{edge}。" if following else f"最末已排运段终于{edge}。"
            result["cards"] = [
                card(
                    "before",
                    label,
                    detail,
                    "可选择时间轴上任一运柱。",
                    [
                        evidence(
                            "运", "时间轴边界（北京时间）：" + edge, (member["id"], "month")
                        )
                    ],
                )
            ]
        else:
            reason = (
                "出生时刻或交节先后尚待确认"
                if chart["major_cycles"]["status"] == "need_birth_time"
                else "未填写排大运所用的性别"
            )
            result["cards"] = [
                card(
                    "missing-cycle",
                    "起运资料待补",
                    reason + "，暂无法确定十年运段。",
                    "补充档案后可查看交运日期。",
                    [
                        evidence(
                            "运",
                            reason + "。顺逆取决于年干阴阳与性别，起运取出生与相邻节的距离。",
                            (member["id"], "year"),
                            (member["id"], "month"),
                        )
                    ],
                )
            ]
    else:
        chosen_year = year if year is not None else max(result["current_year"], minimum)
        if chosen_year < minimum:
            raise ApiError(422, "year_before_birth", "所选流年早于出生，请选择其他年份。")
        if chosen_year > result["bounds"][1]:
            raise ApiError(422, "year_out_of_range", "所选年份超出这份档案的可读区间。")
        annual, segments = annual_segments(member, chosen_year)
        result.update(title="流年解读", year=chosen_year, annual=annual, segments=segments)
    if chapter == "annual":
        result["active_segment_start"] = next(
            (segment["start"] for segment in result["segments"] if segment["start"] <= str(now) < segment["end"]),
            None,
        )
    return result
