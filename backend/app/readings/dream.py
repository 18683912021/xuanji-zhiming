import re

VERSION = "dream-2"
PERSON_WORDS = (
    "男朋友", "女朋友", "陌生人", "同事", "同学", "老师", "伴侣", "朋友",
    "父亲", "母亲", "爸爸", "妈妈", "哥哥", "姐姐", "弟弟", "妹妹", "孩子", "家人",
)
PERSON = re.compile("|".join(PERSON_WORDS))


def organize_dream(text: str, mood: str | None, topic: str | None) -> dict:
    # Retain literal fragments. Word matches help recall and need confirmation.
    fragments = [part.strip() for part in re.split(r"(?<=[。！？!?；;])|\n+", text) if part.strip()]
    result = {
        "mood": mood or "",
        "fragments": [part[:200] for part in fragments[:3]],
        "people": list(dict.fromkeys(PERSON.findall(text)))[:8],
    }
    if topic:
        result["topic"] = topic
    return result
