# Parameters

What each tool takes of the [Scrapfly Python SDK](https://github.com/scrapfly/python-scrapfly), and why the rest stays out.

An agent fills the parameters marked **llm**: each one is in the function schema of its tool, which is in every prompt
the agent sends. The builder of the app sets the parameters marked **form** once, in the tool settings. A parameter an
agent has no basis to choose stays out of the schema, since every parameter there costs tokens on each call and makes
the agent's choices worse. `tests/test_declarations.py` caps the schema of each tool at 1,600 characters.

| Mark | Meaning |
|------|---------|
| llm | the agent fills it |
| form | the builder sets it in the tool settings |
| no | not exposed, for the reason given |

## Scrape: `scrape` (`ScrapeConfig`)

| SDK parameter | Tool | Why |
|---------------|------|-----|
| `url` | llm | |
| `format` | form: markdown, text, clean_html, raw | markdown by default |
| `render_js` | llm | the agent turns it on when a page needs JavaScript |
| `unblocker` (`asp`) | form `asp`, on by default | |
| `country` | llm | |
| `wait_for_selector`, `rendering_wait` | llm | either one turns `render_js` on: Scrapfly waits only on a rendered page |
| `headers` | llm: a JSON object of strings | |
| `extraction_prompt` | llm | the tool then returns the extracted data instead of the page |
| `proxy_pool` | form: datacenter (default), residential | |
| `cache` | form, off by default | |
| `cache_ttl`, `cache_clear` | no | the API's cache lifetime |
| `method`, `body`, `data` | no | the tool reads pages; sending a form or an API call to a site is out of its scope |
| `cookies`, `session`, `session_sticky_proxy` | no | state kept across calls: the browser tools keep a session |
| `js`, `js_scenario`, `rendering_stage`, `auto_scroll` | no | the browser tools drive a page step by step |
| `screenshots`, `screenshot_flags` | no | the `screenshot` tool |
| `extraction_template`, `extraction_ephemeral_template`, `extraction_model`, `extract` | no | the `extract` tool |
| `format_options` | no | the formats' defaults suit an LLM |
| `os`, `lang`, `browser_brand`, `geolocation` | no | browser fingerprint settings an agent has no basis to choose |
| `retry`, `timeout` | no | the SDK's and the API's defaults |
| `ssl`, `dns`, `debug` | no | connection details and replays for the Scrapfly dashboard, not page content |
| `tags`, `correlation_id` | no | labels of the account's monitoring; the scrape tool sets the tag `dify` itself |
| `webhook` | no | Dify waits for the answer of each call |
| `raise_on_upstream_error`, `proxified_response` | no | the tool returns the content with the status the site answered |
| `cost_budget` | no | the account's limits apply |

## Screenshot: `screenshot` (`ScreenshotConfig`)

| SDK parameter | Tool | Why |
|---------------|------|-----|
| `url` | llm | |
| `capture` | form: viewport, fullpage | |
| `format` | form: png (default), jpg, webp | |
| `resolution` | llm | |
| `wait_for_selector`, `rendering_wait` | llm | |
| `auto_scroll` | llm | |
| `country`, `proxy_pool` | no | |
| `js`, `options` | no | the browser tools drive a page step by step |
| `vision_deficiency` | no | |
| `cache`, `cache_ttl`, `cache_clear` | no | |
| `timeout`, `webhook`, `raise_on_upstream_error` | no | as for `scrape` |

## Extraction: `extract` (`ExtractionConfig`)

Exactly one of `extraction_prompt` and `extraction_model` per call. An `extraction_template` set in the tool settings
replaces both.

| SDK parameter | Tool | Why |
|---------------|------|-----|
| `body` | llm `content` | the document to extract from |
| `content_type` | form: text/html by default | |
| `url` | llm | the document's address, which resolves its relative links |
| `extraction_prompt` | llm | |
| `extraction_model` | llm: the 19 models | |
| `extraction_template` | form | the name of a template saved in the Scrapfly dashboard, set once by the builder |
| `extraction_ephemeral_template` | no | a template written as JSON on each call; the builder saves it in the dashboard instead |
| `template`, `ephemeral_template` | no | deprecated names of `extraction_template` and `extraction_ephemeral_template` |
| `charset` | no | detected by the API |
| `is_document_compressed`, `document_compression_format` | no | the tool sends the document as text |
| `timeout`, `webhook`, `raise_on_upstream_error` | no | as for `scrape` |

## Crawler: `crawl` and `crawl_results` (`CrawlerConfig`)

`crawl` starts a crawl, waits for it up to `wait_seconds` (120 by default, 240 at most, within the 300 seconds Dify
gives a tool call) and returns its first `pages_per_call` pages (10 by default, 50 at most). `crawl_results` returns the
status and the pages of a crawl from an `offset`: `next_offset` in a result is where the next batch starts. Its
`content_format` is the one of `crawl`: a crawl keeps its pages only in the format it was started with.

| SDK parameter | Tool | Why |
|---------------|------|-----|
| `url` | llm | |
| `include_only_paths`, `exclude_paths` | llm | one of the two per crawl |
| `page_limit` | form: 10 by default | |
| `max_depth` | form | |
| `content_formats` | form `content_format`: markdown, text, clean_html, html | one format, the one the pages come back in |
| `unblocker` (`asp`) | form `asp`, off by default | |
| `url_list`, `remote_url_list` | no | a list of pages is a series of `scrape` calls |
| `max_duration`, `max_api_credit` | no | `page_limit` bounds the crawl |
| `ignore_base_path_restriction`, `follow_external_links`, `allowed_external_domains`, `follow_internal_subdomains`, `allowed_internal_subdomains` | no | the path filters cover what an agent asks for |
| `headers`, `user_agent`, `proxy_pool`, `country` | no | |
| `delay`, `max_concurrency`, `rendering_delay` | no | the API's pacing |
| `use_sitemaps`, `respect_robots_txt`, `ignore_no_follow` | no | the API's defaults |
| `cache`, `cache_ttl`, `cache_clear` | no | |
| `extraction_rules` | no | the `extract` tool |
| `webhook_name`, `webhook_events` | no | `crawl_results` reads a crawl when the agent needs it |
| `search`, `refresh`, `refresh_interval` | no | |

## Cloud Browser: `browser_open`, `browser_action` and `browser_close`

`browser_open` calls `cloud_browser_unblock` and drives the session through its MCP endpoint; `browser_close` calls
`cloud_browser_session_stop`. No tool returns the session's WebSocket URL or MCP endpoint, which carry the API key.

| SDK parameter | Tool | Why |
|---------------|------|-----|
| `url` | llm | |
| `country` | llm | |
| `browser_timeout` | form `session_timeout`: 300 seconds by default | |
| `enable_mcp` | always on | the browser tools act through it |
| `os`, `browser_brand` | no | browser fingerprint settings an agent has no basis to choose |
| `session` | no | the API names each session |
| `timeout`, `debug` | no | |

`browser_action` runs one of the session's MCP tools per call:

| Action | MCP tool | Takes |
|--------|----------|-------|
| navigate | `navigate_page` | value: the URL |
| click | `click` | target |
| fill | `fill` | target and value |
| type | `type_text` | value |
| press_key | `press_key` | value, such as Enter |
| scroll | `scroll` | value in pixels (800 by default), or target |
| wait_for | `wait_for` | value: a text the page shows |
| snapshot | `take_snapshot` | |
| screenshot | `take_screenshot` | target, or the page |
| evaluate | `evaluate_script` | value: a JavaScript expression |
| back | `go_back` | |

Not mapped: `go_forward`, `refresh`, `hover` and `drag`, which agents rarely need, and `list_webmcp_tools` and
`execute_webmcp_tool`, the tools a page itself offers.

## Not tools

The SDK's account APIs (monitoring, schedules, browser extensions and vaults, crawl artifacts) configure or report on an
account: they answer no question an agent is asked.
