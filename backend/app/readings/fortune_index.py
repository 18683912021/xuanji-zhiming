"""Versioned editorial scoring of the events actually scanned by the ephemeris."""
from math import floor, isfinite

INDEX_VERSION = "transit-index-v1"
DIMENSIONS = {
    "love": ("爱情", ("venus", "moon"), "先说清时间和期待，给彼此一个确认的机会。"),
    "wealth": ("财富", ("venus", "jupiter"), "回看一项已经发生的支出，再决定下一步。"),
    "career": ("事业", ("sun", "mars", "saturn"), "只选一项能推进的工作，写下可交付的一步。"),
    "study": ("学习", ("mercury", "jupiter"), "挑一个问题做十分钟练习，记录有哪里还没弄懂。"),
}
ANGLE_WEIGHT = {0: 0, 60: .6, 90: -.7, 120: 1, 180: -1}


def reference_index(events, natal, *, start, end, source, orb_limit=None, exact=False):
    planets = {body["id"] for body in natal["planets"]}
    available = natal["mode"] == "timed"
    evidence = {}
    unweighted = set()
    for event in events:
        key = event.get("id") or "~".join(str(event[field]) for field in ("first", "second", "angle", "exact_at"))
        angle = event["angle"]
        if angle not in ANGLE_WEIGHT or key in evidence:
            continue
        orb = event.get("orb")
        if not exact and (not isinstance(orb, (int, float)) or not isfinite(orb) or not orb_limit):
            unweighted.add(event["second"])
            continue
        weight = 1.0 if exact else round(max(0, 1 - abs(orb) / orb_limit), 6)
        evidence[key] = {
            "id": key, "second": event["second"], "angle": angle,
            "label": f"行运{event['transit_name']}与本命{event['natal_name']}{event['name']}",
            "local": event.get("observed_local") or event.get("local"),
            "orb": orb, "weight": weight, "angle_weight": ANGLE_WEIGHT[angle],
        }

    dimensions = []
    for key, (label, bodies, action) in DIMENSIONS.items():
        selected = [item for item in evidence.values() if item["second"] in bodies and item["weight"] > 0]
        if not available:
            reason = "需要确认出生时刻，才能计算精确行运。"
        elif not planets.issuperset(bodies) or unweighted.intersection(bodies):
            reason = "这项缺少星体或相位偏差资料。"
        else:
            reason = ""
        weighted = sum(item["weight"] * item["angle_weight"] for item in selected)
        total_weight = sum(item["weight"] for item in selected)
        value = None if reason else floor(50 + 40 * weighted / (1 + total_weight) + .5)
        dimensions.append({
            "id": key, "label": label, "bodies": bodies, "action": action,
            "value": value, "reason": reason, "events": [] if reason else selected,
        })
    values = [item["value"] for item in dimensions if item["value"] is not None]
    return {
        "version": INDEX_VERSION, "source": source, "start": start, "end": end,
        "orb_limit": orb_limit, "exact": exact, "coverage": len(values), "dimensions": dimensions,
        "overall": floor(sum(values) / len(DIMENSIONS) + .5) if len(values) == len(DIMENSIONS) else None,
    }
