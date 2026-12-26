"""Ollama's failures become reasons the interface can explain."""

import asyncio
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from app.answering.llm import ModelError, OllamaModel, Turn
from app.core.config import Settings


@pytest.fixture
def ollama():
    """A server that speaks the part of Ollama's protocol that the app uses."""

    class Handler(BaseHTTPRequestHandler):
        status = 200
        received: list[dict] = []  # noqa: RUF012

        def do_POST(self):
            Handler.received.append(
                json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            )
            self.send_response(Handler.status)
            self.end_headers()
            if Handler.status != 200:
                self.wfile.write(b'{"error": "model not found"}')
            elif self.path == "/api/chat":
                for word in ("Hola", " mundo", ""):
                    part = {"message": {"role": "assistant", "content": word}, "done": not word}
                    self.wfile.write(json.dumps(part).encode() + b"\n")
            else:
                self.wfile.write(b'{"model_info": {}}')

        def log_message(self, *args):
            pass

    Handler.received = []
    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield Handler, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def build(url):
    return OllamaModel(Settings(_env_file=None, ollama_base_url=url, llm_max_tokens=77))


async def collect(model):
    return [part async for part in model.stream([Turn("user", "Hola")])]


def test_it_streams_with_the_configured_options(ollama):
    handler, url = ollama
    assert asyncio.run(collect(build(url))) == ["Hola", " mundo"]
    assert handler.received[0]["options"]["num_predict"] == 77
    assert asyncio.run(build(url).status()) == "ready"


@pytest.mark.parametrize(
    ("status", "code", "health"),
    [(404, "model_missing", "model_missing"), (500, "model_failed", "unreachable")],
)
def test_errors_have_a_code(ollama, status, code, health):
    handler, url = ollama
    handler.status = status
    with pytest.raises(ModelError) as error:
        asyncio.run(collect(build(url)))
    assert error.value.code == code
    assert asyncio.run(build(url).status()) == health


def test_ollama_is_not_running():
    model = build("http://127.0.0.1:9")
    with pytest.raises(ModelError) as error:
        asyncio.run(collect(model))
    assert error.value.code == "model_unreachable"
    assert asyncio.run(model.status()) == "unreachable"
