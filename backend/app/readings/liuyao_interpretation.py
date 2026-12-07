import json
from pathlib import Path

from app.readings.rules import YAO_LABELS, YAO_NAMES, hexagram

FOCUS = json.loads(Path(__file__).with_name("liuyao_deep.json").read_text())


def describe(doc):
    lines = doc.result.get("lines") or []
    if len(lines) != 6:
        return
    refs, moving, values = [], [], []
    for index, line in enumerate(lines):
        value = line.get("value") if isinstance(line, dict) else line
        if value not in YAO_LABELS:
            return
        values.append(value)
        if value in (6, 9):
            moving.append(index)
        refs.append(doc.fact(f"/lines/{index}", YAO_NAMES[index], f"{value} · {YAO_LABELS[value]}",
                             rule="由初到上记录。6 与 9 翻转阴阳，7 与 8 保持原阴阳。"))
    analysis = doc.result.get("analysis") or {}
    focus = analysis.get("focus") or {}
    topic = focus.get("topic") or doc.request.get("topic") or "general"
    base = doc.result.get("hexagram") or hexagram(values)
    changed = doc.result.get("changed_hexagram")
    changes = "、".join(YAO_NAMES[i] for i in moving)
    doc.scope = (focus.get("label") or "按保存的六值回读") + " · " + base
    method = doc.request.get("method")
    method_ref = doc.fact("/method", "起卦方式", {"mixed": "三钱与手录混合", "manual": "手动录入", "coins": "三钱模拟"}.get(method),
                          source="request") if method else None
    kin = focus.get("kin")
    field, label = ("kin", "六亲") if kin else ("role", "所处位置")
    candidates, names = [], []
    rows = (analysis.get("base") or {}).get("lines") or []
    for n in dict.fromkeys(n for n in focus.get("positions", []) if type(n) is int and 1 <= n <= len(rows) and n <= 6):
        row = rows[n - 1]
        value = row.get(field) if isinstance(row, dict) else None
        if (kin and value != kin) or (not kin and value not in ("世", "应")):
            continue
        names.append(YAO_NAMES[n - 1] + ("" if kin else "（" + value + "）"))
        candidates.extend([refs[n - 1], doc.fact(f"/analysis/base/lines/{n - 1}/{field}", YAO_NAMES[n - 1] + label,
                                                kind="传统取用" if kin else "世应", rule=focus.get("reason", ""))])
    category = doc.fact("/analysis/focus/topic", "所问事项", focus.get("label"))
    question = doc.fact("/question", "本次所问", source="request", kind="本人自述")
    evidence = [category, question, *candidates] if candidates else [category, question, method_ref, *refs]
    if names and kin:
        sentence = "、".join(names) + f"同属{kin}，都可用来观察{focus.get('label')}。"
    elif names:
        sentence = "先看本卦的" + "和".join(names) + "。把手里能确认的事实与需要进一步核实的条件分开记录。"
    elif kin:
        sentence = "本卦没有这类明现候选，现有材料只够核对原值。"
    else:
        sentence = "这份记录能还原六个爻值及其动静，缺少可核对的世应位置。"
    if names:
        doc.summary = f"本次起得{base}，先看{'、'.join(names)}与所问事项的关系。"
    elif kin:
        doc.summary = f"{base}里未找到与本次所问对应的{kin}爻。"
    else:
        doc.summary = f"本次起得{base}，{changes + '动' if moving else '六爻均静'}。"
    if names and topic in FOCUS:
        direction, next_step = FOCUS[topic]
        doc.action = direction + next_step
    elif names:
        doc.action = f"用{'和'.join(names)}作为两个观察位置。先说清自己已确认的一项条件，再问对方是否同意这一点。"
    elif moving:
        doc.action = f"先核对{changes}在记录里的原值和变化，再考虑把哪一项现实条件重新确认一遍。"
    else:
        doc.action = "先核对保存的六爻记录，确认由初爻到上爻的顺序。"
    doc.section("focus", "这件事主要看哪里", doc.summary, sentence, "", evidence)
    salient = ([refs[i] for i in moving] if moving else refs[:]) + [
        doc.fact("/hexagram", "本卦"), doc.fact("/changed_hexagram", "变卦")]
    for i in moving:
        salient.append(doc.fact(f"/analysis/base/lines/{i}/role", YAO_NAMES[i] + "所处位置", kind="世应"))
    movement = (f"{changes}动" + (f"，{base}之{changed}。" if base and changed else "。")
                if moving else "本次是静卦，六个位置均保持原阴阳。")
    if not analysis.get("time", {}).get("day_pillar"):
        doc.notice = "没有完整日月数据，只读已保存的爻值与变化。"
    doc.section("change", "发生变化的部分", movement, "", "", salient)
    roles = []
    for i in range(6):
        ref = doc.fact(f"/analysis/base/lines/{i}/role", YAO_NAMES[i] + "所处位置", kind="世应",
                       rule="世、应区分本卦两个观察位置，双方的实际想法仍要询问本人。")
        if ref:
            roles.append(ref)
    clock_refs = [doc.fact("/analysis/time/" + key, label) for key, label in (
        ("local", "起卦地方时"), ("timezone", "排盘时区"), ("day_boundary", "换日口径"),
        ("month_pillar", "月建"), ("day_pillar", "日辰"))]
    doc.section("verify", "现在能核实什么", doc.action, "", "", evidence + roles + clock_refs + [method_ref])
