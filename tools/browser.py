import json
import time
from typing import Any

import requests
from scrapfly import ScrapflyClient

from tools.client import ScrapflyToolError, response_error, unreachable_error

# MCP protocol version spoken to a browser session's endpoint.
MCP_PROTOCOL_VERSION = "2025-03-26"
MCP_CLIENT = {"name": "scrapfly-dify-plugin", "version": "1"}
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
# Read timeout of one exchange with a browser session: wait_for waits up to 30 seconds by default.
BROWSER_READ_TIMEOUT_SECONDS = 90
# Seconds between two snapshots of a page that does not list its elements yet.
SNAPSHOT_POLL_SECONDS = 1

SESSION_ID_REQUIRED = "The session_id parameter must be the session_id that browser_open returned."
SESSION_GONE = "The browser session {session_id} has ended or does not exist. Open a new one with browser_open."
NO_ANSWER = "The browser ended the exchange without an answer. Retry the action."


class CloudBrowserSession:
    """A Cloud Browser session driven through its MCP endpoint, within one MCP session opened on entry and ended on exit."""

    def __init__(self, client: ScrapflyClient, session_id: str):
        # The client's HTTP session as the call starts: the client can be closed while the call runs.
        self._http = client.http_session
        self._key = client.key
        self._connect_timeout = client.connect_timeout
        self._session_id = session_id
        self._endpoint = client.cloud_browser_api_host + "/mcp"
        self._headers = dict(MCP_HEADERS)
        self._last_request_id = 0

    def __enter__(self) -> "CloudBrowserSession":
        self._exchange("initialize", {"protocolVersion": MCP_PROTOCOL_VERSION, "capabilities": {}, "clientInfo": MCP_CLIENT})
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return self

    def __exit__(self, *exc_info) -> None:
        if "Mcp-Session-Id" not in self._headers:
            return
        try:
            self._http.delete(
                self._endpoint,
                params=self._params(),
                headers=self._headers,
                timeout=(self._connect_timeout, BROWSER_READ_TIMEOUT_SECONDS),
            )
        except requests.RequestException:
            # The MCP session ends with the browser session anyway.
            pass

    def call(self, tool: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
        """The content blocks the browser answered to one of its MCP tools."""
        result = self._exchange("tools/call", {"name": tool, "arguments": arguments})
        content = result.get("content")
        if not isinstance(content, list):
            raise ScrapflyToolError(NO_ANSWER)
        if result.get("isError"):
            texts = []
            for block in content:
                if block.get("type") == "text":
                    texts.append(block["text"])
            raise ScrapflyToolError(" ".join(texts) or f"The browser could not run {tool}.")
        return content

    def loaded_snapshot(self, seconds: float) -> list[dict[str, Any]]:
        """A snapshot of the page once it lists its elements, or the last one taken when the seconds ran out."""
        deadline = time.monotonic() + seconds
        content = self.call("take_snapshot", {})
        while not self.lists_elements(content) and time.monotonic() < deadline:
            time.sleep(SNAPSHOT_POLL_SECONDS)
            content = self.call("take_snapshot", {})
        return content

    @staticmethod
    def lists_elements(content: list[dict[str, Any]]) -> bool:
        """Whether a snapshot names at least one element, as a line starting with id=."""
        for block in content:
            if block.get("type") == "text" and "\nid=" in block["text"]:
                return True
        return False

    def _exchange(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """The result of one JSON-RPC request, read from a JSON answer or from the events of a stream."""
        self._last_request_id += 1
        response = self._post({"jsonrpc": "2.0", "id": self._last_request_id, "method": method, "params": params})
        if method == "initialize" and response.headers.get("mcp-session-id"):
            self._headers["Mcp-Session-Id"] = response.headers["mcp-session-id"]
        if response.headers.get("content-type", "").startswith("text/event-stream"):
            bodies = []
            for line in response.text.splitlines():
                if line.startswith("data:"):
                    bodies.append(line[len("data:"):])
        else:
            bodies = [response.text]
        for body in bodies:
            try:
                message = json.loads(body)
            except ValueError:
                raise ScrapflyToolError(NO_ANSWER) from None
            if not isinstance(message, dict):
                raise ScrapflyToolError(NO_ANSWER)
            if message.get("id") != self._last_request_id:
                continue
            if "error" in message:
                raise ScrapflyToolError(f"The browser refused {method}: {message['error'].get('message')}")
            result = message.get("result")
            if not isinstance(result, dict):
                raise ScrapflyToolError(NO_ANSWER)
            return result
        raise ScrapflyToolError(NO_ANSWER)

    def _post(self, payload: dict[str, Any]) -> requests.Response:
        try:
            response = self._http.post(
                self._endpoint,
                params=self._params(),
                json=payload,
                headers=self._headers,
                timeout=(self._connect_timeout, BROWSER_READ_TIMEOUT_SECONDS),
            )
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        if response.status_code == 404:
            raise ScrapflyToolError(SESSION_GONE.format(session_id=self._session_id))
        if response.status_code >= 400:
            raise response_error(response)
        return response

    def _params(self) -> dict[str, str]:
        return {"key": self._key, "session": self._session_id}
