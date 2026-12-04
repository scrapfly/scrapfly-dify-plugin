"""The crawl tools against a fake Crawler API: the settings that reach it, the wait for the crawl, and its pages one batch per call."""

import pytest
from dify_plugin.entities.tool import ToolInvokeMessage

import tools.crawl
from tests.harness import Reply, make_tool
from tools.client import ScrapflyToolError
from tools.crawl import ONE_PATH_FILTER, CrawlTool
from tools.crawl_results import CRAWL_UUID_REQUIRED, CrawlResultsTool
from tools.crawler import FORMAT_NOT_KEPT, MORE_PAGES, STILL_RUNNING, UNKNOWN_CRAWL

STATUS_PATH = "/crawl/crawl-1/status"
CONTENTS_PATH = "/crawl/crawl-1/contents"
PAGES = [("https://web-scraping.dev/products", "# Products"), ("https://web-scraping.dev/product/1", "# Box of Chocolate Candy")]


def crawl_status(status):
    finished = status == "DONE"
    return {
        "crawler_uuid": "crawl-1",
        "status": status,
        "is_success": True if finished else None,
        "is_finished": finished,
        "state": {
            "urls_visited": 2,
            "urls_extracted": 5,
            "urls_to_crawl": 3,
            "urls_failed": 1,
            "urls_skipped": 0,
            "api_credit_used": 7,
            "duration": 3,
            "start_time": 1,
            "stop_time": 4 if finished else None,
            "stop_reason": "page_limit" if finished else None,
        },
    }


def contents(pages, content_format="markdown", next_offset=None):
    """An answer of the contents endpoint: the pages in one format, and the link to the next batch when there is one."""
    batch = {}
    for url, text in pages:
        batch[url] = {content_format: text}
    next_link = None
    if next_offset is not None:
        next_link = f"https://api.scrapfly.io/crawl/crawl-1/contents?limit=5&offset={next_offset}"
    return {"contents": batch, "links": {"next": next_link, "prev": None}}


def run(tool_class, parameters):
    (message,) = list(make_tool(tool_class)._invoke(parameters))
    assert message.type == ToolInvokeMessage.MessageType.JSON
    return message.message.json_object


def refusal_of(tool_class, parameters):
    with pytest.raises(ScrapflyToolError) as raised:
        list(make_tool(tool_class)._invoke(parameters))
    return str(raised.value)


@pytest.fixture
def finished_crawl(scrapfly_api):
    scrapfly_api.route("POST", "/crawl", Reply(200, {"crawler_uuid": "crawl-1", "status": "PENDING"}))
    scrapfly_api.route("GET", STATUS_PATH, Reply(200, crawl_status("DONE")))
    scrapfly_api.route("GET", CONTENTS_PATH, lambda request: Reply(200, contents(PAGES, content_format=request.query["formats"])))
    return scrapfly_api


def test_a_crawl_that_finishes_within_the_wait_returns_its_pages(scrapfly_api, clock):
    scrapfly_api.route("POST", "/crawl", Reply(200, {"crawler_uuid": "crawl-1", "status": "PENDING"}))
    scrapfly_api.route("GET", STATUS_PATH, Reply(200, crawl_status("RUNNING")), Reply(200, crawl_status("RUNNING")), Reply(200, crawl_status("DONE")))
    scrapfly_api.route("GET", CONTENTS_PATH, Reply(200, contents(PAGES)))

    result = run(CrawlTool, {"url": "https://web-scraping.dev/products"})

    assert result == {
        "crawl_uuid": "crawl-1",
        "status": "DONE",
        "pages_visited": 2,
        "pages_failed": 1,
        "api_credit_used": 7,
        "stop_reason": "page_limit",
        "pages": [{"url": url, "content": text} for url, text in PAGES],
    }
    assert clock.sleeps == [5, 5]
    (request,) = scrapfly_api.requests_to("GET", CONTENTS_PATH)
    assert request.query == {"key": "key", "formats": "markdown", "limit": "10", "offset": "0"}
    assert request.headers["accept"] == "application/json"


@pytest.mark.parametrize(
    ("parameters", "expected"),
    [
        (
            {"url": "https://web-scraping.dev/products"},
            {"url": "https://web-scraping.dev/products", "page_limit": 10, "content_formats": ["markdown"]},
        ),
        (
            {"url": "https://web-scraping.dev/products", "page_limit": 3, "max_depth": 2, "include_only_paths": "/product/*, /products", "content_format": "text", "asp": True},
            {"url": "https://web-scraping.dev/products", "page_limit": 3, "max_depth": 2, "include_only_paths": ["/product/*", "/products"], "content_formats": ["text"], "asp": True},
        ),
        (
            {"url": "https://web-scraping.dev/products", "exclude_paths": "/login*"},
            {"url": "https://web-scraping.dev/products", "page_limit": 10, "exclude_paths": ["/login*"], "content_formats": ["markdown"]},
        ),
    ],
    ids=["defaults", "settings", "excluded-paths"],
)
def test_the_crawl_settings_reach_the_crawler_api(finished_crawl, clock, parameters, expected):
    run(CrawlTool, parameters)

    (request,) = finished_crawl.requests_to("POST", "/crawl")
    assert request.json() == expected


def test_both_path_filters_are_refused_before_a_crawl_starts(scrapfly_api):
    message = refusal_of(CrawlTool, {"url": "https://web-scraping.dev", "include_only_paths": "/a", "exclude_paths": "/b"})

    assert message == ONE_PATH_FILTER
    assert scrapfly_api.requests == []


