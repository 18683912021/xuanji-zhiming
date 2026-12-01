from datetime import datetime
from itertools import product
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.readings.liuyao import build_liuyao, calendar_basis, palace_for
from app.readings.router import LiuyaoInput
from app.readings.rules import hexagram
from app.readings.snapshots import make_snapshot

BEIJING = ZoneInfo("Asia/Shanghai")
EXAMPLE_TIME = datetime.fromisoformat("2024-04-21T12:00:00+08:00")


def test_all_eight_palaces_follow_the_classic_sequence():
    # 《增删卜易》八宫章 grouping, checked independently of the line masks.
    expected = {
        "乾": "乾 姤 遁 否 观 剥 晋 大有",
        "坎": "坎 节 屯 既济 革 丰 明夷 师",
        "艮": "艮 贲 大畜 损 睽 履 中孚 渐",
        "震": "震 豫 解 恒 升 井 大过 随",
        "巽": "巽 小畜 家人 益 无妄 噬嗑 颐 蛊",
        "离": "离 旅 鼎 未济 蒙 涣 讼 同人",
        "坤": "坤 复 临 泰 大壮 夬 需 比",
        "兑": "兑 困 萃 咸 蹇 谦 小过 归妹",
    }
    values = {hexagram(list(lines)): list(lines) for lines in product((7, 8), repeat=6)}
    assert len(values) == 64
    for name, sequence in expected.items():
        for idx, (title, shi, ying) in enumerate(
            zip(sequence.split(), [6, 1, 2, 3, 4, 5, 4, 3], [3, 4, 5, 6, 1, 2, 1, 6], strict=True),
            start=1,
        ):
            palace = palace_for(values[title])
            assert (palace["name"], palace["order"], palace["shi"], palace["ying"]) == (name, idx, shi, ying)
            if idx in (7, 8):
                assert palace["stage"] == ("游魂" if idx == 7 else "归魂")


def test_family_to_adornment_agrees_with_the_classic_void_example():
    result = build_liuyao([7, 8, 7, 8, 9, 7], EXAMPLE_TIME, BEIJING, topic="money")
    chart = result["analysis"]
    assert (result["hexagram"], result["changed_hexagram"], result["moving_lines"]) == ("家人", "贲", [5])
    assert (chart["time"]["month_pillar"], chart["time"]["day_pillar"]) == ("戊辰", "乙卯")
    assert chart["time"]["void_branches"] == ["子", "丑"]
    assert [line["branch"] for line in chart["base"]["lines"]] == list("卯丑亥未巳卯")
    assert chart["focus"]["positions"] == [2, 4]
    line = chart["base"]["lines"][1]
    assert (line["stem"], line["kin"], line["role"]) == ("己", "妻财", "世")
    assert [mark["label"] for mark in line["marks"]] == ["旬空"]
    changed_line = chart["changed"]["lines"][4]
    assert (changed_line["branch"], changed_line["kin"], changed_line["role"]) == ("子", "父母", "应")


def test_static_and_multiple_moving_lines_keep_independent_marks_and_original_kin():
    pure = build_liuyao([7] * 6, EXAMPLE_TIME, BEIJING)
    assert not pure["analysis"]["changed"] and not pure["moving_lines"]
    last = pure["analysis"]["base"]["lines"][-1]
    assert last["stem"] == "壬" and last["branch"] == "戌"
    assert [mark["label"] for mark in last["marks"]] == ["月破", "日合"]
    # 《增删卜易》浑天甲子章 includes this pair and changes both outer and inner trigram.
    multi = build_liuyao([9, 7, 7, 7, 7, 6], EXAMPLE_TIME, BEIJING)
    assert (multi["hexagram"], multi["changed_hexagram"], multi["moving_lines"]) == ("夬", "姤", [1, 6])
    transformed = multi["analysis"]["changed"]["lines"]
    assert [(transformed[i]["branch"], transformed[i]["kin"]) for i in (0, 5)] == [("丑", "兄弟"), ("戌", "兄弟")]


def test_terms_use_shared_instant_and_day_boundary_changes_the_void_pair():
    before = datetime.fromisoformat("2024-02-04T08:27:06Z")
    exact = datetime.fromisoformat("2024-02-04T08:27:07Z")
    assert calendar_basis(before, BEIJING)["month_pillar"] == "乙丑"
    at_term = calendar_basis(exact, ZoneInfo("America/Los_Angeles"))
    assert at_term["month_pillar"] == "丙寅"
    assert at_term["day_pillar"] == calendar_basis(exact, BEIJING)["day_pillar"]
    assert at_term["terms"][0] == {"name": "立春", "time": "2024-02-04T16:27:07+08:00"}

    night = datetime.fromisoformat("2024-04-19T23:30:00+08:00")
    midnight = calendar_basis(night, BEIJING)
    early_zi = calendar_basis(night, BEIJING, "late_zi")
    assert (midnight["day_pillar"], midnight["void_branches"]) == ("癸丑", ["寅", "卯"])
    assert (early_zi["day_pillar"], early_zi["void_branches"]) == ("甲寅", ["子", "丑"])
    assert calendar_basis(night, ZoneInfo("UTC"), "late_zi")["day_pillar"] == "癸丑"


def test_mixed_cast_keeps_coin_faces_at_their_original_positions():
    lines = [6, 8, 7, 9, 7, 8]
    coins = [[2, 2, 2], None, [2, 2, 3], None, None, None]
    payload = LiuyaoInput.model_validate({"method": "mixed", "lines": lines, "coins": coins})
    result = build_liuyao(
        payload.lines, EXAMPLE_TIME, BEIJING, coins=payload.model_dump(mode="json")["coins"]
    )
    assert result["coins"] == coins
    assert [line["value"] for line in result["lines"]] == lines
    assert result["moving_lines"] == [1, 4]
    snapshot = make_snapshot("liuyao", payload.model_dump(mode="json"), result, result["analysis"]["version"])
    assert snapshot["configuration"]["method"] == "mixed"
    assert [row["path"] for row in snapshot["evidence"] if row["path"].startswith("/coins/")] == ["/coins/0", "/coins/2"]

    with pytest.raises(ValidationError, match="铜钱"):
        LiuyaoInput.model_validate({"method": "mixed", "lines": lines, "coins": [[3, 3, 3], *coins[1:]]})
    with pytest.raises(ValidationError, match="铜钱"):
        LiuyaoInput.model_validate({"method": "coins", "lines": lines, "coins": coins})
    assert LiuyaoInput.model_validate({"method": "coins", "lines": lines}).coins is None
