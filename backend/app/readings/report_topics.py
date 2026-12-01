from dataclasses import dataclass

from app.readings import rules
from app.readings.models import Reading


@dataclass(frozen=True)
class TopicReport:
    topic: str
    title: str
    source_kind: str
    description: str
    conclusion: str
    action: str


TOPIC_REPORTS = {
    "love-style": TopicReport(
        "love", "我在亲密关系里需要什么？", "astro",
        "不需要另一人的档案。看自己表达喜欢、接受关心和保留独处空间的方式。",
        "从一次让你觉得被理解的经历找线索，看看你更希望对方先听你说、陪你做一件事，还是给你一点独处时间。",
        "写下「发生了什么、我希望对方怎么回应、我能怎么说」各一句。有伴侣时可以交流，单身时也可以回看已有的关系经验。",
    ),
    "career-direction": TopicReport(
        "career", "下一步工作值得投入什么？", "bazi",
        "用自己的八字记录，梳理值得尝试的工作方式与下一步。",
        "先选一个可以试做和验收的工作方向，把你想承担的责任、能调用的资源和完成标准分开核对。",
        "给一个真实任务写一周内的可见成果，确认负责人、资源和回看时间后再决定是否继续投入。",
    ),
    "social-boundary": TopicReport(
        "relationships", "和对方相处，哪件事该先说清？", "match-bazi",
        "用已有合盘找一个能商量的相处问题，适合伴侣、家人、朋友或合作。",
        "挑最近一次需要共同做决定的事，把彼此可调整的部分和希望提前确认的部分分别说清。",
        "让每个人各举一个例子，然后只约定一个小改变。多人合盘可从一组配对开始，别把一对的观察用到全组。",
    ),
    "choice-clarity": TopicReport(
        "choices", "两个选项，怎么比较才清楚？", "tarot",
        "从一份抽牌记录提取可以核对的比较条件和低成本尝试。",
        "给两个选项用同一套条件，先对照时间、成本和是否容易反悔，再挑出最值得核实的一项。",
        "给两个选项各写一个现实例子，圈出最不确定的一栏，找一次能低成本验证它的行动。",
    ),
    "self-pattern": TopicReport(
        "self", "什么样的节奏更适合我？", "astro",
        "从自己的本命盘看行动意愿与休息需求，对照近期真实经历。",
        "回想一个既能专注又有余力的日子，比起给自己贴标签，更值得找出那天的开始方式、任务长度和休息条件。",
        "未来三天各记一段专注和一段恢复的时间，比较哪些环境和安排有帮助。",
    ),
    "today-focus": TopicReport(
        "daily", "今天先做哪一件小事？", "daily",
        "重读原日签的牌位与正逆位，把提示化成当天可以试的一件事。",
        "先选一件自己能控制的小事来试，行动的大小以今天能完成为准。",
        "为这项行动留一个可以执行的时段，晚上记一句实际发生的事。",
    ),
}


def fact(label: str, excerpt: str) -> dict:
    return {"label": label, "excerpt": excerpt}


def planet_fact(planet: dict) -> dict:
    placement = ""
    if planet.get("sign"):
        sign = rules.zodiac(planet["sign"])
        placement = f"{sign['name']} · {sign['element']}象"
    elif names := (planet.get("range") or {}).get("signs"):
        placement = "或".join(rules.zodiac(name)["name"] for name in names) + "（出生日期范围）"
    longitude = planet.get("longitude")
    if longitude is not None:
        placement += f" · 黄经 {longitude:.2f}°"
    if house := planet.get("house"):
        placement += f" · 第 {house} 宫"
    return fact(planet["name"], placement or "这份记录未确认该星体落点。")


def tarot_fact(card: dict) -> dict:
    direction = "逆位" if card["reversed"] else "正位"
    return fact(f"{card['position']} · {card['name']}{direction}", card["meaning"])


