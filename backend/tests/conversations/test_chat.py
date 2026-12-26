"""Conversations that are written, deleted and stopped at the same time."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.answering.service import Answer
from app.conversations.store import Exchange


def start(services, question):
    return services.chat.stream(question, "s", "docs", services.providers.choose())


async def ask(services, question):
    return [event async for event in start(services, question)]


def test_a_conversation_deleted_while_it_answers_does_not_come_back(services, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply = "La fianza son dos meses."
    asyncio.run(ask(services, "¿Cuánto es la fianza?"))

    async def delete_halfway():
        stream = start(services, "¿Y la fianza?")
        async for event in stream:
            if isinstance(event, str):
                services.conversations.delete("s")
                break
        await stream.aclose()

    asyncio.run(delete_halfway())
    assert services.conversations.sessions(10) == []


def test_a_first_answer_stopped_halfway_is_kept(services, add, model):
    add("piso.md", "La fianza son dos meses.")
    model.reply = "La fianza son dos meses."

    async def stop_halfway():
        stream = start(services, "¿Cuánto es la fianza?")
        async for event in stream:
            assert not isinstance(event, Answer)
            if event == " fianza":
                break
        await stream.aclose()

    asyncio.run(stop_halfway())
    assert [m.status for m in services.conversations.messages("s")] == ["complete", "stopped"]


def test_first_questions_at_the_same_time_are_all_saved(services, monkeypatch):
    """Both see that the conversation does not exist, and both create it."""
    store, together = services.conversations, Barrier(2)
    find, waiting = store._add, iter([True, True])

    def add_together(*args):
        if next(waiting, False):
            together.wait(5)
        return find(*args)

    monkeypatch.setattr(store, "_add", add_together)
    for _ in range(20):
        waiting = iter([True, True])
        store.delete("s")
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda n: store.add("s", Exchange(f"q{n}", "a")), range(2)))
        assert len(store.messages("s")) == 4
