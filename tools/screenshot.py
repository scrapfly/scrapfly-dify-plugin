from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScreenshotConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, ScrapflyToolError, to_tool_error, unreachable_error


MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}


class ScreenshotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        url = tool_parameters.get("url")
        if not url:
            raise ScrapflyToolError(URL_REQUIRED)
        image_format = tool_parameters.get("format") or "png"
        config = ScreenshotConfig(
            url=url,
            format=image_format,
            capture=tool_parameters.get("capture") or "viewport",
            resolution=tool_parameters.get("resolution") or None,
            wait_for_selector=tool_parameters.get("wait_for_selector") or None,
            rendering_wait=int(tool_parameters.get("rendering_wait") or 0) or None,
            auto_scroll=bool(tool_parameters.get("auto_scroll")) or None,
        )
        try:
            response = client.screenshot(config)
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_blob_message(
            response.image,
            meta={"mime_type": MIME_TYPES[image_format], "filename": f"screenshot.{image_format}"},
        )
