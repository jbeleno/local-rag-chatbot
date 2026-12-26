"""Every format is reduced to headings, paragraphs and tables."""

import io

import pytest
from docx import Document
from pypdf import PdfWriter

from app.documents.blocks import BlockKind
from app.documents.errors import DocumentError
from app.documents.extraction import extract
from evals import CORPUS


def kinds(document):
    return [(b.kind, b.text) for b in document.blocks]


def test_markdown_headings_tables_and_inline_marks():
    table = "| Código | Avería |\n|---|---|\n| E-17 | Clave |"
    text = f"# Manual\n\nPulsa **OK** en `Ajustes`.\n\n{table}"
    assert kinds(extract("md", text.encode())) == [
        (BlockKind.HEADING, "Manual"),
        (BlockKind.TEXT, "Pulsa OK en Ajustes."),
        (BlockKind.TABLE, "Código | Avería\nE-17 | Clave"),
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_in_the_usual_encodings(encoding):
    document = extract("txt", "El año empezó con lluvia.".encode(encoding))
    assert document.text == "El año empezó con lluvia."


@pytest.mark.parametrize("heading", ["Artículo 7. Fianza", "## Fianza", "FIANZA"])
def test_plain_text_recognises_the_usual_headings(heading):
    document = extract("txt", f"{heading}\n\nSon dos meses.".encode())
    assert [b.kind for b in document.blocks] == [BlockKind.HEADING, BlockKind.TEXT]


def test_docx_keeps_its_tables_in_place():
    source = Document()
    source.add_heading("Protocolo", 1)
    source.add_paragraph("Antes de la tabla.")
    table = source.add_table(rows=2, cols=2)
    values = ["Color", "Residuo", "Amarillo", "Biológico"]
    for cell, value in zip(table._cells, values, strict=True):
        cell.text = value
    source.add_paragraph("Después de la tabla.")
    buffer = io.BytesIO()
    source.save(buffer)
    assert kinds(extract("docx", buffer.getvalue())) == [
        (BlockKind.HEADING, "Protocolo"),
        (BlockKind.TEXT, "Antes de la tabla."),
        (BlockKind.TABLE, "Color | Residuo\nAmarillo | Biológico"),
        (BlockKind.TEXT, "Después de la tabla."),
    ]


def test_pdf_pages_and_headings():
    document = extract("pdf", (CORPUS / "contrato-arrendamiento.pdf").read_bytes())
    assert document.pages == 3
    headings = {b.text: b.page for b in document.blocks if b.kind is BlockKind.HEADING}
    assert headings["Primera. Duración"] == 1
    assert headings["Sexta. Uso de la vivienda"] == 3


def pdf(password=None):
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    if password:
        writer.encrypt(password, algorithm="AES-256")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("extension", "data", "code"),
    [
        ("pdf", pdf(), "no_text"),
        ("pdf", pdf(password="secreta"), "encrypted"),
        ("pdf", b"%PDF-1.7 truncated", "corrupt"),
        ("docx", b"PK not a zip", "corrupt"),
    ],
)
def test_an_unreadable_file_says_why(extension, data, code):
    with pytest.raises(DocumentError) as error:
        extract(extension, data)
    assert error.value.code == code


def test_accents_written_in_two_characters_are_joined():
    document = extract("txt", "El co\u0301digo de la caja".encode())
    assert document.blocks[0].text == "El código de la caja"


def test_null_characters_are_removed():
    """PostgreSQL cannot store them."""
    [block] = extract("txt", "La fianza\0 son dos meses".encode("utf-16")).blocks
    assert block.text == "La fianza son dos meses"
