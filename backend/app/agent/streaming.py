"""Project only the answer tool's user-visible text from the model stream."""
import re
from collections.abc import Awaitable, Callable

from pydantic_ai.messages import PartDeltaEvent, PartStartEvent, ToolCallPart, ToolCallPartDelta
from pydantic_core import from_json

from app.agent.prompts import has_internal_copy
from app.agent.schemas import Answer

OUTPUT_TOOL = "final_result"
type Publish = Callable[[str], Awaitable[None]]


class AnswerStream:
    def __init__(self, publish: Publish):
        self.publish = publish
        self.visible = ""
        self.call_id = None
        self.revised = False

    async def handle(self, ctx, events):
        parts = {}
        async for event in events:
            if isinstance(event, PartStartEvent) and isinstance(event.part, ToolCallPart):
                part = parts[event.index] = event.part
            elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, ToolCallPartDelta) and event.index in parts:
                part = parts[event.index] = event.delta.apply(parts[event.index])
            else:
                continue
            if part.tool_name != OUTPUT_TOOL or not part.args:
                continue
            if self.call_id and part.tool_call_id != self.call_id:
                # A validator requested a different answer. Only the terminal reply replaces the draft.
                self.revised = True
            self.call_id = part.tool_call_id
            if self.revised:
                continue
            try:
                if ctx.deps.task == "reading":
                    # A partial JSON string can be a prefix of a different source id.
                    answer = (Answer.model_validate(part.args) if isinstance(part.args, dict)
                              else Answer.model_validate_json(part.args))
                    ids = {*answer.source_ids, *(i for point in answer.points for i in point.source_ids)}
                    if str(ctx.deps.reference_id) not in ctx.deps.used_sources or not ids.issubset(ctx.deps.used_sources):
                        continue
                    value = {"text": answer.text}
                else:
                    value = part.args if isinstance(part.args, dict) else from_json(part.args, allow_partial="trailing-strings")
            except ValueError:
                continue
            if not isinstance(value, dict) or not isinstance(value.get("text"), str):
                continue
            text = value["text"][:3000].lstrip()
            if has_internal_copy(text):
                self.revised = True
                continue
            if not text.startswith(self.visible):
                self.revised = True
                continue
            delta = text[len(self.visible):]
            if delta and (len(delta) >= 48 or re.search(r"[。！？.!?\n]", delta)
                          or (not self.visible and len(delta) >= 6)):
                await self.publish(delta)
                self.visible = text
