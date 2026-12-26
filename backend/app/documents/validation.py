"""Checks on an uploaded file: name, size, and that the content is what it claims to be."""

import io
import re
import unicodedata
import zipfile
from pathlib import PurePosixPath

from app.documents.errors import DocumentError

EXTENSIONS = ("pdf", "docx", "md", "txt")
_MAX_UNZIPPED = 200 * 1024 * 1024
_MAX_NAME = 200


def clean_filename(filename: str | None) -> str:
    """Only for display: files on disk are named after their id."""
    name = unicodedata.normalize("NFC", filename or "").replace("\\", "/")
    name = PurePosixPath(name).name
    name = re.sub(r'[<>:"|?*\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e]', "", name).strip()
    suffix = PurePosixPath(name).suffix
    return name if len(name) <= _MAX_NAME else name[: _MAX_NAME - len(suffix)] + suffix


def file_extension(filename: str) -> str:
    return PurePosixPath(filename).suffix[1:].lower()


def check_file(filename: str, data: bytes, max_bytes: int) -> str:
    """Return the extension, or raise ``DocumentError``."""
    extension = file_extension(filename)
    if extension == "doc":
        raise DocumentError(
            "legacy_word",
            "The old Word format .doc is not supported. "
            "Save the file as .docx or PDF and upload it again.",
        )
    if extension not in EXTENSIONS:
        raise DocumentError(
            "unsupported_type",
            f"File extension '{extension}' not allowed. "
            f"Allowed extensions: {', '.join(EXTENSIONS)}",
        )
    if not data.strip():
        raise DocumentError("empty", "File is empty")
    if len(data) > max_bytes:
        raise too_large(max_bytes)
    if not _CHECKS[extension](data):
        raise DocumentError("wrong_content", f"The content of the file is not {extension.upper()}")
    return extension


def too_large(max_bytes: int) -> DocumentError:
    return DocumentError("too_large", f"File is too large. Maximum: {max_bytes // 1024**2} MB")


def _is_pdf(data: bytes) -> bool:
    return b"%PDF-" in data[:1024]


def _is_docx(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        return False
    if sum(entry.file_size for entry in entries) > _MAX_UNZIPPED:
        return False
    return "word/document.xml" in {entry.filename for entry in entries}


def _is_text(data: bytes) -> bool:
    return data.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" not in data


_CHECKS = {"pdf": _is_pdf, "docx": _is_docx, "md": _is_text, "txt": _is_text}
