# Scrapfly

Scrape any web page from your Dify apps with [Scrapfly](https://scrapfly.io). Scrapfly gets past anti-bot protection, renders JavaScript, routes through proxies in the country you pick, and returns the page as Markdown, ready for an LLM.

Source: https://github.com/scrapfly/scrapfly-dify-plugin

## Tools

- **Scrape web page**: fetch a URL and return its content as Markdown, text, clean HTML or raw HTML. Options: render JavaScript, wait for a selector or a set time, anti-bot bypass (on by default), proxy country, datacenter or residential proxies, extra request headers, cache, and an extraction prompt that returns structured data. Text pages come back as text. Binary files such as PDFs or images come back as a file, and large responses are fetched automatically.
- **Screenshot web page**: take a screenshot of the visible area or the full page, as PNG, JPEG or WebP. Options: window resolution, wait for a selector or a set time, scroll to load lazy images.

## Setup

1. Create a Scrapfly account at https://scrapfly.io/register. The free plan includes credits to try it.
2. Copy your API key from https://scrapfly.io/dashboard.
3. In Dify, install the Scrapfly plugin, open **Tools**, select Scrapfly, click **Authorize** and paste the API key.

The plugin uses the official [Scrapfly Python SDK](https://github.com/scrapfly/python-scrapfly) to call `https://api.scrapfly.io`, so your Dify instance needs outbound HTTPS access to it.

## Usage

Add **Scrape web page** to an agent or a workflow and give it a URL. In an agent, the model fills the URL and decides when to render JavaScript, what to wait for, which headers to send and what to extract. In a workflow, the Markdown is in the tool's `text` output, and `json` holds the final URL, the HTTP status, the `content_type`, the `format` (`text` or `binary`) and, for text, its `length`. With an extraction prompt, `json` also holds `extracted_data`. For binary content, the file is in the tool's `files` output and `json` holds the size instead of the content.

Each call uses Scrapfly credits. Anti-bot bypass, JavaScript rendering, residential proxies and extraction prompts cost more credits than a plain request. See https://scrapfly.io/docs/scrape-api/billing.

When a call fails, the tool returns a message that says what went wrong and what to do next: fix the API key, check the plan, retry with JavaScript rendering, check the URL, or wait and retry.

## Support

Open a ticket from the help desk in the Scrapfly dashboard at https://scrapfly.io/dashboard. Documentation: https://scrapfly.io/docs
