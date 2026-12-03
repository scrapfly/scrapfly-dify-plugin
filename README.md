# Scrapfly

Scrape any web page from your Dify apps with [Scrapfly](https://scrapfly.io). Scrapfly gets past anti-bot protection, renders JavaScript, routes through proxies in the country you pick, and returns the page as Markdown, ready for an LLM.

Source: https://github.com/scrapfly/scrapfly-dify-plugin

## Tools

- **Scrape web page**: fetch a URL and return its content as Markdown, text, clean HTML or raw HTML. Options: render JavaScript, anti-bot bypass (on by default), proxy country.
- **Screenshot web page**: take a PNG screenshot of the visible area or the full page.

## Setup

1. Create a Scrapfly account at https://scrapfly.io/register. The free plan includes credits to try it.
2. Copy your API key from https://scrapfly.io/dashboard.
3. In Dify, install the Scrapfly plugin, open **Tools**, select Scrapfly, click **Authorize** and paste the API key.

The plugin calls `https://api.scrapfly.io`, so your Dify instance needs outbound HTTPS access to it.

## Usage

Add **Scrape web page** to an agent or a workflow and give it a URL. In an agent, the model fills the URL and decides when to render JavaScript. In a workflow, the Markdown is in the tool's `text` output, and `json` holds the final URL, the HTTP status and the content.

Each call uses Scrapfly credits. Anti-bot bypass and JavaScript rendering cost more credits than a plain request. See https://scrapfly.io/docs/scrape-api/billing.

## Support

support@scrapfly.io or https://scrapfly.io/docs