def report_sections(template: str, reading: Reading, source_sections: list[dict]) -> list[dict]:
    spec = TOPIC_REPORTS[template]
    data = reading.result
    conclusion = spec.conclusion
    if spec.source_kind == "astro":
        targets = ("moon", "venus") if spec.topic == "love" else ("sun", "moon")
        planets = {planet["id"]: planet for planet in data["planets"]}
        evidence = [planet_fact(planets[key]) for key in targets if key in planets]
        explanation = (
            "占星文化里，月亮用于讨论情绪需要，金星用于讨论亲近与表达。"
            if spec.topic == "love" else
            "占星文化里，太阳用于观察主动投入的方向，月亮用于观察休息和熟悉感。"
        )
        if data.get("mode") == "date":
            explanation += "此盘按出生日期核算，依据保留可确认的范围。"
        anchor = planets.get("venus" if spec.topic == "love" else "moon", {})
        if sign := anchor.get("sign"):
            element = rules.zodiac(sign)["element"]
            if spec.topic == "love":
                prompt = {"火": "由谁主动提出下一次见面", "土": "什么实际行动让承诺变得可靠",
                          "风": "怎样交流才会觉得被认真听见", "水": "什么时候需要先安顿感受"}[element]
                conclusion = f"先观察一件事：{prompt}。回想一个真实相处的片段，再试着把自己的期待说出来。"
            else:
                prompt = {"火": "短时间集中投入再主动休息", "土": "固定起点和连续的专注时间",
                          "风": "交替处理信息与实际产出", "水": "安静、少变动的环境"}[element]
                conclusion = f"可以先试试{prompt}。用一次近期真实的任务检验，记录什么条件让你更容易坚持。"
    elif spec.source_kind in ("tarot", "daily"):
        evidence = [tarot_fact(card) for card in data["cards"]]
        if spec.source_kind == "daily":
            explanation = "沿用那一天保存的牌义和牌面方向，回顾时也保留当时的提示。"
            saved = data.get("daily_text") or {}
            if action := saved.get("action"):
                conclusion = action
                evidence.append(fact("原日签小行动", action))
        elif data["spread"]["id"] == "choices":
            explanation = "选项 A 和 B 分别对应各自牌位，第三张提供一个同时核对两边的角度。"
            if len(data["cards"]) == 3:
                criterion = data["cards"][2]["meaning"].split("。", 1)[0]
                conclusion = f"先用第三张牌给的线索「{criterion}」同时看两个选项。再把这句话改写成一个能用现实信息核对的条件。"
                evidence = [evidence[2], *evidence[:2]]
        else:
            explanation = "这份记录使用的是「" + data["spread"]["name"] + "」。原牌位可当作提问线索，选项仍需用现实条件对照。"
    else:
        if spec.source_kind == "bazi":
            career = [part for part in source_sections if "事业" in part["title"]]
            chosen = career or source_sections[:2]
            if career:
                conclusion = career[0]["content"].split("\n", 1)[-1]
            explanation = "优先使用原记录中的事业解读。旧命盘保留可确认的四柱和原有解释。"
        else:
            communication = [part for part in source_sections if "沟通" in part["title"]]
            if communication:
                conclusion = communication[0]["content"].split("\n", 1)[-1]
            chosen = communication + [part for part in source_sections if "共性" in part["title"] or "对照" in part["title"]]
            chosen = chosen or source_sections[:3]
            explanation = "沿用原报告中的成员和场景，用已确定柱位的关系作观察。"
        evidence = [
            item
            for part in chosen[:3]
            for item in (part.get("evidence") or [fact(part["title"], part["content"])])[:2]
        ]
    if not evidence:
        return []
    return [
        {"title": "先看结论", "content": conclusion, "evidence": evidence[:2]},
        {"title": "怎么联系到我的记录", "content": explanation, "evidence": evidence},
        {"title": "这件事可以怎么做", "content": spec.action, "evidence": evidence[:1]},
    ]
