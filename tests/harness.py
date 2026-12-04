import types


def make_tool(cls, credentials=None):
    return cls.from_credentials({"api_key": "key"} if credentials is None else credentials)


def scrape_result(content, content_type="text/html; charset=utf-8", url="https://web-scraping.dev/page", status=200):
    return types.SimpleNamespace(
        scrape_result={
            "content": content,
            "url": url,
            "status_code": status,
            "response_headers": {"content-type": content_type},
        }
    )
