"""The plugin's declarations: one version, every tool declared and defined, and what the LLM reads of each tool kept short."""

import importlib
import inspect
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import yaml
from dify_plugin import Tool

ROOT = Path(__file__).resolve().parents[1]
PROVIDER = yaml.safe_load((ROOT / "provider" / "scrapfly.yaml").read_text())
TOOL_FILES = PROVIDER["tools"]
# Characters of the function schema the LLM reads for one tool, about 400 tokens: every tool an agent is given is in
# every prompt it sends.
MAX_LLM_SCHEMA_CHARACTERS = 1600


def declaration(tool_file):
    return yaml.safe_load((ROOT / tool_file).read_text())


def llm_schema(tool):
    """The function schema Dify builds for the LLM from a tool's declaration: its llm description and its llm parameters."""
    properties = {}
    for parameter in tool.get("parameters", []):
        if parameter["form"] != "llm":
            continue
        properties[parameter["name"]] = {"type": parameter["type"], "description": parameter.get("llm_description", "")}
        if parameter["type"] == "select":
            properties[parameter["name"]]["enum"] = [option["value"] for option in parameter["options"]]
    return {"name": tool["identity"]["name"], "description": tool["description"]["llm"], "parameters": properties}


def test_the_manifest_and_the_project_carry_one_version():
    manifest = yaml.safe_load((ROOT / "manifest.yaml").read_text())
    project = re.search(r'^version = "([^"]+)"$', (ROOT / "pyproject.toml").read_text(), re.MULTILINE).group(1)

    assert manifest["version"] == project


def test_the_provider_declares_every_tool_file():
    assert sorted(TOOL_FILES) == sorted(str(path.relative_to(ROOT)) for path in (ROOT / "tools").glob("*.yaml"))


@pytest.mark.parametrize("tool_file", TOOL_FILES)
def test_each_tool_declaration_names_a_source_that_defines_one_tool(tool_file):
    source = declaration(tool_file)["extra"]["python"]["source"]

    module = importlib.import_module(source.removesuffix(".py").replace("/", "."))

    tools = [value for value in vars(module).values() if inspect.isclass(value) and issubclass(value, Tool) and value is not Tool]
    assert len(tools) == 1, f"{source} defines {tools}"


@pytest.mark.parametrize("tool_file", TOOL_FILES)
def test_each_parameter_the_llm_fills_tells_it_what_to_pass(tool_file):
    missing = [parameter["name"] for parameter in declaration(tool_file).get("parameters", []) if parameter["form"] == "llm" and not parameter.get("llm_description")]

    assert missing == []


@pytest.mark.parametrize("tool_file", TOOL_FILES)
def test_each_parameter_is_labelled_in_english_and_chinese(tool_file):
    unlabelled = [
        parameter["name"]
        for parameter in declaration(tool_file).get("parameters", [])
        for text in (parameter["label"], parameter["human_description"])
        if not (text.get("en_US") and text.get("zh_Hans"))
    ]

    assert unlabelled == []


@pytest.mark.parametrize("tool_file", TOOL_FILES)
def test_what_the_llm_reads_of_each_tool_stays_short(tool_file):
    size = len(json.dumps(llm_schema(declaration(tool_file)), ensure_ascii=False))

    assert size <= MAX_LLM_SCHEMA_CHARACTERS, f"{tool_file}: {size} characters; move settings an agent cannot choose well to form: form"


SCRAPFLY_LINK = re.compile(r"https://scrapfly\.io(?:[/?#][^\s)>\"'`]*)?")
LINKED_FILES = ["README.md", "PRIVACY.md", "provider/scrapfly.yaml", "docs/marketplace-pull-request.md"]


@pytest.mark.parametrize("path", LINKED_FILES)
def test_links_to_scrapfly_carry_the_utm_pair(path):
    """Every link to scrapfly.io says it comes from the Dify integration."""
    links = SCRAPFLY_LINK.findall((ROOT / path).read_text())

    assert links
    for link in links:
        query = parse_qs(urlparse(link.rstrip(".,;:")).query)
        assert query.get("utm_source") == ["dify"], link
        assert query.get("utm_medium") == ["integration"], link
