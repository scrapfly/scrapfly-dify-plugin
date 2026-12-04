import http.server
import importlib
import json
import threading
import types
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dify_plugin.entities.tool import ToolInvokeMessage

ROOT = Path(__file__).resolve().parents[1]


def make_tool(cls, credentials=None):
    return cls.from_credentials({"api_key": "key"} if credentials is None else credentials)


def use_clients(monkeypatch, clients):
    """Makes every tool and the provider take their Scrapfly clients from clients."""
    names = [f"tools.{path.stem}" for path in sorted((ROOT / "tools").glob("*.py")) if not path.stem.startswith("_")]
    for module in map(importlib.import_module, [*names, "provider.scrapfly"]):
        if hasattr(module, "SCRAPFLY_CLIENTS"):
            monkeypatch.setattr(module, "SCRAPFLY_CLIENTS", clients)


def json_of(messages):
    return next(message.message.json_object for message in messages if message.type == ToolInvokeMessage.MessageType.JSON)


def text_of(messages):
    return "".join(message.message.text for message in messages if message.type == ToolInvokeMessage.MessageType.TEXT)


def blobs_of(messages):
    return [message.message.blob for message in messages if message.type == ToolInvokeMessage.MessageType.BLOB]


def scrape_result(content, content_type="text/html; charset=utf-8", url="https://web-scraping.dev/page", status=200):
    return types.SimpleNamespace(
        scrape_result={
            "content": content,
            "url": url,
            "status_code": status,
            "response_headers": {"content-type": content_type},
        }
    )


class FakeClock:
    """A monotonic clock that only sleeping moves, for the code that waits."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


@dataclass
class Request:
    method: str
    path: str
    query: dict[str, str]
    headers: dict[str, str]
    body: bytes

    def json(self):
        return json.loads(self.body)


@dataclass
class Reply:
    status: int = 200
    body: Any = None
    headers: dict[str, str] = field(default_factory=dict)

    def payload(self) -> bytes:
        if self.body is None:
            return b""
        if isinstance(self.body, bytes):
            return self.body
        if isinstance(self.body, str):
            return self.body.encode()
        return json.dumps(self.body).encode()


class FakeScrapfly:
    """The Scrapfly API and the Cloud Browser API on a local port.

    Each route answers with its replies in turn, and with the last one again once the others are used. A reply can
    also be a function of the request. Every request is recorded, and a request of no route answers 418.
    """

    def __init__(self):
        self.requests: list[Request] = []
        self._routes: dict[tuple[str, str], list[Reply | Callable[[Request], Reply]]] = {}
        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeScrapflyHandler)
        self._server.daemon_threads = True
        self._server.fake = self
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={"poll_interval": 0.05})
        self._thread.start()

    @property
    def url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def route(self, method: str, path: str, *replies: Reply | Callable[[Request], Reply]) -> None:
        self._routes[(method, path)] = list(replies)

    def requests_to(self, method: str, path: str) -> list[Request]:
        return [request for request in self.requests if request.method == method and request.path == path]

    def answer(self, request: Request) -> Reply:
        self.requests.append(request)
        replies = self._routes.get((request.method, request.path))
        if not replies:
            return Reply(418, {"message": f"no route for {request.method} {request.path}"})
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        return reply(request) if callable(reply) else reply

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


class _FakeScrapflyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # Sends each reply at once: Nagle's algorithm holds its body back for the client's delayed acknowledgement.
    disable_nagle_algorithm = True

    def do_GET(self):
        self._answer()

    def do_POST(self):
        self._answer()

    def do_DELETE(self):
        self._answer()

    def _answer(self):
        url = urllib.parse.urlsplit(self.path)
        body = self.rfile.read(int(self.headers.get("content-length") or 0))
        request = Request(
            method=self.command,
            path=url.path,
            query={name: values[-1] for name, values in urllib.parse.parse_qs(url.query).items()},
            headers={name.lower(): value for name, value in self.headers.items()},
            body=body,
        )
        reply = self.server.fake.answer(request)
        payload = reply.payload()
        self.send_response(reply.status)
        headers = {"content-type": "application/json", **reply.headers}
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass
