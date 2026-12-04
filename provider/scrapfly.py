from typing import Any

import requests
from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from scrapfly import ScrapflyClient
from scrapfly.errors import ScrapflyError


class ScrapflyProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = credentials.get("api_key")
        if not api_key:
            raise ToolProviderCredentialValidationError("The Scrapfly API key is required.")
        try:
            ScrapflyClient(key=api_key).account()
        except ScrapflyError as e:
            raise ToolProviderCredentialValidationError(str(e)) from e
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code in (401, 403):
                raise ToolProviderCredentialValidationError(
                    "Scrapfly rejected the API key, check it in the dashboard."
                ) from e
            raise ToolProviderCredentialValidationError(f"Could not reach Scrapfly: {e}") from e
        except requests.RequestException as e:
            raise ToolProviderCredentialValidationError(f"Could not reach Scrapfly: {e}") from e
