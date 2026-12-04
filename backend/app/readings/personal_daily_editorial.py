EDITORIAL_VERSION = "personal-daily-editorial-v2"

SUBJECTS = {
    "sun": ("行动方向", "写下今天最重要的一件事，并给它留出一段不被打扰的时间。"),
    "moon": ("情绪与休息", "在日程里留一段缓冲，观察哪些安排让你放松或紧张。"),
    "mercury": ("沟通与信息", "挑一件容易说岔的事，先核对细节，再表达自己的想法。"),
    "venus": ("关系与偏好", "留意一段关系里的期待，试着说出一项具体而温和的请求。"),
    "mars": ("行动与边界", "挑一件可在今天完成的小事，明确自己愿意投入多少精力。"),
    "jupiter": ("学习与尝试", "为想尝试的事写下一个可以当日验证的小步骤。"),
    "saturn": ("责任与安排", "检查一项长期承诺，把今天能完成的部分单独排进日程。"),
    "uranus": ("变化与弹性", "为一项可能变动的安排准备一个备选方案。"),
    "neptune": ("想象与界限", "把目前已确认的信息和自己的猜测分别写下来。"),
    "pluto": ("取舍与调整", "选一项反复占用精力的安排，考虑哪些部分可以放手。"),
}
ANGLE_NOTES = {
    0: "适合观察两种主题如何彼此加强。",
    60: "适合留意可以主动尝试的小机会。",
    90: "适合观察两个需求之间的取舍。",
    120: "适合留意哪些做法已经可以自然配合。",
    180: "适合厘清两端的期待，并寻找可以协调的部分。",
}


def interpret(events: list[dict], has_birth_time: bool) -> dict:
    if not events:
        return {
            "theme": "今天给自己留一点余量" if has_birth_time else "今天先做好一件小事",
            "focus": ("选一项已经安排好的事先完成，并留一段空档应对变化。"
                      if has_birth_time else "从手头选一件十分钟能推进的小事。做完再看看，哪一步让你更踏实。"),
            "note": None,
        }
    lead = events[0]
    theme, focus = SUBJECTS.get(lead["second"], ("观察日常变化", "选一件在意的事，记下今天能核实的一处变化。"))
    return {"theme": theme, "focus": focus, "note": ANGLE_NOTES[lead["angle"]]}
