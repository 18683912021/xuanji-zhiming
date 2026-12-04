from bisect import insort
from dataclasses import dataclass
from math import hypot, sumprod

from openai import AsyncOpenAI, OpenAIError
from sqlalchemy import select

from app.agent.models import EMBEDDING_DIMENSIONS, KnowledgeChunk
from app.agent.prompts import ROLES
from app.agent.schemas import Citation
from app.core.config import Settings

# Original editorial knowledge with stable references for the first release.
SEED_CHUNKS = [
    (
        "tarot-positions",
        "tarot",
        "牌位与牌阵",
        "先读清牌位对问题的限定，再将同一牌阵内的线索联系起来。过去、现在、未来是观察层次，未来位置不代表已经确定的事件。",
        ["牌位", "牌阵", "过去", "现在", "未来"],
    ),
    (
        "tarot-orientation",
        "tarot",
        "正位与逆位",
        "正位和逆位可以提示同一主题的不同表达。逆位可用来观察受阻、过度或尚在发展中的环节，再结合牌位和具体问题核对。",
        ["正位", "逆位", "反向"],
    ),
    (
        "astrology-houses",
        "astrologer",
        "宫位",
        "宫位指盘面中与不同生活领域相对应的区域。第七宫常用来谈一对一的关系与合作。个人解读还需查看宫制、宫头、所在行星和宫主。",
        ["宫位", "第七宫", "合作", "宫主"],
    ),
    (
        "astrology-aspects",
        "astrologer",
        "行星与相位",
        "相位描述两颗天体在黄道经度上的角距。判断时需要实际经度、相位类型和容许度。仅有太阳星座时无法确定个人盘中的相位。",
        ["相位", "行星", "容许度", "刑", "冲", "合相"],
    ),
    (
        "divination-lines",
        "diviner",
        "本卦、动爻与变卦",
        "爻从初爻往上记录。老阴、老阳为动爻，分别变为阳、阴。所有动爻翻转后得到变卦。六爻均静时保留本卦。",
        ["本卦", "变卦", "动爻", "静卦", "六爻", "老阴", "老阳"],
    ),
    (
        "divination-verse",
        "diviner",
        "签文与问题",
        "可以从签文的具体意象出发，记录它和问题中哪项可验证的事实相关。签文为传统文化形式，解释可以随问题产生不同阅读角度。",
        ["问签", "签文", "签", "意象"],
    ),
    (
        "dream-observation",
        "dream",
        "记录梦境时的情绪",
        "可以把梦里的画面、醒来时的感觉和最近的生活线索分开写。讨论意象时，优先询问它对本人意味着什么。",
        ["梦境", "醒来", "情绪", "感受"],
    ),
    (
        "dream-road",
        "dream",
        "道路与移动",
        "回到梦中具体的地点与移动方向。问本人那段路更像是探索、等待，还是赶时间。也可以允许它没有特别联想。",
        ["道路", "路上", "迷路", "车站", "赶车", "走在", "寻找出口"],
    ),
    (
        "dream-water",
        "dream",
        "雨与水",
        "先问梦中的水是安静、流动还是让人难受。把感受到的声音、温度或距离分开记录，再请本人说它使自己想到什么。",
        ["下雨", "雨声", "雨水", "海水", "河流", "游泳", "洪水"],
    ),
    (
        "dream-flight",
        "dream",
        "飞翔与下落",
        "请本人区分飞翔、悬空或跌落，再问当时感到轻松、害怕还是难以判断。不同感受可以导向不同的个人联想。",
        ["飞翔", "飞行", "低空飞", "坠落", "悬空", "跌落"],
    ),
    (
        "dream-meeting",
        "dream",
        "遇见与告别",
        "先确认梦里见到的是熟人、陌生人还是身份不明的人。问互动中最清楚的动作或一句话，再听本人是否愿意谈现实联想。",
        ["遇见", "告别", "陌生人", "久未见", "重逢", "敲门"],
    ),
    (
        "report-chart-basis",
        "report",
        "核对排盘口径",
        "读报告时可先核对盘型、时区和计算口径，分清已确定的盘面字段与输入缺失导致的空项。",
        ["报告", "四柱", "命盘", "星盘", "时辰"],
    ),
    (
        "divination-dice",
        "diviner",
        "星骰三面",
        "星骰分别呈现动力、表达方式和生活场景。按行星位、星座、宫位核对本轮三个骰面的名称和原释义，再结合提问。",
        ["星骰", "骰面", "行星位", "生活场景", "北交点", "南交点"],
    ),
    (
        "astrology-timing",
        "astrologer",
        "本命、比较与行运",
        "本命盘记录当时的出生信息和盘面。比较盘以 A、B 分开记录星体与落宫。行运把所选时刻的星体与本命星体对照。入相、出相和精确时刻须以计算记录为依据。",
        ["行运", "比较盘", "落宫", "入相", "出相", "精确时刻"],
    ),
    (
        "report-unknown-fields",
        "report",
        "出生时刻与待定字段",
        "八字时辰未知时，时柱保持待定，涉及交界的其他柱也可能待定。西洋出生日期盘展示日内黄经范围，宫位、四轴和精确相位需要相应输入。",
        ["待定", "未知", "出生时刻", "时柱", "宫位", "四轴"],
    ),
]

