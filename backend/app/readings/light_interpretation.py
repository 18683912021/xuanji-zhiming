import json
from pathlib import Path

from app.readings.rules import book_catalog

COPY = json.loads(Path(__file__).with_name("light_deep.json").read_text())


def describe_oracle(doc):
    r = doc.result
    if not (r.get("verse") and r.get("reading")):
        return
    doc.scope = " · ".join(filter(None, [r.get("id"), r.get("title"), r.get("topic_label")]))
    doc.summary = r["reading"]
    doc.action = ("写下自己的回答：" + r["reflection"]) if r.get("reflection") else "从签中挑一句和眼前处境相符的话，记一件可以核实的事。"
    refs = [doc.fact("/id", "签号"), doc.fact("/verse", "本签原文"), doc.fact("/reading", "项目白话", kind="编辑释义"),
            doc.fact("/topic_label", "本次主题"), doc.fact("/reflection", "本签自问", kind="编辑建议")]
    doc.section("verse", "把签文放回这件事", doc.summary, r["verse"], doc.action, refs)
    doc.section("source", "这支签出自哪里", r.get("source", ""), "", "",
                [doc.fact("/source", "签库出处", kind="项目原创"), doc.fact("/library_version", "签库版本"), refs[0]])


def describe_dice(doc):
    r = doc.result
    faces = r.get("faces") or []
    if len(faces) != 3 or not all(isinstance(f, dict) and f.get("label") and f.get("meaning") for f in faces):
        doc.notice = "旧记录保留的骰面可以核对；缺少三面映射时只显示原值。"
        return
    refs = []
    for i, (label, key) in enumerate((("动力", "planet"), ("表达方式", "sign_name"), ("生活场景", "house"))):
        refs += [doc.fact("/" + key, label + " · 原掷值"),
                 doc.fact(f"/faces/{i}/meaning", faces[i]["label"] + " · " + label, kind="项目映射")]
    planet, sign, house = faces
    doc.scope = " · ".join(f["label"] for f in faces)
    doc.summary = f"从{planet['meaning'].split('。')[0]}入手，把注意力放到{house['meaning'].split('。')[0]}。"
    doc.action = sign["meaning"].partition("。")[2] or sign["meaning"]
    if planet["id"] == "mercury" and sign["id"] == "virgo" and str(house["id"]) == "3":
        doc.action = "把没说清的事拆成一个具体问题，约对方确认下一步。"
    doc.section("three-faces", "三面合起来怎么试", doc.summary, sign["meaning"], doc.action, refs)


def describe_book(doc):
    r = doc.result
    answer = r.get("answer")
    if not answer:
        return
    entry = next((p for p in book_catalog["entries"] if p["id"] == r.get("entry_id") and p["text"] == answer), None)
    question, action = COPY["book"][entry["id"]] if entry else ("这句话让你想起哪件具体的事？", "记下第一个想到的小动作。")
    doc.scope, doc.summary, doc.action = "答案之书 · 本页", answer, action
    if not entry:
        doc.notice = "这页保存了原句，条目或版本无法完整核对。"
    doc.section("question", "读完再问自己一句", question, "", action, [
        doc.fact("/answer", "保存的原句"), doc.fact("/entry_id", "页内编号"), doc.fact("/content_version", "短句版本")])


def describe_personality(doc):
    axes = doc.result.get("axes") or []
    review = doc.result.get("review") or []
    if not axes:
        return
    doc.scope = f"本次{len(review)}道答题" if review else "历史四维分数"
    ranked = sorted(enumerate(axes), key=lambda pair: -abs(pair[1].get("left_score", 0) - pair[1].get("right_score", 0)))
    strong = ranked[0][1]
    label = strong.get("left_label") if strong.get("preference") == strong.get("left") else strong.get("right_label")
    doc.summary = f"这份答卷在「{strong['name']}」上较偏向{label}。" if label and strong.get("preference") != "X" else "答卷中两侧的选择接近，适合按实际场景对照。"
    doc.action = "选下次同类小事，试一次平常较少用的做法，记下哪种更顺手。"
    groups = [("habit", "日常较常用的做法", [pair for pair in ranked if not pair[1].get("near_midline")]),
              ("near", "接近分界时对照两种场景", [pair for pair in ranked if pair[1].get("near_midline")])]
    for key, title, group in groups:
        if not group:
            continue
        observations, scenes, refs = [], [], []
        for i, axis in group:
            left, right = axis["left_score"], axis["right_score"]
            observations.append(f"{axis['name']} · {axis['left']} {left} / {axis['right']} {right}")
            cues = COPY["axes"].get(axis["id"], [axis["left_label"], axis["right_label"]])
            scenes.append("与".join(cues) + "可以分别试一次。")
            refs.append(doc.fact(f"/axes/{i}", axis["name"], observations[-1], rule=f"本次接近分界的分差口径为 {doc.result.get('near_margin', '未保存')}。"))
            for q, row in enumerate(review):
                if row.get("axis") == axis["id"] and row.get("answer") in (0, 1):
                    refs.append(doc.fact(f"/review/{q}", row["prompt"], row["options"][row["answer"]],
                                         rule=f"本题给 {row['award']} 侧记 {row['weight']} 分。", kind="本人答题"))
        doc.section(key, title, "；".join(observations) + "。", "".join(scenes), doc.action if key == "near" else "", refs)
