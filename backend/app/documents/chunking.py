"""Split a document by its own structure: sections first, then paragraphs, then sentences."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import groupby
from operator import itemgetter

from app.documents.blocks import Block, BlockKind

_SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=[\"'«¿¡(\[]*[A-ZÁÉÍÓÚÑÜ0-9])")


@dataclass(frozen=True, slots=True)
class Chunk:
    """A passage that can be retrieved and cited on its own."""

    ordinal: int
    text: str
    section: str
    page: int | None = None
    page_end: int | None = None


@dataclass(frozen=True, slots=True)
class _Piece:
    text: str
    page: int | None


def chunk_blocks(blocks: list[Block], max_chars: int) -> list[Chunk]:
    """Pack consecutive paragraphs of the same section up to ``max_chars``."""
    chunks: list[Chunk] = []
    for section, parts in groupby(_sections(blocks, max_chars), key=itemgetter(0)):
        for group in _pack([piece for _, pieces in parts for piece in pieces], max_chars):
            pages = [piece.page for piece in group if piece.page is not None]
            chunks.append(
                Chunk(
                    ordinal=len(chunks),
                    text="\n\n".join(piece.text for piece in group),
                    section=section,
                    page=min(pages) if pages else None,
                    page_end=max(pages) if pages else None,
                )
            )
    return chunks


def _sections(blocks: list[Block], max_chars: int) -> Iterator[tuple[str, list[_Piece]]]:
    """Yield each section with its heading path (``Manual › Limpieza``).

    A heading with nothing below is not a section: it is text of the one that contains it.
    """
    path: list[Block] = []
    pieces: list[_Piece] = []
    for block in blocks:
        if block.kind is not BlockKind.HEADING:
            pieces += _pieces(block, max_chars)
            continue
        if pieces:
            yield _path_text(path), pieces
            pieces = []
        elif path and path[-1].level >= block.level:
            yield _path_text(path[:-1]), _pieces(path[-1], max_chars)
        while path and path[-1].level >= block.level:
            path.pop()
        path.append(block)
    if pieces:
        yield _path_text(path), pieces
    elif path:
        yield _path_text(path[:-1]), _pieces(path[-1], max_chars)


def _pieces(block: Block, max_chars: int) -> list[_Piece]:
    return [_Piece(part, block.page) for part in _split(block, max_chars)]


def _path_text(path: list[Block]) -> str:
    return " › ".join(heading.text for heading in path)


def _pack(pieces: list[_Piece], max_chars: int) -> Iterator[list[_Piece]]:
    group: list[_Piece] = []
    size = 0
    for piece in pieces:
        if group and size + len(piece.text) > max_chars:
            yield group
            group, size = [], 0
        group.append(piece)
        size += len(piece.text)
    if group:
        yield group


def _split(block: Block, max_chars: int) -> list[str]:
    if len(block.text) <= max_chars:
        return [block.text]
    if block.kind is BlockKind.TABLE:
        header, *rows = block.text.split("\n")
        return [f"{header}\n{part}" for part in _merge(rows, max_chars - len(header) - 1, "\n")]
    units = [u for line in block.text.split("\n") for u in _SENTENCE.split(line)]
    return _merge(units, max_chars, " ")


def _merge(units: list[str], max_chars: int, joiner: str) -> list[str]:
    parts: list[str] = []
    current = ""
    for unit in (piece for u in units for piece in _hard_split(u, max_chars)):
        if current and len(current) + len(joiner) + len(unit) > max_chars:
            parts.append(current)
            current = ""
        current = f"{current}{joiner}{unit}" if current else unit
    if current:
        parts.append(current)
    return parts


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Last resort for text without sentence ends: cut at spaces."""
    parts = []
    while len(text) > max_chars:
        cut = text.rfind(" ", max_chars // 2, max_chars)
        cut = cut if cut > 0 else max_chars
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    if text:
        parts.append(text)
    return parts
