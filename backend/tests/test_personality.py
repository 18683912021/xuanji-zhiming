from app.readings.personality import CATALOG, PersonalityInput, score


def test_weighted_hand_sample_reversed_options_and_order_invariance():
    subsets = {"energy": set(range(1, 8)), "information": {1, 2, 3, 4}, "decision": {1, 2, 3}, "pace": set()}
    questions = CATALOG["questions"]
    answers = {
        question["id"]: int((int(question["id"].split("-")[1]) not in subsets[question["axis"]]) ^ question["reverse"])
        for question in questions
    }
    order = [item["id"] for item in questions]
    first = score(PersonalityInput(version=CATALOG["version"], order=order, answers=answers))
    reverse = score(PersonalityInput(version=CATALOG["version"], order=order[::-1], answers=answers))

    assert first["pattern"] == "ESXP"
    assert set(first["candidates"]) == {"ESTP", "ESFP"}
    assert [(axis["left_score"], axis["right_score"]) for axis in first["axes"]] == [(8, 0), (5, 3), (4, 4), (0, 8)]
    assert [axis["near_midline"] for axis in first["axes"]] == [False, True, True, False]
    assert reverse["axes"] == first["axes"]
    assert reverse["review"] == first["review"][::-1]
    inverted = score(PersonalityInput(version=CATALOG["version"], order=order, answers={k: 1 - v for k, v in answers.items()}))
    assert inverted["pattern"] == "INXJ"
