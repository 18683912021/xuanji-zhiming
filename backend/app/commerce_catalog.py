"""Versioned sample inventory used by the catalogue and checkout."""

CATALOG_VERSION = "b23-samples-v1"
CATEGORIES = [
    {"id": "all", "label": "全部样品"},
    {"id": "journal", "label": "观察记录"},
    {"id": "tarot", "label": "塔罗图鉴"},
    {"id": "mansion", "label": "东方星宿"},
    {"id": "study", "label": "入门资料"},
]

SAMPLE_ADDRESSES = {
    "north": "演示收件人甲 · 样例北区 · 虚构月影路 01 号",
    "south": "演示收件人乙 · 样例南区 · 虚构星河路 02 号",
    "west": "演示收件人丙 · 样例西区 · 虚构云图路 03 号",
}


def variant(artwork: str, label: str, description: str, amount: int) -> dict:
    return {"id": artwork, "artwork": artwork, "label": label, "description": description, "unitAmount": amount}


PRODUCTS = {
    "journal": {
        "id": "journal",
        "title": "星象观察手札",
        "categories": ["journal"],
        "description": "节气写生、月相小记与日常观察的留白页。",
        "stock": 12,
        "variants": [
            variant("journal", "玄夜紫 · 64 页", "深紫布面配金色月相，内页为暖色空白纸。", 36),
            variant("journal-smoke", "烟雾紫 · 64 页", "浅灰紫布面配金色月相，保留同样的暖色空白纸。", 36),
        ],
    },
    "cards": {
        "id": "cards",
        "title": "紫曜塔罗图鉴卡",
        "categories": ["tarot", "study"],
        "description": "原创紫曜配色的牌义图鉴示例，用来学习牌位与正逆位。",
        "stock": 8,
        "variants": [
            variant("cards", "基础图鉴 · 22 张", "收录 22 张大阿卡那图示，适合开始读牌。", 62),
            variant("cards-full", "完整图鉴 · 78 张", "收录大阿卡那与四组小阿卡那，共 78 张。", 62),
        ],
    },
    "print": {
        "id": "print",
        "title": "东方星宿折页",
        "categories": ["mansion", "study"],
        "description": "四象与二十八星宿的中文索引示例。",
        "stock": 15,
        "variants": [
            variant("print", "月白纸", "暖白折页搭配深色星线，方便在白天翻查。", 22),
            variant("print-night", "夜紫纸", "深紫折页搭配金色星线，保留相同的星宿索引。", 22),
        ],
    },
}
