import asyncio
from types import SimpleNamespace

from pydantic_ai.messages import PartDeltaEvent, PartStartEvent, ToolCallPart, ToolCallPartDelta

from app.agent.streaming import AnswerStream


def test_scoped_stream_only_emits_authorized_answer_text():
    async def run():
        segments = []
        ctx = SimpleNamespace(deps=SimpleNamespace(task="reading", reference_id="owned", used_sources={"owned": 1, "owned#/cards/0": 1}))

        async def publish(text):
            segments.append(text)

        async def events():
            yield PartStartEvent(index=0, part=ToolCallPart("read_evidence", {"text": "内部工具参数。"}, "tool"))
            yield PartStartEvent(index=1, part=ToolCallPart("final_result", '{"text":"已核对的牌面。"', "answer"))
            assert not segments
            yield PartDeltaEvent(index=1, delta=ToolCallPartDelta(args_delta=',"source_ids":["owned","owned#/cards/0"]}'))
            yield PartStartEvent(index=2, part=ToolCallPart("final_result", {"text": "校验重试的另一份答案。", "source_ids": ["owned"]}, "retry"))

        await AnswerStream(publish).handle(ctx, events())
        assert segments == ["已核对的牌面。"]

        async def unapproved():
            yield PartStartEvent(index=0, part=ToolCallPart("final_result", {"text": "未经核准的引用。", "source_ids": ["someone-else"]}))

        async def internal_copy():
            yield PartStartEvent(index=0, part=ToolCallPart("final_result", {"text": "read_snapshot 工具不可用。", "source_ids": ["owned"]}))

        async def incomplete_id():
            yield PartStartEvent(index=0, part=ToolCallPart("final_result", '{"text":"未完成的引用。","source_ids":["owned'))
            assert segments == ["已核对的牌面。"]
            yield PartDeltaEvent(index=0, delta=ToolCallPartDelta(args_delta='-other"]}'))

        await AnswerStream(publish).handle(ctx, incomplete_id())
        await AnswerStream(publish).handle(ctx, unapproved())
        await AnswerStream(publish).handle(ctx, internal_copy())
        assert segments == ["已核对的牌面。"]
    asyncio.run(run())
