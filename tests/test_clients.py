"""One open client per API key: shared by the credential check and the tools, reusing its connections, bounded in time, closed and freed once evicted."""

import gc
import http.server
import threading
import time
import types
import weakref
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
import urllib3.connectionpool
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from scrapfly import ScrapflyClient

import provider.scrapfly
import tools.client
from provider.scrapfly import ScrapflyProvider
from tests.harness import make_tool, scrape_result
from tools.client import SCRAPFLY_CLIENTS, ScrapflyClients
from tools.scrape import ScrapeTool
from tools.screenshot import ScreenshotTool

ACCOUNT = b'{"subscription": {}}'

# Calls in flight at once.
CONCURRENT_CALLS = 16


class AccountApi(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self.server.connections.add(self.client_address)
        self.server.in_flight.wait(timeout=5)
        time.sleep(self.server.delay_seconds)
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(ACCOUNT)))
        self.end_headers()
        self.wfile.write(ACCOUNT)
        self.close_connection = self.server.closes_after_answer

    def finish(self):
        super().finish()
        self.server.connection_closed.set()

    def log_message(self, format, *args):
        pass


@pytest.fixture
def account_api():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), AccountApi)
    server.daemon_threads = True
    server.connections = set()
    server.in_flight = threading.Barrier(1)
    server.delay_seconds = 0
    server.closes_after_answer = False
    server.connection_closed = threading.Event()
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()
    thread.join()


@pytest.fixture
def clients_of_account_api(account_api):
    host, port = account_api.server_address
    clients = ScrapflyClients(capacity=2, host=f"http://{host}:{port}")
    yield clients
    clients.close()


@pytest.fixture
def no_cycle_collector():
    gc.disable()
    yield
    gc.enable()


def run_at_once(call, times):
    with ThreadPoolExecutor(max_workers=times) as pool:
        futures = [pool.submit(call) for _ in range(times)]

    return [future.result() for future in futures]


def test_the_credential_check_and_every_tool_call_of_a_key_share_one_client(monkeypatch):
    callers = []

    def account(client):
        callers.append(client)
        return {"subscription": {}}

    def scrape(client, config):
        callers.append(client)
        return scrape_result("x")

    def screenshot(client, config):
        callers.append(client)
        return types.SimpleNamespace(image=b"")

    monkeypatch.setattr(ScrapflyClient, "account", account)
    monkeypatch.setattr(ScrapflyClient, "scrape", scrape)
    monkeypatch.setattr(ScrapflyClient, "screenshot", screenshot)
    credentials = {"api_key": "shared-key"}

    ScrapflyProvider()._validate_credentials(credentials)
    list(make_tool(ScrapeTool, credentials)._invoke({"url": "https://web-scraping.dev"}))
    list(make_tool(ScrapeTool, credentials)._invoke({"url": "https://web-scraping.dev"}))
    list(make_tool(ScreenshotTool, credentials)._invoke({"url": "https://web-scraping.dev"}))

    shared = SCRAPFLY_CLIENTS.client_for(credentials)
    assert len(callers) == 4
    assert all(caller is shared for caller in callers)


def test_calls_of_a_key_reuse_one_connection(account_api, clients_of_account_api):
    for _ in range(3):
        clients_of_account_api.client_for({"api_key": "key"}).account()

    assert len(account_api.connections) == 1, "every call opened a connection of its own"


def test_concurrent_calls_of_a_key_keep_their_connections_for_the_next_ones(account_api, clients_of_account_api):
    client = clients_of_account_api.client_for({"api_key": "key"})
    account_api.in_flight = threading.Barrier(CONCURRENT_CALLS)

    run_at_once(client.account, CONCURRENT_CALLS)
    run_at_once(client.account, CONCURRENT_CALLS)

    assert len(account_api.connections) == CONCURRENT_CALLS, "the second calls opened new connections"


def test_a_request_the_sdk_sends_without_a_timeout_times_out(monkeypatch, account_api, clients_of_account_api):
    monkeypatch.setattr(tools.client, "DEFAULT_READ_TIMEOUT_SECONDS", 0.2)
    account_api.delay_seconds = 2
    client = clients_of_account_api.client_for({"api_key": "key"})

    with pytest.raises(requests.ReadTimeout):
        client.account()


