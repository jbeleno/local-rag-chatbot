"""What answering needs from a language model, whoever runs it."""

from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, TypeVar

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class Turn:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class Usage:
    """What an answer spent. None is what the provider did not say."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    # In the credits of the provider, only when it returns it
    cost: float | None = None
    # The answer reached the limit of tokens before its end
    is_cut: bool = False

    def __add__(self, later: "Usage") -> "Usage":
        """What two requests spent together."""
        return Usage(
            _total(self.input_tokens, later.input_tokens),
            _total(self.output_tokens, later.output_tokens),
            _total(self.cost, later.cost),
            later.is_cut,
        )


_Number = TypeVar("_Number", int, float)


def _total(one: _Number | None, other: _Number | None) -> _Number | None:
    known = [n for n in (one, other) if n is not None]
    return sum(known[1:], known[0]) if known else None


@dataclass(frozen=True, slots=True)
class ModelInfo:
    id: str
    name: str


class ModelError(RuntimeError):
    """The model cannot answer. The code is what the interface translates."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class LanguageModel(Protocol):
    def stream(self, turns: Sequence[Turn]) -> AsyncGenerator[str | Usage]:
        """The answer as it is written and, at the end, what it spent."""
        ...

    async def models(self) -> list[ModelInfo]:
        """The models that can be chosen where this one lives."""
        ...


@dataclass(frozen=True, slots=True)
class Responder:
    """Who writes an answer: said before asking, and kept next to the answer."""

    provider: str
    name: str
    model: str
    # Who receives the question and the passages. None when they stay on this computer
    sends_to: str | None = None


@dataclass(frozen=True, slots=True)
class Writer:
    responder: Responder
    model: LanguageModel
