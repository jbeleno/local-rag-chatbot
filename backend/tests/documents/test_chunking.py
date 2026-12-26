"""Chunks follow the structure of the document and never lose text."""

from app.documents.blocks import Block, BlockKind
from app.documents.chunking import chunk_blocks

SENTENCE = "La fotosíntesis convierte la luz en energía química. "


def heading(text, level):
    return Block(BlockKind.HEADING, text, level=level)


def paragraph(text, page=None):
    return Block(BlockKind.TEXT, text, page)


def test_each_chunk_carries_the_path_of_its_section():
    blocks = [
        heading("Manual", 1),
        paragraph("Introducción."),
        heading("Uso", 2),
        heading("Limpieza", 3),
        paragraph("Con agua."),
        heading("Garantía", 2),
        paragraph("Tres años."),
    ]
    assert [(c.section, c.text) for c in chunk_blocks(blocks, 800)] == [
        ("Manual", "Introducción."),
        ("Manual › Uso › Limpieza", "Con agua."),
        ("Manual › Garantía", "Tres años."),
    ]


def test_a_long_paragraph_is_cut_between_sentences():
    text = (SENTENCE * 40).strip()
    chunks = chunk_blocks([paragraph(text)], 500)
    assert len(chunks) > 3
    assert all(len(c.text) <= 500 and c.text.endswith("química.") for c in chunks)
    assert " ".join(c.text for c in chunks) == text


def test_text_without_sentences_is_cut_at_spaces():
    chunks = chunk_blocks([paragraph("palabra " * 300)], 400)
    assert max(len(c.text) for c in chunks) <= 400
    assert sum(c.text.count("palabra") for c in chunks) == 300


def test_every_part_of_a_table_repeats_its_header():
    rows = "\n".join(f"E-{i} | avería número {i}" for i in range(60))
    chunks = chunk_blocks([Block(BlockKind.TABLE, f"Código | Avería\n{rows}")], 400)
    assert len(chunks) > 2
    assert all(c.text.startswith("Código | Avería\n") for c in chunks)


def test_a_chunk_knows_the_pages_it_spans():
    [chunk] = chunk_blocks([paragraph("Uno.", page=2), paragraph("Dos.", page=3)], 800)
    assert (chunk.page, chunk.page_end) == (2, 3)


def test_a_heading_with_nothing_below_is_text_of_its_section():
    blocks = [
        heading("Horario", 1),
        paragraph("De nueve a dos."),
        heading("Cerrado en agosto", 2),
        heading("Precios", 1),
        paragraph("Dos euros."),
        heading("Niños gratis", 2),
    ]
    assert [(c.section, c.text) for c in chunk_blocks(blocks, 800)] == [
        ("Horario", "De nueve a dos.\n\nCerrado en agosto"),
        ("Precios", "Dos euros.\n\nNiños gratis"),
    ]


def test_a_document_made_of_headings_is_not_empty():
    blocks = [heading("Aviso", 1), heading("Cerrado por obras", 1)]
    assert [(c.section, c.text) for c in chunk_blocks(blocks, 800)] == [
        ("", "Aviso\n\nCerrado por obras")
    ]