def test_a_request_carrying_its_own_timeout_keeps_it(monkeypatch, account_api, clients_of_account_api):
    monkeypatch.setattr(tools.client, "DEFAULT_READ_TIMEOUT_SECONDS", 0.2)
    account_api.delay_seconds = 1
    host, port = account_api.server_address
    client = clients_of_account_api.client_for({"api_key": "key"})

    response = client.http_session.request("GET", f"http://{host}:{port}/account", timeout=(1, 5))

    assert response.status_code == 200


def test_a_client_past_the_capacity_is_closed_and_freed(account_api, clients_of_account_api, no_cycle_collector):
    evicted = clients_of_account_api.client_for({"api_key": "first"})
    evicted.account()
    session_ref = weakref.ref(evicted.http_session)

    kept = clients_of_account_api.client_for({"api_key": "second"})
    clients_of_account_api.client_for({"api_key": "third"})

    assert evicted.http_session is None, "the evicted client was not closed"
    assert account_api.connection_closed.wait(timeout=5), "the evicted client's connection stayed open"
    assert clients_of_account_api.client_for({"api_key": "second"}) is kept
    evicted_ref = weakref.ref(evicted)
    del evicted
    assert evicted_ref() is None, "something still holds the evicted client"
    assert session_ref() is None, "a reference cycle holds the evicted client's session"


def test_the_least_recently_used_key_is_the_one_evicted():
    clients = ScrapflyClients(capacity=2)
    first = clients.client_for({"api_key": "first"})
    second = clients.client_for({"api_key": "second"})
    clients.client_for({"api_key": "first"})

    clients.client_for({"api_key": "third"})

    assert clients.client_for({"api_key": "first"}) is first
    assert second.http_session is None
    clients.close()


def test_closing_the_cache_closes_every_client():
    clients = ScrapflyClients(capacity=2)
    first = clients.client_for({"api_key": "first"})
    second = clients.client_for({"api_key": "second"})

    clients.close()

    assert first.http_session is None
    assert second.http_session is None
    assert clients.client_for({"api_key": "first"}) is not first


def test_concurrent_first_calls_of_a_key_open_one_client(monkeypatch):
    opened = []
    open_session = ScrapflyClient.open

    def slow_open(client):
        opened.append(client)
        time.sleep(0.01)
        open_session(client)

    def first_call():
        return clients.client_for({"api_key": "key"})

    monkeypatch.setattr(ScrapflyClient, "open", slow_open)
    clients = ScrapflyClients(capacity=2)

    run_at_once(first_call, 8)

    assert len(opened) == 1
    clients.close()


def test_the_credential_check_passes_when_the_pooled_connections_died_while_idle(monkeypatch, account_api, clients_of_account_api):
    monkeypatch.setattr(provider.scrapfly, "SCRAPFLY_CLIENTS", clients_of_account_api)
    client = clients_of_account_api.client_for({"api_key": "key"})
    account_api.in_flight = threading.Barrier(2)
    account_api.closes_after_answer = True
    run_at_once(client.account, 2)
    account_api.in_flight = threading.Barrier(1)
    account_api.closes_after_answer = False
    monkeypatch.setattr(urllib3.connectionpool, "is_connection_dropped", lambda connection: False)

    ScrapflyProvider()._validate_credentials({"api_key": "key"})

    assert len(account_api.connections) == 3, "the check did not end on a new connection"


def test_an_api_that_cannot_be_reached_is_not_asked_twice_by_the_credential_check(monkeypatch):
    calls = []

    def account(client):
        calls.append(client)
        raise requests.ConnectTimeout("connect timed out")

    monkeypatch.setattr(ScrapflyClient, "account", account)

    with pytest.raises(ToolProviderCredentialValidationError, match="Could not reach Scrapfly"):
        ScrapflyProvider()._validate_credentials({"api_key": "key"})

    assert len(calls) == 1


@pytest.mark.parametrize("status", [pytest.param(401, id="rejected"), pytest.param(403, id="refused")])
def test_a_key_the_api_turns_down_loses_its_client(monkeypatch, status):
    response = requests.Response()
    response.status_code = status

    def account(client):
        raise requests.HTTPError("turned down", response=response)

    monkeypatch.setattr(ScrapflyClient, "account", account)
    credentials = {"api_key": "bad"}
    checked = SCRAPFLY_CLIENTS.client_for(credentials)

    with pytest.raises(ToolProviderCredentialValidationError):
        ScrapflyProvider()._validate_credentials(credentials)

    assert checked.http_session is None
    assert SCRAPFLY_CLIENTS.client_for(credentials) is not checked
