from importlib.metadata import version
from typing import Literal

from pydantic import BaseModel, Field

from app.readings.bazi import BAZI_VERSION, PILLAR_LABELS
from app.readings.liuyao import TEXT_SOURCE
from app.readings.rules import CATALOG_VERSION

LUNAR_VERSION = version("lunar-python")


class Source(BaseModel):
    kind: Literal["calculation", "traditional", "editorial", "random", "user"]
    name: str
    version: str | None = None
    scope: str


class Evidence(BaseModel):
    label: str
    path: str  # JSON Pointer into the saved result
    value: str


class ReadingSnapshot(BaseModel):
    schema_version: Literal[1] = 1
    input_source: str
    configuration: dict = Field(default_factory=dict)
    sources: list[Source]
    summary: str
    evidence: list[Evidence] = Field(default_factory=list)


def chart_configuration(chart: dict) -> dict:
    return {
        key: chart[key]
        for key in (
            "birth_snapshot", "birth_gender", "timezone", "time_precision", "clock_basis",
            "effective_time", "day_boundary", "hour_stem_basis", "longitude", "solar_term_basis",
        )
        if key in chart
    }


def chart_evidence(chart: dict, prefix: str = "", name: str = "") -> list[Evidence]:
    rows = [
        Evidence(label=name + label, path=f"{prefix}/pillars/{key}/ganzhi", value=pillar["ganzhi"])
        for key, label in PILLAR_LABELS.items()
        if (pillar := chart["pillars"].get(key))
    ]
    periods = chart["major_cycles"].get("periods", [])
    if periods:
        rows.append(Evidence(label=name + "起运（UTC+08:00）",
                             path=prefix + "/major_cycles/periods/0/start",
                             value=periods[0]["start"]))
    return rows


