from collections.abc import Generator
from mimetypes import guess_extension
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import unquote, urlparse

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ScrapeConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, ScrapflyToolError, to_tool_error, unreachable_error


CONVERTED_TYPES = {"markdown": "text/markdown", "text": "text/plain", "clean_html": "text/html"}


class ScrapeTool(Tool):
    @staticmethod
    def _filename(url: str, content_type: str) -> str:
        name = unquote(PurePosixPath(urlparse(url).path).name).replace("/", "").replace("\\", "")
        if name in ("", ".", "..") or name.startswith("."):
            name = "download"
        if "." in name:
            return name
        return name + (guess_extension(content_type) or ".bin")

    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        output_format = tool_parameters.get("format") or "markdown"
        url = tool_parameters.get("url")
        if not url:
            raise ScrapflyToolError(URL_REQUIRED)
        config = ScrapeConfig(
            url=url,
            format=None if output_format == "raw" else output_format,
            render_js=bool(tool_parameters.get("render_js")),
            asp=tool_parameters.get("asp", True) is not False,
            country=tool_parameters.get("country") or None,
        )
        try:
            result = client.scrape(config).scrape_result
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        content = result["content"]
        content_type = (
            result["response_headers"].get("content-type", "").split(";")[0].strip()
            or "application/octet-stream"
        )
        if isinstance(content, str):
            content_type = CONVERTED_TYPES.get(output_format, content_type)
            yield self.create_text_message(content)
            yield self.create_json_message(
                {
                    "url": result["url"],
                    "status_code": result["status_code"],
                    "content_type": content_type,
                    "format": "text",
                    "length": len(content),
                }
            )
            return
        data = content.getvalue()
        yield self.create_blob_message(
            data,
            meta={
                "mime_type": content_type,
                "filename": self._filename(result["url"], content_type),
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
