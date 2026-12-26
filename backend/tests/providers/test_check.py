"""The command to try a key from the terminal: what it prints, and that the key is not there."""

import sys

import pytest

from app.providers import check
from tests.providers.fake_server import Reply, openai_answer

KEY = "sk-a-secret-of-the-tests-1234"


@pytest.fixture
def run(server, monkeypatch, capsys):
    monkeypatch.setattr(check, "getpass", lambda _prompt: f" {KEY}\n")
    arguments = ["check", "custom", "--address", server.url, "--model", "a-model"]
    monkeypatch.setattr(sys, "argv", arguments)

    def run_it() -> str:
        try:
            check.main()
        except SystemExit as end:
            return f"{capsys.readouterr().out}{end.code}"
        return capsys.readouterr().out

    return run_it


def test_it_says_that_the_key_works_and_what_was_spent(server, run):
    server.replies["/models"] = Reply(b'{"data": [{"id": "a-model"}, {"id": "other"}]}')
    usage = {"prompt_tokens": 40, "completion_tokens": 6}
    server.replies["/chat/completions"] = openai_answer("Es ", "4815.", usage=usage)
    printed = run()
    assert "Modelos que ofrece: 2. a-model está en la lista" in printed
    assert "Es 4815.\nTokens leídos: 40, escritos: 6\nFunciona" in printed
    assert KEY not in printed
    assert {r.headers["authorization"] for r in server.requests} == {f"Bearer {KEY}"}


def test_a_rejected_key_says_so_without_repeating_it(server, run):
    body = f'{{"error": {{"message": "Incorrect API key provided: {KEY}"}}}}'.encode()
    server.replies["/models"] = Reply(body, status=401)
    printed = run()
    assert "No funciona (key_rejected)" in printed
    assert KEY not in printed
