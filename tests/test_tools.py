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
    ScrapflyProxyError,
    ScrapflyThrottleError,
    UpstreamHttpClientError,
)

from provider.scrapfly import ScrapflyProvider
from tests.harness import make_tool, scrape_result
from tools.client import ScrapflyToolError, attributed
from tools.scrape import ScrapeTool
from tools.screenshot import ScreenshotTool

DOCS = "https://scrapfly.io/docs/scrape-api/errors#api"
DOCS_LINK = "https://scrapfly.io/docs/scrape-api/errors?utm_source=dify&utm_medium=integration#api"


def http_error(cls, status, reason, code, message="failed", documentation_url=DOCS, is_retryable=False):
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
        is_retryable=is_retryable,
    )


def run_scrape(params, result=None, error=None):
    with mock.patch.object(ScrapflyClient, "scrape", return_value=result, side_effect=error) as scrape:
        messages = list(make_tool(ScrapeTool)._invoke(params))
    return messages, scrape


def scrape_error_message(error):
    with pytest.raises(ScrapflyToolError) as raised:
        run_scrape({"url": "https://web-scraping.dev"}, error=error)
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
    messages, scrape = run_scrape({"url": "https://web-scraping.dev/page"}, scrape_result("# Hello"))

    assert [m.type for m in messages] == [ToolInvokeMessage.MessageType.TEXT, ToolInvokeMessage.MessageType.JSON]
    assert messages[0].message.text == "# Hello"
    assert messages[1].message.json_object == {
        "url": "https://web-scraping.dev/page",
        "status_code": 200,
        "content_type": "text/markdown",
        "format": "text",
        "length": 7,
    }
    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["url"] == "https://web-scraping.dev/page"
    assert params["format"] == "markdown"
    assert params["asp"] == "true"
    assert "render_js" not in params
    assert "country" not in params


def test_scrape_options_chosen_by_the_user_reach_scrapfly():
    _, scrape = run_scrape(
        {"url": "https://web-scraping.dev", "format": "text", "render_js": True, "asp": False, "country": "de"},
        scrape_result("hi"),
    )

    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["format"] == "text"
    assert params["render_js"] == "true"
    assert params["country"] == "de"
    assert "asp" not in params


def test_scrape_carries_the_integration_tag():
    _, scrape = run_scrape({"url": "https://web-scraping.dev"}, scrape_result("hi"))

    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["tags"] == "dify"


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://scrapfly.io/docs", "https://scrapfly.io/docs?utm_source=dify&utm_medium=integration"),
        ("https://scrapfly.io/docs?page=2#api", "https://scrapfly.io/docs?page=2&utm_source=dify&utm_medium=integration#api"),
        ("https://scrapfly.io/docs?utm_source=dify&utm_medium=integration", "https://scrapfly.io/docs?utm_source=dify&utm_medium=integration"),
        ("https://scrapfly.io/docs?a=&b=1", "https://scrapfly.io/docs?a=&b=1&utm_source=dify&utm_medium=integration"),
        ("https://scrapfly.io/docs?myutm_source_x=1", "https://scrapfly.io/docs?myutm_source_x=1&utm_source=dify&utm_medium=integration"),
    ],
    ids=["no-query", "query-and-fragment", "already-paired", "blank-value", "name-containing-utm"],
)
def test_attributed_adds_the_utm_pair_once(url, expected):
    assert attributed(url) == expected


def test_agent_options_for_slow_pages_reach_scrapfly():
    _, scrape = run_scrape(
        {
            "url": "https://web-scraping.dev",
            "wait_for_selector": ".product",
            "rendering_wait": 1500.0,
            "headers": '{"Accept-Language": "de"}',
            "proxy_pool": "public_residential_pool",
            "cache": True,
        },
        scrape_result("hi"),
    )

    params = scrape.call_args.args[0].to_api_params(key="k")
    assert params["wait_for_selector"] == ".product"
    assert params["rendering_wait"] == 1500
    assert params["headers[Accept-Language]"] == "de"
    assert params["proxy_pool"] == "public_residential_pool"
    assert params["cache"] == "true"


