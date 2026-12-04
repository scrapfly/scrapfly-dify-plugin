"""The packaged plugin in the Dify plugin runtime: dify plugin run installs its dependencies, loads its declarations and
answers each tool over the protocol Dify speaks to it."""

from pathlib import Path

import pytest
import yaml
from dify_plugin.config.integration_config import IntegrationConfig
from dify_plugin.core.entities.plugin.request import (
    PluginInvokeType,
    ToolActions,
    ToolInvokeRequest,
    ToolValidateCredentialsRequest,
)
from dify_plugin.entities.tool import ToolInvokeMessage
from dify_plugin.integration.run import PluginRunner
from pydantic import BaseModel, ConfigDict

pytestmark = pytest.mark.runtime

ROOT = Path(__file__).resolve().parents[2]
TOOLS = [yaml.safe_load((ROOT / path).read_text())["identity"]["name"] for path in yaml.safe_load((ROOT / "provider" / "scrapfly.yaml").read_text())["tools"]]


class Answer(BaseModel):
    model_config = ConfigDict(extra="allow")


@pytest.fixture(scope="module")
def runtime():
    with PluginRunner(config=IntegrationConfig(), plugin_package_path=str(ROOT)) as runner:
        yield runner


def invoke(runtime, tool, parameters, api_key=""):
    payload = ToolInvokeRequest(user_id="test", provider="scrapfly", tool=tool, credentials={"api_key": api_key}, tool_parameters=parameters)
    return list(runtime.invoke(PluginInvokeType.Tool, ToolActions.InvokeTool, payload=payload, response_type=ToolInvokeMessage))


@pytest.mark.parametrize("tool", TOOLS)
def test_each_declared_tool_runs_in_the_dify_runtime(runtime, tool):
    with pytest.raises(ValueError, match="The Scrapfly API key is missing"):
        invoke(runtime, tool, {"url": "https://web-scraping.dev"})


def test_the_credential_check_runs_in_the_dify_runtime(runtime):
    payload = ToolValidateCredentialsRequest(user_id="test", provider="scrapfly", credentials={"api_key": ""})

    with pytest.raises(ValueError, match="The Scrapfly API key is required"):
        list(runtime.invoke(PluginInvokeType.Tool, ToolActions.ValidateCredentials, payload=payload, response_type=Answer))

