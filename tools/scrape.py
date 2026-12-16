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

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, to_tool_error, unreachable_error
from tools.parameters import ToolParameters

CONVERTED_TYPES = {"markdown": "text/markdown", "text": "text/plain", "clean_html": "text/html"}
INTEGRATION_TAG = "dify"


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
        parameters = ToolParameters(tool_parameters)
        url = parameters.required_text("url", URL_REQUIRED)
        output_format = parameters.text("format") or "markdown"
        wait_for_selector = parameters.text("wait_for_selector")
        rendering_wait = parameters.number("rendering_wait") or None
        extraction_prompt = parameters.text("extraction_prompt")
        config = ScrapeConfig(
            url=url,
            format=None if output_format == "raw" else output_format,
            # Scrapfly waits on a page only when it renders it.
            render_js=parameters.flag("render_js", False) or bool(wait_for_selector or rendering_wait),
            wait_for_selector=wait_for_selector,
            rendering_wait=rendering_wait,
            unblocker=parameters.flag("asp", True),
            country=parameters.text("country"),
            proxy_pool=parameters.text("proxy_pool"),
            headers=parameters.headers("headers"),
            extraction_prompt=extraction_prompt,
            cache=parameters.flag("cache", False),
            tags=[INTEGRATION_TAG],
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
        summary = {"url": result["url"], "status_code": result["status_code"]}
        if extraction_prompt:
            # The data asked for replaces the page, which the agent did not ask to read.
            extracted = result.get("extracted_data")
            summary["extracted_data"] = None if extracted is None else extracted["data"]
            yield self.create_json_message(summary)
            return
        if isinstance(content, str):
            yield self.create_text_message(content)
            summary["content_type"] = CONVERTED_TYPES.get(output_format, content_type)
            summary["format"] = "text"
            summary["length"] = len(content)
            yield self.create_json_message(summary)
            return
        data = content.getvalue()
        yield self.create_blob_message(
            data,
            meta={
                "mime_type": content_type,
                "filename": self._filename(result["url"], content_type),
            },
        )
        summary["content_type"] = content_type
        summary["format"] = "binary"
        summary["size"] = len(data)
        yield self.create_json_message(summary)
