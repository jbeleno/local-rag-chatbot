"""The shape every file format is reduced to before chunking."""

from dataclasses import dataclass
from enum import StrEnum


class BlockKind(StrEnum):
    HEADING = "heading"
    TEXT = "text"
    TABLE = "table"


@dataclass(frozen=True, slots=True)
class Block:
    """A paragraph, heading or table. ``page`` is None in formats without pages."""

    kind: BlockKind
    text: str
    page: int | None = None
    level: int = 0


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    blocks: list[Block]
    pages: int | None = None

    @property
    def text(self) -> str:
        return "\n\n".join(block.text for block in self.blocks)