REVIEWED = {
    identifier: (scope, title, text, tags, "1.0.0")
    for identifier, scope, title, text, tags in SEED_CHUNKS
}
TOPICS = {
    "tarot": {"tarot-positions", "tarot-orientation"},
    "daily": {"tarot-positions", "tarot-orientation"},
    "liuyao": {"divination-lines"},
    "oracle": {"divination-verse"},
    "dice": {"divination-dice"},
    "astro": {"astrology-houses", "astrology-aspects"},
    "match-astro": {"astrology-houses", "astrology-aspects", "astrology-timing"},
    "astro-transit": {"astrology-aspects", "astrology-timing"},
    "astro-daily": {"astrology-aspects", "astrology-timing"},
}


@dataclass(frozen=True)
class Evidence:
    citation: Citation
    text: str


async def embed(client: AsyncOpenAI, model: str, texts: list[str]) -> list[list[float]]:
    response = await client.embeddings.create(
        input=texts, model=model, dimensions=EMBEDDING_DIMENSIONS
    )
    return [item.embedding for item in sorted(response.data, key=lambda item: item.index)]


async def retrieve(
    sessions, settings: Settings, client: AsyncOpenAI | None, role: str, query: str,
    reading_kind: str | None = None,
) -> dict[str, Evidence]:
    vector = None
    if role != "dream" and client is not None and settings.ai_embedding_model:
        try:
            vector = (await embed(client, settings.ai_embedding_model, [query]))[0]
        except (OpenAIError, IndexError):
            # A temporary embedding failure still allows retrieval by editorial aliases.
            pass

    candidates = {}
    if role in ROLES:
        relevant = TOPICS.get(reading_kind)
        candidates = {identifier: KnowledgeChunk(**row) for identifier, row in (
            (entry["id"], entry) for entry in seed_entries()
        ) if row["role"] == role and (relevant is None or identifier in relevant or role == "report")}
        # The reviewed local text works before the optional vector index is seeded.
        if not candidates:
            return {}
    async with sessions() as db:
        scoped = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.role == role)
            .execution_options(yield_per=32)
        )
        lexical: list[tuple[float, str, KnowledgeChunk]] = []
        nearest: list[tuple[float, str, KnowledgeChunk]] = []
        query_norm = hypot(*(vector or []))
        if role in ROLES:
            scoped = scoped.where(KnowledgeChunk.id.in_(candidates))
        async for stored in await db.stream_scalars(scoped):
            if role not in ROLES:
                candidates[stored.id] = stored
            elif stored.version == candidates[stored.id].version and stored.text == candidates[stored.id].text:
                current = candidates[stored.id]
                current.embedding = stored.embedding
                current.embedding_model = stored.embedding_model
        for chunk in candidates.values():
            clean_query = query.casefold()
            score = sum(len(tag) for tag in chunk.tags if tag.casefold() in clean_query)
            if score or (reading_kind and chunk.id in TOPICS.get(reading_kind, ())) or (reading_kind == "dream" and chunk.id == "dream-observation"):
                insort(lexical, (-score, chunk.id, chunk))
                del lexical[4:]
            embedding = chunk.embedding
            if (
                vector
                and query_norm
                and embedding
                and len(embedding) == len(vector)
                and chunk.embedding_model == settings.ai_embedding_model
            ):
                denominator = query_norm * hypot(*embedding)
                if denominator:
                    distance = 1 - sumprod(vector, embedding) / denominator
                    if distance <= 0.55:
                        insort(nearest, (distance, chunk.id, chunk))
                        del nearest[4:]
        ordered = {chunk.id: chunk for _, _, chunk in [*lexical, *nearest]}
    return {
        chunk.id: Evidence(
            citation=Citation(
                id=chunk.id, title=chunk.title, source=chunk.source, version=chunk.version,
                excerpt=chunk.text,
                method="站内编辑审核 · 按角色和资料主题检索" if chunk.id in REVIEWED else None,
            ),
            text=chunk.text,
        )
        for chunk in list(ordered.values())[:4]
    }


def seed_entries() -> list[dict]:
    return [
        {
            "id": identifier,
            "role": role,
            "title": title,
            "text": text,
            "tags": tags,
            "source": "命盘说-万象有解知识条目 · " + ROLES[role]["name"],
            "version": "1.0.0",
        }
        for identifier, role, title, text, tags in SEED_CHUNKS
    ]
