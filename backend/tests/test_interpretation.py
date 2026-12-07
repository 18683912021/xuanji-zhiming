from copy import deepcopy

import pytest

from app.readings import interpretation as deep
from app.readings import rules


def fixed(spread, indexes, directions, **kwargs):
    cards = [dict(index=i, name=rules.cards[i][0], reversed=r, meaning=rules.cards[i][1 + int(r)], position=position)
             for i, r, position in zip(indexes, directions, rules.spreads[spread]["positions"])]
    return {"spread": rules.spreads[spread], "cards": cards, **kwargs}


def check(doc, result, request=None):
    roots = {"result": result, "request": request or {}, "context": doc["context"]}
    facts = {fact["id"]: fact for fact in doc["facts"]}
    assert 0 < len(doc["sections"]) <= 3
    for part in doc["sections"]:
        assert part["evidence_ids"]
        for ref in part["evidence_ids"]:
            fact = facts[ref]
            assert deep.resolve(roots[fact["source"]], fact["path"]) is not None


def test_all_card_orientations_and_spreads():
    actions = set()
    for index in range(78):
        for reverse in (False, True):
            result = fixed("single", [index], [reverse])
            doc = deep.build_document("tarot", result, {}, None, "old", reading_id="unit")
            check(doc, result)
            actions.add(doc["action"])
            assert doc["facts"][0]["path"] == "/cards/0"
            assert doc["notice"] and doc["facts"][0]["rule"]
    assert len(actions) == 156
    for spread in ("timeline", "relationship", "choices", "review"):
        result = fixed(spread, [0, 35, 77], [False, True, False], choices=["先学习", "先实习"], choice_criterion="每周用时")
        doc = deep.build_document("tarot", result, {}, None, "old", reading_id="unit")
        check(doc, result)
        assert len(doc["sections"]) == 3 and "方向不同" in doc["sections"][1]["scene"]
        if spread == "choices":
            assert doc["sections"][0]["title"] == "先学习"
            result["choices"].reverse()
            swapped = deep.build_document("tarot", result, {}, None, "old", reading_id="unit")
            assert swapped["sections"][0]["title"] == "先实习"
            assert "每周用时" in swapped["summary"]
    sample = deep.star_example()
    assert "刚想起你" in sample["action"]
    result = fixed("single", [17], [False])
    career = deep.build_document("tarot", result, {"topic": "career"}, None, "old", reading_id="unit")
    assert career["action"] != sample["action"]
    partial = deepcopy(fixed("timeline", [1, 2], [False, True]))
    doc = deep.build_document("tarot", partial, {}, None, "old", reading_id="unit")
    assert "部分牌位" in doc["notice"] and len(doc["sections"]) == 2


@pytest.mark.parametrize("reverse", [False, True])
def test_daily_uses_saved_editorial(reverse):
    result = fixed("single", [77], [reverse])
    result["daily_text"] = rules.daily_tarot_text(result["cards"][0])
    request = {"date": "2026-12-01", "timezone": "Asia/Shanghai"}
    doc = deep.build_document("daily", result, request, None, "test", reading_id="unit")
    check(doc, result, request)
    assert "2026-12-01" in doc["scope"] and doc["action"] == result["daily_text"]["action"]


def test_liuyao_finance_candidates_and_missing_chart():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.readings.liuyao import build_liuyao

    at = datetime.fromisoformat("2024-04-21T12:00:00+08:00")
    result = build_liuyao([7, 8, 7, 8, 9, 7], at, ZoneInfo("Asia/Shanghai"), topic="money")
    def read(r):
        doc = deep.build_document("liuyao", r, {"method": "mixed"}, None, "test", reading_id="test")
        check(doc, r, {"method": "mixed"})
        return doc
    doc = read(result)
    assert "家人之贲" in doc["sections"][1]["meaning"]
    assert "二爻、四爻" in doc["sections"][0]["scene"]
    paths = {f["path"]: f["value"] for f in doc["facts"]}
    assert paths["/analysis/base/lines/1/role"] == "世" and paths["/analysis/base/lines/4/role"] == "应"
    assert paths["/lines/4"] == "9 · 老阳" and paths["/analysis/base/lines/3/kin"] == "妻财"
    assert paths["/analysis/time/month_pillar"] and paths["/analysis/time/day_pillar"]
    general = read(build_liuyao([7, 8, 7, 8, 9, 7], at, ZoneInfo("Asia/Shanghai"), topic="general"))
    section = general["sections"][0]
    assert "二爻（世）" in section["scene"] and "五爻（应）" in section["scene"]
    assert "None" not in section["scene"]
    assert "result:/analysis/base/lines/1/role" in section["evidence_ids"]
    assert "result:/analysis/base/lines/4/role" in section["evidence_ids"]
    assert all(not ref.endswith("/kin") for ref in section["evidence_ids"])
    assert general["content_version"] == "deep-3"
    assert "家人" in general["summary"] and "二爻" in general["action"]
    simple = read({"lines": [8, 7, 7, 8, 7, 8]})
    assert "静卦" in simple["sections"][1]["meaning"] and "没有完整日月" in simple["notice"]
    assert all("/time" not in f["path"] for f in simple["facts"])
    result["analysis"]["focus"]["positions"] = []
    assert "没有这类明现候选" in read(result)["sections"][0]["scene"]
    multiple = read({"lines": [9, 6, 7, 8, 7, 8]})
    assert "初爻、二爻" in multiple["sections"][1]["meaning"]
    assert "初爻、二爻" in multiple["action"] and multiple["summary"] != simple["summary"]


def test_light_tools_refer_to_their_own_values_and_legacy_book():
    from app.readings import oracle, personality

    examples = {"oracle": oracle.draw_oracle("work")}
    dice = rules.dice_catalog
    faces = [next(f for f in dice[key] if f["id"] == pos) for key, pos in
             (("planets", "mercury"), ("signs", "virgo"), ("houses", "3"))]
    examples["dice"] = {"planet": "水星", "sign_name": "处女座", "house": 3, "faces": faces}
    for page in rules.book_catalog["entries"]:
        result = {"answer": page["text"], "entry_id": page["id"], "content_version": rules.BOOK_VERSION}
        check(deep.build_document("book", result, {}, None, "v", reading_id="page"), result)
    result = {"answer": "旧书页原句"}
    old = deep.build_document("book", result, {}, None, "v", reading_id="old")
    check(old, result)
    assert "无法完整核对" in old["notice"]
    questions = personality.CATALOG["questions"]
    ids = [q["id"] for q in questions]
    examples["mbti"] = personality.score(personality.PersonalityInput(
        version=personality.VERSION, order=ids, answers={q: i % 2 for i, q in enumerate(ids)}))
    for kind, result in examples.items():
        doc = deep.build_document(kind, result, {}, None, "v", reading_id="unit")
        check(doc, result)
        paths = {f["path"] for f in doc["facts"]}
        if kind == "oracle":
            assert {"/id", "/verse", "/library_version", "/reading"} <= paths
        elif kind == "dice":
            assert {"/planet", "/sign_name", "/house"} <= paths and "没说清" in doc["action"]
        else:
            assert len([p for p in paths if p.startswith("/review/")]) == 28
