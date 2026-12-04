"""The browser tools against a fake Cloud Browser API: a session opened past anti-bot protection, driven through its MCP endpoint, closed, and the API key never shown."""

import base64
import json

import pytest
import yaml
from dify_plugin.entities.tool import ToolInvokeMessage

import tools.browser_action
from tests.harness import ROOT, Reply, make_tool
from tools.browser import NO_ANSWER, SESSION_GONE
from tools.browser_action import ACTIONS, BAD_SCROLL, TARGET_REQUIRED, UNKNOWN_ACTION, VALUE_REQUIRED, BrowserActionTool
from tools.browser_close import BrowserCloseTool
from tools.browser_open import BrowserOpenTool
from tools.client import ScrapflyToolError

API_KEY = "scp-live-0123456789"
SNAPSHOT = 'Page: Products\nURL: https://web-scraping.dev/products\n\nid=12 link "Box of Chocolate Candy"'
LOADING = "Page: \nURL: about:blank\n"
ALLOCATION = {
    "session_id": "session-1",
    "run_id": "run-1",
    "ws_url": f"wss://browser.scrapfly.io/session-1?key={API_KEY}",
    "mcp_endpoint": f"https://browser.scrapfly.io/mcp?key={API_KEY}&session=session-1",
}


def text(value):
    return {"content": [{"type": "text", "text": value}]}


class FakeBrowser:
    """A session's MCP endpoint: answers initialize, the initialized notification, and each tool with the answers given for it in turn."""

    def __init__(self, api, transport="events"):
        self.calls = []
        self._answers = {}
        self._transport = transport
        api.route("POST", "/mcp", self.answer)
        api.route("DELETE", "/mcp", Reply(200))

    def result(self, tool, *results):
        """Answers each call of the tool with the next of the results, in a message of the call's id."""
        answers = []
        for result in results:
            answers.append(("result", result))
        self._answers[tool] = answers

    def messages(self, tool, answer):
        """Answers the calls of the tool with the messages answer(call id) returns, or with its text as the body."""
        self._answers[tool] = [("messages", answer)]

    def answer(self, request):
        message = request.json()
        if message["method"] == "notifications/initialized":
            return Reply(202)
        if message["method"] == "initialize":
            initialized = {"jsonrpc": "2.0", "id": message["id"], "result": {"protocolVersion": "2025-03-26", "serverInfo": {"name": "cloud-browser-mcp"}}}
            return self._reply([initialized], {"mcp-session-id": "mcp-1"})
        name = message["params"]["name"]
        self.calls.append((name, message["params"]["arguments"]))
        answers = self._answers[name]
        kind, answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if kind == "result":
            return self._reply([{"jsonrpc": "2.0", "id": message["id"], "result": answer}], {})
        return self._reply(answer(message["id"]), {})

    def _reply(self, messages, headers):
        if isinstance(messages, str):
            bodies = [messages]
        else:
            bodies = []
            for message in messages:
                bodies.append(json.dumps(message))
        if self._transport == "json":
            (body,) = bodies
            return Reply(200, body, headers)
        events = ""
        for body in bodies:
            events += f"event: message\ndata: {body}\n\n"
        stream_headers = dict(headers)
        stream_headers["content-type"] = "text/event-stream"
        return Reply(200, events, stream_headers)


@pytest.fixture
def browser(scrapfly_api):
    return FakeBrowser(scrapfly_api)


def messages_of(tool_class, parameters):
    return list(make_tool(tool_class, {"api_key": API_KEY})._invoke(parameters))


def refusal_of(tool_class, parameters):
    with pytest.raises(ScrapflyToolError) as raised:
        messages_of(tool_class, parameters)
    return str(raised.value)


