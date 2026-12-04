import json
import re
from typing import Any

from tools.client import ScrapflyToolError

BAD_HEADERS = 'The {name} parameter must be a JSON object of header names to string values, for example {{"Accept-Language": "de"}}. Fix it and retry.'
# An id Scrapfly returned, such as a session id or a crawl uuid: it goes into a request's path, so it holds no slash and no dot segment.
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,255}")


class ToolParameters:
    """The parameters Dify passed to a tool, read by type. A missing, null or blank value reads as unset."""

    def __init__(self, values: dict[str, Any]):
        self._values = values

    def text(self, name: str) -> str | None:
        value = self._values.get(name)
        if value is None:
            return None
        return str(value).strip() or None

    def required_text(self, name: str, error: str) -> str:
        value = self.text(name)
        if value is None:
            raise ScrapflyToolError(error)
        return value

    def required_identifier(self, name: str, error: str) -> str:
        """An id Scrapfly returned, refused with the error when it is missing or is not shaped as an id."""
        value = self.required_text(name, error)
        if IDENTIFIER.fullmatch(value) is None:
            raise ScrapflyToolError(error)
        return value

    def verbatim(self, name: str) -> str | None:
        """A text as it was given, its spaces kept. A missing, null or empty value reads as unset."""
        value = self._values.get(name)
        if value is None or value == "":
            return None
        return str(value)

    def flag(self, name: str, default: bool) -> bool:
        value = self._values.get(name)
        if value is None or value == "":
            return default
        if isinstance(value, str):
            return value.strip().lower() == "true"
        return bool(value)

    def number(self, name: str, default: int | None = None) -> int | None:
        value = self._values.get(name)
        if value is None or value == "":
            return default
        try:
            number = float(value)
            whole = int(number)
        except (TypeError, ValueError, OverflowError):
            whole = number = None
        if whole is None or whole != number:
            raise ScrapflyToolError(f"The {name} parameter must be a whole number, not {value!r}.")
        return whole

    def headers(self, name: str) -> dict[str, str] | None:
        """Request headers written as a JSON object of header names to string values."""
        value = self.text(name)
        if value is None:
            return None
        try:
            headers = json.loads(value)
        except ValueError:
            headers = None
        if not isinstance(headers, dict) or not all(isinstance(header, str) for header in headers.values()):
            raise ScrapflyToolError(BAD_HEADERS.format(name=name))
        return headers or None

    def items(self, name: str) -> list[str] | None:
        """A list written one item per line or with commas between the items."""
        value = self.text(name)
        if value is None:
            return None
        return [item.strip() for item in value.replace("\n", ",").split(",") if item.strip()] or None
