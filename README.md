# Scrapfly

Scrape web pages from your Dify apps with [Scrapfly](https://scrapfly.io/?utm_source=dify&utm_medium=integration). Scrapfly gets past anti-bot protection, renders JavaScript, routes through proxies in the country you pick, and returns the page as Markdown, ready for an LLM. The plugin also extracts structured data from documents, crawls whole websites and drives cloud browsers.

Source: https://github.com/scrapfly/scrapfly-dify-plugin

## Tools

- **Scrape web page**: fetch a URL and return its content as Markdown, text, clean HTML or raw HTML. Options: render JavaScript, wait for a selector or a set time, anti-bot bypass (on by default), proxy country, datacenter or residential proxies, extra request headers, cache, and an extraction prompt that returns structured data instead of the page. Text pages come back as text. Binary files such as PDFs or images come back as a file, and large responses are fetched automatically.
- **Screenshot web page**: take a screenshot of the visible area or the full page, as PNG, JPEG or WebP. Options: window resolution, wait for a selector or a set time, scroll to load lazy images.
- **Extract data**: extract structured data from an HTML, Markdown, text or XML document, with a prompt, with one of 19 models (product, article, job posting, review list and more), or with a template saved in the Scrapfly dashboard and set in the tool settings, which then replaces the prompt and the model.
- **Crawl website**: crawl a website from a URL, within the paths you allow and the page limit set in the tool settings, and return its pages in the format chosen there.
- **Crawl results**: return the status and the pages of a crawl, from an offset, for a crawl still running or one with more pages than a call returns. Its page format is the one set in Crawl website.
- **Open browser**: open a cloud browser on a URL. It returns the session ID and a snapshot of the page: its title, its URL and the elements you can act on, each with an id.
- **Browser action**: run one action in that browser: navigate, click, fill, type, press a key, scroll, wait for a text, take a snapshot or a screenshot, run JavaScript, or go back. Most actions return the new snapshot.
- **Close browser**: end the browser session. A session also ends at the session timeout set in the tool settings of Open browser.

## Setup

1. Create a Scrapfly account at https://scrapfly.io/register?utm_source=dify&utm_medium=integration. The free plan includes credits to try it.
2. Copy your API key from https://scrapfly.io/dashboard?utm_source=dify&utm_medium=integration.
3. In Dify, install the Scrapfly plugin, open **Tools**, select Scrapfly, click **Authorize** and paste the API key.

The plugin uses the official [Scrapfly Python SDK](https://github.com/scrapfly/python-scrapfly) to call `https://api.scrapfly.io` and the Cloud Browser API at `https://browser.scrapfly.io`, so your Dify instance needs outbound HTTPS access to both.

## Usage

Add the tools to an agent or a workflow.

- **Scrape web page**: the content is in the tool's `text` output, and `json` holds the final URL, the HTTP status, the `content_type`, the `format` (`text` or `binary`) and, for text, its `length`. For binary content, the file is in the tool's `files` output and `json` holds the size instead of the content. With an extraction prompt, `json` holds the `extracted_data` instead of the page.
- **Extract data**: `json` holds the `content_type` of the result and the extracted `data`.
- **Crawl website** and **Crawl results**: `json` holds the `crawl_uuid`, its `status`, the `pages` (each a `url` and its `content`), the pages visited and failed, the credits used and, when the crawl holds more pages, the `next_offset` to pass to Crawl results. The crawl waits up to the seconds set in the tool settings (120 by default, 240 at most); a crawl still running then is read later with Crawl results.
- **Browser tools**: Open browser returns the `session_id` that Browser action and Close browser take. Element ids come from the latest snapshot. A screenshot comes back as a file.

The plugin never returns the browser's WebSocket URL or MCP endpoint, which carry your API key.

Each call uses Scrapfly credits. Anti-bot bypass, JavaScript rendering, residential proxies and extraction prompts cost more credits than a plain request. See https://scrapfly.io/docs/scrape-api/billing?utm_source=dify&utm_medium=integration.

When a call fails, the tool returns a message that says what went wrong and what to do next: fix the API key, check the plan, retry with JavaScript rendering, check the URL, or wait and retry.

### What an agent reads

The description and parameters of each tool you add to an agent are in every prompt it sends: the eight tools come to about 1,600 tokens. Add the tools the agent needs. Settings an agent has no basis to choose, such as the page limit of a crawl or the output format, are tool settings you set once. Results stay small too: Extract data returns only the data, a crawl returns its pages in batches (10 by default, set in the tool settings), and a browser snapshot lists the page's elements rather than its HTML.

[docs/parameters.md](https://github.com/scrapfly/scrapfly-dify-plugin/blob/main/docs/parameters.md) lists every parameter of the SDK for each product and whether a tool takes it.

## Development

The commands need [uv](https://docs.astral.sh/uv/), curl and git.

```bash
make test      # unit tests on Python 3.12, the Dify plugin runtime's (PYTHON=3.15 make test for another)
make runtime   # every tool in the Dify plugin runtime, with the dify CLI
make live      # every tool against Scrapfly with the key in SCRAPFLY_API_KEY, which spends its credits
make package   # dist/scrapfly-VERSION.difypkg
make check     # the Dify Marketplace validator on the package, and what the package and the source archive leave out; needs yq and unzip
```

`make runtime` runs the tests of `tests/integration/test_runtime.py` with the test runner of the Dify plugin SDK (`dify_plugin.integration.run.PluginRunner`): it starts `dify plugin run` on the plugin, which installs its dependencies from `uv.lock`, loads its declarations and answers each tool over the protocol Dify speaks to it. `scripts/dify-plugin.sh` downloads the dify CLI of the pinned release once and checks it against its SHA-256.

`make live` calls `https://api.scrapfly.io` unless `SCRAPFLY_HOST` and `SCRAPFLY_CLOUD_BROWSER_HOST` name another Scrapfly API, and scrapes `https://web-scraping.dev` unless `WEB_SCRAPING_DEV_TARGET` names another copy of it.

CI runs the unit tests on Python 3.12 to 3.15, each with the lowest and the highest versions of the dependencies `pyproject.toml` allows, then packages the plugin, checks the package and runs the runtime tests.

## Release

```bash
make release              # 0.0.1 to 0.0.2
make release BUMP=minor   # 0.0.1 to 0.1.0; BUMP=major, or BUMP=1.2.0 for a given version
```

From an up-to-date `main` with no local changes, it runs the tests, sets the version in `pyproject.toml` and `manifest.yaml`, locks, commits, tags `vX.Y.Z` and pushes the commit and the tag. The release workflow runs CI on the tag, the live tests when the repository has the `SCRAPFLY_API_KEY` secret, and publishes a GitHub release with the package. The Dify Marketplace takes the package through a pull request to [langgenius/dify-plugins](https://github.com/langgenius/dify-plugins).

### Dify Marketplace

The pull request adds the package of a release as `scrapfly/scrapfly/scrapfly-VERSION.difypkg`, one package per pull request ([submission requirements](https://docs.dify.ai/en/develop-plugin/publishing/marketplace-listing/submit-plugin-to-marketplace)). Its text is [docs/marketplace-pull-request.md](docs/marketplace-pull-request.md): set the version, test the plugin end to end through remote debugging in Dify Community Edition and Dify Cloud, or say in the reviewer notes what was not tested, then check the package against the text with the validator the Marketplace runs, and paste its result in the text:

```bash
scripts/marketplace-check.sh dist/scrapfly-VERSION.difypkg docs/marketplace-pull-request.md
```

## Support

Open a ticket from the help desk in the Scrapfly dashboard at https://scrapfly.io/dashboard?utm_source=dify&utm_medium=integration. Documentation: https://scrapfly.io/docs?utm_source=dify&utm_medium=integration