@pytest.mark.parametrize(
    ("action", "target", "value", "call"),
    [
        ("navigate", None, " https://web-scraping.dev/products ", ("navigate_page", {"url": "https://web-scraping.dev/products"})),
        ("click", "12", None, ("click", {"uid": "12"})),
        ("fill", "4", " chocolate ", ("fill", {"uid": "4", "value": " chocolate "})),
        ("type", None, " candy", ("type_text", {"text": " candy"})),
        ("press_key", None, "Enter", ("press_key", {"key": "Enter"})),
        ("scroll", None, None, ("scroll", {"deltaY": 800})),
        ("scroll", None, "-300", ("scroll", {"deltaY": -300})),
        ("scroll", "12", None, ("scroll", {"uid": "12"})),
        ("wait_for", None, "Reviews", ("wait_for", {"text": ["Reviews"]})),
        ("snapshot", None, None, ("take_snapshot", {})),
        ("screenshot", None, None, ("take_screenshot", {})),
        ("screenshot", "12", None, ("take_screenshot", {"uid": "12"})),
        ("evaluate", None, "document.title", ("evaluate_script", {"expression": "document.title"})),
        ("back", None, None, ("go_back", {})),
    ],
    ids=["navigate", "click", "fill-keeps-spaces", "type-keeps-spaces", "press-key", "scroll-default", "scroll-pixels", "scroll-to-element", "wait-for", "snapshot", "screenshot", "screenshot-element", "evaluate", "back"],
)
def test_each_action_runs_the_browser_tool_that_does_it(action, target, value, call):
    assert BrowserActionTool.mcp_call(action, target, value) == call


def test_the_actions_the_llm_can_choose_are_the_ones_the_tool_runs():
    declaration = yaml.safe_load((ROOT / "tools" / "browser_action.yaml").read_text())
    (action,) = [parameter for parameter in declaration["parameters"] if parameter["name"] == "action"]
    offered = [option["value"] for option in action["options"]]

    run = []
    for name in offered:
        run.append(BrowserActionTool.mcp_call(name, "1", "1")[0])

    assert offered == list(ACTIONS)
    assert all(run)


@pytest.mark.parametrize(
    ("action", "target", "value", "error"),
    [
        ("click", None, None, TARGET_REQUIRED.format(action="click")),
        ("fill", None, "text", TARGET_REQUIRED.format(action="fill")),
        ("fill", "4", None, VALUE_REQUIRED.format(action="fill", what="the text to put in the field")),
        ("type", None, None, VALUE_REQUIRED.format(action="type", what="the text to type")),
        ("navigate", None, "  ", VALUE_REQUIRED.format(action="navigate", what="the URL to open")),
        ("evaluate", None, None, VALUE_REQUIRED.format(action="evaluate", what="the JavaScript expression to run")),
        ("hover", "12", None, UNKNOWN_ACTION),
        ("scroll", None, "down", BAD_SCROLL),
    ],
    ids=["click-without-target", "fill-without-target", "fill-without-value", "type-without-value", "navigate-to-a-blank-url", "evaluate-without-script", "unknown", "scroll-by-words"],
)
def test_an_action_missing_what_it_needs_says_what_to_pass(action, target, value, error):
    with pytest.raises(ScrapflyToolError) as raised:
        BrowserActionTool.mcp_call(action, target, value)

    assert str(raised.value) == error


@pytest.mark.parametrize("transport", ["events", "json"])
def test_an_action_runs_in_one_mcp_session_of_the_browser_session(scrapfly_api, transport):
    browser = FakeBrowser(scrapfly_api, transport)
    browser.result("click", text("Clicked.\n\n" + SNAPSHOT))

    messages = messages_of(BrowserActionTool, {"session_id": "session-1", "action": "click", "target": "12"})

    assert [message.message.text for message in messages] == ["Clicked.\n\n" + SNAPSHOT]
    assert browser.calls == [("click", {"uid": "12"})]
    posts = scrapfly_api.requests_to("POST", "/mcp")
    assert [request.json()["method"] for request in posts] == ["initialize", "notifications/initialized", "tools/call"]
    assert all(request.query == {"key": API_KEY, "session": "session-1"} for request in posts)
    assert [request.headers.get("mcp-session-id") for request in posts] == [None, "mcp-1", "mcp-1"]
    (closing,) = scrapfly_api.requests_to("DELETE", "/mcp")
    assert closing.headers["mcp-session-id"] == "mcp-1"


def test_the_text_to_enter_reaches_the_browser_with_its_spaces(scrapfly_api, browser):
    browser.result("type_text", text('Typed text " candy"'))

    messages_of(BrowserActionTool, {"session_id": "session-1", "action": "type", "value": " candy"})

    assert browser.calls == [("type_text", {"text": " candy"})]


