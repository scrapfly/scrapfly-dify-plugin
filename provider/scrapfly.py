from typing import Any

import httpx
from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError

API_HOST = "https://api.scrapfly.io"


class ScrapflyProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        try:
            response = httpx.get(
                f"{API_HOST}/account",
                params={"key": credentials["api_key"]},
                timeout=30,
            )
        except httpx.HTTPError as e:
            raise ToolProviderCredentialValidationError(
                f"Could not reach Scrapfly: {e}"
            ) from e
        if response.status_code != 200:
            raise ToolProviderCredentialValidationError(
                f"Scrapfly rejected the API key (HTTP {response.status_code}): {response.text[:300]}"
            )
