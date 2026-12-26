"""The five chunking strategies."""
import io

import pytest
from docx import Document
from pypdf import PdfWriter

from app.core.config import settings
from app.services.chunking_strategies import ChunkingStrategies
from app.services.document_processor import DocumentProcessor

TEXT = "\n\n".join(f"Párrafo {i}. " + "La fotosíntesis convierte luz en energía. " * 8 for i in range(20))


@pytest.mark.parametrize(
    "strategy", ["recursive", "paragraphs", "characters", "tokens", "adaptive"]
)
def test_strategy_splits_the_whole_text(strategy):
    chunks = DocumentProcessor().create_chunks(TEXT, {"file_extension": "txt"}, strategy)
    assert len(chunks) > 1
    assert "Párrafo 0" in chunks[0]["content"]
    assert "Párrafo 19" in chunks[-1]["content"]
    assert chunks[0]["metadata"]["chunking_strategy"] == strategy


def test_adaptive_depends_on_file_type():
    strategies = ChunkingStrategies()
    assert strategies.chunk_adaptive(TEXT, "pdf") == strategies.chunk_by_paragraphs(TEXT)
    assert strategies.chunk_adaptive(TEXT, "txt") == strategies.chunk_recursive(TEXT)
    assert max(map(len, strategies.chunk_recursive(TEXT))) <= settings.CHUNK_SIZE


def test_docx_text_is_extracted(tmp_path):
    document = Document()
    document.add_paragraph("Texto en un DOCX")
    document.save(tmp_path / "a.docx")
    assert DocumentProcessor().extract_text(str(tmp_path / "a.docx"), "docx") == "Texto en un DOCX"


def test_pdf_without_text_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "DOCUMENTS_DIR", str(tmp_path))
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    buffer = io.BytesIO()
    writer.write(buffer)
    with pytest.raises(ValueError, match="no contiene texto"):
        DocumentProcessor().process_document(buffer.getvalue(), "blank.pdf")
