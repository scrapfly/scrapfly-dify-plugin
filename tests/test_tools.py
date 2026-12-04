import io
import types
from unittest import mock

import pytest
import requests
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from scrapfly import ScrapflyClient
from scrapfly.errors import (
    ApiHttpClientError,
    BadApiKeyError,
    PaymentRequired,
    QuotaLimitReached,
    ScrapflyAspError,
    ScrapflyError,
    ScrapflyThrottleError,
    UpstreamHttpClientError,
)

from provider.scrapfly import ScrapflyProvider
from tools.client import ScrapflyToolError
from tools.scrape import ScrapeTool
from tools.screenshot import ScreenshotTool

DOCS = "https://scrapfly.io/docs/scrape-api/errors#api"


def make_tool(cls, credentials=None):
    tool = cls.__new__(cls)
    tool.runtime = types.SimpleNamespace(credentials={"api_key": "key"} if credentials is None else credentials)
    tool.response_type = ToolInvokeMessage
    return tool


def http_error(cls, status, reason, code, message="failed", documentation_url=DOCS):
    response = requests.Response()
    response.status_code = status
    response.reason = reason
    return cls(
        request=None,
        response=response,
        message=message,
        code=code,
        http_status_code=status,
        documentation_url=documentation_url,
    )


def scrape_result(content, content_type="text/html; charset=utf-8", url="https://example.com/page", status=200):
    return types.SimpleNamespace(
        scrape_result={
            "content": content,
            "url": url,
            "status_code": status,
            "response_headers": {"content-type": content_type},
        }
    )


def run_scrape(params, result=None, error=None):
    with mock.patch.object(ScrapflyClient, "scrape", return_value=result, side_effect=error) as scrape:
        messages = list(make_tool(ScrapeTool)._invoke(params))
    return messages, scrape


def scrape_error_message(error):
    with pytest.raises(ScrapflyToolError) as raised:
        run_scrape({"url": "https://example.com"}, error=error)
    return str(raised.value)


@pytest.mark.parametrize("credentials", [{}, {"api_key": ""}, {"api_key": None}])
def test_provider_rejects_a_missing_api_key_without_calling_scrapfly(credentials):
    with mock.patch.object(ScrapflyClient, "account") as account:
        with pytest.raises(ToolProviderCredentialValidationError):
            ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials(credentials)
    account.assert_not_called()


def test_provider_accepts_a_key_the_scrapfly_account_endpoint_accepts():
    with mock.patch.object(ScrapflyClient, "account", return_value={"subscription": {}}) as account:
        ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": "good"})
    account.assert_called_once()


def test_provider_reports_a_rejected_key_as_a_credential_error():
    error = http_error(BadApiKeyError, 401, "Unauthorized", "ERR::AUTH::INVALID_KEY", message="Invalid API key")
    with mock.patch.object(ScrapflyClient, "account", side_effect=error):
        with pytest.raises(ToolProviderCredentialValidationError, match="Invalid API key"):
            ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": "bad"})


def test_scraping_a_page_returns_its_text_and_a_json_summary_using_markdown_by_default():
    messages, scrape = run_scrape({"url": "https://example.com/page"}, scrape_result("# Hello"))

    assert [m.type for m in messages] == [ToolInvokeMessage.MessageType.TEXT, ToolInvokeMessage.MessageType.JSON]
    assert messages[0].message.text == "# Hello"
    assert messages[1].message.json_object == {
        "url": "https://example.com/page",
        "status_code": 200,
        "content_type": "text/html",
        "format": "text",
        "content": "# Hello",
    }
    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["url"] == "https://example.com/page"
    assert params["format"] == "markdown"
    assert params["asp"] == "true"
    assert "render_js" not in params
    assert "country" not in params


def test_scrape_options_chosen_by_the_user_reach_scrapfly():
    _, scrape = run_scrape(
        {"url": "https://example.com", "format": "text", "render_js": True, "asp": False, "country": "de"},
        scrape_result("hi"),
    )

    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["format"] == "text"
    assert params["render_js"] == "true"
    assert params["country"] == "de"
    assert "asp" not in params


def test_raw_html_format_asks_scrapfly_for_the_page_as_is():
    messages, scrape = run_scrape({"url": "https://example.com", "format": "raw"}, scrape_result("<html></html>"))

    assert "format" not in scrape.call_args.args[0].to_api_params(key="k")
    assert messages[0].message.text == "<html></html>"


def test_a_binary_download_is_returned_as_a_file_with_its_size_but_no_inline_content():
    messages, _ = run_scrape(
        {"url": "https://example.com/report.pdf"},
        scrape_result(io.BytesIO(b"%PDF-1.7"), content_type="application/pdf", url="https://example.com/report.pdf"),
    )

    blob, summary = messages
    assert blob.type == ToolInvokeMessage.MessageType.BLOB
    assert blob.message.blob == b"%PDF-1.7"
    assert blob.meta == {"mime_type": "application/pdf", "filename": "report.pdf"}
    assert summary.message.json_object == {
        "url": "https://example.com/report.pdf",
        "status_code": 200,
        "content_type": "application/pdf",
        "format": "binary",
        "size": 8,
    }


