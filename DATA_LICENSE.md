# Data licence

This site republishes derived statistics, charts, and (for the in browser builder) the daily share price series itself. Only sources whose terms allow that public use are in the build.

## Chosen source: Thrift Savings Plan share prices

The price file is the official daily history published by the Thrift Savings Plan:

- Download: https://www.tsp.gov/data/fund-price-history.csv
- Human page: https://www.tsp.gov/share-price-history/
- Agency: Federal Retirement Thrift Investment Board, an independent agency of the United States

Works of the United States government are not subject to copyright under 17 U.S.C. § 105. The series in the file is the agency's own daily net asset value for each fund (a fact the agency calculates and publishes for the public), not a republication of a commercial exchange feed. The snapshot in `data/prices/tsp_funds.csv` keeps four funds: C (S&P 500), S (U.S. small and mid caps), I (international stocks), and F (U.S. bonds). History in that file starts on 2003-05-31, when the published share prices are 10, and runs through the latest session the file returned.

What this source does not contain, and what the site therefore does not invent:

- An opening price, a high, or a low. Close to close is the whole move.
- SPY, QQQ, sector SPDRs, or leveraged ETFs as traded market prices.
- Earnings dates.

## Calendars

These are dates, which are facts, taken from the publishers' own pages.

| File | What it is | Source |
| --- | --- | --- |
| `data/calendars/nfp.csv` | Employment Situation release dates, 1997 through the published schedule | Bureau of Labor Statistics annual schedules, for example https://www.bls.gov/schedule/2024/home.htm, plus the lapse revision page https://www.bls.gov/bls/2025-lapse-revised-release-dates.htm |
| `data/calendars/cpi.csv` | CPI release dates, same span | The same BLS schedule pages |
| `data/calendars/fomc.csv` | FOMC decision days (statement dates, or the last day of a scheduled meeting when the statement is not posted yet) | https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm and the yearly history pages such as https://www.federalreserve.gov/monetarypolicy/fomchistorical2008.htm |
| `data/calendars/nyse_holidays.csv` | Full day NYSE closures, including special closures, from 1990 | NYSE holiday schedule https://www.nyse.com/markets/hours-calendars, compiled from the exchange's published rules via the `exchange-calendars` library and checked against that library's session list where the session list has coverage |

BLS annual schedule pages exist online from 1997. The 1990s paper table was not machine readable from this environment, so the committed calendar starts in 1997 rather than with guessed first Fridays. Known delays are the Bureau's dates, not a first Friday approximation: 22 October 2013 instead of 4 October 2013, 20 November 2025 instead of 3 October 2025, 16 December 2025 instead of 5 December 2025, and 11 February 2026 instead of 6 February 2026. Canceled releases are omitted.

FOMC statement links on the Fed's historical pages are complete enough to use from 2000, which covers the price sample that starts in 2003. A few late 1990s statement links are present. Years that did not expose statement URLs were not filled in by hand.

## Sources that were not used

Commercial and "free but personal use" feeds were rejected because a public website that shows the results, and a builder that ships the price series to the browser, is display or redistribution, not private research.

| Source | Why it was not used | Price if you later approve it |
| --- | --- | --- |
| Yahoo Finance / yfinance | Forbidden by the project rule, and Yahoo's terms do not allow redistribution | n/a |
| Stooq | The historical data page says the files are for personal use and that commercial use is prohibited. The terms require Stooq's consent before redistribution. | No public paid plan that grants this use was found. |
| Tiingo, free Starter, Power ($30 a month or $300 a year), and Commercial ($50 a month or $499 a year) | Self serve plans are internal use only. The Starter plan also forbids storing the data. Derived products that can be turned back into the price path (a return series, a rebased chart) are prohibited without a written exception. API data is internal consumption unless a redistribution licence is granted. Terms: https://www.tiingo.com/tos/ and https://www.tiingo.com/llms.txt (checked December 2026). | Base Equities display redistribution: **$250 a month** for startups with fewer than 5 employees, **$500 a month** for enterprises. That package is display, not a bulk download. A browser JSON of daily prices may still need a white label quote from sales@tiingo.com. |
| Twelve Data free Basic, and individual Grow / Pro / Ultra plans | Basic is not licensed for commercial use. Individual plans are personal or internal, and the data is not to be shown to the public. | Venture business plan, which includes external display, starts at **$149 a month** (or $124 a month billed annually) at the lowest credit tier on https://twelvedata.com/pricing-business (checked December 2026). Redistribution of the raw series is a separate agreement. |
| EODHD personal plans, including the free tier and the paid personal EOD plan around $19.99 a month | Personal plans prohibit displaying or redistributing the data, including on a noncommercial website. The commercial internal use plan at **$499 a month** still does not allow display outside the company. Public display is a custom quote. https://eodhd.com/commercial-pricing | Custom, from the internal use plan's floor |
| Alpha Vantage, Finnhub free tiers, Financial Modeling Prep free tier, Massive (formerly Polygon) basic | Public summaries of those plans describe personal, internal, or evaluation use, not a right to put the history on a public site. | Not priced here, because a clearly stated display tier was not what the pages offered |

No API key is required for the source this repository actually fetches. `TIINGO_API_KEY` is intentionally not wired. Adding it would not make the free plan legal for this site.

## Earnings

Not included. The licence clean route is SEC EDGAR Form 8-K filings (a U.S. government source). That parser is not built yet.
