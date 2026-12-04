import pytest

from tools.client import SCRAPFLY_CLIENTS


@pytest.fixture(autouse=True)
def closed_clients_after_each_test():
    yield
    SCRAPFLY_CLIENTS.close()
