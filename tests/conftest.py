# dify_plugin patches the standard library for gevent on import, as the plugin runtime does before anything else.
import dify_plugin  # noqa: F401  isort: skip
import socket

import pytest

import tools.browser
import tools.crawler
from tests.harness import FakeClock, FakeScrapfly, use_clients
from tools.client import SCRAPFLY_CLIENTS, ScrapflyClients


@pytest.fixture(autouse=True)
def closed_clients_after_each_test():
    yield
    SCRAPFLY_CLIENTS.close()


@pytest.fixture
def scrapfly_api(monkeypatch):
    """A fake Scrapfly API that the tools call instead of Scrapfly."""
    api = FakeScrapfly()
    clients = ScrapflyClients(capacity=2, host=api.url, cloud_browser_host=api.url)
    use_clients(monkeypatch, clients)
    yield api
    clients.close()
    api.close()


@pytest.fixture
def unreachable_scrapfly(monkeypatch):
    """Points the tools at a local port where nothing listens: one the system gave and took back."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    clients = ScrapflyClients(capacity=2, host=url, cloud_browser_host=url)
    use_clients(monkeypatch, clients)
    yield
    clients.close()


@pytest.fixture
def clock(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(tools.crawler, "time", clock)
    monkeypatch.setattr(tools.browser, "time", clock)
    return clock
