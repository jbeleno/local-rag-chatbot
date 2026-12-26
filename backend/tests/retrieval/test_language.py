"""Words, stems and language."""

import pytest

from app.retrieval.language import detect_language, terms


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("extracción", "extraccion"),
        ("vacaciones", "vacación"),
        ("¿E-17?", "error e-17"),
        ("1.560 euros", "son 1.560 euro"),
    ],
)
def test_equivalent_spellings_share_terms(a, b):
    assert set(terms(a)) <= set(terms(b)) | set(terms(a)) & set(terms(b))


def test_function_words_are_not_terms():
    assert terms("¿Qué es lo que hay en la casa?") == terms("casa")


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("cual es la politica de asistencia medica", "es"),
        ("¿Aforo?", "es"),
        ("What is the capital of France?", "en"),
        ("is there parking", "en"),
    ],
)
def test_language(text, language):
    assert detect_language(text) == language


def test_without_evidence_the_language_of_the_conversation_stays():
    assert detect_language("PCL-114", default="en") == "en"
