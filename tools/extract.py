from collections.abc import Generator
from typing import Any

import requests
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage
from scrapfly import ExtractionConfig
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS, ScrapflyToolError, to_tool_error, unreachable_error
from tools.parameters import ToolParameters

CONTENT_REQUIRED = "The content parameter is required: pass the HTML, Markdown, text or XML document to extract data from."
ONE_METHOD = (
    "Set exactly one way to extract: extraction_prompt (an instruction or a question) "
    "or extraction_model (the kind of document, such as product or article)."
)


class ExtractTool(Tool):
    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        client = SCRAPFLY_CLIENTS.client_for(self.runtime.credentials)
        parameters = ToolParameters(tool_parameters)
        content = parameters.required_text("content", CONTENT_REQUIRED)
        prompt = parameters.text("extraction_prompt")
        model = parameters.text("extraction_model")
        template = parameters.text("extraction_template")
        if template is not None:
            # A template set in the tool settings replaces the prompt and the model of the agent.
            prompt = model = None
        elif (prompt is None) == (model is None):
            raise ScrapflyToolError(ONE_METHOD)
        config = ExtractionConfig(
            body=content,
            content_type=parameters.text("content_type") or "text/html",
            url=parameters.text("url"),
            extraction_prompt=prompt,
            extraction_model=model,
            extraction_template=template,
        )
        try:
            result = client.extract(config).extraction_result
        except ScrapflyError as e:
            raise to_tool_error(e) from e
        except requests.RequestException as e:
            raise unreachable_error(e) from e
        yield self.create_json_message({"content_type": result["content_type"], "data": result["data"]})
