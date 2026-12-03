from collections.abc import Generator
from typing import Any

import httpx
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

API_HOST = "https://api.scrapfly.io"


class ScrapeTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        params = {
            "key": self.runtime.credentials["api_key"],
            "url": tool_parameters["url"],
            "format": tool_parameters.get("format") or "markdown",
            "render_js": str(bool(tool_parameters.get("render_js"))).lower(),
            "asp": str(tool_parameters.get("asp", True) is not False).lower(),
        }
        if tool_parameters.get("country"):
            params["country"] = tool_parameters["country"]
        response = httpx.get(f"{API_HOST}/scrape", params=params, timeout=165)
        if response.status_code != 200:
            raise RuntimeError(
                f"Scrapfly scrape failed (HTTP {response.status_code}): {response.text[:500]}"
            )
        result = response.json()["result"]
        yield self.create_text_message(result["content"])
        yield self.create_json_message(
            {
                "url": result["url"],
                "status_code": result["status_code"],
                "content": result["content"],
            }
        )
