import threading
from collections import OrderedDict
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import requests
from requests.adapters import BaseAdapter, HTTPAdapter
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
    api_error_args,
)
from scrapfly.transport import without_key

# Error of a tool called with no API key.
MISSING_KEY = "The Scrapfly API key is missing. Ask the user to add it in the Scrapfly plugin settings. Do not retry."

# API keys that keep an open client; past it the least recently used one is closed.
MAX_OPEN_CLIENTS = 32

# Idle connections to the API each client keeps for reuse.
POOLED_CONNECTIONS_PER_CLIENT = 16

# Read timeout of the requests the SDK sends without one, such as the account check.
DEFAULT_READ_TIMEOUT_SECONDS = 30


class ScrapflyToolError(Exception):
    pass


class DefaultTimeoutAdapter(BaseAdapter):
    """An HTTPAdapter that sends the requests carrying no timeout with a default one."""

    def __init__(self, adapter: HTTPAdapter, timeout: tuple[float, float]):
        super().__init__()
        self._adapter = adapter
        self._timeout = timeout

    def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
        if timeout is None:
            timeout = self._timeout

        return self._adapter.send(request, stream=stream, timeout=timeout, verify=verify, cert=cert, proxies=proxies)

    def close(self):
        self._adapter.close()


class ScrapflyClients:
    """One open ScrapflyClient per API key, shared by the credential check and every tool call that carries the key."""

    def __init__(self, capacity: int, host: str = ScrapflyClient.HOST, cloud_browser_host: str | None = None):
        self._capacity = capacity
        self._host = host
        self._cloud_browser_host = cloud_browser_host
        # Least recently used first.
        self._clients: OrderedDict[str, ScrapflyClient] = OrderedDict()
        self._lock = threading.Lock()

    def client_for(self, credentials: dict[str, Any]) -> ScrapflyClient:
        api_key = credentials.get("api_key")

        if not api_key:
            raise ScrapflyToolError(MISSING_KEY)

        with self._lock:
            client = self._clients.get(api_key)

            if client is not None:
                self._clients.move_to_end(api_key)
                return client

            client = self._open(api_key)
            self._clients[api_key] = client

            if len(self._clients) > self._capacity:
                _, least_recently_used = self._clients.popitem(last=False)
                least_recently_used.close()

            return client

    def discard(self, api_key: str) -> None:
        with self._lock:
            client = self._clients.pop(api_key, None)

        if client is not None:
            client.close()

    def close(self) -> None:
        with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()

        for client in clients:
            client.close()

    def _open(self, api_key: str) -> ScrapflyClient:
        client = ScrapflyClient(key=api_key, host=self._host, cloud_browser_host=self._cloud_browser_host)
        # Opens the HTTP session before the first request.
        client.open()
        pool = HTTPAdapter(pool_maxsize=POOLED_CONNECTIONS_PER_CLIENT)
        adapter = DefaultTimeoutAdapter(pool, timeout=(client.connect_timeout, DEFAULT_READ_TIMEOUT_SECONDS))
        client.http_session.mount(self._host, adapter)
        return client


SCRAPFLY_CLIENTS = ScrapflyClients(capacity=MAX_OPEN_CLIENTS)


URL_REQUIRED = "The url parameter is required and must be a non-empty web address. Ask for it and include https://."


def unreachable_error(error: Exception) -> ScrapflyToolError:
    return ScrapflyToolError(f"Could not reach Scrapfly ({type(error).__name__}). Retry later. {without_key(error)}")


BAD_KEY = "The Scrapfly API key is invalid. Ask the user to fix the API key in the Scrapfly plugin settings. Stop and do not retry."
NO_CREDITS = "The Scrapfly account has no credits or quota left for this request. Ask the user to check their Scrapfly plan. Stop and do not retry."
BLOCKED_STEPS = 'Retry once with render_js set to true; if it still fails, ask the user to turn on "Anti-bot bypass" in the tool settings.'
BLOCKED = f"The target site blocked the request. {BLOCKED_STEPS}"
THROTTLED = "Scrapfly is rate limiting or throttling this account. Wait a while, then retry later."


def _advice(error: ScrapflyError) -> str:
    if isinstance(error, BadApiKeyError):
        return BAD_KEY
    if isinstance(error, (PaymentRequired, QuotaLimitReached, ExtraUsageForbidden)):
        return NO_CREDITS
    if isinstance(error, (TooManyRequest, TooManyConcurrentRequest, ScrapflyThrottleError)):
        return THROTTLED
    if isinstance(error, ScrapflyAspError):
        return BLOCKED
    if isinstance(error, ScrapflyProxyError):
        return "Scrapfly had a proxy error, retry the same request."
    if isinstance(error, UpstreamHttpError):
        status = error.api_response.scrape_result.get("status_code")
        if status in (403, 429):
            return f"The target site blocked or rate limited the request (HTTP {status}). {BLOCKED_STEPS}"
        return f"The target site returned HTTP {status}. Check that the URL is correct and reachable."
    status = error.http_status_code
    if status == 401:
        return BAD_KEY
    if status == 402:
        return NO_CREDITS
    if status == 429:
        return THROTTLED
    if status and status >= 500:
        if not error.is_retryable:
            return "The request failed on Scrapfly's side. Do not retry the same request."
        return "Scrapfly had a server-side problem with this request. Retry later."
    return "Scrapfly request failed."


ATTRIBUTION = {"utm_source": "dify", "utm_medium": "integration"}


def attributed(url: str) -> str:
    """The link with the utm pair added to its query, whatever query or fragment it already has."""
    parts = urlparse(url)
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    names = {name for name, _ in pairs}
    query = urlencode([*pairs, *((name, value) for name, value in ATTRIBUTION.items() if name not in names)])
    return urlunparse(parts._replace(query=query))


def to_tool_error(error: ScrapflyError) -> ScrapflyToolError:
    parts = [_advice(error), f"Scrapfly said: {error}"]
    if error.code and error.code not in str(error):
        parts.append(f"Error code: {error.code}")
    if error.documentation_url and error.documentation_url not in str(error):
        parts.append(f"Documentation: {attributed(error.documentation_url)}")
    return ScrapflyToolError(" ".join(parts))


def response_error(response: requests.Response) -> ScrapflyToolError:
    """The tool error of a Scrapfly answer that the SDK hands back as a plain HTTP response or error."""
    try:
        envelope = response.json()
    except ValueError:
        envelope = None
    if not isinstance(envelope, dict):
        envelope = {}
    if not envelope.get("message") and not envelope.get("reason"):
        # The Cloud Browser and crawler endpoints name their error under error.
        envelope["message"] = envelope.get("error") or f"HTTP {response.status_code}"
    return to_tool_error(ScrapflyError(**api_error_args(envelope, response.status_code)))
