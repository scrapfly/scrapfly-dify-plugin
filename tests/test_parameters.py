"""How a tool reads the parameters Dify passes it: blank is unset, a value of the wrong kind is refused with its name,
an id is refused unless it is shaped as one, and text to enter keeps its spaces."""

import pytest

from tests.harness import make_tool
from tools.browser import SESSION_ID_REQUIRED
from tools.browser_action import BrowserActionTool
from tools.browser_close import BrowserCloseTool
from tools.client import ScrapflyToolError
from tools.crawl_results import CRAWL_UUID_REQUIRED, CrawlResultsTool
from tools.parameters import ToolParameters


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("", None), ("   ", None), (" us ", "us"), (42, "42")],
    ids=["missing", "empty", "blank", "padded", "number"],
)
def test_text_is_stripped_and_blank_text_is_unset(value, expected):
    assert ToolParameters({"name": value}).text("name") == expected


def test_required_text_that_is_blank_raises_the_error_given():
    with pytest.raises(ScrapflyToolError, match="^Ask for it$"):
        ToolParameters({"url": "  "}).required_text("url", "Ask for it")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("", None), ("  ", "  "), (" candy ", " candy "), (42, "42")],
    ids=["missing", "empty", "blank", "padded", "number"],
)
def test_verbatim_text_keeps_its_spaces(value, expected):
    assert ToolParameters({"value": value}).verbatim("value") == expected


@pytest.mark.parametrize(
    "value",
    ["unblock-0a1b2c3d-web-scraping.dev-01JABCDE", "6f1c2a9e-1b2d-4c3e-9f80-1a2b3c4d5e6f", " session-1 "],
    ids=["session-id", "crawl-uuid", "padded"],
)
def test_an_id_scrapfly_returned_is_read_without_its_spaces(value):
    assert ToolParameters({"id": value}).required_identifier("id", "Pass the id") == value.strip()


@pytest.mark.parametrize(
    "value",
    [None, "  ", "../extension", "a/b", "..", ".hidden", "a?key=x", "a#b", "a%2fb", "a b", "x" * 257],
    ids=["missing", "blank", "parent", "slash", "dot-dot", "leading-dot", "query", "fragment", "escaped-slash", "inner-space", "too-long"],
)
def test_an_id_that_is_not_shaped_as_one_raises_the_error_given(value):
    with pytest.raises(ScrapflyToolError, match="^Pass the id$"):
        ToolParameters({"id": value}).required_identifier("id", "Pass the id")


@pytest.mark.parametrize(
    ("tool_class", "parameters", "error"),
    [
        (BrowserActionTool, {"session_id": "../extension", "action": "snapshot"}, SESSION_ID_REQUIRED),
        (BrowserCloseTool, {"session_id": "../extension?x="}, SESSION_ID_REQUIRED),
        (CrawlResultsTool, {"crawl_uuid": "../account"}, CRAWL_UUID_REQUIRED),
    ],
    ids=["browser-action", "browser-close", "crawl-results"],
)
def test_a_tool_refuses_an_id_that_is_not_shaped_as_one_before_any_request(scrapfly_api, tool_class, parameters, error):
    with pytest.raises(ScrapflyToolError) as raised:
        list(make_tool(tool_class)._invoke(parameters))

    assert str(raised.value) == error
    assert scrapfly_api.requests == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, True), ("", True), ("true", True), (" TRUE ", True), ("false", False), ("yes", False), (True, True), (False, False)],
    ids=["missing", "empty", "true", "padded-upper", "false", "yes", "bool-true", "bool-false"],
)
def test_a_flag_is_true_only_when_it_says_true(value, expected):
    assert ToolParameters({"asp": value}).flag("asp", default=True) is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, 7), ("", 7), (3, 3), (3.0, 3), ("12", 12), (" 12 ", 12), ("1e2", 100), (0, 0)],
    ids=["missing", "empty", "int", "whole-float", "text", "padded-text", "exponent", "zero"],
)
def test_a_whole_number_is_read_from_a_number_or_its_text(value, expected):
    assert ToolParameters({"page_limit": value}).number("page_limit", 7) == expected


@pytest.mark.parametrize("value", [1.5, "1.5", "ten", "inf", "nan", [3]], ids=["fraction", "fraction-text", "word", "inf", "nan", "list"])
def test_a_number_that_is_not_whole_is_refused_with_the_parameter_name(value):
    with pytest.raises(ScrapflyToolError, match="^The page_limit parameter must be a whole number, not"):
        ToolParameters({"page_limit": value}).number("page_limit")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("  ", None), ("{}", None), ('{"Accept-Language": "de"}', {"Accept-Language": "de"})],
    ids=["missing", "blank", "empty-object", "object"],
)
def test_headers_are_read_from_a_json_object(value, expected):
    assert ToolParameters({"headers": value}).headers("headers") == expected


@pytest.mark.parametrize("value", ["not json", "[1, 2]", '"de"', '{"X-Count": 3}'], ids=["not-json", "list", "text", "number-value"])
def test_headers_that_are_not_an_object_of_strings_are_refused_with_the_parameter_name(value):
    with pytest.raises(ScrapflyToolError, match="^The headers parameter must be a JSON object"):
        ToolParameters({"headers": value}).headers("headers")


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), (" , ,", None), ("/blog/*", ["/blog/*"]), ("/blog/*, /docs/*", ["/blog/*", "/docs/*"]), ("/a\n/b,\n/c", ["/a", "/b", "/c"])],
    ids=["missing", "only-separators", "one", "commas", "lines-and-commas"],
)
def test_items_are_split_on_commas_and_lines(value, expected):
    assert ToolParameters({"paths": value}).items("paths") == expected
