"""Choose the extractor and give its failures a reason the user can act on."""

import logging
import unicodedata
from dataclasses import replace

from app.documents.blocks import ExtractedDocument
from app.documents.errors import DocumentError
from app.documents.extract_docx import extract_docx
from app.documents.extract_pdf import extract_pdf
from app.documents.extract_text import extract_markdown, extract_text

logger = logging.getLogger(__name__)

_EXTRACTORS = {
    "pdf": extract_pdf,
    "docx": extract_docx,
    "md": extract_markdown,
    "txt": extract_text,
}


def extract(extension: str, data: bytes) -> ExtractedDocument:
    try:
        document = _EXTRACTORS[extension](data)
    except DocumentError:
        raise
    except Exception as error:
        logger.warning("Unreadable %s: %s", extension, error)
        raise DocumentError("corrupt", "The file is damaged and cannot be read") from error
    clean = replace(document, blocks=[replace(b, text=_clean(b.text)) for b in document.blocks])
    if not clean.text.strip():
        raise DocumentError("no_text", "The document has no text (is it a scan?)")
    return clean


def _clean(text: str) -> str:
    """PDFs and macOS often write «ó» as two characters, and PostgreSQL rejects the null one."""
    return unicodedata.normalize("NFC", text.replace("\0", ""))
