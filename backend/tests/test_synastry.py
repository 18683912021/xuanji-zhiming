from app.readings.synastry import compare_planets, overlays, separation_range


def member(slot, planet, cusps=None):
    return {"slot": slot, "chart": {"planets": [{"id": "sun", **planet}], "cusps": cusps or []}}


def test_comparison_checks_wrapped_angles_and_inclusive_orb():
    first = member("A", {"longitude": 359})
    second = member("B", {"longitude": 1})

    assert separation_range((359, 359), (1, 1)) == (2, 2)
    assert separation_range((179, 181), (0, 0)) == (179, 180)
    assert compare_planets(first, second, 1.999)[0] == []
    aspects, uncertain = compare_planets(first, second, 2)
    assert aspects[0]["separation"] == [2, 2]
    assert aspects[0]["max_deviation"] == 2
    assert uncertain == 0

    unknown_time = member("B", {"longitude": None, "range": {"from": 358, "to": 3}})
    assert compare_planets(first, unknown_time, 3) == ([], 1)
    assert compare_planets(first, unknown_time, 4)[0][0]["separation"] == [0, 4]


def test_date_range_requires_one_receiving_house_for_every_position():
    cusps = [float((350 + index * 30) % 360) for index in range(12)]
    receiver = member("B", {"longitude": 10}, cusps)
    sender = member("A", {"longitude": None, "range": {"from": 355, "to": 5}})

    assert overlays(sender, receiver) == [{
        "planet": "sun", "house": 1, "cusps": [350, 20], "longitude": [355, 5], "from": "A", "to": "B",
    }]
    assert overlays(receiver, sender) == []
    sender["chart"]["planets"][0]["range"]["to"] = 20
    assert overlays(sender, receiver) == []
