"""From the question to a checked answer."""

import asyncio

import pytest

from app.answering.llm import Turn, Usage
from app.answering.service import Answer, Sources


def ask(services, question, **kwargs):
    return asyncio.run(services.answerer.ask(question, services.providers.choose(), **kwargs))


def test_the_answer_cites_the_sentence_that_supports_it(services, add, model):
    add("piso.md", "# Contrato\n\n## Fianza\n\nSe firma en mayo. La fianza son dos meses.")
    model.reply = "La fianza son dos meses."
    answer = ask(services, "¿Cuánto es la fianza?")
    assert answer.text == "La fianza son dos meses [1]."
    [citation] = answer.citations
    assert citation.passage.section == "Contrato › Fianza"
    assert citation.passage.text[citation.start : citation.end] == "La fianza son dos meses."


def test_an_unrelated_question_never_reaches_the_model(services, add, model):
    add("piso.md", "La fianza son dos meses.")
    answer = ask(services, "What is the capital of Australia?")
    assert (answer.text, answer.found) == ("That is not in your documents.", False)
    assert model.calls == []


def test_without_documents_it_says_so(services, model):
    assert "No hay documentos" in ask(services, "¿Qué es Python?").text
    assert model.calls == []


def test_when_the_model_does_not_find_it_there_are_no_citations(services, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply = "No está en tus documentos."
    answer = ask(services, "¿Qué color tiene la fianza?")
    assert not answer.found
    assert answer.citations == []


@pytest.mark.parametrize(
    ("reply", "found", "cited"),
    [
        ("No está en tus documentos. Sin embargo, la fianza son dos meses.", True, True),
        ("No está en tus documentos. Pregunta en la oficina.", False, False),
        ("Hablan de la fianza y del contrato. No está en tus documentos.", False, False),
    ],
)
def test_not_found_is_decided_by_the_whole_answer(services, add, model, reply, found, cited):
    add("piso.md", "La fianza son dos meses.")
    model.reply = reply
    answer = ask(services, "¿Cuánto es la fianza?")
    assert (answer.found, bool(answer.citations)) == (found, cited)


NOT_FOUND = "No está en tus documentos."


@pytest.fixture
def replies(add, model, monkeypatch):
    """Two passages about the question, and what the model says each time it is asked."""
    add("piso.md", "# Fianza\n\nSon dos meses.\n\n# Devolución de la fianza\n\nEn treinta días.")
    said: list[str] = []

    async def stream(turns):
        model.calls.append(turns)
        for word in said[len(model.calls) - 1].split(" "):
            yield f"{word} "
        yield Usage(100, 5)

    monkeypatch.setattr(model, "stream", stream)
    return said


def test_before_giving_up_the_best_passage_is_read_alone(services, model, replies):
    """Small models overlook an answer among several passages."""
    replies += [NOT_FOUND, "Son dos meses."]

    async def run():
        writer = services.providers.choose()
        return [e async for e in services.answerer.stream("¿Cuánto es la fianza?", writer)]

    sources, *words, answer = asyncio.run(run())
    assert len(sources.passages) == 2
    assert "".join(words).strip() == "Son dos meses."
    assert (answer.text, answer.found) == ("Son dos meses [1].", True)
    assert answer.usage == Usage(200, 10)
    first, second = (turns[-1].content for turns in model.calls)
    assert ("dos meses" in first, "treinta" in first) == (True, True)
    assert ("dos meses" in second, "treinta" in second) == (True, False)


def test_what_is_not_there_is_said_once(services, model, replies):
    replies += [NOT_FOUND, NOT_FOUND]
    answer = ask(services, "¿Qué color tiene la fianza?")
    assert (answer.text, answer.found) == (NOT_FOUND, False)
    assert len(answer.sources.passages) == 2


def test_a_found_answer_is_asked_only_once(services, model, replies):
    replies += ["No hay que pagar más: son dos meses."]
    assert ask(services, "¿Cuánto es la fianza?").found
    assert len(model.calls) == 1


def test_an_invented_figure_is_reported(services, add, model):
    add("piso.md", "La fianza son 2 meses.")
    model.reply = "La fianza son 2 meses, 1.560 euros."
    assert ask(services, "¿Cuánto es la fianza?").unsupported == ["1560"]


def test_a_figure_that_only_the_question_says_is_reported(services, add, model):
    """Otherwise a false premise that the model accepts would look checked."""
    add("piso.md", "La fianza son dos meses.")
    model.reply = "Sí, la fianza son 5 meses."
    assert ask(services, "¿La fianza son 5 meses?").unsupported == ["5"]


def test_the_history_travels_as_turns_and_completes_a_follow_up(services, add, model):
    add("dietas.md", "# Dietas\n\n## Berlín\n\nHasta 140 euros.\n\n## Lisboa\n\nHasta 90 euros.")
    history = [Turn("user", "¿Dietas en Lisboa?"), Turn("assistant", "90 euros.")]
    ask(services, "¿Y en Berlín?", history=history)
    assert [turn.role for turn in model.calls[0]] == ["system", "user", "assistant", "user"]
    assert "Hasta 140 euros" in model.last_prompt


def test_only_the_hybrid_mode_goes_to_the_web(services, add, model, web):
    add("cafe.md", "El café cuesta dos euros en la cafetería.")
    ask(services, "¿Cuánto cuesta el café?")
    assert web.queries == []

    answer = ask(services, "¿Cuánto cuesta el café?", mode="hybrid")
    assert web.queries == ["¿Cuánto cuesta el café?"]
    assert "Dato de internet" in model.last_prompt
    assert "dos euros en la cafetería" in model.last_prompt
    assert answer.sources.web_results[0].url == "https://example.org"


def test_hybrid_does_not_give_the_model_unrelated_documents(services, add, model):
    add("cafe.md", "El café cuesta dos euros.")
    ask(services, "capital de Australia", mode="hybrid")
    assert "café" not in model.last_prompt


def test_the_sources_arrive_before_the_first_word(services, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply = "Dos meses."

    async def collect():
        stream = services.answerer.stream("¿Cuánto es la fianza?", services.providers.choose())
        return [event async for event in stream]

    events = asyncio.run(collect())
    assert [type(e) for e in events] == [Sources, str, str, Answer]


@pytest.mark.parametrize("mode", ["docs", "hybrid"])
def test_it_answers_in_the_language_of_the_question(services, add, model, mode):
    add("trip.md", "Hotels in Paris cost up to 180 euros.")
    ask(services, "How much can hotels cost?", mode=mode)
    assert "Answer in English" in model.calls[0][0].content
