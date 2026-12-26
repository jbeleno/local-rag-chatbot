"""Some models write their reasoning inside the answer, between marks."""

from collections.abc import AsyncIterator

from app.answering.llm import Usage

_OPEN, _CLOSE = "<think>", "</think>"


async def without_thinking(parts: AsyncIterator[str | Usage]) -> AsyncIterator[str | Usage]:
    """Leave out what is between the marks that open an answer. The rest passes as it comes."""
    held, is_answer = "", False
    async for part in parts:
        if is_answer or isinstance(part, Usage):
            yield part
            continue
        held += part
        start = held.lstrip()
        if start.startswith(_OPEN):
            _, closed, rest = start.partition(_CLOSE)
            is_answer, held = bool(closed), rest if closed else held
        else:
            # It could still be the beginning of the mark
            is_answer = not _OPEN.startswith(start)
        if is_answer and held:
            yield held
    if held and not is_answer and not held.lstrip().startswith(_OPEN):
        yield held