def test_an_answer_streamed_after_other_messages_is_read_from_the_message_of_the_request(scrapfly_api, browser):
    browser.messages(
        "take_snapshot",
        lambda request_id: [
            {"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info", "data": "loading"}},
            {"jsonrpc": "2.0", "id": request_id + 100, "result": text("another request")},
            {"jsonrpc": "2.0", "id": request_id, "result": text(SNAPSHOT)},
        ],
    )

    messages = messages_of(BrowserActionTool, {"session_id": "session-1", "action": "snapshot"})

    assert [message.message.text for message in messages] == [SNAPSHOT]


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        (lambda request_id: [{"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "bad"}}], "The browser refused tools/call: bad"),
        (lambda request_id: [{"jsonrpc": "2.0", "id": request_id + 100, "result": text("another request")}], NO_ANSWER),
        (lambda request_id: "not json", NO_ANSWER),
        (lambda request_id: [[request_id]], NO_ANSWER),
        (lambda request_id: [{"jsonrpc": "2.0", "id": request_id, "result": "done"}], NO_ANSWER),
        (lambda request_id: [{"jsonrpc": "2.0", "id": request_id, "result": {"isError": False}}], NO_ANSWER),
    ],
    ids=["refused", "no-message-of-its-id", "not-json", "not-an-object", "result-not-an-object", "no-content"],
)
def test_an_answer_the_tool_cannot_use_says_why(scrapfly_api, browser, answer, error):
    browser.messages("take_snapshot", answer)

    assert refusal_of(BrowserActionTool, {"session_id": "session-1", "action": "snapshot"}) == error


def test_a_screenshot_comes_back_as_an_image_file(scrapfly_api, browser):
    image = b"\xff\xd8\xff\xe0JPEG"
    browser.result("take_screenshot", {"content": [{"type": "text", "text": "Screenshot of the viewport"}, {"type": "image", "mimeType": "image/jpeg", "data": base64.b64encode(image).decode()}]})

    caption, blob = messages_of(BrowserActionTool, {"session_id": "session-1", "action": "screenshot"})

    assert caption.message.text == "Screenshot of the viewport"
    assert blob.type == ToolInvokeMessage.MessageType.BLOB
    assert blob.message.blob == image
    assert blob.meta == {"mime_type": "image/jpeg", "filename": "screenshot.jpeg"}


def test_a_browser_tool_error_is_reported_with_its_text(scrapfly_api, browser):
    browser.result("navigate_page", {"isError": True, "content": [{"type": "text", "text": "net::ERR_NAME_NOT_RESOLVED"}]})

    message = refusal_of(BrowserActionTool, {"session_id": "session-1", "action": "navigate", "value": "https://web-scraping.invalid"})

    assert message == "net::ERR_NAME_NOT_RESOLVED"


def test_an_ended_session_tells_the_agent_to_open_a_new_one(scrapfly_api):
    scrapfly_api.route("POST", "/mcp", Reply(404, {"message": "session not found"}))

    message = refusal_of(BrowserActionTool, {"session_id": "session-1", "action": "snapshot"})

    assert message == SESSION_GONE.format(session_id="session-1")


def test_an_action_whose_client_closes_while_it_runs_still_ends_its_mcp_session(scrapfly_api, browser):
    def snapshot_after_the_client_closed(request_id):
        tools.browser_action.SCRAPFLY_CLIENTS.close()
        return [{"jsonrpc": "2.0", "id": request_id, "result": text(SNAPSHOT)}]

    browser.messages("take_snapshot", snapshot_after_the_client_closed)

    messages = messages_of(BrowserActionTool, {"session_id": "session-1", "action": "snapshot"})

    assert [message.message.text for message in messages] == [SNAPSHOT]
    assert len(scrapfly_api.requests_to("DELETE", "/mcp")) == 1


def test_opening_a_browser_returns_its_session_and_a_snapshot_that_lists_elements(scrapfly_api, browser, clock):
    scrapfly_api.route("POST", "/unblock", Reply(200, ALLOCATION))
    browser.result("take_snapshot", text(LOADING), text(SNAPSHOT))

    snapshot, session = messages_of(BrowserOpenTool, {"url": "https://web-scraping.dev/products", "country": "us"})

    assert snapshot.message.text.startswith("Opened browser session session-1.")
    assert snapshot.message.text.endswith(SNAPSHOT)
    assert session.message.json_object == {"session_id": "session-1"}
    assert clock.sleeps == [1]
    (allocation,) = scrapfly_api.requests_to("POST", "/unblock")
    assert allocation.json() == {"url": "https://web-scraping.dev/products", "country": "us", "browser_timeout": 300, "enable_mcp": True}


def test_an_opened_browser_never_shows_the_api_key(scrapfly_api, browser, clock):
    scrapfly_api.route("POST", "/unblock", Reply(200, ALLOCATION))
    browser.result("take_snapshot", text(SNAPSHOT))

    messages = messages_of(BrowserOpenTool, {"url": "https://web-scraping.dev/products"})

    shown = json.dumps([message.message.model_dump() for message in messages])
    assert API_KEY not in shown
    assert "wss://" not in shown


def test_a_page_that_never_lists_elements_returns_its_last_snapshot_after_ten_seconds(scrapfly_api, browser, clock):
    scrapfly_api.route("POST", "/unblock", Reply(200, ALLOCATION))
    browser.result("take_snapshot", text(LOADING))

    snapshot, _ = messages_of(BrowserOpenTool, {"url": "https://web-scraping.dev/products"})

    assert snapshot.message.text.endswith(LOADING)
    assert sum(clock.sleeps) == 10


@pytest.mark.parametrize(
    ("breaks", "raised"),
    [
        (lambda api, browser: api.route("POST", "/mcp", Reply(503, {"message": "browser not ready"})), ScrapflyToolError),
        (lambda api, browser: browser.result("take_snapshot", {"content": [{"type": "text"}]}), KeyError),
    ],
    ids=["refused", "unreadable-snapshot"],
)
def test_a_browser_the_tool_cannot_drive_is_stopped(scrapfly_api, browser, clock, breaks, raised):
    scrapfly_api.route("POST", "/unblock", Reply(200, ALLOCATION))
    scrapfly_api.route("POST", "/session/session-1/stop", Reply(200))
    breaks(scrapfly_api, browser)

    with pytest.raises(raised):
        messages_of(BrowserOpenTool, {"url": "https://web-scraping.dev/products"})

    assert len(scrapfly_api.requests_to("POST", "/session/session-1/stop")) == 1


@pytest.mark.parametrize(
    ("status", "advice"),
    [(401, "fix the API key"), (402, "check their Scrapfly plan"), (429, "Wait a while")],
    ids=["bad-key", "no-credits", "throttled"],
)
def test_a_refused_browser_tells_the_agent_what_to_do(scrapfly_api, status, advice):
    scrapfly_api.route("POST", "/unblock", Reply(status, {"message": "refused", "code": "ERR::BROWSER::REFUSED"}))

    message = refusal_of(BrowserOpenTool, {"url": "https://web-scraping.dev/products"})

    assert advice in message
    assert "Error code: ERR::BROWSER::REFUSED" in message


@pytest.mark.parametrize(
    ("status", "answer"),
    [(200, "Closed the browser session session-1."), (404, "The browser session session-1 was already closed.")],
    ids=["open", "already-closed"],
)
def test_closing_a_browser_says_whether_it_was_still_open(scrapfly_api, status, answer):
    scrapfly_api.route("POST", "/session/session-1/stop", Reply(status))

    (message,) = messages_of(BrowserCloseTool, {"session_id": "session-1"})

    assert message.message.text == answer


@pytest.mark.parametrize(
    ("envelope", "said"),
    [
        ({"message": "stop failed"}, "Scrapfly said: stop failed"),
        ({"error": "stop failed"}, "Scrapfly said: stop failed"),
        ({}, "Scrapfly said: HTTP 500"),
    ],
    ids=["message", "error", "no-envelope"],
)
def test_a_failed_close_reports_what_scrapfly_said(scrapfly_api, envelope, said):
    scrapfly_api.route("POST", "/session/session-1/stop", Reply(500, envelope))

    assert said in refusal_of(BrowserCloseTool, {"session_id": "session-1"})


@pytest.mark.parametrize(
    ("retryable", "advice"),
    [(True, "Retry later"), (False, "Do not retry the same request")],
    ids=["retryable", "not-retryable"],
)
def test_a_failed_close_says_whether_to_retry_as_scrapfly_tells(scrapfly_api, retryable, advice):
    scrapfly_api.route("POST", "/session/session-1/stop", Reply(503, {"message": "stop failed", "retryable": retryable}))

    assert advice in refusal_of(BrowserCloseTool, {"session_id": "session-1"})


@pytest.mark.parametrize("tool_class", [BrowserOpenTool, BrowserActionTool, BrowserCloseTool])
def test_an_unreachable_browser_api_never_shows_the_api_key(unreachable_scrapfly, tool_class):
    message = refusal_of(tool_class, {"url": "https://web-scraping.dev", "session_id": "session-1", "action": "snapshot"})

    assert message.startswith("Could not reach Scrapfly")
    assert API_KEY not in message
