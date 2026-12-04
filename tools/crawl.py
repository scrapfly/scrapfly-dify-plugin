from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import CrawlerConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, URL_REQUIRED, ScrapflyToolError, to_tool_error, unreachable_error
from tools.crawler import Crawls
from tools.parameters import ToolParameters

# Pages a crawl visits when the tool settings set no limit.
DEFAULT_PAGE_LIMIT = 10
# Seconds the tool waits for the crawl to finish when the tool settings set no wait.
DEFAULT_WAIT_SECONDS = 120
# Pages one call returns when the tool settings set no number.
DEFAULT_PAGES_PER_CALL = 10
ONE_PATH_FILTER = "Set include_only_paths or exclude_paths, not both."


class CrawlTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        url = parameters.required_text("url", URL_REQUIRED)
        include_only_paths = parameters.items("include_only_paths")
        exclude_paths = parameters.items("exclude_paths")
        if include_only_paths and exclude_paths:
            raise ScrapflyToolError(ONE_PATH_FILTER)
        content_format = parameters.text("content_format") or "markdown"
        config = CrawlerConfig(
            url=url,
            page_limit=parameters.number("page_limit", DEFAULT_PAGE_LIMIT),
            max_depth=parameters.number("max_depth"),
            include_only_paths=include_only_paths,
            exclude_paths=exclude_paths,
            content_formats=[content_format],
            unblocker=parameters.flag("asp", False),
        )
        crawls = Crawls(client)
        try:
            uuid = client.start_crawl(config).uuid
            status = crawls.wait(uuid, parameters.number("wait_seconds", DEFAULT_WAIT_SECONDS))
            result = crawls.result(status, content_format, 0, parameters.number("pages_per_call", DEFAULT_PAGES_PER_CALL))
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_json_message(result)
