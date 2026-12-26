"""A provider on this computer. It says what each test wants and remembers what it was asked."""

import asyncio
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from typing import Any

from app.answering.llm import LanguageModel, Turn


@dataclass
class Reply:
    # In pieces, each one is sent on its own
    body: bytes | Sequence[bytes] = b"{}"
    status: int = 200
    type: str = "application/json"
    headers: dict[str, str] = field(default_factory=dict)
    # The connection breaks at the end of the body, before it is complete
    is_cut: bool = False
    # Wait here until the client leaves
    hangs: bool = False


@dataclass(frozen=True)
class Received:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes

    @property
    def json(self) -> Any:
        return json.loads(self.body)


class FakeServer:
    def __init__(self) -> None:
        self.replies: dict[str, Reply] = {}
        self.requests: list[Received] = []
        self.client_left = Event()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}"

    def __enter__(self) -> "FakeServer":
        Thread(target=self._server.serve_forever, args=(0.01,), daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _handler(fake) -> type[BaseHTTPRequestHandler]:
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                headers = {name.lower(): value for name, value in self.headers.items()}
                fake.requests.append(Received(self.command, self.path, headers, body))
                missing = Reply(b'{"error": "not found"}', status=404)
                self.write(fake.replies.get(self.path.partition("?")[0], missing))

            do_GET = do_POST = answer

            def write(self, reply: Reply) -> None:
                self.send_response(reply.status)
                for name, value in {"Content-Type": reply.type, **reply.headers}.items():
                    self.send_header(name, value)
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                pieces = [reply.body] if isinstance(reply.body, bytes) else reply.body
                for piece in filter(None, pieces):
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
                    self.wfile.flush()
                if reply.hangs:
                    # Returns when the client closes its side
                    self.rfile.read(1)
                    fake.client_left.set()
                self.close_connection = reply.is_cut or reply.hangs
                if not self.close_connection:
                    self.wfile.write(b"0\r\n\r\n")

            def log_message(self, *args: object) -> None:
                pass

        return Handler


def collect(model: LanguageModel, turns: Sequence[Turn] = (Turn("user", "Hola"),)) -> list:
    async def run() -> list:
        return [part async for part in model.stream(turns)]

    return asyncio.run(run())


def ollama_answer(*words: str, reason: str = "stop", is_cut: bool = False) -> Reply:
    parts = [{"message": {"role": "assistant", "content": w}, "done": False} for w in words]
    if not is_cut:
        parts.append(
            {
                "message": {"role": "assistant", "content": ""},
                "done": True,
                "done_reason": reason,
                "prompt_eval_count": 12,
                "eval_count": 5,
            }
        )
    lines = [json.dumps(part).encode() + b"\n" for part in parts]
    return Reply(lines, type="application/x-ndjson", is_cut=is_cut)


def openai_answer(
    *words: str, reason: str | None = "stop", usage: dict | None = None, is_cut: bool = False
) -> Reply:
    chunks: list[dict] = [{"choices": [{"index": 0, "delta": {"content": w}}]} for w in words]
    if not is_cut:
        chunks.append({"choices": [{"index": 0, "delta": {}, "finish_reason": reason}]})
        chunks.append({"choices": [], "usage": usage})
    lines = [f"data: {json.dumps(chunk)}\n\n".encode() for chunk in chunks]
    if not is_cut:
        lines.append(b"data: [DONE]\n\n")
    return Reply(lines, type="text/event-stream", is_cut=is_cut)


def anthropic_answer(*words: str, reason: str = "end_turn", is_cut: bool = False) -> Reply:
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 1},
    }
    text = {"type": "text", "text": ""}
    events: list[dict] = [
        {"type": "message_start", "message": message},
        {"type": "content_block_start", "index": 0, "content_block": text},
    ]
    for word in words:
        delta = {"type": "text_delta", "text": word}
        events.append({"type": "content_block_delta", "index": 0, "delta": delta})
    if not is_cut:
        end = {"stop_reason": reason, "stop_sequence": None}
        events += [
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": end, "usage": {"output_tokens": 5}},
            {"type": "message_stop"},
        ]
    return Reply([anthropic_event(e) for e in events], type="text/event-stream", is_cut=is_cut)


def anthropic_event(event: dict) -> bytes:
    return f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()
