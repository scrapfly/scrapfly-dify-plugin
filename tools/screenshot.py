from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScreenshotConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, ScrapflyToolError, to_tool_error, unreachable_error
from tools.parameters import ToolParameters

MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}
UNKNOWN_FORMAT = "The format parameter must be png, jpg or webp."


class ScreenshotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        url = parameters.required_text("url", URL_REQUIRED)
        image_format = parameters.text("format") or "png"
        if image_format not in MIME_TYPES:
            raise ScrapflyToolError(UNKNOWN_FORMAT)
        config = ScreenshotConfig(
            url=url,
            format=image_format,
            capture=parameters.text("capture") or "viewport",
            resolution=parameters.text("resolution"),
            wait_for_selector=parameters.text("wait_for_selector"),
            rendering_wait=parameters.number("rendering_wait") or None,
            auto_scroll=parameters.flag("auto_scroll", False) or None,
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
