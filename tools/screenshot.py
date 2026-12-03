from collections.abc import Generator
from typing import Any

import httpx
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

API_HOST = "https://api.scrapfly.io"


class ScreenshotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        params = {
            "key": self.runtime.credentials["api_key"],
            "url": tool_parameters["url"],
            "format": "png",
            "capture": tool_parameters.get("capture") or "viewport",
        }
        response = httpx.get(f"{API_HOST}/screenshot", params=params, timeout=165)
        if response.status_code != 200:
            raise RuntimeError(
                f"Scrapfly screenshot failed (HTTP {response.status_code}): {response.text[:500]}"
            )
        yield self.create_blob_message(
            response.content,
            meta={"mime_type": "image/png", "filename": "screenshot.png"},
        )
