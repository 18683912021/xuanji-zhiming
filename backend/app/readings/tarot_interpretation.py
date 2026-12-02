from app.readings.rules import cards, spreads
from app.readings.rules import tarot_deep as EDITORIAL


def describe(doc):
    result = doc.result
    spread = (result.get("spread") or {}).get("id", "single")
    if spread not in spreads:
        return
    drawn = result.get("cards") or []
    rows = []
    for i, card in enumerate(drawn):
        if not isinstance(card, dict):
            continue
        index, reversed_ = card.get("index"), card.get("reversed")
        if not isinstance(index, int) or not 0 <= index < len(cards) or not isinstance(reversed_, bool):
            continue
        name = cards[index][0]
        if card.get("name", name) != name:
            continue
        theme, upright, reverse = EDITORIAL["entries"][name]
        action = reverse if reversed_ else upright
        position = card.get("position") or f"第{i + 1}牌位"
        meaning = card.get("meaning") or cards[index][2 if reversed_ else 1]
        label = f"{name} · {'逆位' if reversed_ else '正位'}"
        ref = doc.fact(f"/cards/{i}", position, label, rule=meaning + EDITORIAL["limits"][int(reversed_)])
        rows.append(dict(name=name, label=label, position=position, theme=theme, action=action, meaning=meaning,
                         reversed=reversed_, ref=ref))
    if not rows:
        return
    first = rows[0]
    topic = doc.request.get("topic")
    question = doc.request.get("question") or ""
    relationship = doc.context.get("relationship")
    scene = EDITORIAL["scenes"].get(topic) or ""
    refs = [r["ref"] for r in rows]
    if topic:
        refs.append(doc.fact("/topic", "所选主题", source="request", kind="本人选择"))
    doc.scope = spreads[spread]["name"]
    doc.summary, doc.action = first["meaning"], first["action"]
    if doc.kind == "daily":
        daily = result.get("daily_text") or {}
        today, zone = doc.request.get("date"), doc.snapshot.get("configuration", {}).get("timezone") or doc.request.get("timezone")
        doc.scope = " · ".join(v for v in (today, zone, "每日一牌") if v)
        doc.summary = daily.get("insight") or first["meaning"]
        doc.action = daily.get("action") or first["action"]
        refs.append(doc.fact("/date", "日签日期", source="request"))
        doc.section("today", "今天可以留意什么", doc.summary, scene, doc.action, refs)
        for i, item in enumerate(daily.get("topics", [])[:2]):
            ref = doc.fact(f"/daily_text/topics/{i}/content", item["title"])
            doc.section(f"daily-{i}", item["title"], item["content"], "", "", [refs[0], ref])
        return
    if len(rows) < len(spreads[spread]["positions"]):
        doc.notice = "这份记录只保留了部分牌位。以下只读已确认的牌。"
        for i, r in enumerate(rows):
            doc.section(f"card-{i}", r["position"], r["meaning"], "", r["action"], [r["ref"]])
        return
    if len(rows) == 1:
        if first["name"] == "星星" and not first["reversed"] and (relationship == "朋友" or "朋友" in question) and any(word in question for word in ("联系", "修复", "和好", "开口")):
            doc.summary = "今天可以先恢复一次轻松的联系，给彼此留出慢慢熟悉的空间。"
            doc.action = "发一句「刚想起你，最近怎么样？」让对方自己选择何时回应。"
            scene = "如果回得慢，先观察几次真实交流，再决定要不要谈上次的不愉快。"
            refs.append(doc.fact("/question", "这次想问的事", source="request", kind="本人自述"))
        elif topic == "career":
            doc.action = "选工作里一件尚未完成的小事。" + first["action"]
        elif topic in ("relationships", "love"):
            doc.action = "从最近一次交流开始。" + first["action"]
        doc.section("position", first["position"] + " · " + first["theme"], doc.summary, scene, doc.action, refs)
        return
    a, b, c = rows[:3]
    contrast = (f"「{a['name']}」和「{b['name']}」方向不同。可以一边试「{a['theme']}」，一边核对「{b['theme']}」的条件。"
                if a["reversed"] != b["reversed"] else f"前两张同向，分别从「{a['theme']}」和「{b['theme']}」核对同一件事。")
    if spread == "choices":
        choices = result.get("choices") or [a["position"], b["position"]]
        standard = result.get("choice_criterion")
        criterion = f"按「{standard}」" if standard else "先约定同一项标准，再"
        doc.summary = f"{criterion}比较「{choices[0]}」的{a['theme']}和「{choices[1]}」的{b['theme']}。"
        doc.action = f"两边各试相同的时长，用同一张表记下实际投入，再对照「{c['theme']}」。"
        refs += [doc.fact("/choices/0", "方案 A"), doc.fact("/choices/1", "方案 B"), doc.fact("/choice_criterion", "共同标准")]
        titles = [choices[0], choices[1], "用同一把尺衡量"]
    elif spread == "relationship":
        doc.summary = f"先说清自己在「{a['theme']}」上的需要，再向对方核实「{b['theme']}」是否也是关注点。"
        doc.action = f"围绕「{c['theme']}」问一句「你希望我们先从哪件小事说起？」"
        titles = ["我在意的", "可以向对方核实的", "可以怎样开口"]
    elif spread == "timeline":
        doc.summary = f"把过去的「{a['theme']}」当作起点，眼下可先调整「{b['theme']}」。"
        doc.action = b["action"]
        titles = ["过去留下的条件", "现在能调整什么", "如果延续这个做法"]
    else:
        doc.summary = f"回想一件体现「{a['theme']}」的进展，再看看阻力是否和「{b['theme']}」有关。"
        doc.action = c["action"]
        titles = ["找一件真实进展", "核对阻力", "下次回顾的迹象"]
    doc.section("first", titles[0], a["meaning"], scene, a["action"], [a["ref"], *refs[3:]])
    doc.section("second", titles[1], b["meaning"] if spread != "relationship" else "可以问问这条线索是否贴近对方的经验。", contrast, b["action"], refs[:2] + refs[3:])
    doc.section("together", titles[2], doc.summary, f"若延续现在的做法，下次可观察「{c['theme']}」有没有变化。" if spread == "timeline" else c["meaning"], doc.action, refs)
