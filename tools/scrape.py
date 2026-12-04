from collections.abc import Generator
from mimetypes import guess_extension
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import urlparse

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScrapeConfig
from scrapfly.errors import ScrapflyError

from tools.client import build_client, to_tool_error


def _filename(url: str, content_type: str) -> str:
    name = PurePosixPath(urlparse(url).path).name
    if name and "." in name:
        return name
    return (name or "download") + (guess_extension(content_type) or ".bin")


class ScrapeTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = build_client(self.runtime.credentials)
        output_format = tool_parameters.get("format") or "markdown"
        config = ScrapeConfig(
            url=tool_parameters["url"],
            format=None if output_format == "raw" else output_format,
            render_js=bool(tool_parameters.get("render_js")),
            asp=tool_parameters.get("asp", True) is not False,
            country=tool_parameters.get("country") or None,
        )
        try:
            result = client.scrape(config).scrape_result
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        content = result["content"]
        content_type = (
            result["response_headers"].get("content-type", "").split(";")[0].strip()
            or "application/octet-stream"
        )
        if isinstance(content, str):
            yield self.create_text_message(content)
            yield self.create_json_message(
                {
                    "url": result["url"],
                    "status_code": result["status_code"],
                    "content_type": content_type,
                    "format": "text",
                    "content": content,
                }
            )
            return
        data = content.getvalue()
        yield self.create_blob_message(
            data,
            meta={
                "mime_type": content_type,
                "filename": _filename(result["url"], content_type),
            },
        )
        yield self.create_json_message(
            {
                "url": result["url"],
                "status_code": result["status_code"],
                "content_type": content_type,
                "format": "binary",
                "size": len(data),
            }
        )
