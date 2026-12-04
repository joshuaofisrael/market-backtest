# Market Backtest

Historical answers to specific market questions. One situation, one window, one fund, compared with ordinary sessions over the same years.

The brand name lives in `config/site.json`. The placeholder is **Market Backtest**.

Hypothetical historical results, not investment advice.

## What a page is

A precomputed page is an event study with four parts:

1. **Condition.** A price move (the session, or the prior five sessions, past a threshold), a weekday, a down streak, and/or a calendar match. Conditions combine with AND.
2. **Window.** The next session (close to close), the next five sessions, the anchor session itself, or the session before the anchor. Open gap and open to close exist in the engine for series that have an open.
3. **Instrument.** C Fund (S&P 500), S Fund (U.S. small and mid caps), I Fund (international stocks), F Fund (U.S. bonds). These are Thrift Savings Plan share prices, not ETF trades.
4. **Baseline.** Every session in the same date range, same window, no condition.

Each page reports the sample size, mean, median, share up, 5th and 95th percentiles, standard deviation, a 95 percent interval for the mean, Welch's t-test against the other sessions, a bootstrap p-value against the baseline mean, and a binomial test of the up share. Samples under 30, p-values above 0.10, and wide intervals are flagged in plain language. A histogram and the full date list are on the page.

## Data

See [DATA_LICENSE.md](DATA_LICENSE.md). Short version: prices are the U.S. government's TSP daily share price file. Calendars are BLS, the Federal Reserve, and the NYSE holiday list. Yahoo, Stooq, and Tiingo's self serve plans are not used, because their terms do not allow this public display. Paid display options and their prices are listed in the licence file for a later decision.

There is no opening price. Monday pages are Friday close to Monday close. Jobs report pages are prior close to release day close. Earnings dates are not included yet (SEC EDGAR 8-K is the intended source).

## Layout

```
config/site.json          brand, analytics IDs, Pages project name, contact endpoint
data/prices/              committed TSP snapshot
data/calendars/           NFP, CPI, FOMC, NYSE holidays
pipeline/                 fetch, statistics, event study, narration, static build
templates/                HTML
static/                   CSS, favicon, builder engine
tests/                    statistics, calendar matching, windows
dist/                     build output, not committed
.github/workflows/ci.yml       test and build on pull requests
.github/workflows/nightly.yml  refresh, build, Cloudflare Pages, at most once a day
```

The question builder is `static/engine.js` plus `static/builder.js`. It downloads `static/builder-data.json` and computes in the browser. No server.

## Develop

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python -m pipeline.build
```

The build writes `dist/` and fails if a page is missing its disclaimer, analytics hooks, sample of questions, guide length, or if prose uses an em dash, en dash, or spaced hyphen.

Refresh data (network):

```bash
python -m pipeline.fetch
```

The fetcher refuses to overwrite the committed files if a download comes back truncated.

## Add a question

1. Add a `Study` in `pipeline/questions.py`. Set `instrument` to `C`, `S`, `I`, or `F`. Set `window` to one of `forward_close`, `forward_week`, `event_close`, `prior_close` (or an open window if the series has opens). Add conditions:
   - `{"type": "weekday", "weekday": 4}` for Friday (Monday is 0)
   - `{"type": "return", "lookback": 1, "op": "<=", "threshold": -0.01}`
   - `{"type": "streak", "length": 3, "direction": "down"}`
   - `{"type": "event", "which": "nfp", "when": "on"}` with `when` of `on`, `before`, or `after`, and `which` of `nfp`, `cpi`, `fomc`, or `holiday`
   - `require_next_weekday=0` when the next session must be a Monday
2. Related links fill in from the same category.
3. Run `python -m pytest -q` and `python -m pipeline.build`.
4. The page text is generated from that question's own numbers. You do not hand type the average.

## Deploy

GitHub holds the code. Cloudflare Pages holds the site. The nightly workflow builds and deploys with `cloudflare/wrangler-action`. It does not deploy on every push, so production updates at most once a day (plus a manual run).

Create a Cloudflare Pages project named `market-backtest` (the name in `config/site.json`) as a direct upload project. Create an API token with Account, Cloudflare Pages, Edit. Add these GitHub Actions secrets:

- `CLOUDFLARE_API_TOKEN`
- `CLOUDFLARE_ACCOUNT_ID`

Optional repository variables, which override `config/site.json` at build time:

- `SITE_URL` (no trailing slash)
- `GA4_MEASUREMENT_ID` (placeholder in config is `G-XXXXXXXXXX`)
- `CLOUDFLARE_ANALYTICS_TOKEN` (placeholder in config)
- `TURNSTILE_SITE_KEY` (config uses Cloudflare's published test key, which always passes; replace it)
- `CONTACT_ENDPOINT` (empty until you have a form backend)
- `INDEXNOW_KEY` as a secret. When set, the build writes `/<key>.txt` and the workflow pings IndexNow with the sitemap.

Run the nightly workflow once by hand after the secrets exist. Then the 08:00 UTC cron keeps it current. Do not also connect the Pages project to GitHub's built in builder, or a commit will build twice.

There is no CNAME file, no ads.txt, and no AdSense snippet. Image slots (`data-slot` on the hero and on each guide) are ready for AI generated photos, with the caption class `ai-caption`. Until those files exist, the pages use original SVG.

## Analytics and robots

Every page includes a GA4 gtag hook and a Cloudflare Web Analytics beacon. `robots.txt` allows all crawlers and names Googlebot, Bingbot, OAI-SearchBot, GPTBot, PerplexityBot, ClaudeBot, Google-Extended, and Applebot-Extended. `sitemap.xml`, `feed.xml`, and `llms.txt` are generated. Pages are indexable (no `noindex`).