@pytest.mark.parametrize("option", [{"wait_for_selector": "#app"}, {"rendering_wait": 500}], ids=["selector", "wait"])
def test_waiting_on_the_page_alone_turns_on_rendering(option):
    _, scrape = run_scrape({"url": "https://web-scraping.dev", **option}, scrape_result("hi"))

    assert scrape.call_args.args[0].to_api_params(key="k")["render_js"] == "true"


def test_bad_headers_are_refused_before_any_call_to_scrapfly():
    with mock.patch.object(ScrapflyClient, "scrape") as scrape:
        with pytest.raises(ScrapflyToolError, match="must be a JSON object"):
            list(make_tool(ScrapeTool)._invoke({"url": "https://web-scraping.dev", "headers": "not json"}))
    scrape.assert_not_called()


def test_an_extraction_prompt_returns_the_extracted_data_instead_of_the_page():
    result = scrape_result("# Shop")
    result.scrape_result["extracted_data"] = {"data": {"products": ["Box"]}, "content_type": "application/json"}

    messages, scrape = run_scrape({"url": "https://web-scraping.dev", "extraction_prompt": "list products"}, result)

    assert scrape.call_args.args[0].to_api_params(key="k")["extraction_prompt"] == "list products"
    assert [m.type for m in messages] == [ToolInvokeMessage.MessageType.JSON]
    assert messages[0].message.json_object == {
        "url": "https://web-scraping.dev/page",
        "status_code": 200,
        "extracted_data": {"products": ["Box"]},
    }


def test_raw_html_format_asks_scrapfly_for_the_page_as_is():
    messages, scrape = run_scrape({"url": "https://web-scraping.dev", "format": "raw"}, scrape_result("<html></html>"))

    assert "format" not in scrape.call_args.args[0].to_api_params(key="k")
    assert messages[0].message.text == "<html></html>"


def test_a_binary_download_is_returned_as_a_file_with_its_size_but_no_inline_content():
    messages, _ = run_scrape(
        {"url": "https://web-scraping.dev/report.pdf"},
        scrape_result(io.BytesIO(b"%PDF-1.7"), content_type="application/pdf", url="https://web-scraping.dev/report.pdf"),
    )

    blob, summary = messages
    assert blob.type == ToolInvokeMessage.MessageType.BLOB
    assert blob.message.blob == b"%PDF-1.7"
    assert blob.meta == {"mime_type": "application/pdf", "filename": "report.pdf"}
    assert summary.message.json_object == {
        "url": "https://web-scraping.dev/report.pdf",
        "status_code": 200,
        "content_type": "application/pdf",
        "format": "binary",
        "size": 8,
    }


def test_screenshot_returns_a_png_of_the_requested_capture_by_default():
    response = types.SimpleNamespace(image=b"\x89PNG", metadata={"extension_name": "png"})
    with mock.patch.object(ScrapflyClient, "screenshot", return_value=response) as screenshot:
        messages = list(make_tool(ScreenshotTool)._invoke({"url": "https://web-scraping.dev", "capture": "fullpage"}))

    assert len(messages) == 1
    assert messages[0].type == ToolInvokeMessage.MessageType.BLOB
    assert messages[0].message.blob == b"\x89PNG"
    assert messages[0].meta == {"mime_type": "image/png", "filename": "screenshot.png"}
    params = screenshot.call_args.args[0].to_api_params(key="k")
    assert params["capture"] == "fullpage"
    assert params["url"] == "https://web-scraping.dev"


def test_screenshot_options_reach_scrapfly_and_the_image_keeps_the_chosen_format():
    response = types.SimpleNamespace(image=b"\xff\xd8", metadata={"extension_name": "jpg"})
    with mock.patch.object(ScrapflyClient, "screenshot", return_value=response) as screenshot:
        messages = list(
            make_tool(ScreenshotTool)._invoke(
                {
                    "url": "https://web-scraping.dev",
                    "format": "jpg",
                    "resolution": "375x812",
                    "wait_for_selector": ".chart",
                    "rendering_wait": 800.0,
                    "auto_scroll": True,
                }
            )
        )

    assert messages[0].meta == {"mime_type": "image/jpeg", "filename": "screenshot.jpg"}
    params = screenshot.call_args.args[0].to_api_params(key="k")
    assert params["format"] == "jpg"
    assert params["resolution"] == "375x812"
    assert params["wait_for_selector"] == ".chart"
    assert params["rendering_wait"] == 800
    assert params["auto_scroll"] == "true"


