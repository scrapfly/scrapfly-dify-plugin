import time
from typing import Any

from scrapfly import ScrapflyClient
from scrapfly.crawler.crawler_response import CrawlerStatusResponse
from scrapfly.errors import ScrapflyError

from tools.client import ScrapflyToolError, response_error

# Seconds between two reads of a running crawl's status.
STATUS_POLL_SECONDS = 5
# Longest wait for a crawl to finish that a tool accepts, within the 300 seconds Dify gives a tool call.
MAX_WAIT_SECONDS = 240
# Most pages one call returns: the API's largest page of contents.
MAX_PAGES_PER_CALL = 50
# Read timeout of one request of a crawl's contents.
CONTENTS_READ_TIMEOUT_SECONDS = 60

UNKNOWN_CRAWL = "No crawl of this account has this crawl_uuid. Check it, or start a new crawl."
STILL_RUNNING = "The crawl is still running. Call crawl_results with this crawl_uuid to get its pages once it finishes."
MORE_PAGES = "The crawl holds more pages. Call crawl_results with this crawl_uuid and offset {offset} to get the next ones."
FORMAT_NOT_KEPT = (
    "The crawl kept none of its pages as {content_format}. "
    "Ask the user to set the page format of crawl_results to the one the crawl tool uses."
)


class Crawls:
    """The crawls of one client: their status, awaited until they finish, and their pages, one batch per call."""

    def __init__(self, client: ScrapflyClient):
        self._client = client
        # The client's HTTP session as the call starts: the client can be closed while the call runs.
        self._http = client.http_session

    def wait(self, uuid: str, seconds: int) -> CrawlerStatusResponse:
        """The crawl's status once it finished, or once the seconds ran out."""
        deadline = time.monotonic() + min(max(seconds, 0), MAX_WAIT_SECONDS)
        while True:
            try:
                status = self._client.get_crawl_status(uuid)
            except ScrapflyError as e:
                if e.http_status_code in (403, 404):
                    raise ScrapflyToolError(UNKNOWN_CRAWL) from e
                raise
            remaining = deadline - time.monotonic()
            if status.is_finished or remaining <= 0:
                return status
            time.sleep(min(STATUS_POLL_SECONDS, remaining))

    def result(self, status: CrawlerStatusResponse, content_format: str, offset: int, limit: int) -> dict[str, Any]:
        """What a tool returns of the crawl: its progress and, once it finished, the batch of pages from the offset."""
        result = {
            "crawl_uuid": status.uuid,
            "status": status.status,
            "pages_visited": status.state.urls_visited,
            "pages_failed": status.state.urls_failed,
            "api_credit_used": status.state.api_credit_used,
            "pages": [],
        }
        if not status.is_finished:
            result["message"] = STILL_RUNNING
            return result
        result["stop_reason"] = status.state.stop_reason
        offset = max(offset, 0)
        response = self._http.get(
            f"{self._client.host}/crawl/{status.uuid}/contents",
            params={"formats": content_format, "limit": min(max(limit, 1), MAX_PAGES_PER_CALL), "offset": offset},
            headers={"Accept": "application/json"},
            timeout=(self._client.connect_timeout, CONTENTS_READ_TIMEOUT_SECONDS),
        )
        if response.status_code in (403, 404):
            raise ScrapflyToolError(UNKNOWN_CRAWL)
        if response.status_code != 200:
            raise response_error(response)
        body = response.json()
        for url, formats in body["contents"].items():
            result["pages"].append({"url": url, "content": formats[content_format]})
        # A page the crawl did not keep in the format asked is left out of the answer.
        if not result["pages"] and offset < status.state.urls_visited:
            raise ScrapflyToolError(FORMAT_NOT_KEPT.format(content_format=content_format))
        if body["links"]["next"] is not None:
            result["next_offset"] = offset + len(result["pages"])
            result["message"] = MORE_PAGES.format(offset=result["next_offset"])
        return result