def make_snapshot(
    kind: str, request: dict, result: dict, rules_version: str, *,
    context: dict | None = None,
) -> dict:
    config = dict(context or {})
    sources = []
    evidence = []

    def source(level, name, scope, source_version=rules_version):
        sources.append(Source(kind=level, name=name, version=source_version, scope=scope))

    def fact(label, path, value):
        evidence.append(Evidence(label=label, path=path, value=str(value)))

    if kind in ("bazi", "match-bazi", "bazi-study"):
        source("calculation", "lunar-python 历法库", "公农历换算、节气与干支", LUNAR_VERSION)
        source("traditional", "子平四柱与大运规则",
               "按保存的日界、节气与时辰口径计算。时辰不明时只展示可确定的柱位。", BAZI_VERSION)
        if kind == "bazi":
            input_source = "出生档案" if request.get("profile_id") else "直接录入生辰"
            config["chart"] = chart_configuration(result)
            evidence = chart_evidence(result)
            summary = " · ".join(row.value for row in evidence if "/pillars/" in row.path)
        else:
            input_source = "历史档案快照" if config.get("source_reading_id") else "出生档案"
            if kind == "bazi-study":
                members = [(f"/members/{i}", m) for i, m in enumerate(result["members"])]
                source("editorial", "命盘说-万象有解八字解读", "解读逐项引用本次成员、柱位与时间区间。")
                config.update(chapter=result["chapter"], year=result["year"], scene=result["scene"])
                for i, segment in enumerate(result["segments"]):
                    fact("流年分段（UTC+08:00）", f"/segments/{i}", f"{segment['start']} 至 {segment['end']} · {segment['stage']}")
                if period := result.get("period"):
                    fact("大运区间（UTC+08:00）", "/period", f"{period['start']} 至 {period['end']} · {period['ganzhi']}")
                summary = "、".join(member["name"] for _, member in members)
                if result["year"]:
                    summary += f" · {result['year']}"
            else:
                members = [(f"/{key}", result[key]) for key in ("first", "second")]
                summary = " × ".join(member["name"] for _, member in members)
                for i, relation in enumerate(result["relations"]):
                    fact(relation["type"], f"/relations/{i}",
                         f"{relation['left']}与{relation['right']} · {relation['pair']}")
            config["members"] = [
                {"name": member["name"], **chart_configuration(member["chart"])}
                for _, member in members
            ]
            for path, member in members:
                evidence.extend(chart_evidence(member["chart"], path + "/chart", member["name"] + " · "))
    elif kind == "match-astro":
        input_source = "两份出生档案"
        source("calculation", "pyephemera 星历库", "分别计算两张本命盘及可用的宫头。", result["natal_version"])
        source("editorial", "命盘说-万象有解比较盘规则", "同一黄道制内逐对比较星体。议题只调整阅读顺序。")
        config.update(result["settings"])
        config["topic"] = result["topic"]["id"]
        config["members"] = [
            {"name": item["name"], "birth_snapshot": item["birth"], "location": item["location"],
             "time_precision": item["chart"]["time_precision"], "timezone": item["chart"]["timezone"],
             **({"natal_snapshot_id": item["natal_snapshot_id"]} if item.get("natal_snapshot_id") else {})}
            for item in result["members"]
        ]
        summary = " × ".join(item["name"] for item in result["members"])
        for i, item in enumerate(result["members"]):
            fact(item["slot"] + " · 出生时区", f"/members/{i}/chart/timezone", item["chart"]["timezone"])
    elif kind == "advanced-astro":
        input_source = "出生档案与本次进阶盘参数"
        config.update(result["settings"], method=result["method"], convention=result["convention"])
        config["members"] = [
            {"name": member["name"], "birth_snapshot": member["birth"],
             **{key: member["chart"][key] for key in (
                 "timezone", "time_precision", "latitude", "longitude", "place", "utc", "place_source",
             ) if key in member["chart"]}}
            for member in result["members"]
        ]
        source("calculation", "pyephemera 星历库", "本命星体、宫头与指定时刻的地心黄经。", result["natal_version"])
        source("traditional", "进阶盘计算口径", result["convention"])
        summary = " × ".join(member["name"] for member in result["members"])
        if target := result["settings"].get("target_date"):
            summary += f" · {target}"
        if chart := result["chart"]:
            if chart["local_time"]:
                fact("排盘时刻", "/chart/local_time", chart["local_time"])
            fact("上升点", "/chart/ascendant", f"{chart['ascendant']:.6f}°")
        details = result["details"]
        for key, label in (
            ("return_degree", "返照黄经"),
            ("residual", "返回残差"),
            ("ephemeris_utc", "映射星历时刻（UTC）"),
            ("solar_arc", "正向太阳弧"),
            ("sect", "昼夜盘"),
            ("age", "小限周岁"),
        ):
            if key in details:
                fact(label, f"/details/{key}", details[key])
        for index, segment in enumerate(details.get("periods", [])):
            if segment["active"]:
                fact("当前运段", f"/details/periods/{index}", f"{segment['ruler']} · {segment['start']} 至 {segment['end']}")
    elif kind == "astro":
        input_source = "录入的生辰与地点"
        source("calculation", "pyephemera 星历库", "采用当日地心黄道坐标。宫位取所选地点和宫制，相位按黄经最短角距计算。")
        config.update(birth=request["birth"], timezone=request["birth"]["timezone"],
                      time_precision=result["time_precision"], ayanamsa=result["ayanamsa"],
                      node_type=result["node_type"], place=result["place"], frame=result["frame"], profile_id=request.get("profile_id"),
                      **{key: request[key] for key in ("latitude", "longitude", "zodiac", "house_system", "orb", "extras")})
        if "place_source" in result:
            config["place_source"] = result["place_source"]
        if result["mode"] == "date":
            summary = "出生日期盘 · 日内黄经范围"
            fact("取样起点（UTC）", "/utc_start", result["utc_start"])
            fact("取样终点（UTC）", "/utc_end", result["utc_end"])
            for i, planet in enumerate(result["planets"]):
                span = planet["range"]
                fact(planet["name"], f"/planets/{i}/range", f"{span['from']:.3f}° 至 {span['to']:.3f}°")
        else:
            ascendant = result["ascendant"]
            summary = f"上升点 {ascendant:.2f}°" if ascendant is not None else "西洋本命盘 · 地心星体"
            fact("出生时刻（UTC）", "/utc", result["utc"])
            if ascendant is not None:
                fact("上升点", "/ascendant", summary)
            for i, planet in enumerate(result["planets"]):
                position = f"{planet['longitude']:.2f}°"
                if planet["house"] is not None:
                    position += f" · 第 {planet['house']} 宫"
                fact(planet["name"], f"/planets/{i}", position)
    elif kind == "guide":
        if result.get("reference"):
            input_source = "所选星座与期间重新核对"
            source("calculation", "星历与本期星座运势规则", "使用本期星历核对星座、日期、阶段及分项内容。")
        else:
            input_source = "用户正在查看的页面内容"
            source("user", result["title"], "按打开深度解读时页面提供的所选结果记录。")
        summary = result["summary"]
        for index, field in enumerate(result["facts"]):
            fact(field["label"], f"/facts/{index}/value", field["value"])
    elif kind == "astro-daily":
        event = result.get("event")
        input_source = "本人档案的单条行运" if event else "本人档案的当日行运"
        source("calculation", "pyephemera 星历库", "按当日所选时区与本命星体计算黄经和相位。", result["ephemeris_version"])
        config.update(date=result["day"], timezone=result["timezone"], day_start=result["day_start"], day_end=result["day_end"])
        if event:
            summary = f"{event['transit_name']}与本命{event['natal_name']} · {event['name']}"
            fact("星历取样", "/event/observed_local", event["observed_local"])
            fact("实测角距", "/event/separation", f"{event['separation']}°")
            fact("容许度", "/orb_limit", f"{result['orb_limit']}°")
        else:
            summary = result["overview"]["theme"]
            fact("今天可试", "/overview/action", result["overview"]["action"])
            for body, sign in result["overview"]["natal_signs"].items():
                fact("本命" + body, f"/overview/natal_signs/{body}", sign)
    elif kind == "astro-period":
        input_source = "出生档案" if result["subject"]["kind"] == "profile" else "本命盘快照"
        source("calculation", "pyephemera 星历库", result["scope"], result["ephemeris_version"])
        source("editorial", "命盘说-万象有解行运主题", "按本命星体和相位给出观察主题及行动建议。")
        config.update(**{key: result[key] for key in ("subject", "date", "period", "timezone", "utc_start", "utc_end")})
        summary = result["summary"]
        for index, event in enumerate(result["events"]):
            fact(event["transit_name"] + " · " + event["name"], f"/events/{index}", event["exact_at"])
    elif kind == "astro-transit":
        has_natal = result.get("natal") is not None
        input_source = "所选天象时刻与本命盘快照" if has_natal else "所选天象时刻"
        source("calculation", "pyephemera 星历库", "行运与本命盘采用一致黄道制。相位按最短角距取值，精确时刻以区间求根。")
        config.update(**{key: result[key] for key in ("natal_id", "natal_version", "timezone", "local", "utc", "zodiac", "orb", "days")})
        if request.get("source_transit_id"):
            config["source_transit_id"] = request["source_transit_id"]
        summary = result["local"][:16] + " · " + (f"{len(result['active'])} 组当前相位" if has_natal else "实时天象")
        fact("目标时刻（UTC）", "/utc", result["utc"])
        for index, aspect in enumerate(result["active"][:12]):
            fact(aspect["name"], f"/active/{index}", f"实际角距 {aspect['separation']:.4f}° · 偏差 {aspect['orb']:.4f}°")
    elif kind == "ziwei":
        input_source = "已保存的出生档案"
        source("calculation", "x-iztro · iztro 默认天盘", "从当地出生日期、时辰和五行局计算十二宫、星曜与运限。")
        source("traditional", "《紫微斗数全书》卷二", "用于核对命身宫、五行局及安星的传统口径。")
        config.update(birth=request["birth"], timezone=result["input"]["timezone"], day_boundary=result["rules"]["day_boundary"],
                      leap_policy=result["rules"]["leap_policy"], hour_index=result["input"]["hour_index"], profile_id=request["profile_id"])
        config.update(
            effective_date=result["input"]["effective_date"], time_precision=result["input"].get("time_precision"),
            chart_hour_index=result["input"]["chart_hour_index"], palace_month=result["palace_month"],
            gender=result["input"]["gender"],
        )
        soul = result["palaces"][result["soul_palace"]]
        body = result["palaces"][result["body_palace"]]
        summary = f"命宫 {soul['branch']} · 身宫 {body['branch']} · {result['element']}"
        fact("命宫", "/soul_palace", soul["branch"])
        fact("身宫", "/body_palace", body["branch"])
        fact("五行局", "/element", result["element"])
        for index, palace in enumerate(result["palaces"]):
            prefix = f"/palaces/{index}"
            fact(palace["name"] + " · 宫支", prefix + "/branch", palace["branch"])
            for star_index, star in enumerate(palace["major"]):
                fact(palace["name"] + " · 主星", f"{prefix}/major/{star_index}/name", star["name"])
        for index, value in enumerate(result["transformations"]):
            fact("生年化" + value["kind"], f"/transformations/{index}/star", value["star"])
        if (decadal := result["period"]["decadal"]) and decadal.get("age_range"):
            fact("排盘年大限虚岁", "/period/decadal/age_range", "–".join(map(str, decadal["age_range"])))
    elif kind in ("tarot", "daily"):
        if kind == "daily":
            input_source = "自然日"
        else:
            selection_sources = {"manual": "手动选牌", "quick": "快速抽牌", "mixed": "手选后快速补齐"}
            input_source = selection_sources.get(request.get("selection_method")) or (
                "手动选牌" if request.get("positions") else "自动抽牌"
            )
        source("random", "塔罗洗牌与正逆位", "使用一次洗牌的牌序与正逆位，本次牌位和牌义随结果保存。", "tarot-v1")
        source("editorial", "命盘说-万象有解塔罗牌义与牌位文案", "按本次牌和牌位作象征性解读。")
        if kind == "daily":
            config.update(date=request["date"], time_precision="day")
            if daily_text := result.get("daily_text"):
                config["content_version"] = daily_text["version"]
                source("editorial", "命盘说-万象有解每日塔罗", "按本次牌义、牌组和方向提供启发与行动。", daily_text["version"])
                fact("今日启发", "/daily_text/insight", daily_text["insight"])
                fact("小行动", "/daily_text/action", daily_text["action"])
        else:
            config["spread"] = result["spread"]["name"]
            if request.get("positions"):
                config["positions"] = request["positions"]
            if result.get("choices"):
                config["choices"] = result["choices"]
                config["choice_criterion"] = result["choice_criterion"]
                fact("共同标准", "/choice_criterion", result["choice_criterion"])
            if result.get("action"):
                fact("可试的小行动", "/action", result["action"])
        cards = [f"{card['name']} · {'逆位' if card['reversed'] else '正位'}" for card in result["cards"]]
        summary = " / ".join(cards)
        for i, (card, label) in enumerate(zip(result["cards"], cards, strict=True)):
            position = card["position"]
            if result.get("choices") and i < 2:
                position += " · " + result["choices"][i] if position != result["choices"][i] else ""
            fact(f"第 {i + 1} 牌位 · {position}", f"/cards/{i}", label)
    elif kind == "liuyao":
        if request.get("method") == "mixed":
            input_source = "三钱模拟与手录，各爻保留原输入"
        elif request.get("coins") is not None:
            input_source = "逐轮三钱模拟与已确认的六爻"
        elif request.get("method") == "manual":
            input_source = "手动录入的六个爻值"
        else:
            input_source = "六个爻值" if request.get("lines") is not None else "服务端三钱模拟"
        if request.get("method"):
            config["method"] = request["method"]
        source("traditional", "三钱起卦与阴阳变爻", "由初爻到上爻，以 6、9 为动爻，翻转对应阴阳。")
        summary = result["hexagram"] + (f" → {result['changed_hexagram']}" if result["changed_hexagram"] else " · 静卦")
        for i, line in enumerate(result["lines"]):
            fact(line["name"], f"/lines/{i}", f"{line['value']} · {line['label']}")
        for i, coins in enumerate(result.get("coins") or []):
            if coins is not None:
                fact(f"{result['lines'][i]['name']}钱面", f"/coins/{i}", " + ".join(map(str, coins)))
        if analysis := result.get("analysis"):
            clock = analysis["time"]
            config.update(timezone=clock["timezone"], time_precision="second", date=clock["local"][:10],
                          cast_time=clock["local"], day_boundary=clock["day_boundary"], topic=analysis["focus"]["topic"])
            source("traditional", TEXT_SOURCE, "八宫卦序、纳甲、世应、六亲、月破、旬空和用神类别。")
            source("calculation", "lunar-python 历法库", "交节时刻与所选当地日界的干支。", analysis["calendar_version"])
            palace = analysis["base"]["palace"]
            fact("归宫", "/analysis/base/palace", f"{palace['name']}宫{palace['element']} · {palace['stage']}")
            fact("月建", "/analysis/time/month_pillar", clock["month_pillar"])
            fact("日辰", "/analysis/time/day_pillar", clock["day_pillar"])
            fact("旬空", "/analysis/time/void_branches", "、".join(clock["void_branches"]))
    elif kind == "oracle":
        input_source = "问题与处境主题"
        config.update(topic=result["requested_topic"], drawn_from=result["drawn_from"])
        source("editorial", result["source"], "签题、签文、白话释义和自问提示均为项目原创内容。")
        source("random", "按主题筛选后随机抽取", f"从{result['pool_label']}签库的 {result['candidate_count']} 条候选中抽取并保存原结果。")
        summary = result["verse"]
        fact("本次签题", "/title", result["title"])
        fact("签号", "/id", result["id"])
        fact("抽取范围", "/drawn_from", result["pool_label"])
    elif kind == "dice":
        input_source = "问题（可选）"
        source("random", "行星、星座、宫位三枚骰子", "分别从各自候选集中随机取值。")
        source("editorial", "命盘说-万象有解星骰十二面映射", "按动力、表达方式、生活场景阅读本次结果。", result.get("mapping_version", CATALOG_VERSION))
        summary = f"{result['planet']} · {result['sign_name']} · 第{result['house']}宫"
        for label, key in (("行星", "planet"), ("星座", "sign_name"), ("宫位", "house")):
            fact(label, "/" + key, result[key])
    elif kind == "book":
        input_source = "问题（可选）"
        source("editorial", "命盘说-万象有解答案之书", "从短句库抽取，连续翻页时排除上一句。", result.get("content_version"))
        summary = result["answer"]
        fact("本次抽取", "/answer", summary)
        if entry_id := result.get("entry_id"):
            fact("短句编号", "/entry_id", entry_id)
    elif kind == "mbti":
        input_source = f"本人选择的 {len(result['review'])} 道原题选项"
        config.update(version=result["version"], near_margin=result["near_margin"])
        source("editorial", "命盘说-万象有解四维偏好题库", "项目题库、计分方向与权重随本次结果保存。")
        summary = "本次偏好 · " + result["pattern"]
        for i, axis in enumerate(result["axes"]):
            fact(axis["name"], f"/axes/{i}", f"{axis['left']} {axis['left_score']} / {axis['right']} {axis['right_score']}")
    else:
        input_source = "本人梦境与醒后感受"
        source("user", "本人填写", "保存梦境与醒后感受。", None)
        summary = "私人梦境记录"
        if result.get("mood"):
            summary = "醒来的感受 · " + result["mood"]
            fact("醒后感受", "/mood", result["mood"])
        if result.get("topic"):
            fact("本人所选主题", "/topic", result["topic"])

    return ReadingSnapshot(
        input_source=input_source, configuration=config, sources=sources, summary=summary, evidence=evidence,
    ).model_dump(mode="json")
