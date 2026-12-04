from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.browser import CloudBrowserSession
from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, response_error, unreachable_error
from tools.parameters import ToolParameters

# Seconds a browser stays open when the tool settings set no timeout.
DEFAULT_SESSION_SECONDS = 300
# Seconds to wait for the opened page to list its elements.
PAGE_LOAD_SECONDS = 10


class BrowserOpenTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        url = parameters.required_text("url", URL_REQUIRED)
        try:
            allocation = client.cloud_browser_unblock(
                url=url,
                country=parameters.text("country"),
                browser_timeout=parameters.number("session_timeout", DEFAULT_SESSION_SECONDS),
                enable_mcp=True,
            )
        except requests.HTTPError as e:
            raise response_error(e.response) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        session_id = allocation["session_id"]
        try:
            with CloudBrowserSession(client, session_id) as browser:
                snapshot = browser.loaded_snapshot(PAGE_LOAD_SECONDS)
            texts = []
            for block in snapshot:
                if block.get("type") == "text":
                    texts.append(block["text"])
        except Exception:
            # Stops the browser before the error reaches the agent, which never gets its id.
            try:
                client.cloud_browser_session_stop(session_id)
            except requests.RequestException:
                # The browser closes itself at its timeout.
                pass
            raise
        yield self.create_text_message(
            f"Opened browser session {session_id}. Pass it as session_id to browser_action, "
            f"and to browser_close once done.\n\n" + "\n".join(texts)
        )
        yield self.create_json_message({"session_id": session_id})