def test_an_image_format_the_tool_does_not_know_is_refused_before_any_call_to_scrapfly():
    with mock.patch.object(ScrapflyClient, "screenshot") as screenshot:
        with pytest.raises(ScrapflyToolError, match="must be png, jpg or webp"):
            list(make_tool(ScreenshotTool)._invoke({"url": "https://web-scraping.dev", "format": "gif"}))
    screenshot.assert_not_called()


@pytest.mark.parametrize("tool_class", [ScrapeTool, ScreenshotTool])
def test_tools_refuse_to_run_without_an_api_key_and_never_call_scrapfly(tool_class):
    with mock.patch.object(ScrapflyClient, "scrape") as scrape, mock.patch.object(ScrapflyClient, "screenshot") as shot:
        with pytest.raises(ScrapflyToolError, match="API key is missing"):
            list(make_tool(tool_class, credentials={"api_key": ""})._invoke({"url": "https://web-scraping.dev"}))
    scrape.assert_not_called()
    shot.assert_not_called()


def test_an_invalid_api_key_tells_the_agent_to_fix_the_key_and_not_retry():
    message = scrape_error_message(http_error(BadApiKeyError, 401, "Unauthorized", "ERR::AUTH::INVALID_KEY"))

    assert "fix the API key" in message
    assert "do not retry" in message
    assert "Error code: ERR::AUTH::INVALID_KEY" in message
    assert f"Documentation: {DOCS_LINK}" in message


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
    assert 'turn on "Anti-bot bypass"' in message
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
            list(make_tool(ScreenshotTool)._invoke({"url": "https://web-scraping.dev"}))


def test_provider_reports_a_401_from_the_account_endpoint_as_a_bad_key():
    response = requests.Response()
    response.status_code = 401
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
    message = scrape_error_message(http_error(ApiHttpClientError, status, "Err", "ERR::API::X", is_retryable=True))

    assert expected in message
    assert "Scrapfly request failed" not in message


@pytest.mark.parametrize("tool_class", [ScrapeTool, ScreenshotTool])
@pytest.mark.parametrize("params", [{}, {"url": ""}, {"url": None}])
def test_tools_reject_a_missing_url_before_calling_scrapfly(tool_class, params):
    with mock.patch.object(ScrapflyClient, "scrape") as scrape, mock.patch.object(ScrapflyClient, "screenshot") as shot:
        with pytest.raises(ScrapflyToolError, match="url parameter is required"):
            list(make_tool(tool_class)._invoke(params))
    scrape.assert_not_called()
    shot.assert_not_called()


@pytest.mark.parametrize("method, tool_class", [("scrape", ScrapeTool), ("screenshot", ScreenshotTool)])
def test_network_failures_in_tools_name_the_error_class_and_keep_the_masked_text(method, tool_class):
    error = requests.ConnectionError("failed for url ...?key=REDACTED")
    with mock.patch.object(ScrapflyClient, method, side_effect=error):
        with pytest.raises(ScrapflyToolError) as raised:
            list(make_tool(tool_class)._invoke({"url": "https://web-scraping.dev"}))
    message = str(raised.value)
    assert "Could not reach Scrapfly (ConnectionError). Retry later." in message
    assert "key=REDACTED" in message


def upstream_error(status, scrape_result=None, http_status=None):
    api_response = types.SimpleNamespace(scrape_result={"status_code": status, "reason": "Blocked"} if scrape_result is None else scrape_result)
    return UpstreamHttpClientError(
        request=None,
        response=None,
        message=f"{status} upstream",
        code="ERR::SCRAPE::BAD_UPSTREAM_RESPONSE",
        http_status_code=http_status or status,
        documentation_url=DOCS,
        api_response=api_response,
    )


