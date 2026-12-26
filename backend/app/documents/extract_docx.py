"""Word documents to blocks, tables included."""

import io
import re

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.documents.blocks import Block, BlockKind, ExtractedDocument


def extract_docx(data: bytes) -> ExtractedDocument:
    blocks: list[Block] = []
    for item in Document(io.BytesIO(data)).iter_inner_content():
        block = _table(item) if isinstance(item, Table) else _paragraph(item)
        if block.text:
            blocks.append(block)
    return ExtractedDocument(blocks)


def _paragraph(paragraph: Paragraph) -> Block:
    text = " ".join(paragraph.text.split())
    style = (paragraph.style.name if paragraph.style else "") or ""
    match = re.match(r"(?:Heading|Título) (\d)", style)
    if match:
        return Block(BlockKind.HEADING, text, level=int(match[1]) + 1)
    if style in ("Title", "Título"):
        return Block(BlockKind.HEADING, text, level=1)
    return Block(BlockKind.TEXT, text)


def _table(table: Table) -> Block:
    rows = []
    for row in table.rows:
        cells: list[str] = []
        previous = None
        for cell in row.cells:
            # A merged cell is repeated once per column it spans
            if cell._tc is not previous:
                cells.append(" ".join(cell.text.split()))
            previous = cell._tc
        if any(cells):
            rows.append(" | ".join(cells))
    return Block(BlockKind.TABLE, "\n".join(rows))
