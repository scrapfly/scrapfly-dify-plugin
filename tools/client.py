from typing import Any

from scrapfly import ScrapflyClient
from scrapfly.errors import (
    BadApiKeyError,
    ExtraUsageForbidden,
    PaymentRequired,
    QuotaLimitReached,
    ScrapflyAspError,
    ScrapflyError,
    ScrapflyProxyError,
    ScrapflyThrottleError,
    TooManyConcurrentRequest,
    TooManyRequest,
    UpstreamHttpError,
)


class ScrapflyToolError(Exception):
    pass


def build_client(credentials: dict[str, Any]) -> ScrapflyClient:
    api_key = credentials.get("api_key")
    if not api_key:
        raise ScrapflyToolError(
            "The Scrapfly API key is missing. Ask the user to add it in the Scrapfly plugin settings. Do not retry."
        )
    return ScrapflyClient(key=api_key)


BAD_KEY = "The Scrapfly API key is invalid. Ask the user to fix the API key in the Scrapfly plugin settings. Stop and do not retry."
NO_CREDITS = "The Scrapfly account has no credits, quota or payment left for this request. Ask the user to check their Scrapfly plan. Stop and do not retry."
THROTTLED = "Scrapfly is rate limiting or throttling this account. Wait a while, then retry later."


def _advice(error: ScrapflyError) -> str:
    if isinstance(error, BadApiKeyError):
        return BAD_KEY
    if isinstance(error, (PaymentRequired, QuotaLimitReached, ExtraUsageForbidden)):
        return NO_CREDITS
    if isinstance(error, (TooManyRequest, TooManyConcurrentRequest, ScrapflyThrottleError)):
        return THROTTLED
    if isinstance(error, (ScrapflyAspError, ScrapflyProxyError)):
        return "The target site blocked the request. Retry once with render_js set to true and anti-bot bypass (asp) on."
    if isinstance(error, UpstreamHttpError):
        status = error.api_response.scrape_result["status_code"]
        return f"The target site returned HTTP {status}. Check that the URL is correct and reachable."
    status = error.http_status_code
    if status == 401:
        return BAD_KEY
    if status == 402:
        return NO_CREDITS
    if status == 429:
        return THROTTLED
    if status and status >= 500:
        return "Scrapfly had a server-side problem with this request. Retry later."
    return "Scrapfly request failed."


def to_tool_error(error: ScrapflyError) -> ScrapflyToolError:
    parts = [_advice(error), f"Scrapfly said: {error}"]
    if error.code:
        parts.append(f"Error code: {error.code}")
    if error.documentation_url and error.documentation_url not in str(error):
        parts.append(f"Documentation: {error.documentation_url}")
    return ScrapflyToolError(" ".join(parts))