@pytest.mark.parametrize("status", [403, 429])
def test_a_target_site_block_gets_the_block_advice(status):
    message = scrape_error_message(upstream_error(status))

    assert "blocked or rate limited the request" in message
    assert "Retry once with render_js set to true" in message
    assert 'turn on "Anti-bot bypass"' in message
    assert "check that the URL is correct" not in message


def test_a_proxy_error_is_transient_and_not_a_block():
    message = scrape_error_message(http_error(ScrapflyProxyError, 422, "Unprocessable", "ERR::PROXY::POOL_NOT_FOUND"))

    assert "proxy error, retry the same request" in message
    assert "Anti-bot bypass" not in message


def test_a_non_retryable_server_error_tells_the_agent_not_to_retry():
    message = scrape_error_message(http_error(ApiHttpClientError, 503, "Err", "ERR::API::X", is_retryable=False))

    assert "Do not retry the same request" in message


def test_a_retryable_server_error_still_says_retry_later():
    message = scrape_error_message(http_error(ApiHttpClientError, 503, "Err", "ERR::API::X", is_retryable=True))

    assert "Retry later" in message


def test_text_results_do_not_repeat_the_content_in_the_json():
    messages, _ = run_scrape({"url": "https://web-scraping.dev", "format": "text"}, scrape_result("hello"))

    assert messages[0].message.text == "hello"
    assert "content" not in messages[1].message.json_object
    assert messages[1].message.json_object["length"] == 5


@pytest.mark.parametrize(
    "output_format, expected",
    [
        ("markdown", "text/markdown"),
        ("text", "text/plain"),
        ("clean_html", "text/html"),
        ("raw", "application/json"),
    ],
)
def test_text_content_type_reports_the_converted_format(output_format, expected):
    messages, _ = run_scrape(
        {"url": "https://web-scraping.dev", "format": output_format},
        scrape_result("x", content_type="application/json"),
    )

    assert messages[1].message.json_object["content_type"] == expected


@pytest.mark.parametrize(
    "url, expected",
    [
        ("https://web-scraping.dev/my%20file.pdf", "my file.pdf"),
        ("https://web-scraping.dev/a/report", "report.pdf"),
        ("https://web-scraping.dev/", "download.pdf"),
        ("https://web-scraping.dev/..", "download.pdf"),
        ("https://web-scraping.dev/.", "download.pdf"),
        ("https://web-scraping.dev/.env", "download.pdf"),
        ("https://web-scraping.dev/%2e%2e", "download.pdf"),
        ("https://web-scraping.dev/..%2Fetc%2Fpasswd", "download.pdf"),
        ("https://web-scraping.dev/a%5Cb.pdf", "ab.pdf"),
    ],
)
def test_download_filenames_are_decoded_and_safe(url, expected):
    assert ScrapeTool._filename(url, "application/pdf") == expected


def test_an_error_code_already_in_the_message_is_not_repeated():
    error = ScrapflyError(message="ERR::SCRAPE::OPERATION_TIMEOUT happened", code="ERR::SCRAPE::OPERATION_TIMEOUT", http_status_code=504)

    assert "Error code:" not in scrape_error_message(error)


def test_provider_gives_a_403_its_own_message():
    response = requests.Response()
    response.status_code = 403
    with mock.patch.object(ScrapflyClient, "account", side_effect=requests.HTTPError("x", response=response)):
        with pytest.raises(ToolProviderCredentialValidationError, match=r"refused this API key \(HTTP 403\)"):
            ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": "k"})


def test_provider_reports_a_500_as_unreachable_and_never_leaks_the_key():
    response = requests.Response()
    response.status_code = 500
    secret = "secret-key-123"
    errors = [
        requests.HTTPError("500 for url ...?key=REDACTED", response=response),
        requests.HTTPError("500", response=response),
        requests.ConnectionError("down"),
    ]
    for error in errors:
        with mock.patch.object(ScrapflyClient, "account", side_effect=error):
            with pytest.raises(ToolProviderCredentialValidationError) as raised:
                ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": secret})
        assert "Could not reach Scrapfly" in str(raised.value)
        assert secret not in str(raised.value)
