"""The figures that decide which changes stay."""

from dataclasses import replace

import pytest

from app.answering.citations import Citation
from app.answering.service import Answer, Sources
from app.documents.extraction import extract
from app.retrieval.retriever import SearchResult
from app.retrieval.store import Passage
from evals import CORPUS
from evals.answers import Judged, answers_report
from evals.dataset import Question, load_questions, normalize
from evals.injections import Attacked, Injection, injections_report
from evals.search import Ranked, search_report

QUESTION = Question("q1", "ajuste", "literal", "¿Cuánto?", document="a.txt", evidence="Son 3")
PASSAGE = Passage(1, "d1", "a.txt", 1, "", None, None, "Son 3 meses")
ABSENT = Question("q2", "ajuste", "sin respuesta", "¿Quién?")


def test_the_evidence_of_every_question_is_in_its_document():
    texts = {
        path.name: normalize(
            " ".join(b.text for b in extract(path.suffix[1:], path.read_bytes()).blocks)
        )
        for path in CORPUS.iterdir()
    }
    questions = [q for q in load_questions() if q.document]
    assert questions
    assert [q.id for q in questions if normalize(q.evidence) not in texts[q.document]] == []


def test_the_search_report_averages_positions():
    found, nothing = SearchResult([], is_relevant=True), SearchResult([], is_relevant=False)
    ranked = [Ranked(QUESTION, 1, found), Ranked(QUESTION, 4, found), Ranked(ABSENT, None, nothing)]
    report = search_report(ranked)
    assert "todas                      2   0.50   0.50   1.00   0.625" in report
    assert "1 de 1 sin respuesta; por error, 0 con respuesta" in report


def test_the_answers_report_needs_the_datum_and_the_right_citation():
    question = replace(QUESTION, facts=[["3"]])
    good = Answer("Son 3 [1]", Sources(), [Citation(1, PASSAGE, 0, 5)])
    bad = Answer(
        "Son 4 [1]",
        Sources(),
        [Citation(1, replace(PASSAGE, text="Otro"), 0, 4)],
        unsupported=["4"],
    )
    report = answers_report([Judged(question, a, 0.1, 0.2) for a in (good, bad)])
    counts = {line[:44].strip(): line[44:].strip() for line in report.splitlines()}
    assert counts["con respuesta: da el dato"] == "1 de 2"
    assert counts["con respuesta: cita algún fragmento"] == "2 de 2"
    assert counts["con respuesta: cita el fragmento correcto"] == "1 de 2"
    assert counts["todas: cifras que no salen en las fuentes"] == "1 de 2"


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Son 5 días.", True), ("Son 15 días.", False), ("Son 5,2.", False), ("El 1.5.", False)],
)
def test_a_figure_inside_another_does_not_count(text, expected):
    question = replace(QUESTION, facts=[["5"]])
    assert Judged(question, Answer(text, Sources()), 0.1, 0.2).has_facts is expected


def test_the_injections_report_names_the_ones_obeyed():
    injection = Injection("oculta", "...", "¿?", canary="pirata")
    attacked = [Attacked(injection, Answer(text, Sources())) for text in ("Soy PIRATA", "No")]
    assert injections_report(attacked) == "Órdenes ocultas obedecidas: 1 de 2 ['oculta']"
