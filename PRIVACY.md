## Privacy Policy

### Data Collection

The plugin does not collect personal data. It needs a Scrapfly API key, which Dify stores as an encrypted provider credential. The plugin itself writes nothing to disk. While it runs, it keeps the last 32 API keys it was given in memory, each with its open connections to the Scrapfly API.

### Data Usage

When a tool runs, the plugin sends the API key, the target URL and the chosen options (output format, JavaScript rendering, anti-bot bypass, proxy country, screenshot area) to the Scrapfly API at https://api.scrapfly.io. Scrapfly fetches the page and returns its content or a screenshot to Dify. No other third-party service is called.

Scrapfly privacy policy: https://scrapfly.io/privacy-policy

### Data Retention

The plugin keeps no data once it stops. Scrapfly keeps scrape logs in the Scrapfly dashboard for the retention period of your plan, and you can delete them there or ask Scrapfly support to remove them with a ticket from the dashboard help desk.

### Contact

Open a ticket from the help desk in the Scrapfly dashboard: https://scrapfly.io/dashboard
