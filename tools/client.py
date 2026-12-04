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


def _advice(error: ScrapflyError) -> str:
    if isinstance(error, BadApiKeyError):
        return "The Scrapfly API key is invalid. Ask the user to fix the API key in the Scrapfly plugin settings. Stop and do not retry."
    if isinstance(error, (PaymentRequired, QuotaLimitReached, ExtraUsageForbidden)):
        return "The Scrapfly account has no credits, quota or payment left for this request. Ask the user to check their Scrapfly plan. Stop and do not retry."
    if isinstance(error, (TooManyRequest, TooManyConcurrentRequest, ScrapflyThrottleError)):
        return "Scrapfly is rate limiting or throttling this account. Wait a while, then retry later."
    if isinstance(error, (ScrapflyAspError, ScrapflyProxyError)):
        return "The target site blocked the request. Retry once with render_js set to true and anti-bot bypass (asp) on."
    if isinstance(error, UpstreamHttpError):
        status = error.api_response.scrape_result["status_code"]
        return f"The target site returned HTTP {status}. Check that the URL is correct and reachable."
    return "Scrapfly request failed."


def to_tool_error(error: ScrapflyError) -> ScrapflyToolError:
    parts = [_advice(error), f"Scrapfly said: {error}"]
    if error.code:
        parts.append(f"Error code: {error.code}")
    if error.documentation_url and error.documentation_url not in str(error):
        parts.append(f"Documentation: {error.documentation_url}")
    return ScrapflyToolError(" ".join(parts))
