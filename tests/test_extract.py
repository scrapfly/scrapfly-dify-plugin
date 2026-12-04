"""The extract tool against a fake Extraction API: one way to extract per call, what reaches the API, and only the data back."""

import pytest
from dify_plugin.entities.tool import ToolInvokeMessage

from tests.harness import Reply, make_tool
from tools.client import ScrapflyToolError
from tools.extract import CONTENT_REQUIRED, ONE_METHOD, ExtractTool

HTML = "<html><body><h1>Box of Chocolate Candy</h1></body></html>"
EXTRACTION = {"content_type": "application/json", "data": {"name": "Box of Chocolate Candy"}, "data_quality": {"fulfilled": True}}


@pytest.fixture
def extraction_api(scrapfly_api):
    scrapfly_api.route("POST", "/extraction", Reply(200, EXTRACTION))
    return scrapfly_api


def run(parameters):
    return list(make_tool(ExtractTool)._invoke(parameters))


def refusal_of(parameters):
    with pytest.raises(ScrapflyToolError) as raised:
        run(parameters)
    return str(raised.value)


def test_extraction_returns_only_the_data_and_its_content_type(extraction_api):
    messages = run({"content": HTML, "extraction_prompt": "The product name"})

    assert [message.type for message in messages] == [ToolInvokeMessage.MessageType.JSON]
    assert messages[0].message.json_object == {"content_type": "application/json", "data": {"name": "Box of Chocolate Candy"}}


@pytest.mark.parametrize(
    ("parameters", "query"),
    [
        (
            {"content": HTML, "extraction_prompt": "The product name"},
            {"key": "key", "content_type": "text/html", "extraction_prompt": "The product name"},
        ),
        (
            {"content": "# Box", "content_type": "text/markdown", "url": "https://web-scraping.dev/product/1", "extraction_model": "product"},
            {"key": "key", "content_type": "text/markdown", "url": "https://web-scraping.dev/product/1", "extraction_model": "product"},
        ),
        (
            {"content": HTML, "extraction_template": "products"},
            {"key": "key", "content_type": "text/html", "extraction_template": "persistent:products"},
        ),
        (
            {"content": HTML, "extraction_template": "products", "extraction_prompt": "The product name", "extraction_model": "product"},
            {"key": "key", "content_type": "text/html", "extraction_template": "persistent:products"},
        ),
    ],
    ids=["prompt", "model", "template", "template-over-the-agent-choice"],
)
def test_the_way_to_extract_and_the_document_reach_scrapfly(extraction_api, parameters, query):
    run(parameters)

    (request,) = extraction_api.requests_to("POST", "/extraction")
    assert request.query == query
    assert request.body == parameters["content"].encode()


@pytest.mark.parametrize(
    "parameters",
    [{"content": HTML}, {"content": HTML, "extraction_prompt": "The product name", "extraction_model": "product"}],
    ids=["none", "prompt-and-model"],
)
def test_extraction_takes_either_a_prompt_or_a_model(scrapfly_api, parameters):
    assert refusal_of(parameters) == ONE_METHOD
    assert scrapfly_api.requests == []


def test_extraction_without_content_is_refused_before_calling_scrapfly(scrapfly_api):
    assert refusal_of({"content": " ", "extraction_prompt": "The product name"}) == CONTENT_REQUIRED
    assert scrapfly_api.requests == []


def test_an_extraction_error_tells_the_agent_what_to_do(scrapfly_api):
    envelope = {"error_id": "error-1", "http_code": 402, "code": "ERR::ACCOUNT::PAYMENT_REQUIRED", "message": "No credits left", "retryable": False}
    scrapfly_api.route("POST", "/extraction", Reply(402, envelope))

    message = refusal_of({"content": HTML, "extraction_prompt": "The product name"})

    said = message.split("Scrapfly said: ", 1)[1]
    assert "Stop and do not retry" in message
    assert "No credits left" in said
    assert "ERR::ACCOUNT::PAYMENT_REQUIRED" in said
