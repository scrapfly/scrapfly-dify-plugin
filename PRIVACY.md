## Privacy Policy

### Data Collection

The plugin does not collect personal data. It needs a Scrapfly API key, which Dify stores as an encrypted provider credential. The plugin itself writes nothing to disk. While it runs, it keeps the last 32 API keys it was given in memory, each with its open connections to the Scrapfly API.

### Data Usage

When a tool runs, the plugin sends the API key and what the tool was given to Scrapfly:

- Scrape web page and Screenshot web page: the target URL and the options set in the tool settings or by the agent (output format, JavaScript rendering, the selector or time to wait for, anti-bot bypass, proxy country and proxy pool, request headers, which can carry cookies or credentials, cache, the extraction prompt, and for a screenshot its area, image format, window resolution and scrolling), to the Scrapfly API (`api.scrapfly.io`).
- Extract data: the document passed to the tool, its URL and the prompt, model or template, to the Scrapfly API.
- Crawl website and Crawl results: the start URL, the path filters and the crawl settings, to the Scrapfly API.
- Open browser, Browser action and Close browser: the URL, the proxy country, and each action with its target and value (such as a URL, the text to type or a JavaScript expression), to the Scrapfly Cloud Browser API (`browser.scrapfly.io`).

Scrapfly fetches the pages and returns their content, screenshots, extracted data or browser snapshots to Dify. No other third-party service is called.

Scrapfly privacy policy: https://scrapfly.io/privacy-policy?utm_source=dify&utm_medium=integration

Links from the plugin to scrapfly.io carry `utm_source=dify&utm_medium=integration`, which only tells Scrapfly that a click came from the plugin.

### Data Retention

The plugin keeps no data once it stops. Scrapfly keeps the logs of scrapes, screenshots, extractions, crawls and browser sessions in the Scrapfly dashboard for the retention period of your plan, and you can delete them there or ask Scrapfly support to remove them with a ticket from the dashboard help desk.

### Contact

Open a ticket from the help desk in the Scrapfly dashboard: https://scrapfly.io/dashboard?utm_source=dify&utm_medium=integration
