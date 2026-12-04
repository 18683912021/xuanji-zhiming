import json
from uuid import UUID

from app.agent.prompts import READING_LABELS
from app.agent.schemas import Citation
from app.readings.models import ReadingReport

ASTRO_KEYS = (
    "mode", "time_precision", "zodiac", "ayanamsa", "house_system", "orb", "node_type",
    "frame", "ascendant", "midheaven", "cusps", "planets", "aspects",
)
BAZI_KEYS = ("pillars", "day_master", "elements", "day_boundary", "clock_basis", "time_precision")
BODIES = {
    "sun": "太阳", "moon": "月亮", "mercury": "水星", "venus": "金星", "mars": "火星",
    "jupiter": "木星", "saturn": "土星", "uranus": "天王星", "neptune": "海王星",
    "pluto": "冥王星", "chiron": "凯龙星", "true_node": "真北交点", "mean_node": "平均北交点",
}
FACT_FIELDS = {
    "position": "位置", "name": "名称", "label": "名称", "meaning": "释义", "value": "爻值",
    "ganzhi": "干支", "kin": "六亲", "branch": "地支", "role": "世应", "moving": "动爻",
    "longitude": "黄经", "range": "范围", "sign": "星座", "house": "宫位", "angle": "标准角",
    "separation": "实际角距", "max_deviation": "最大偏差", "deviation": "偏差", "orb": "容许度",
    "exact_at": "精确时刻（UTC）", "phase": "状态", "from": "起点", "to": "终点",
    "start": "起始", "end": "截止", "ruler": "主星", "title": "标题", "text": "解读",
    "transit_longitude": "行运黄经", "natal_longitude": "本命黄经", "observed_local": "当地取样时刻",
}


def select(result: dict, keys: tuple[str, ...]) -> dict:
    return {key: result[key] for key in keys if key in result}


def evidence_text(value) -> str:
    if isinstance(value, str):
        return value[:1100]
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))[:1100]


def evidence_excerpt(value) -> str:
    if not isinstance(value, dict):
        return evidence_text(value)
    rows = []
    for key, item in value.items():
        if item is None:
            continue
        if key == "reversed":
            rows.append("逆位" if item else "正位")
        elif key == "within_orb":
            rows.append("在容许度内" if item else "超出容许度")
        elif label := FACT_FIELDS.get(key):
            if isinstance(item, bool):
                item = "是" if item else "否"
            elif isinstance(item, list):
                item = " 至 ".join(str(entry) for entry in item)
            elif isinstance(item, dict):
                if "from" in item and "to" in item:
                    item = f"{item['from']}° 至 {item['to']}°" + ("（跨 0°）" if item.get("wraps_zero") else "")
                else:
                    continue
            if key in ("longitude", "angle", "separation", "max_deviation", "deviation", "orb",
                       "transit_longitude", "natal_longitude"):
                item = f"{item}°"
            if key == "phase":
                item = {"exact": "精确", "applying": "入相", "separating": "出相", "stationary": "变化很小"}.get(item, item)
            rows.append(f"{label} · {item}")
    return "\n".join(rows)[:1100] or evidence_text(value)


def report_snapshot(report: ReadingReport) -> tuple[dict, dict[str, Citation]]:
    version = str(report.source.get("template_version") or "已保存版本")
    facts = {}
    for index, section in enumerate(report.sections, start=1):
        title = str(section.get("title") or f"第 {index} 节")
        content = section.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        ident = f"{report.id}#section/{index}"
        facts[ident] = Citation(
            id=ident, title=title, source=report.title, version=version, report_id=report.id,
            pointer=f"/sections/{index - 1}", excerpt=evidence_text(content),
        )
    return {
        "kind": "report", "label": report.title, "rules_version": version,
        "sources": [{"name": "当前引用的已保存报告"}],
        "result": {"category": report.category},
    }, facts


