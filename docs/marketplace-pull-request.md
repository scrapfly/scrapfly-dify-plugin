# Plugin Submission

## Plugin information

- **Author**: scrapfly
- **Plugin name**: scrapfly
- **Version**: VERSION
- **Source repository**: https://github.com/scrapfly/scrapfly-dify-plugin
- **Contact**: dev@scrapfly.io

## Submission type

- [x] New plugin
- [ ] Version update

## What changed

Dify has no Scrapfly plugin yet. Agents and workflows often need web content that a plain HTTP request does not get: pages behind anti-bot protection, pages that JavaScript renders, content that depends on the visitor's country, screenshots, and pages that need a click or a form. This plugin brings Scrapfly's Web Scraping, Screenshot, Extraction, Crawler and Cloud Browser APIs to Dify as eight tools, with results sized for an LLM: pages as Markdown, extracted data only, crawl pages in batches, and browser snapshots that list the elements to act on.

Scrapfly for Dify: eight tools that call the Scrapfly API (https://scrapfly.io/?utm_source=dify&utm_medium=integration) with the user's Scrapfly API key.

- Scrape web page: the content of a URL as Markdown, text, clean HTML or raw HTML, with anti-bot bypass, JavaScript rendering, proxies by country, request headers, cache and an optional extraction prompt. Binary responses such as PDFs come back as files.
- Screenshot web page: the visible area or the full page, as PNG, JPEG or WebP.
- Extract data: structured data from a document passed to the tool, with a prompt, one of Scrapfly's extraction models or a template saved in the Scrapfly dashboard.
- Crawl website and Crawl results: a crawl from a URL within the page limit and depth set in the tool settings, its pages returned in batches.
- Open browser, Browser action and Close browser: a session of the Scrapfly Cloud Browser, driven through its MCP endpoint (navigate, click, fill, type, press a key, scroll, wait for a text, snapshot, screenshot, evaluate JavaScript, go back).

## Risk level

- [ ] Low risk
- [ ] Medium risk
- [x] High risk

## Required checks

- [x] I have read and followed the [Marketplace submission requirements](https://github.com/langgenius/dify-plugins/blob/main/docs/plugin-submission-requirements.md).
- [x] I have read and comply with the [Plugin Development Guidelines](https://docs.dify.ai/en/develop-plugin/publishing/standards/contributor-covenant-code-of-conduct).
- [ ] I tested this plugin on Dify Community Edition and Dify Cloud, or documented any limitation below.
- [x] The package contains only files needed at runtime.
- [x] The package does not contain secrets, local credentials, `.env` files, `.git` directories, virtual environments, caches, logs, or IDE files.
- [x] The package does not contain executables or bundled binaries, or I explained why they are required below.
- [x] The plugin README includes setup steps, usage instructions, required APIs or credentials, connection requirements, and the source repository link.
- [x] The plugin includes `PRIVACY.md` or a hosted privacy policy, and `manifest.yaml` references it.
- [x] All user-facing text is primarily in English, with any localized README files following the [i18n guidance](https://docs.dify.ai/en/develop-plugin/features-and-specs/plugin-types/multilingual-readme).

## Security and privacy notes

- Browser automation: Open browser, Browser action and Close browser drive a browser that Scrapfly hosts (`browser.scrapfly.io`), not a browser on the Dify host. Browser action can evaluate a JavaScript expression in that remote page. Nothing runs on the Dify host.
- Arbitrary URL fetching and crawling: Scrape web page, Screenshot web page, Crawl website and Open browser take a URL from the user or the agent. The plugin opens no connection to that URL: it sends the URL to the Scrapfly API, which fetches the page from Scrapfly's infrastructure. The plugin connects only to `api.scrapfly.io` and `browser.scrapfly.io`, the two domains `manifest.yaml` declares.
- Proxying: Scrapfly fetches pages through its own proxy pools (datacenter or residential, in the country chosen). The plugin forwards no traffic.
- Request headers: Scrape web page can send extra request headers to the target site, which can carry cookies or credentials the user gives it. They go to Scrapfly only, as `PRIVACY.md` says.
- File operations: binary responses and screenshots come back as Dify files. The plugin writes nothing to disk, and the file name taken from a URL keeps no path.
- Credentials: the Scrapfly API key is a Dify provider credential (`secret-input`). The plugin masks it in every error message, and never returns the browser's WebSocket URL or MCP endpoint, which carry it.
- Input constraints: output formats, image formats and browser actions are fixed lists. The crawl's page limit, depth, wait and batch size, the output format, the anti-bot bypass, the proxy pool, the cache and the browser session timeout (60 to 1800 seconds) are tool settings that only the user sets.
- Timeouts: every request has a read timeout. A crawl waits 240 seconds at most, within the 300 seconds Dify gives a tool call. A browser session ends at its timeout even when Close browser is not called.
- Sensitive data: the plugin does not collect or store personal data, and keeps no data once it stops (`PRIVACY.md`).

## Local validation

```
dify plugin package . -o dist/scrapfly-VERSION.difypkg
python3 validator/validate-difypkg.py dist/scrapfly-VERSION.difypkg --output-dir ./validation-report --pr-body-file pr-body.md
```

Result: exit 0, no blocking failure. Warnings:

- `package_secrets`: `requirements.txt:36` names `tiktoken`, a dependency of `dify-plugin`, not a secret.
- `access_domains`: the code holds no literal hostname: the Scrapfly SDK calls `api.scrapfly.io`, and the Cloud Browser endpoint is `browser.scrapfly.io`, both declared in `network.domains`.
- `dependency_vulnerabilities`: 49 dependencies pinned by `uv.lock`, no known vulnerability.

The source repository's CI runs the unit tests on Python 3.12 to 3.15 with the lowest and the highest dependency versions, runs every tool in the Dify plugin runtime (`dify plugin run`, through the SDK's `PluginRunner`) and validates the package as above.

## Reviewer notes

- The package's `requirements.txt` is exported from `uv.lock`: every dependency is pinned.
