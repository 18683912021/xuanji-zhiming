import json
import re
import secrets
from datetime import date
from pathlib import Path
from random import Random, SystemRandom

from lunar_python import Solar

from app.core.errors import ApiError

with Path(__file__).with_name("catalog.json").open(encoding="utf-8") as file:
    catalog = json.load(file)

CATALOG_VERSION = catalog["version"]
signs = {sign["id"]: sign for sign in catalog["signs"]}
with Path(__file__).with_name("tarot_catalog.json").open(encoding="utf-8") as file:
    tarot_catalog = json.load(file)
with Path(__file__).with_name("daily_tarot_editorial.json").open(encoding="utf-8") as file:
    daily_tarot_editorial = json.load(file)
with Path(__file__).with_name("tarot_deep.json").open(encoding="utf-8") as file:
    tarot_deep = json.load(file)
spreads = {spread["id"]: spread for spread in tarot_catalog["spreads"]}
cards = tarot_catalog["cards"]
with Path(__file__).with_name("light_catalog.json").open(encoding="utf-8") as file:
    light_catalog = json.load(file)
dice_catalog = light_catalog["dice"]
book_catalog = light_catalog["book"]
DICE_VERSION = dice_catalog["version"]
BOOK_VERSION = book_catalog["version"]

TRIGRAMS = ("111", "110", "101", "100", "011", "010", "001", "000")
HEXAGRAMS = (
    ("乾", "履", "同人", "无妄", "姤", "讼", "遁", "否"),
    ("夬", "兑", "革", "随", "大过", "困", "咸", "萃"),
    ("大有", "睽", "离", "噬嗑", "鼎", "未济", "旅", "晋"),
    ("大壮", "归妹", "丰", "震", "恒", "解", "小过", "豫"),
    ("小畜", "中孚", "家人", "益", "巽", "涣", "渐", "观"),
    ("需", "节", "既济", "屯", "井", "坎", "蹇", "比"),
    ("大畜", "损", "贲", "颐", "蛊", "蒙", "艮", "剥"),
    ("泰", "临", "明夷", "复", "升", "师", "谦", "坤"),
)
YAO_LABELS = {6: "老阴", 7: "少阳", 8: "少阴", 9: "老阳"}
YAO_NAMES = ("初爻", "二爻", "三爻", "四爻", "五爻", "上爻")
TAROT_THREADS = {
    "relationship": "从自己的感受开始：「{}」。把「{}」当作和对方核实的线索。下次开口时，可以用「{}」来准备第一句话。",
    "review": "回顾进展时，用「{}」找一个实例。遇到阻力时，再想想「{}」。下一步可以围绕「{}」做一次小尝试。",
    "timeline": "回头看，「{}」和哪段经历相呼应？此刻用「{}」核对眼前的处境。若沿用目前的做法，下次回顾时再观察「{}」。",
}


def zodiac(sign_id: str) -> dict:
    sign = signs.get(sign_id)
    if sign is None:
        raise ApiError(404, "sign_not_found", "星座不存在。")
    return sign


def draw_tarot(
    spread_id: str, positions: list[int] | None = None, *, seed: bytes | None = None, daily: bool = False
) -> dict:
    spread = spreads[spread_id]
    rng = SystemRandom() if seed is None else Random(seed)
    deck = rng.sample(range(len(cards)), len(cards))
    orientations = [bool(rng.getrandbits(1)) for _ in deck]
    slots = list(range(len(spread["positions"]))) if positions is None else positions
    result = []
    for slot, position in zip(slots, spread["positions"]):
        index = deck[slot]
        name, upright, reversed_text = cards[index]
        reversed_ = orientations[slot]
        position = "今日" if daily else position
        result.append(
            {
                "index": index,
                "name": name,
                "position": position,
                "reversed": reversed_,
                "meaning": reversed_text if reversed_ else upright,
                "position_note": tarot_catalog["position_notes"][position],
            }
        )
    return {"spread": spread, "cards": result}


