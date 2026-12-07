"""Free editorial readings. Paths are JSON Pointers relative to their named source."""
import hashlib
import json
import logging
from pathlib import Path

VERSION = "deep-2"
def content_version(kind: str) -> str:
    return "deep-3" if kind == "liuyao" else VERSION


SITUATIONS = json.loads(Path(__file__).with_name("situation.json").read_text())
READER_KINDS = {"tarot", "daily", "liuyao", "oracle", "dice", "book", "mbti", "bazi-study", "astro", "astro-transit", "match-astro", "advanced-astro", "ziwei"}
logger = logging.getLogger(__name__)


def fingerprint(value: dict) -> str:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def resolve(root, path):
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    for token in path[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(root, list) and token.isdecimal() and int(token) < len(root):
            root = root[int(token)]
        elif isinstance(root, dict) and token in root:
            root = root[token]
        else:
            return None
    return root


class Document:
    def __init__(self, kind, result, request, snapshot, version, context):
        self.kind = kind
        self.result = result
        self.request = request
        self.snapshot = snapshot or {}
        self.version = version
        self.context = context
        self.facts = {}
        self.sections = []
        self.scope = "本次保存的结果"
        self.summary = self.snapshot.get("summary") or ""
        self.action = ""
        self.notice = "" if snapshot else "当时没有保存完整快照；以下只引用仍可核对的原值。"

    def fact(self, path, label, value=None, *, source="result", kind="记录事实", rule=""):
        root = {"result": self.result, "request": self.request, "context": self.context}[source]
        raw = resolve(root, path)
        if raw is None or raw == "":
            return None
        if value is None:
            if isinstance(raw, (dict, list)):
                return None
            value = str(raw)
        key = source + ":" + path
        self.facts[key] = dict(id=key, source=source, path=path, label=label, value=str(value), kind=kind, rule=rule)
        return key

    def section(self, key, title, meaning, scene, action, refs):
        refs = list(dict.fromkeys(ref for ref in refs if ref in self.facts))
        if refs and len(self.sections) < 3:
            self.sections.append(dict(id=key, title=title, meaning=meaning, scene=scene, action=action,
                                      evidence_ids=refs, scope=self.scope, version=content_version(self.kind)))

    def saved_evidence(self):
        refs = []
        for row in self.snapshot.get("evidence", []):
            if resolve(self.result, row["path"]) is None:
                logger.warning("Missing interpretation evidence kind=%s path=%s", self.kind, row["path"])
                continue
            if ref := self.fact(row["path"], row["label"], row["value"]):
                refs.append(ref)
        return refs

    def fallback(self):
        refs = self.saved_evidence()
        if not refs:
            for key, label in (("answer", "原句"), ("verse", "签文"), ("hexagram", "本卦"), ("pattern", "当时的偏好")):
                if ref := self.fact("/" + key, label):
                    refs.append(ref)
        if not refs:
            self.notice = "这条记录缺少可核对的原始字段。"
            return
        self.summary = self.summary or self.facts[refs[0]]["value"]
        self.section("saved", "当时保留的结果", self.summary, "", "", refs[:6])


def build_document(kind, result, request, snapshot, version, *, reading_id, context=None,
                   audience="owner", created_at=None):
    used = (request.get("situation") or {}) if context is None else context
    doc = Document(kind, result, request, snapshot, version, used)
    build_content(doc)
    if not doc.sections:
        doc.fallback()
    applied = []
    for field in ("stage", "horizon", "relationship"):
        choice = used.get(field)
        if cue := SITUATIONS[field].get(choice):
            ref = doc.fact("/" + field, {"stage": "当前阶段", "horizon": "观察期限", "relationship": "关系"}[field],
                           source="context", kind="本人选择", rule=cue)
            applied.append((ref, cue))
    if applied and doc.sections:
        part = doc.sections[-1]
        part["evidence_ids"].extend(ref for ref, _ in applied)
        extra = "".join(cue for _, cue in applied)
        part["scene"] = (part["scene"] + " " + extra).strip()
        doc.action += " " + applied[0][1]
    return dict(reading_id=reading_id, audience=audience, schema_version=1, snapshot_version=(snapshot or {}).get("schema_version"),
                rules_version=version, content_version=content_version(kind), scope=doc.scope, summary=doc.summary,
                action=doc.action, sections=doc.sections, facts=list(doc.facts.values()), notice=doc.notice,
                context=used, created_at=created_at, sources=(snapshot or {}).get("sources", []))


def build_content(doc):
    if doc.kind in ("tarot", "daily"):
        from app.readings.tarot_interpretation import describe
        describe(doc)
    elif doc.kind == "liuyao":
        from app.readings.liuyao_interpretation import describe
        describe(doc)
    elif doc.kind in ("astro", "astro-transit", "match-astro", "advanced-astro", "ziwei"):
        from app.readings.chart_interpretation import describe
        describe(doc)
    elif doc.kind == "bazi-study":
        from app.readings.study_interpretation import describe
        describe(doc)
    elif doc.kind in ("oracle", "dice", "book", "mbti"):
        from app.readings import light_interpretation as light
        {"oracle": light.describe_oracle, "dice": light.describe_dice,
         "book": light.describe_book, "mbti": light.describe_personality}[doc.kind](doc)


def preview(document):
    return {key: document[key] for key in ("scope", "summary", "action", "content_version")}


def star_example():
    from app.readings.rules import cards, spreads, tarot_catalog
    from app.readings.snapshots import make_snapshot

    name, meaning, _ = cards[17]
    request = {"spread_id": "single", "question": "一直想跟朋友修复关系，今天可以从哪一步开始？",
               "topic": "relationships", "situation": {"relationship": "朋友"}}
    result = {"spread": spreads["single"], "cards": [
        {"index": 17, "name": name, "reversed": False, "position": "此刻", "meaning": meaning},
    ]}
    version = tarot_catalog["version"]
    snap = make_snapshot("tarot", request, result, version)
    return build_document("tarot", result, request, snap, version, reading_id="example:star", audience="example")
