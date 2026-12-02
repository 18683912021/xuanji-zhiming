import json
from pathlib import Path

from app.readings.interpretation import resolve
from app.readings.rules import signs

GUIDES = json.loads(Path(__file__).with_name("chart_guides.json").read_text())
KINDS = {"astro", "astro-transit", "match-astro", "advanced-astro", "ziwei"}


def display(value):
    if isinstance(value, list):
        return "、".join(display(v) for v in value) or "无"
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, str) and value in signs:
        return signs[value]["name"]
    if isinstance(value, float):
        return f"{value:.5f}".rstrip("0").rstrip(".")
    return str(value)


def describe(doc):
    r = doc.result
    if doc.kind == "astro":
        key = "astro-date" if r.get("mode") == "date" else "astro-timed"
    elif doc.kind == "astro-transit":
        key = "transit-active" if r.get("active") else "transit-empty" if r.get("natal") else "transit-sky"
    elif doc.kind == "advanced-astro":
        key = r.get("method")
    else:
        key = {"ziwei": "ziwei", "match-astro": "synastry"}.get(doc.kind)
    recipe = GUIDES.get(key)
    if not recipe:
        return
    periods = (r.get("details") or {}).get("periods") or []
    palace = r.get("soul_palace", 0)
    indices = {"period": next((i for i, p in enumerate(periods) if p.get("active")), -1), "planet": 0,
               "event": 0, "overlay": 0, "palace": palace,
               "transform": next((i for i, t in enumerate(r.get("transformations") or []) if t.get("palace") == palace), -1)}
    refs, values = [], {}
    for label, path in recipe["fields"]:
        for name, index in indices.items():
            path = path.replace("@" + name, str(index))
        value = resolve(r, path)
        if value is not None and value != "" and not isinstance(value, dict):
            values[label] = display(value)
            refs.append(doc.fact(path, label, values[label]))
    if not refs:
        return
    sentence = recipe["summary"]
    for label, value in values.items():
        sentence = sentence.replace("{"+label+"}", value)
    doc.scope = " · ".join(filter(None, [recipe["title"], values.get("查询日期") or values.get("时刻") or values.get("所读年")]))
    doc.summary = sentence if "{" not in sentence else recipe["title"] + "，按这份记录仍可核对所选参数。"
    doc.action = recipe["action"]
    doc.section(key, recipe["title"], doc.summary, values.get("计算口径", ""), doc.action, refs)
