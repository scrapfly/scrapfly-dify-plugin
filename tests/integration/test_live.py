"""Each tool against the Scrapfly API, with the key in SCRAPFLY_API_KEY, whose credits they spend. SCRAPFLY_HOST and
SCRAPFLY_CLOUD_BROWSER_HOST name another Scrapfly API, WEB_SCRAPING_DEV_TARGET another copy of web-scraping.dev."""

import os
import re

import pytest
from scrapfly import ScrapflyClient

from provider.scrapfly import ScrapflyProvider
from tests.harness import blobs_of, json_of, make_tool, text_of, use_clients
from tools.browser_action import BrowserActionTool
from tools.browser_close import BrowserCloseTool
from tools.browser_open import BrowserOpenTool
from tools.client import ScrapflyClients, ScrapflyToolError
from tools.crawl import CrawlTool
from tools.crawl_results import CrawlResultsTool
from tools.extract import ExtractTool
from tools.scrape import ScrapeTool
from tools.screenshot import ScreenshotTool

pytestmark = pytest.mark.live

TARGET = os.environ.get("WEB_SCRAPING_DEV_TARGET", "https://web-scraping.dev").rstrip("/")
PRODUCTS = f"{TARGET}/products"
PRODUCT = f"{TARGET}/product/1"
PRODUCT_NAME = "Box of Chocolate Candy"
DOCUMENT = f"<html><body><h1>{PRODUCT_NAME}</h1><p class='price'>$9.99</p></body></html>"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
JPEG_SIGNATURE = b"\xff\xd8\xff"


@pytest.fixture(scope="module")
def api_key():
    key = os.environ.get("SCRAPFLY_API_KEY")
    if not key:
        pytest.fail("SCRAPFLY_API_KEY is not set: the live tests call Scrapfly with its key.")
    return key


@pytest.fixture(scope="module", autouse=True)
def scrapfly():
    clients = ScrapflyClients(
        capacity=1,
        host=os.environ.get("SCRAPFLY_HOST") or ScrapflyClient.HOST,
        cloud_browser_host=os.environ.get("SCRAPFLY_CLOUD_BROWSER_HOST") or None,
    )
    with pytest.MonkeyPatch.context() as monkeypatch:
        use_clients(monkeypatch, clients)
        yield
    clients.close()


def run(api_key, tool_class, **parameters):
    return list(make_tool(tool_class, {"api_key": api_key})._invoke(parameters))


def act(api_key, session_id, action, target=None, value=None):
    return text_of(run(api_key, BrowserActionTool, session_id=session_id, action=action, target=target, value=value))


def element_id(snapshot, role, name):
    return re.search(rf'^id=(\S+) {role} "{re.escape(name)}"$', snapshot, re.MULTILINE).group(1)


def test_the_api_key_passes_the_credential_check(api_key):
    ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": api_key})


def test_a_page_is_scraped_as_markdown(api_key):
    messages = run(api_key, ScrapeTool, url=PRODUCT, asp=False)

    assert json_of(messages)["status_code"] == 200
    assert re.search(rf"^#+ {PRODUCT_NAME}$", text_of(messages), re.MULTILINE)
    assert "<html" not in text_of(messages)


def test_data_is_extracted_from_a_scraped_page_instead_of_the_page(api_key):
    messages = run(api_key, ScrapeTool, url=PRODUCT, asp=False, extraction_prompt="What is the price of the product?")

    assert text_of(messages) == ""
    assert "9.99" in str(json_of(messages)["extracted_data"])


def test_a_screenshot_of_a_page_is_taken(api_key):
    messages = run(api_key, ScreenshotTool, url=PRODUCT)

    (image,) = blobs_of(messages)
    assert image.startswith(PNG_SIGNATURE)


def test_a_screenshot_is_taken_in_the_format_chosen(api_key):
    messages = run(api_key, ScreenshotTool, url=PRODUCT, format="jpg")

    (image,) = blobs_of(messages)
    assert image.startswith(JPEG_SIGNATURE)


def test_data_is_extracted_with_a_prompt(api_key):
    messages = run(api_key, ExtractTool, content=DOCUMENT, url=PRODUCT, extraction_prompt="What is the price of the product?")

    assert "9.99" in str(json_of(messages)["data"])


def test_data_is_extracted_with_a_model(api_key):
    messages = run(api_key, ExtractTool, content=DOCUMENT, extraction_model="product")

    assert json_of(messages)["data"]["name"] == PRODUCT_NAME


@pytest.fixture(scope="module")
def crawl(api_key):
    """A crawl of three pages, of which the crawl tool returns the first two."""
    return json_of(run(api_key, CrawlTool, url=PRODUCTS, page_limit=3, pages_per_call=2, wait_seconds=300))


def test_a_site_is_crawled_and_its_first_pages_returned(crawl):
    assert crawl["status"] == "DONE", crawl
    assert crawl["pages_visited"] == 3
    assert len(crawl["pages"]) == 2
    assert all(page["url"].startswith(f"{TARGET}/") and page["content"] for page in crawl["pages"])
    assert crawl["next_offset"] == 2


def test_the_rest_of_a_crawl_is_read_from_its_offset(api_key, crawl):
    rest = json_of(run(api_key, CrawlResultsTool, crawl_uuid=crawl["crawl_uuid"], offset=crawl["next_offset"]))

    assert len(rest["pages"]) == 1
    assert rest["pages"][0]["url"] not in [page["url"] for page in crawl["pages"]]
    assert "next_offset" not in rest


@pytest.fixture
def browser(api_key):
    """A browser session on the products page and the text that opened it, closed after the test."""
    opened = run(api_key, BrowserOpenTool, url=PRODUCTS)
    session_id = json_of(opened)["session_id"]
    yield session_id, text_of(opened)
    run(api_key, BrowserCloseTool, session_id=session_id)


def test_a_browser_opens_on_a_snapshot_of_the_page(api_key, browser):
    _, opened = browser

    assert re.search(rf'^id=\S+ link "{re.escape(PRODUCT_NAME)}"$', opened, re.MULTILINE)
    assert api_key not in opened
    assert "wss://" not in opened


def test_a_browser_navigates_to_a_page(api_key, browser):
    session_id, _ = browser

    snapshot = act(api_key, session_id, "navigate", value=PRODUCT)

    assert f"URL: {PRODUCT}" in snapshot
    assert f'heading "{PRODUCT_NAME}"' in snapshot


def test_a_browser_clicks_an_element(api_key, browser):
    session_id, opened = browser

    snapshot = act(api_key, session_id, "click", target=element_id(opened, "link", PRODUCT_NAME))

    assert f"URL: {PRODUCT}" in snapshot


def test_a_browser_evaluates_javascript(api_key, browser):
    session_id, _ = browser

    answer = act(api_key, session_id, "evaluate", value="document.title")

    assert '"web-scraping.dev product page 1"' in answer


def test_a_closed_browser_takes_no_more_actions(api_key, browser):
    session_id, _ = browser

    closed = text_of(run(api_key, BrowserCloseTool, session_id=session_id))

    assert closed == f"Closed the browser session {session_id}."
    with pytest.raises(ScrapflyToolError, match="has ended or does not exist"):
        act(api_key, session_id, "snapshot")
