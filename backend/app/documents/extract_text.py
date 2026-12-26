"""Plain text and Markdown to blocks."""

import re

from app.documents.blocks import Block, BlockKind, ExtractedDocument

_BOMS = {b"\xff\xfe": "utf-16", b"\xfe\xff": "utf-16", b"\xef\xbb\xbf": "utf-8-sig"}
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
# "Artículo 14.", "CAPÍTULO SEGUNDO", "Section 3": headings of laws and contracts
NUMBERED_PART = re.compile(
    r"^(?:art[íi]culo|cap[íi]tulo|secci[óo]n|t[íi]tulo|anexo|article|chapter|section|annex)"
    r"\s+[\w.]{1,14}(?:\s+\w{1,14})?\.?$",
    re.IGNORECASE,
)
_LIST_ITEM = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
_TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}")
_FENCE = re.compile(r"^\s*(```|~~~)")


def decode(data: bytes) -> str:
    """UTF-8 first; anything else is read as Windows-1252, which never fails."""
    for bom, encoding in _BOMS.items():
        if data.startswith(bom):
            return data.decode(encoding)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def extract_text(data: bytes) -> ExtractedDocument:
    return ExtractedDocument(_parse(decode(data), markdown=False))


def extract_markdown(data: bytes) -> ExtractedDocument:
    return ExtractedDocument(_parse(decode(data), markdown=True))


def _parse(text: str, *, markdown: bool) -> list[Block]:
    blocks: list[Block] = []
    pending: list[str] = []
    fenced = False

    def flush() -> None:
        if pending:
            blocks.append(_block_from(pending))
            pending.clear()

    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if markdown and _FENCE.match(line):
            fenced = not fenced
        heading = None if fenced else _heading(line, markdown)
        if heading:
            flush()
            blocks.append(heading)
        elif not line.strip() and not fenced:
            flush()
        else:
            pending.append(line.rstrip())
    flush()
    return blocks


def _heading(line: str, markdown: bool) -> Block | None:
    # Many .txt files are notes written with Markdown headings
    if match := _MD_HEADING.match(line):
        return Block(BlockKind.HEADING, clean_inline(match[2]), level=len(match[1]))
    if markdown:
        return None
    stripped = line.strip()
    if NUMBERED_PART.match(stripped):
        return Block(BlockKind.HEADING, stripped, level=2)
    has_word = re.search(r"[^\W\d_]{3}", stripped)
    if has_word and len(stripped) < 90 and stripped == stripped.upper():
        return Block(BlockKind.HEADING, stripped, level=1)
    return None


def _block_from(lines: list[str]) -> Block:
    if len(lines) > 1 and "|" in lines[0] and _TABLE_RULE.match(lines[1]):
        rows = [lines[0], *lines[2:]]
        cells = [[clean_inline(c) for c in row.strip().strip("|").split("|")] for row in rows]
        return Block(BlockKind.TABLE, "\n".join(" | ".join(row) for row in cells))
    return Block(BlockKind.TEXT, unwrap(lines))


def clean_inline(text: str) -> str:
    return re.sub(r"\*\*|__|`", "", text).strip()


def unwrap(lines: list[str]) -> str:
    """Join hard-wrapped lines into a paragraph, keeping list items on their own line."""
    out: list[str] = []
    for line in lines:
        text = clean_inline(line)
        if not text:
            continue
        if out and not _LIST_ITEM.match(line):
            out[-1] += " " + text
        else:
            out.append(text)
    return "\n".join(out)
