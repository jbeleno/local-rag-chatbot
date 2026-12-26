"""Figures without a source are reported, and only those."""

import pytest

from app.answering.figures import unsupported_figures


def test_figures_that_no_source_contains_are_reported():
    sources = ["La garantía cubre 36 meses.", "La cafetera cuesta 1.560 euros."]
    answer = "Cubre 36 meses [1], cuesta 1560 euros y pesa 12,5 kg. Error E-99."
    assert unsupported_figures(answer, sources) == ["12.5", "e-99"]


def test_the_number_of_a_list_item_is_not_a_figure():
    assert unsupported_figures("1. Abre la tapa.\n2. Echa agua.", ["Abre y echa agua."]) == []


@pytest.mark.parametrize(
    ("source", "answer"),
    [
        ("Son quince días hábiles.", "Son 15 días."),
        ("Dura treinta y seis meses.", "Dura 36 meses."),
        ("It lasts forty-two hours.", "It lasts 42 hours."),
        ("Se paga en veintitrés plazos.", "Son 23 plazos."),
    ],
)
def test_a_number_written_with_letters_is_the_same_figure(source, answer):
    assert unsupported_figures(answer, [source]) == []
    assert unsupported_figures("Son 77.", [source]) == ["77"]
