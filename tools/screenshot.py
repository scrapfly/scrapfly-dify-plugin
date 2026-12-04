from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScreenshotConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, ScrapflyToolError, to_tool_error, unreachable_error


class ScreenshotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        url = tool_parameters.get("url")
        if not url:
            raise ScrapflyToolError(URL_REQUIRED)
        config = ScreenshotConfig(
            url=url,
            format="png",
            capture=tool_parameters.get("capture") or "viewport",
        )
        try:
            response = client.screenshot(config)
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_blob_message(
            response.image,
            meta={"mime_type": "image/png", "filename": "screenshot.png"},
        )
