"""PDF pages to blocks, using font size and line spacing to recover the structure."""

import io
import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise
from statistics import median
from typing import Any

import pypdf

from app.documents.blocks import Block, BlockKind, ExtractedDocument
from app.documents.errors import DocumentError
from app.documents.extract_text import NUMBERED_PART, unwrap

_HYPHEN_BREAK = re.compile(r"(\w)[-\u00ad]$")
_SENTENCE_END = re.compile(r"[.:;!?…»\"”)]$")


@dataclass(slots=True)
class _Line:
    text: str = ""
    size: float = 0.0
    bold: bool = False
    y: float = 0.0


@dataclass(slots=True)
class _LineCollector:
    """pypdf reports runs of text; this rebuilds the lines with their style."""

    lines: list[_Line] = field(default_factory=lambda: [_Line()])

    def visit(
        self,
        text: str,
        cm: list[float],
        tm: list[float],
        font: dict[str, Any] | None,
        size: float,
    ) -> None:
        for i, part in enumerate(text.split("\n")):
            if i:
                self.lines.append(_Line())
            if not part.strip():
                self.lines[-1].text += part
                continue
            line = self.lines[-1]
            if not line.text.strip():
                # Rotated text (margin stamps) gets size 0, so it never looks like a heading
                line.size = round((size or 1.0) * abs(tm[3] * cm[3]), 1)
                line.bold = "bold" in str((font or {}).get("/BaseFont", "")).lower()
                line.y = tm[5] * cm[3] + cm[5]
            line.text += part


def extract_pdf(data: bytes) -> ExtractedDocument:
    reader = pypdf.PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        raise DocumentError("encrypted", "The PDF is protected with a password")
    pages = [_page_lines(page) for page in reader.pages]
    repeated = _running_headers(pages)
    body_size = _body_size(pages)
    blocks: list[Block] = []
    for number, lines in enumerate(pages, start=1):
        kept = [line for line in lines if _header_key(line.text) not in repeated]
        blocks.extend(_page_blocks(kept, number, body_size))
    return ExtractedDocument(blocks, pages=len(pages))


def _page_lines(page: pypdf.PageObject) -> list[_Line]:
    collector = _LineCollector()
    page.extract_text(visitor_text=collector.visit)
    for line in collector.lines:
        line.text = " ".join(line.text.split())
    return [line for line in collector.lines if line.text]


def _header_key(text: str) -> str:
    return re.sub(r"\d+", "#", text.lower())


def _running_headers(pages: list[list[_Line]]) -> set[str]:
    """Headers, footers and page numbers: the same edge line on most pages."""
    if len(pages) < 4:
        return set()
    seen: Counter[str] = Counter()
    for lines in pages:
        by_height = sorted(lines, key=lambda line: line.y)
        seen.update({_header_key(line.text) for line in (*by_height[:2], *by_height[-2:])})
    return {key for key, count in seen.items() if count > len(pages) / 2}


def _body_size(pages: list[list[_Line]]) -> float:
    sizes: Counter[float] = Counter()
    for lines in pages:
        for line in lines:
            sizes[line.size] += len(line.text)
    return sizes.most_common(1)[0][0] if sizes else 0.0


def _is_heading(line: _Line, body_size: float) -> bool:
    if len(line.text) > 120 or not re.search(r"[^\W\d_]{2}", line.text):
        return False
    if line.size > body_size * 1.12 or NUMBERED_PART.match(line.text):
        return True
    return line.bold and len(line.text) < 80 and not line.text.endswith((".", ",", ";"))


def _level(line: _Line, body_size: float) -> int:
    if line.size > body_size * 1.12:
        return 1 if line.size > body_size * 1.5 else 2
    return 3


def _page_blocks(lines: list[_Line], page: int, body_size: float) -> list[Block]:
    gaps = [a.y - b.y for a, b in pairwise(lines) if a.y > b.y]
    usual_gap = median(gaps) if gaps else 0.0
    width = max((len(line.text) for line in lines), default=0)
    blocks: list[Block] = []
    pending: list[str] = []

    def flush() -> None:
        if pending:
            blocks.append(Block(BlockKind.TEXT, unwrap(_join_hyphens(pending)), page))
            pending.clear()

    def heading_goes_on(line: _Line) -> bool:
        follows_heading = bool(blocks) and blocks[-1].kind is BlockKind.HEADING
        return follows_heading and previous is not None and previous.size == line.size

    previous: _Line | None = None
    for line in lines:
        if _is_heading(line, body_size):
            flush()
            if heading_goes_on(line):
                last = blocks.pop()
                text = f"{last.text} {line.text}"
                blocks.append(Block(BlockKind.HEADING, text, page, last.level))
            else:
                blocks.append(Block(BlockKind.HEADING, line.text, page, _level(line, body_size)))
        else:
            if previous and pending and _starts_paragraph(previous, line, usual_gap, width):
                flush()
            pending.append(line.text)
        previous = line
    flush()
    return blocks


def _starts_paragraph(previous: _Line, line: _Line, usual_gap: float, width: int) -> bool:
    gap = previous.y - line.y
    if usual_gap and gap > usual_gap * 1.4:
        return True
    ended = bool(_SENTENCE_END.search(previous.text))
    return ended and len(previous.text) < width * 0.75


def _join_hyphens(lines: list[str]) -> list[str]:
    out: list[str] = []
    for line in lines:
        if out and _HYPHEN_BREAK.search(out[-1]) and line[:1].islower():
            out[-1] = out[-1][:-1] + line
        else:
            out.append(line)
    return out
