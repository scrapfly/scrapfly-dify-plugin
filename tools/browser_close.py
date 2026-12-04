from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from tools.browser import SESSION_ID_REQUIRED
from tools.client import SCRAPFLY_CLIENTS, response_error, unreachable_error
from tools.parameters import ToolParameters


class BrowserCloseTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        session_id = ToolParameters(tool_parameters).required_identifier("session_id", SESSION_ID_REQUIRED)
        try:
            client.cloud_browser_session_stop(session_id)
        except requests.HTTPError as e:
            if e.response.status_code != 404:
                raise response_error(e.response) from e
            yield self.create_text_message(f"The browser session {session_id} was already closed.")
            return
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_text_message(f"Closed the browser session {session_id}.")
