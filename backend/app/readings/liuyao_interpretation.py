import json
from pathlib import Path

from app.readings.rules import YAO_LABELS, YAO_NAMES

FOCUS = json.loads(Path(__file__).with_name("liuyao_deep.json").read_text())


def describe(doc):
    lines = doc.result.get("lines") or []
    if len(lines) != 6:
        return
    refs, moving = [], []
    for index, line in enumerate(lines):
        value = line.get("value") if isinstance(line, dict) else line
        if value not in YAO_LABELS:
            return
        if value in (6, 9):
            moving.append(index)
        refs.append(doc.fact(f"/lines/{index}", YAO_NAMES[index], f"{value} · {YAO_LABELS[value]}",
                             rule="由初到上记录。6 与 9 翻转阴阳，7 与 8 保持原阴阳。"))
    analysis = doc.result.get("analysis") or {}
    focus = analysis.get("focus") or {}
    topic = focus.get("topic") or doc.request.get("topic") or "general"
    doc.scope = (focus.get("label") or "按保存的六值回读") + " · " + (doc.result.get("hexagram") or "本次卦")
    doc.summary, doc.action = FOCUS.get(topic, FOCUS["general"])
    method = doc.request.get("method")
    method_ref = doc.fact("/method", "起卦方式", {"mixed": "三钱与手录混合", "manual": "手动录入", "coins": "三钱模拟"}.get(method),
                          source="request") if method else None
    candidates = []
    positions = [n for n in focus.get("positions", []) if isinstance(n, int) and 1 <= n <= 6]
    for n in positions:
        candidates.extend([refs[n - 1], doc.fact(f"/analysis/base/lines/{n - 1}/kin", YAO_NAMES[n - 1] + "六亲",
                                                  kind="传统取用", rule=focus.get("reason", ""))])
    category = doc.fact("/analysis/focus/topic", "所问事项", focus.get("label"))
    evidence = [category, *candidates] if category else [method_ref, *refs]
    sentence = ("、".join(YAO_NAMES[n - 1] for n in positions) + f"同属{focus.get('kin')}，都可用来观察{focus.get('label')}。"
                if positions else "本卦没有这类明现候选，现有材料只够核对原值。" if focus.get("kin")
                else "一般问题先看所记六值和动静。" if focus else "这份记录能还原六个爻值及其动静。")
    doc.section("focus", "这件事主要看哪里", doc.summary, sentence, "", evidence)
    changes = "、".join(YAO_NAMES[i] for i in moving)
    base, changed = doc.result.get("hexagram"), doc.result.get("changed_hexagram")
    salient = ([refs[i] for i in moving] if moving else refs[:]) + [
        doc.fact("/hexagram", "本卦"), doc.fact("/changed_hexagram", "变卦")]
    for i in moving:
        salient.append(doc.fact(f"/analysis/base/lines/{i}/role", YAO_NAMES[i] + "所处位置", kind="世应"))
    movement = (f"{changes}动" + (f"，{base}之{changed}。" if base and changed else "。")
                if moving else "本次是静卦，六个位置均保持原阴阳。")
    scene = "多处变化先分开记录，给每一项找一个可观察的条件。" if len(moving) > 1 else "把变化当作再次询问的线索。"
    if not analysis.get("time", {}).get("day_pillar"):
        doc.notice = "没有完整日月数据，只读已保存的爻值与变化。"
    doc.section("change", "发生变化的部分", movement, scene if moving else "可以先复核现有约定。", "", salient)
    roles = []
    for i in range(6):
        ref = doc.fact(f"/analysis/base/lines/{i}/role", YAO_NAMES[i] + "所处位置", kind="世应",
                       rule="世、应区分本卦两个观察位置，双方的实际想法仍要询问本人。")
        if ref:
            roles.append(ref)
    clock_refs = [doc.fact("/analysis/time/" + key, label) for key, label in (
        ("local", "起卦地方时"), ("timezone", "排盘时区"), ("day_boundary", "换日口径"),
        ("month_pillar", "月建"), ("day_pillar", "日辰"))]
    doc.section("verify", "现在能核实什么", doc.action,
                "把自己能核实的一项与需要请对方确认的一项各写在一行。", "", evidence + roles + clock_refs + [method_ref])