def test_a_crawl_still_running_at_the_deadline_returns_its_progress_and_how_to_get_its_pages(scrapfly_api, clock):
    scrapfly_api.route("GET", STATUS_PATH, Reply(200, crawl_status("RUNNING")))

    result = run(CrawlResultsTool, {"crawl_uuid": "crawl-1", "wait_seconds": 12})

    assert result["status"] == "RUNNING"
    assert result["pages"] == []
    assert result["message"] == STILL_RUNNING
    assert "stop_reason" not in result
    assert clock.sleeps == [5, 5, 2]
    assert scrapfly_api.requests_to("GET", CONTENTS_PATH) == []


@pytest.mark.parametrize(("wait_seconds", "waited"), [(-5, 0), (0, 0), (10_000, 240)], ids=["negative", "zero", "past-the-most"])
def test_the_wait_for_a_crawl_is_held_between_zero_and_four_minutes(scrapfly_api, clock, wait_seconds, waited):
    scrapfly_api.route("GET", STATUS_PATH, Reply(200, crawl_status("RUNNING")))

    run(CrawlResultsTool, {"crawl_uuid": "crawl-1", "wait_seconds": wait_seconds})

    assert sum(clock.sleeps) == waited


def test_a_crawl_with_more_pages_gives_the_offset_after_the_pages_returned(finished_crawl, clock):
    finished_crawl.route("GET", CONTENTS_PATH, Reply(200, contents(PAGES, next_offset=12)))

    result = run(CrawlResultsTool, {"crawl_uuid": "crawl-1", "offset": 10, "pages_per_call": 5})

    assert result["next_offset"] == 12
    assert result["message"] == MORE_PAGES.format(offset=12)
    (request,) = finished_crawl.requests_to("GET", CONTENTS_PATH)
    assert (request.query["offset"], request.query["limit"]) == ("10", "5")


@pytest.mark.parametrize(
    ("parameters", "offset", "limit"),
    [({"pages_per_call": 0}, "0", "1"), ({"pages_per_call": 500}, "0", "50"), ({"offset": -3}, "0", "10")],
    ids=["no-pages", "past-the-api-page", "negative-offset"],
)
def test_a_batch_is_held_to_what_the_api_serves(finished_crawl, clock, parameters, offset, limit):
    run(CrawlResultsTool, {"crawl_uuid": "crawl-1", **parameters})

    (request,) = finished_crawl.requests_to("GET", CONTENTS_PATH)
    assert (request.query["offset"], request.query["limit"]) == (offset, limit)


def test_the_pages_come_in_the_format_asked(finished_crawl, clock):
    finished_crawl.route("GET", CONTENTS_PATH, Reply(200, contents(PAGES, content_format="text")))

    result = run(CrawlResultsTool, {"crawl_uuid": "crawl-1", "content_format": "text"})

    assert [page["content"] for page in result["pages"]] == ["# Products", "# Box of Chocolate Candy"]
    assert finished_crawl.requests_to("GET", CONTENTS_PATH)[0].query["formats"] == "text"


def test_a_crawl_that_kept_no_page_in_the_format_asked_names_the_format(finished_crawl, clock):
    finished_crawl.route("GET", CONTENTS_PATH, Reply(200, contents([])))

    message = refusal_of(CrawlResultsTool, {"crawl_uuid": "crawl-1", "content_format": "text"})

    assert message == FORMAT_NOT_KEPT.format(content_format="text")


def test_a_batch_past_the_last_page_holds_no_pages(finished_crawl, clock):
    finished_crawl.route("GET", CONTENTS_PATH, Reply(200, contents([])))

    result = run(CrawlResultsTool, {"crawl_uuid": "crawl-1", "offset": 2})

    assert result["pages"] == []
    assert "next_offset" not in result


def test_a_crawl_whose_client_closes_while_it_waits_still_returns_its_pages(finished_crawl, clock):
    def finished_after_the_client_closed(request):
        tools.crawl.SCRAPFLY_CLIENTS.close()
        return Reply(200, crawl_status("DONE"))

    finished_crawl.route("GET", STATUS_PATH, finished_after_the_client_closed)

    result = run(CrawlTool, {"url": "https://web-scraping.dev/products"})

    assert [page["url"] for page in result["pages"]] == [url for url, _ in PAGES]


@pytest.mark.parametrize("status", [403, 404])
@pytest.mark.parametrize("path", [STATUS_PATH, CONTENTS_PATH], ids=["status", "contents"])
def test_an_unknown_crawl_tells_the_agent_to_check_its_uuid(finished_crawl, clock, path, status):
    finished_crawl.route("GET", path, Reply(status, {"message": "not found", "code": "ERR::CRAWLER::NOT_FOUND"}))

    assert refusal_of(CrawlResultsTool, {"crawl_uuid": "crawl-1"}) == UNKNOWN_CRAWL


@pytest.mark.parametrize("path", [STATUS_PATH, CONTENTS_PATH], ids=["status", "contents"])
def test_a_failed_request_of_a_crawl_reports_what_scrapfly_said(finished_crawl, clock, path):
    finished_crawl.route("GET", path, Reply(500, {"message": "storage unavailable", "code": "ERR::CRAWLER::STORAGE", "http_code": 500, "error_id": "error-1"}))

    message = refusal_of(CrawlResultsTool, {"crawl_uuid": "crawl-1"})

    said = message.split("Scrapfly said: ", 1)[1]
    assert "storage unavailable" in said
    assert "ERR::CRAWLER::STORAGE" in said


def test_crawl_results_needs_the_crawl_uuid(scrapfly_api):
    assert refusal_of(CrawlResultsTool, {"crawl_uuid": " "}) == CRAWL_UUID_REQUIRED