def daily_tarot_text(card: dict) -> dict:
    index = card["index"]
    direction = int(card["reversed"])
    return {
        "version": tarot_deep["version"],
        "insight": card["meaning"],
        "action": tarot_deep["entries"][cards[index][0]][direction + 1],
        "topics": [{"title": title, "content": texts[direction]}
                   for title, texts in daily_tarot_editorial["topics"].items()],
    }


def tarot_thread(result: dict) -> str:
    if len(result["cards"]) != 3:
        return ""
    cues = [re.split(r"[，。；！？]", card["meaning"], maxsplit=1)[0] for card in result["cards"]]
    if result["spread"]["id"] == "choices":
        a, b = result.get("choices", ("选项 A", "选项 B"))
        criterion = result.get("choice_criterion", "一周内的时间投入")
        return (f"按「{criterion}」比较「{a}」和「{b}」。"
                f"A 的线索是「{cues[0]}」，B 的线索是「{cues[1]}」，"
                f"用决策牌的「{cues[2]}」想一个可以同时用于两边的问题。")
    template = TAROT_THREADS.get(result["spread"]["id"])
    return template.format(*cues) if template else ""


def tarot_action(result: dict) -> str:
    spread = result["spread"]["id"]
    if spread == "single":
        return daily_tarot_text(result["cards"][0])["action"]
    return tarot_catalog["spread_actions"].get(spread, "")


def roll_dice() -> dict:
    planet_index = secrets.randbelow(len(dice_catalog["planets"]))
    planet = dice_catalog["planets"][planet_index]
    sign = secrets.choice(dice_catalog["signs"])
    house = secrets.choice(dice_catalog["houses"])
    return {
        "planet_index": planet_index,
        "planet": planet["label"],
        "sign": sign["id"],
        "sign_name": sign["label"],
        "house": int(house["id"]),
        "mapping_version": DICE_VERSION,
        "faces": [planet, sign, house],
    }


def open_book(previous_answer: str | None = None, previous_entry_id: str | None = None) -> dict:
    entry = secrets.choice([
        page for page in book_catalog["entries"]
        if page["id"] != previous_entry_id and page["text"] != previous_answer
    ])
    return {"answer": entry["text"], "entry_id": entry["id"], "content_version": BOOK_VERSION}


def hexagram(lines: list[int]) -> str:
    lower = "".join(str(value % 2) for value in lines[:3])
    upper = "".join(str(value % 2) for value in lines[3:])
    return HEXAGRAMS[TRIGRAMS.index(upper)][TRIGRAMS.index(lower)]


def changed_yao(lines: list[int]) -> list[int]:
    return [{6: 7, 9: 8}.get(value, value) for value in lines]


def cast_liuyao(lines: list[int] | None) -> dict:
    coins = (
        None
        if lines is not None
        else [[secrets.choice((2, 3)) for _ in range(3)] for _ in range(6)]
    )
    values = lines if lines is not None else [sum(group) for group in coins]
    moving = [index for index, value in enumerate(values, start=1) if value in (6, 9)]
    changed = changed_yao(values)
    return {
        "lines": [
            {
                "number": index,
                "name": YAO_NAMES[index - 1],
                "value": value,
                "label": YAO_LABELS[value],
            }
            for index, value in enumerate(values, start=1)
        ],
        "coins": coins,
        "hexagram": hexagram(values),
        "changed_hexagram": hexagram(changed) if moving else None,
        "moving_lines": moving,
    }


def calendar_day(day: date) -> dict:
    solar = Solar.fromYmd(day.year, day.month, day.day)
    lunar = solar.getLunar()
    return {
        "date": day.isoformat(),
        "lunar": {
            "year": lunar.getYear(),
            "month": abs(lunar.getMonth()),
            "day": lunar.getDay(),
            "leap_month": lunar.getMonth() < 0,
            "label": lunar.getMonthInChinese() + "月" + lunar.getDayInChinese(),
        },
        "solar_term": lunar.getJieQi() or None,
        "mansion": {
            "name": lunar.getXiu(),
            "group": lunar.getGong() + "方" + lunar.getShou(),
            "luminary": lunar.getZheng(),
            "animal": lunar.getAnimal(),
            "basis": "traditional_civil_day_v1",
        },
        "festivals": lunar.getFestivals(),
        "gregorian_festivals": solar.getFestivals(),
    }
