import os
import types

import pytest
from dify_plugin.entities.tool import ToolInvokeMessage

from provider.scrapfly import ScrapflyProvider
from tools.scrape import ScrapeTool

API_KEY = os.environ.get("SCRAPFLY_API_KEY")

pytestmark = pytest.mark.skipif(not API_KEY, reason="SCRAPFLY_API_KEY is not set")


def test_a_real_key_validates_and_scrapes_a_page_as_markdown():
    ScrapflyProvider.__new__(ScrapflyProvider)._validate_credentials({"api_key": API_KEY})

    tool = ScrapeTool.__new__(ScrapeTool)
    tool.runtime = types.SimpleNamespace(credentials={"api_key": API_KEY})
    tool.response_type = ToolInvokeMessage
    text, summary = list(tool._invoke({"url": "https://web-scraping.dev/product/1", "asp": False}))

    assert summary.message.json_object["status_code"] == 200
    assert "Box of Chocolate Candy" in text.message.text