def reading_snapshot(reading, dream_context: dict | None = None) -> tuple[dict, dict[str, Citation]]:
    kind, result = reading.kind, reading.result
    meta = reading.snapshot or {}
    sources = meta.get("sources") or []
    method = "、".join(item["name"] for item in sources[:3]) or "命盘说-万象有解体验快照"
    root = str(reading.id)
    facts = {}

    def fact(pointer: str, title: str, value):
        if value is None:
            return
        source_id = root + "#" + pointer
        facts[source_id] = Citation(
            id=source_id, title=title, source=method, version=reading.rules_version,
            reading_id=reading.id, pointer=pointer, excerpt=evidence_excerpt(value),
        )

    def listed(items, path, labels):
        for i, item in enumerate(items or []):
            fact(f"{path}/{i}", labels(item), item)

    def astro(chart, prefix="", who=""):
        clean = select(chart or {}, ASTRO_KEYS)
        for key, label in (("ascendant", "上升"), ("midheaven", "天顶"), ("house_system", "宫位制"),
                           ("time_precision", "时刻精度"), ("zodiac", "黄道制")):
            fact(f"{prefix}/{key}", who + label, clean.get(key))
        listed(clean.get("planets"), prefix + "/planets", lambda p: who + p["name"])
        listed(clean.get("aspects"), prefix + "/aspects", lambda p: who + aspect_title(p))
        if len(clean.get("aspects", [])) > 12:
            clean["aspects"] = clean["aspects"][:12]
        return clean

    def bazi(chart, prefix="", who=""):
        clean = select(chart or {}, BAZI_KEYS)
        for key, title in (("year", "年柱"), ("month", "月柱"), ("day", "日柱"), ("hour", "时柱")):
            fact(prefix + "/pillars/" + key, who + title, clean.get("pillars", {}).get(key))
        for key, title in (("day_boundary", "日界"), ("time_precision", "出生时间精度")):
            fact(prefix + "/" + key, who + title, clean.get(key))
        return clean

    def aspect_title(item):
        return BODIES.get(item["first"], item["first"]) + " · " + item["name"] + " · " + BODIES.get(item["second"], item["second"])

    original_question = reading.request_data.get("question", "")
    if kind in ("tarot", "daily"):
        clean = select(result, ("spread", "cards", "choices", "choice_criterion", "action"))
        choices = result.get("choices", [])
        for i, card in enumerate(clean.get("cards", [])):
            position = choices[i] if i < len(choices) else card["position"]
            direction = "逆位" if card["reversed"] else "正位"
            fact(f"/cards/{i}", f"第 {i + 1} 牌位 · {position} · {card['name']} · {direction}", card)
        fact("/spread", "本次牌阵", clean.get("spread"))
        fact("/choice_criterion", "共同标准", clean.get("choice_criterion"))
        fact("/action", "可试的小行动", clean.get("action"))
        if daily_text := result.get("daily_text"):
            clean["daily_text"] = select(daily_text, ("version", "insight", "action"))
            fact("/daily_text/insight", "今日启发", daily_text.get("insight"))
            fact("/daily_text/action", "今日小行动", daily_text.get("action"))
    elif kind == "liuyao":
        clean = select(result, ("hexagram", "changed_hexagram", "moving_lines", "lines", "coins"))
        fact("/hexagram", "本卦", clean.get("hexagram"))
        fact("/changed_hexagram", "变卦", clean.get("changed_hexagram"))
        fact("/moving_lines", "动爻", clean.get("moving_lines"))
        listed(clean.get("lines"), "/lines", lambda line: line.get("name", "所录爻"))
        if analysis := result.get("analysis"):
            clean["analysis"] = select(analysis, ("version", "base", "changed", "focus"))
            for chapter, title in (("base", "本卦"), ("changed", "变卦")):
                if section := analysis.get(chapter):
                    listed(section["lines"], f"/analysis/{chapter}/lines",
                           lambda line: title + " · 第 " + str(line["position"]) + " 爻")
    elif kind == "oracle":
        clean = select(result, ("title", "verse", "reading", "topic_label", "reflection", "library_version"))
        fact("/verse", "本次签文", result.get("verse"))
        fact("/reading", "签文释义", result.get("reading"))
    elif kind == "dice":
        clean = select(result, ("planet", "sign", "sign_name", "house", "mapping_version", "faces"))
        listed(clean.get("faces"), "/faces", lambda item: item.get("label", "骰面"))
        if not clean.get("faces"):
            for key, title in (("planet", "行星位"), ("sign_name", "星座"), ("house", "宫位")):
                fact("/" + key, title, clean.get(key))
    elif kind == "book":
        clean = select(result, ("answer", "entry_id", "content_version"))
        fact("/answer", "本次翻页", result.get("answer"))
    elif kind == "astro":
        clean = astro(result)
    elif kind == "match-astro":
        clean = select(result, ("settings", "topic", "uncertain_pairs", "natal_version"))
        clean["members"] = [
            {"slot": member["slot"], "chart": astro(member.get("chart"), f"/members/{i}/chart", member["slot"] + " · ")}
            for i, member in enumerate(result.get("members", []))
        ]
        listed(result.get("aspects"), "/aspects", aspect_title)
        clean["aspects"] = result.get("aspects", [])[:10]
        overlays = result.get("overlays", [])
        listed(overlays, "/overlays", lambda item: f"{item['from']} · {BODIES.get(item['planet'], item['planet'])}落{item['to']}第 {item['house']} 宫")
        clean["overlays"] = overlays[:10]
    elif kind == "guide":
        clean = select(result, ("subject", "title", "summary", "facts"))
        for index, field in enumerate(clean["facts"]):
            fact(f"/facts/{index}/value", field["label"], field["value"])
    elif kind == "astro-daily":
        clean = select(result, ("day", "timezone", "day_start", "day_end", "orb_limit", "ephemeris_version", "event", "overview"))
        if event := clean.get("event"):
            fact("/event", event["transit_name"] + "与本命" + event["natal_name"] + " · " + event["name"], event)
        if overview := clean.get("overview"):
            for body, sign in overview["natal_signs"].items():
                fact(f"/overview/natal_signs/{body}", "本命" + body + "星座", sign)
            fact("/overview/theme", "当天的观察重点", overview["theme"])
            fact("/overview/action", "今天可以试试", overview["action"])
        fact("/timezone", "当日分析时区", result["timezone"])
        fact("/day_start", "当日起点（UTC）", result["day_start"])
        fact("/day_end", "次日起点（UTC）", result["day_end"])
    elif kind == "astro-period":
        clean = select(result, ("date", "period", "start", "end", "timezone", "ephemeris_version", "summary", "action"))
        for key, label in (("period", "行运周期"), ("start", "周期开始"), ("end", "周期结束"), ("timezone", "观察时区")):
            fact("/" + key, label, clean.get(key))
        clean["events"] = [
            select(event, ("transit_name", "natal_name", "name", "date", "exact_at", "angle", "day_marks"))
            for event in (result.get("events") or [])[:12]
        ]
        listed(clean["events"], "/events", lambda event: " · ".join(
            event.get(key, "") for key in ("transit_name", "name", "natal_name") if event.get(key)
        ))
    elif kind == "astro-transit":
        clean = select(result, ("zodiac", "orb", "local", "window_end", "timezone", "moving", "natal_version"))
        if result.get("natal"):
            clean["natal"] = astro(result["natal"], "/natal", "本命 · ")
        for key, label in (("active", "当前 · "), ("upcoming", "将至 · ")):
            listed(result.get(key), "/" + key, lambda item: label + aspect_title(item))
            clean[key] = result.get(key, [])[:8]
    elif kind == "advanced-astro":
        clean = select(result, ("method", "convention", "version"))
        if result.get("chart"):
            clean["chart"] = astro(result["chart"], "/chart")
        clean["details"] = select(result.get("details", {}), (
            "tie_points", "houses_defined", "body", "birth_degree", "return_degree",
            "residual", "mapped_days", "houses_basis", "solar_arc", "sect", "solar_altitude",
        ))
        for i, period in enumerate(result.get("details", {}).get("periods", [])):
            if period["active"]:
                active = select(period, ("house", "ruler", "start", "end", "sign", "age"))
                clean["active_period"] = active
                fact(f"/details/periods/{i}", "当前运段", active)
    elif kind == "bazi":
        clean = bazi(result)
    elif kind == "match-bazi":
        clean = {
            side: bazi(result[side]["chart"], f"/{side}/chart", slot)
            for side, slot in (("first", "甲方 · "), ("second", "乙方 · "))
        }
        clean["relations"] = result.get("relations", [])[:14]
        listed(clean["relations"], "/relations", lambda item: item["type"])
    elif kind == "bazi-study":
        clean = select(result, ("chapter", "year", "scene", "groups", "segments"))
        clean["charts"] = [
            {"slot": i + 1, "chart": bazi(member["chart"], f"/members/{i}/chart", f"成员 {i + 1} · ")}
            for i, member in enumerate(result.get("members", []))
        ]
        clean["cards"] = [select(item, ("id", "title", "text")) for item in result.get("cards", [])[:10]]
        listed(clean["cards"], "/cards", lambda item: item["title"])
    elif kind == "ziwei":
        clean = select(result, ("soul_palace", "body_palace", "soul_star", "body_star", "element", "direction"))
        clean["palaces"] = [select(item, ("name", "branch", "major", "soul", "body", "decade")) for item in result.get("palaces", [])]
        listed(clean["palaces"], "/palaces", lambda item: item["name"] + "宫")
        fact("/transformations", "本命四化", result.get("transformations"))
    elif kind == "mbti":
        clean = select(result, ("pattern", "axes", "candidates"))
        fact("/pattern", "本次答卷的偏好组合", clean.get("pattern"))
        fact("/axes", "四个维度的作答分布", clean.get("axes"))
    elif kind == "dream":
        if dream_context is None:
            clean = {}
        else:
            clean = {
                key: dream_context[key] for key in ("scenes", "people", "feelings") if dream_context.get(key)
            }
            if dream_context.get("include_original"):
                clean["text"] = reading.request_data.get("text", "")
            if dream_context.get("include_topic") and result.get("topic"):
                clean["topic"] = result["topic"]
            for key, title in (
                ("scenes", "已核对的梦境片段"), ("people", "已核对的人物"), ("feelings", "已核对的感受"),
                ("text", "本人选用的梦境原文"), ("topic", "本人选用的主题"),
            ):
                fact("/" + key, title, clean.get(key))
    else:
        clean = {}

    situation = reading.request_data.get("situation") or {}
    return {
        "kind": kind, "label": READING_LABELS[kind], "original_question": original_question,
        "situation": select(situation, ("stage", "horizon", "relationship")) if isinstance(situation, dict) else {},
        "result": clean, "rules_version": reading.rules_version, "sources": sources,
    }, facts


def citation_reading_id(data: dict) -> str | None:
    if data.get("report_id"):
        return None
    if data.get("reading_id"):
        return data["reading_id"]
    try:
        return str(UUID(data.get("id", "")))
    except (TypeError, ValueError, AttributeError):
        return None
