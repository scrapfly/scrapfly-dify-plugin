from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, to_tool_error, unreachable_error
from tools.crawl import DEFAULT_PAGES_PER_CALL
from tools.crawler import Crawls
from tools.parameters import ToolParameters

CRAWL_UUID_REQUIRED = "The crawl_uuid parameter must be the crawl_uuid that the crawl tool returned."
# Seconds the tool waits for the crawl to finish when the tool settings set no wait.
DEFAULT_WAIT_SECONDS = 60


class CrawlResultsTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        uuid = parameters.required_identifier("crawl_uuid", CRAWL_UUID_REQUIRED)
        crawls = Crawls(client)
        try:
            status = crawls.wait(uuid, parameters.number("wait_seconds", DEFAULT_WAIT_SECONDS))
            result = crawls.result(
                status,
                parameters.text("content_format") or "markdown",
                parameters.number("offset", 0),
                parameters.number("pages_per_call", DEFAULT_PAGES_PER_CALL),
            )
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_json_message(result)
