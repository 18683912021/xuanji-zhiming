from app.readings.bazi import PILLAR_LABELS


def describe(doc):
    r = doc.result
    members = r.get("members") or []
    if not members:
        return
    people = {m["id"]: (i, m) for i, m in enumerate(members)}
    doc.scope = " · ".join(str(v) for v in ("、".join(m["name"] for m in members), r.get("title"), r.get("year"), r.get("scene") if len(members) > 1 else None) if v)
    entries = []
    chapter = r.get("chapter")
    if chapter == "relations":
        if len(members) > 2:
            entries = [(f"/groups/{i}/insight", g["insight"], "") for i, g in enumerate(r.get("groups", [])) if g.get("insight")]
        if not entries and r.get("pairs"):
            pair = r["pairs"][0]
            entries = [(f"/pairs/0/overview/{i}", c, "") for i, c in enumerate(pair.get("overview", []))]
    elif chapter == "annual":
        for i, seg in enumerate(r.get("segments") or []):
            options = seg.get("cards") or []
            card = next((c for c in options if c["id"].endswith("-overview")), options[0] if options else None)
            if card:
                entries.append((f"/segments/{i}/cards/{options.index(card)}", card, seg["start"] + " 至 " + seg["end"]))
    if not entries:
        entries = [(f"/cards/{i}", c, "") for i, c in enumerate(r.get("cards", []))]
    if chapter == "decade" and r.get("next_insight") and r.get("next_period") != r.get("period"):
        entries.append(("/next_insight", r["next_insight"], r["next_period"]["start"] + " 起"))
    for path, card, when in entries[:3]:
        refs = []
        for i, ev in enumerate(card.get("evidence") or []):
            refs.append(doc.fact(f"{path}/evidence/{i}/value", ev["rule"], rule=ev.get("source", ""), kind="规则依据"))
            for loc in ev.get("refs") or []:
                if loc["member"] in people and loc["pillar"] in PILLAR_LABELS:
                    n, m = people[loc["member"]]
                    key = loc["pillar"]
                    refs.append(doc.fact(f"/members/{n}/chart/pillars/{key}/ganzhi", m["name"] + " · " + PILLAR_LABELS[key]))
        if path.startswith("/segments/"):
            prefix = "/".join(path.split("/")[:3])
            refs.extend([doc.fact(prefix + "/start", "分段起点（北京时间）"), doc.fact(prefix + "/end", "分段终点")])
        elif chapter == "decade":
            prefix = "/next_period" if path == "/next_insight" else "/period"
            refs.extend([doc.fact(prefix + "/" + k, label) for k, label in (("ganzhi", "运柱"), ("start", "交运起点"), ("end", "运段终点"))])
        doc.section(path, card["title"], card["text"], when, card["advice"], refs)
    if doc.sections:
        doc.summary = doc.sections[0]["meaning"]
        doc.action = r.get("group_action") or doc.sections[0]["action"]
        if chapter == "relations" and len(members) == 2 and r.get("pairs"):
            ask = next((c["text"] for c in r["pairs"][0].get("overview", []) if c["id"] == "ask"), None)
            doc.action = ask or doc.action
