from typing import Any

import requests
from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError
from scrapfly.errors import ScrapflyError

from tools.client import SCRAPFLY_CLIENTS


class ScrapflyProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_key = credentials.get("api_key")
        if not api_key:
            raise ToolProviderCredentialValidationError("The Scrapfly API key is required.")

        client = SCRAPFLY_CLIENTS.client_for(credentials)

        try:
            try:
                client.account()
            except requests.ConnectTimeout:
                raise
            except requests.ConnectionError:
                # Reads the account once more, on a new connection.
                client.account()
        except ScrapflyError as e:
            raise ToolProviderCredentialValidationError(str(e)) from e
        except requests.HTTPError as e:
            status = e.response.status_code if e.response is not None else None
            if status == 401 or status == 403:
                SCRAPFLY_CLIENTS.discard(api_key)
            if status == 401:
                raise ToolProviderCredentialValidationError(
                    "Scrapfly rejected the API key, check it in the dashboard."
                ) from e
            if status == 403:
                raise ToolProviderCredentialValidationError(
                    "Scrapfly refused this API key (HTTP 403). Check the key and the account status in the dashboard."
                ) from e
            raise ToolProviderCredentialValidationError(f"Could not reach Scrapfly: {e}") from e
        except requests.RequestException as e:
            raise ToolProviderCredentialValidationError(f"Could not reach Scrapfly: {e}") from e
