import json
import secrets
from pathlib import Path
from typing import Literal

type OracleTopic = Literal["general", "love", "relationship", "work", "study", "life", "choices", "self"]

with Path(__file__).with_name("oracle_catalog.json").open(encoding="utf-8") as file:
    catalog = json.load(file)

VERSION: str = catalog["version"]
TOPICS: dict[str, str] = catalog["topics"]
ENTRIES = tuple(catalog["entries"])


def draw_oracle(topic: OracleTopic) -> dict:
    candidates = [entry for entry in ENTRIES if topic in entry["topics"]]
    resolved = topic if candidates else "general"
    if not candidates:
        candidates = [entry for entry in ENTRIES if "general" in entry["topics"]]
    entry = secrets.choice(candidates)
    return {
        **entry,
        "source": catalog["source"],
        "library_version": VERSION,
        "requested_topic": topic,
        "drawn_from": resolved,
        "topic_label": TOPICS[topic],
        "pool_label": TOPICS[resolved],
        "fallback": topic != resolved,
        "candidate_count": len(candidates),
    }