def test_screenshot_returns_the_image_with_the_mime_type_scrapfly_reports_and_the_requested_capture():
    response = types.SimpleNamespace(image=b"\x89PNG", metadata={"extension_name": "png"})
    with mock.patch.object(ScrapflyClient, "screenshot", return_value=response) as screenshot:
        messages = list(make_tool(ScreenshotTool)._invoke({"url": "https://example.com", "capture": "fullpage"}))

    assert len(messages) == 1
    assert messages[0].type == ToolInvokeMessage.MessageType.BLOB
    assert messages[0].message.blob == b"\x89PNG"
    assert messages[0].meta == {"mime_type": "image/png", "filename": "screenshot.png"}
    params = screenshot.call_args.args[0].to_api_params(key="k")
    assert params["capture"] == "fullpage"
    assert params["url"] == "https://example.com"


@pytest.mark.parametrize("tool_class", [ScrapeTool, ScreenshotTool])
def test_tools_refuse_to_run_without_an_api_key_and_never_call_scrapfly(tool_class):
    with mock.patch.object(ScrapflyClient, "scrape") as scrape, mock.patch.object(ScrapflyClient, "screenshot") as shot:
        with pytest.raises(ScrapflyToolError, match="API key is missing"):
            list(make_tool(tool_class, credentials={"api_key": ""})._invoke({"url": "https://example.com"}))
    scrape.assert_not_called()
    shot.assert_not_called()


def test_an_invalid_api_key_tells_the_agent_to_fix_the_key_and_not_retry():
    message = scrape_error_message(http_error(BadApiKeyError, 401, "Unauthorized", "ERR::AUTH::INVALID_KEY"))

    assert "fix the API key" in message
    assert "do not retry" in message
    assert "Error code: ERR::AUTH::INVALID_KEY" in message
    assert f"Documentation: {DOCS}" in message


@pytest.mark.parametrize(
    "error",
    [
        http_error(QuotaLimitReached, 429, "Too Many Requests", "ERR::ACCOUNT::QUOTA_LIMIT_REACHED"),
        http_error(PaymentRequired, 402, "Payment Required", "ERR::ACCOUNT::PAYMENT_REQUIRED"),
    ],
)
def test_an_account_out_of_credits_tells_the_agent_to_stop(error):
    message = scrape_error_message(error)

    assert "Stop and do not retry" in message
    assert f"Error code: {error.code}" in message


def test_a_blocked_scrape_tells_the_agent_to_retry_with_javascript_rendering():
    message = scrape_error_message(http_error(ScrapflyAspError, 422, "Unprocessable", "ERR::ASP::SHIELD_ERROR"))

    assert "Retry once with render_js set to true" in message
    assert "Error code: ERR::ASP::SHIELD_ERROR" in message


def test_throttling_tells_the_agent_to_wait_before_retrying():
    message = scrape_error_message(http_error(ScrapflyThrottleError, 429, "Too Many Requests", "ERR::THROTTLE::MAX_REQUEST_RATE_EXCEEDED"))

    assert "Wait a while, then retry later" in message


def test_a_target_site_error_names_the_status_the_site_returned():
    api_response = types.SimpleNamespace(scrape_result={"status_code": 404, "reason": "Not Found"})
    error = UpstreamHttpClientError(
        request=None,
        response=None,
        message="404 ERR::SCRAPE::BAD_UPSTREAM_RESPONSE",
        code="ERR::SCRAPE::BAD_UPSTREAM_RESPONSE",
        http_status_code=404,
        documentation_url=DOCS,
        api_response=api_response,
    )

    message = scrape_error_message(error)

    assert "The target site returned HTTP 404" in message
    assert "Target website responded with 404 - Not Found" in message


def test_documentation_link_is_not_repeated_when_scrapfly_already_put_it_in_the_message():
    error = ScrapflyError(message="Something broke", code="ERR::SCRAPE::OPERATION_TIMEOUT", http_status_code=504, documentation_url=DOCS)

    message = scrape_error_message(error)

    assert message.count(DOCS) == 1
    assert "Error code: ERR::SCRAPE::OPERATION_TIMEOUT" in message


def test_screenshot_failures_get_the_same_agent_guidance_as_scrapes():
    error = http_error(BadApiKeyError, 401, "Unauthorized", "ERR::AUTH::INVALID_KEY")
    with mock.patch.object(ScrapflyClient, "screenshot", side_effect=error):
        with pytest.raises(ScrapflyToolError, match="fix the API key"):
            list(make_tool(ScreenshotTool)._invoke({"url": "https://example.com"}))


@pytest.mark.parametrize("status", [401, 403])
def test_provider_reports_an_http_rejection_from_the_account_endpoint_as_a_bad_key(status):
    response = requests.Response()
    response.status_code = status
    error = requests.HTTPError("rejected", response=response)
    with mock.patch.object(ScrapflyClient, "account", side_effect=error):
        with pytest.raises(ToolProviderCredentialValidationError, match="rejected the API key"):
            ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": "bad"})


@pytest.mark.parametrize("error", [requests.ConnectionError("down"), requests.Timeout("slow")])
def test_provider_reports_network_failures_as_unreachable(error):
    with mock.patch.object(ScrapflyClient, "account", side_effect=error):
        with pytest.raises(ToolProviderCredentialValidationError, match="Could not reach Scrapfly"):
            ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": "k"})


@pytest.mark.parametrize(
    "status, expected",
    [
        (401, "fix the API key"),
        (402, "check their Scrapfly plan"),
        (429, "retry later"),
        (503, "server-side problem"),
    ],
)
def test_untyped_api_errors_are_advised_from_their_http_status(status, expected):
    message = scrape_error_message(http_error(ApiHttpClientError, status, "Err", "ERR::API::X"))

    assert expected in message
    assert "Scrapfly request failed" not in message
