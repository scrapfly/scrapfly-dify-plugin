import base64
from collections.abc import Generator
from dataclasses import dataclass
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.browser import SESSION_ID_REQUIRED, CloudBrowserSession
from tools.client import SCRAPFLY_CLIENTS, ScrapflyToolError
from tools.parameters import ToolParameters

ACTIONS = ("navigate", "click", "fill", "type", "press_key", "scroll", "wait_for", "snapshot", "screenshot", "evaluate", "back")
UNKNOWN_ACTION = f"The action parameter must be one of: {', '.join(ACTIONS)}."
TARGET_REQUIRED = "The {action} action needs target: the id of an element from the latest snapshot, such as 42."
VALUE_REQUIRED = "The {action} action needs value: {what}."
BAD_SCROLL = "The scroll action takes value in pixels, such as 800, or an element as target."
# Pixels a scroll moves the page when it names no element and no distance.
DEFAULT_SCROLL_PIXELS = 800


@dataclass(frozen=True)
class ActionInput:
    """The target and the value the agent passed with an action, read as the action needs them."""

    action: str
    target: str | None
    value: str | None

    def element(self) -> str:
        """The id of the element the action acts on."""
        if self.target is None:
            raise ScrapflyToolError(TARGET_REQUIRED.format(action=self.action))
        return self.target

    def word(self, what: str) -> str:
        """The value without the spaces around it, such as a URL or a key."""
        if self.value is None or not self.value.strip():
            raise ScrapflyToolError(VALUE_REQUIRED.format(action=self.action, what=what))
        return self.value.strip()

    def text(self, what: str) -> str:
        """The value as given, its spaces kept: the text to enter."""
        if self.value is None:
            raise ScrapflyToolError(VALUE_REQUIRED.format(action=self.action, what=what))
        return self.value


class BrowserActionTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        session_id = parameters.required_identifier("session_id", SESSION_ID_REQUIRED)
        tool, arguments = self.mcp_call(
            parameters.required_text("action", UNKNOWN_ACTION), parameters.text("target"), parameters.verbatim("value")
        )
        with CloudBrowserSession(client, session_id) as browser:
            content = browser.call(tool, arguments)
        for block in content:
            if block.get("type") == "text":
                yield self.create_text_message(block["text"])
            elif block.get("type") == "image":
                mime_type = block.get("mimeType") or "image/png"
                yield self.create_blob_message(
                    base64.b64decode(block["data"]),
                    meta={"mime_type": mime_type, "filename": "screenshot." + mime_type.split("/")[-1]},
                )

    @staticmethod
    def mcp_call(action: str, target: str | None, value: str | None) -> tuple[str, dict[str, Any]]:
        """The browser's MCP tool that runs the action, with its arguments."""
        given = ActionInput(action, target, value)
        match action:
            case "navigate":
                return "navigate_page", {"url": given.word("the URL to open")}
            case "click":
                return "click", {"uid": given.element()}
            case "fill":
                return "fill", {"uid": given.element(), "value": given.text("the text to put in the field")}
            case "type":
                return "type_text", {"text": given.text("the text to type")}
            case "press_key":
                return "press_key", {"key": given.word("the key to press, such as Enter")}
            case "scroll":
                if target is not None:
                    return "scroll", {"uid": target}
                if value is None or not value.strip():
                    return "scroll", {"deltaY": DEFAULT_SCROLL_PIXELS}
                try:
                    return "scroll", {"deltaY": int(value)}
                except ValueError:
                    raise ScrapflyToolError(BAD_SCROLL) from None
            case "wait_for":
                return "wait_for", {"text": [given.word("the text to wait for")]}
            case "snapshot":
                return "take_snapshot", {}
            case "screenshot":
                if target is None:
                    return "take_screenshot", {}
                return "take_screenshot", {"uid": target}
            case "evaluate":
                return "evaluate_script", {"expression": given.word("the JavaScript expression to run")}
            case "back":
                return "go_back", {}
            case _:
                raise ScrapflyToolError(UNKNOWN_ACTION)
