from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScreenshotConfig
from scrapfly.errors import ScrapflyError

from tools.client import build_client, to_tool_error


class ScreenshotTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = build_client(self.runtime.credentials)
        config = ScreenshotConfig(
            url=tool_parameters["url"],
            format="png",
            capture=tool_parameters.get("capture") or "viewport",
        )
        try:
            response = client.screenshot(config)
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        extension = response.metadata["extension_name"]
        yield self.create_blob_message(
            response.image,
            meta={"mime_type": f"image/{extension}", "filename": f"screenshot.{extension}"},
        )
