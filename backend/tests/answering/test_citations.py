"""Citations come from comparing the answer with its sources."""

import pytest

from app.answering.citations import best_quote, cite, unsupported_figures

SOURCES = [
    "La garantía cubre 36 meses. No incluye golpes ni humedad.",
    "La cafetera cuesta 1.560 euros. El envío es gratis.",
]


def test_each_sentence_gets_the_number_of_its_source():
    text, claims = cite("La garantía cubre 36 meses. La cafetera cuesta 1.560 euros.", SOURCES)
    assert text == "La garantía cubre 36 meses [1]. La cafetera cuesta 1.560 euros [2]."
    assert claims == {1: "La garantía cubre 36 meses.", 2: "La cafetera cuesta 1.560 euros."}


def test_marks_written_by_the_model_are_replaced():
    text, _ = cite("La garantía cubre 36 meses [2][9].", SOURCES)
    assert text == "La garantía cubre 36 meses [1]."


def test_followed_sentences_with_the_same_source_share_one_mark():
    text, _ = cite("La garantía cubre 36 meses. No incluye golpes.", SOURCES)
    assert text == "La garantía cubre 36 meses. No incluye golpes [1]."


def test_a_list_keeps_its_shape():
    text, _ = cite("Datos:\n\n- La garantía cubre 36 meses\n- El envío es gratis", SOURCES)
    assert text == "Datos:\n\n- La garantía cubre 36 meses [1]\n- El envío es gratis [2]"


def test_the_number_of_a_list_item_is_not_a_sentence():
    text, _ = cite("1. La garantía cubre 36 meses.\n2. El envío es gratis.", SOURCES)
    assert text == "1. La garantía cubre 36 meses [1].\n2. El envío es gratis [2]."


@pytest.mark.parametrize("sources", [SOURCES, []])
def test_what_no_source_says_is_not_cited(sources):
    assert cite("El cielo de Marte es rosado.", sources) == ("El cielo de Marte es rosado.", {})


def test_the_quote_is_the_sentence_that_supports_the_claim():
    start, end = best_quote("El envío no se paga, es gratis", SOURCES[1])
    assert SOURCES[1][start:end] == "El envío es gratis."


def test_the_quote_takes_two_sentences_when_the_claim_needs_both():
    wanted = "E-17: la clave es corta. Escribe una más larga en Red."
    text = f"- E-11: no hay señal.\n- {wanted}\n- E-42: otro."
    start, end = best_quote("El error E-17 es una clave corta: escribe una más larga en Red", text)
    assert text[start:end] == wanted


def test_figures_that_no_source_contains_are_reported():
    answer = "Cubre 36 meses [1], cuesta 1560 euros y pesa 12,5 kg. Error E-99."
    assert unsupported_figures(answer, SOURCES) == ["12.5", "e-99"]
