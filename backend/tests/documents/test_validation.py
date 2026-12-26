"""Uploads are judged by their content, not by their name."""

import io
import zipfile

import pytest

from app.documents import validation
from app.documents.errors import DocumentError
from app.documents.validation import check_file, clean_filename

LIMIT = 1024


def zipped(**files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("programa.exe", b"MZ", "unsupported_type"),
        ("sin_extension", b"hola", "unsupported_type"),
        ("viejo.doc", b"\xd0\xcf", "legacy_word"),
        ("vacio.txt", b" \n ", "empty"),
        ("grande.txt", b"a" * (LIMIT + 1), "too_large"),
        ("programa.pdf", b"MZ\x90\x00 not a pdf", "wrong_content"),
        ("hoja.docx", zipped(xl="hoja de calculo"), "wrong_content"),
        ("binario.txt", b"\x89PNG\x00\x01", "wrong_content"),
    ],
)
def test_bad_files_are_rejected_with_their_reason(name, data, code):
    with pytest.raises(DocumentError) as error:
        check_file(name, data, LIMIT)
    assert error.value.code == code


def test_a_zip_bomb_is_rejected_without_unpacking_it(monkeypatch):
    monkeypatch.setattr(validation, "_MAX_UNZIPPED", 10_000)
    bomb = zipped(**{"word/document.xml": "0" * 50_000})
    with pytest.raises(DocumentError):
        check_file("bomba.docx", bomb, LIMIT * 100)


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("../../etc/passwd.txt", "passwd.txt"),
        ("C:\\Users\\ana\\notas.md", "notas.md"),
        ("a\x00b\n.txt", "ab.txt"),
        ("factura\u202efdp.txt", "facturafdp.txt"),
        ("x" * 300 + ".pdf", "x" * 196 + ".pdf"),
        ("poli\u0301tica.md", "política.md"),
        (None, ""),
    ],
)
def test_filenames_are_only_a_safe_label(raw, clean):
    assert clean_filename(raw) == clean
