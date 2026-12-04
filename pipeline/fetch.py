"""Refresh licence-clean prices and official event calendars.

Prices come from the Thrift Savings Plan daily share-price file, a work of
the U.S. government. Calendars are parsed from BLS release schedules, Federal
Reserve FOMC pages, and the NYSE full-day holiday set.

Run: python -m pipeline.fetch
"""

from __future__ import annotations

import csv
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRICE_CSV = ROOT / "data" / "prices" / "tsp_funds.csv"
CAL_DIR = ROOT / "data" / "calendars"

UA = (
    "Mozilla/5.0 (compatible; MarketBacktest/1.0; "
    "+https://github.com/joshuaofisrael/market-backtest)"
)
JINA = "https://r.jina.ai/http://www.bls.gov"
TSP_URL = (
    "https://www.tsp.gov/data/fund-price-history.csv"
    "?startdate=2003-05-01&enddate=2030-12-31&Lfunds=0&InvFunds=1&download=1"
)
FOMC_CAL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FOMC_YEAR = "https://www.federalreserve.gov/monetarypolicy/fomchistorical{year}.htm"
LAPSE_URL = "https://www.bls.gov/bls/2025-lapse-revised-release-dates.htm"
BLS_YEAR = "https://www.bls.gov/schedule/{year}/home.htm"

MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

DATE_RE = re.compile(
    r"\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\.?\s+(\d{1,2})(?:\s*,\s*(\d{4}))?",
    re.I,
)
TIME_RE = re.compile(r"(\d{1,2}:\d{2}\s*[ap]\.?m\.?)", re.I)
EMP_OLD = re.compile(
    r"^The Employment Situation,\s+([A-Za-z]+)\s+(\d{4})\s+(.+)$", re.I
)
CPI_OLD = re.compile(
    r"^Consumer Price Index(?:es)?,\s+([A-Za-z]+)\s+(\d{4})\s+(.+)$", re.I
)
ROW_NEW = re.compile(
    r"\|\s*([A-Za-z]+),\s+([A-Za-z]+)\s+(\d{1,2}),\s+(\d{4})\s*\|"
    r"\s*([^|]*)\|\s*\*\*(Employment Situation|Consumer Price Index)\*\*\s+for\s+"
    r"([A-Za-z]+)\s+(\d{4})",
    re.I,
)
LAPSE_ROW = re.compile(
    r"\|\s*(Employment Situation|Consumer Price Index)\s*\|\s*"
    r"([A-Za-z]+)\s+(\d{4})\s*\|\s*([^|]*)\|\s*([^|]*)\|",
    re.I,
)
YEAR_HEAD = re.compile(r">(\d{4}) FOMC Meetings<")
MEET_SPLIT = re.compile(r'class="[^"]*fomc-meeting__month[^"]*"[^>]*>\s*<strong>([A-Za-z]+)</strong>')


def _get(url: str, timeout: int = 40) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return raw.decode("utf-8", errors="replace")


def _get_retry(url: str, attempts: int = 3) -> str | None:
    last = None
    for i in range(attempts):
        try:
            return _get(url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(0.8 * (i + 1))
    print(f"fetch failed: {url} ({last})", file=sys.stderr)
    return None


def _month(token: str) -> int | None:
    return MONTHS.get(token.lower().rstrip("."))


def _parse_date(text: str, default_year: int | None = None) -> date | None:
    matches = list(DATE_RE.finditer(text))
    if not matches:
        return None
    match = matches[-1]
    month = _month(match.group(1))
    day = int(match.group(2))
    year = int(match.group(3)) if match.group(3) else default_year
    if not month or not year:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _ref_month(name: str, year: int) -> str | None:
    month = _month(name)
    if not month:
        return None
    return f"{year:04d}-{month:02d}"


def parse_bls_markdown(text: str, page_year: int, source_url: str) -> dict[tuple[str, str], dict]:
    """Parse one BLS annual schedule into records keyed by (series, reference month)."""
    found: dict[tuple[str, str], dict] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        new = ROW_NEW.search(line)
        if new:
            series_name = new.group(6)
            series = "nfp" if series_name.lower().startswith("employment") else "cpi"
            # Reject longer titles that only share a prefix. The regex already
            # requires the bold markers to close right after the official name.
            released = date(int(new.group(4)), _month(new.group(2)) or 1, int(new.group(3)))
            ref = _ref_month(new.group(7), int(new.group(8)))
            if ref is None:
                continue
            found[(series, ref)] = {
                "series": series,
                "release_date": released.isoformat(),
                "reference_month": ref,
                "release_time": (new.group(5) or "").strip(),
                "status": "scheduled",
                "note": "",
                "source_url": source_url,
            }
            continue
        for series, cre in (("nfp", EMP_OLD), ("cpi", CPI_OLD)):
            old = cre.match(line)
            if not old:
                continue
            ref = _ref_month(old.group(1), int(old.group(2)))
            released = _parse_date(old.group(3), page_year)
            if ref is None or released is None:
                continue
            time_m = TIME_RE.search(old.group(3))
            found[(series, ref)] = {
                "series": series,
                "release_date": released.isoformat(),
                "reference_month": ref,
                "release_time": time_m.group(1) if time_m else "",
                "status": "scheduled",
                "note": "",
                "source_url": source_url,
            }
    return found


def parse_lapse_markdown(text: str) -> list[dict]:
    """Return override instructions from the BLS lapse revision table."""
    overrides = []
    for line in text.splitlines():
        match = LAPSE_ROW.search(line)
        if not match:
            continue
        series = "nfp" if match.group(1).lower().startswith("employment") else "cpi"
        ref = _ref_month(match.group(2), int(match.group(3)))
        revised = match.group(5).strip()
        if ref is None:
            continue
        if re.search(r"cancel", revised, re.I):
            overrides.append({"series": series, "reference_month": ref, "action": "cancel", "note": revised})
            continue
        if re.search(r"no change", revised, re.I):
            continue
        released = _parse_date(revised)
        if released is None:
            continue
        overrides.append({
            "series": series,
            "reference_month": ref,
            "action": "replace",
            "release_date": released.isoformat(),
            "note": f"Revised after a lapse in appropriations. Was scheduled {match.group(4).strip()}.",
        })
    return overrides


def apply_overrides(records: dict[tuple[str, str], dict], overrides: list[dict]) -> None:
    for item in overrides:
        key = (item["series"], item["reference_month"])
        if item["action"] == "cancel":
            records.pop(key, None)
            continue
        if key not in records:
            records[key] = {
                "series": item["series"],
                "release_date": item["release_date"],
                "reference_month": item["reference_month"],
                "release_time": "8:30 AM",
                "status": "revised",
                "note": item["note"],
                "source_url": LAPSE_URL,
            }
            continue
        records[key]["release_date"] = item["release_date"]
        records[key]["status"] = "revised"
        records[key]["note"] = item["note"]
        records[key]["source_url"] = LAPSE_URL


def fetch_bls(start_year: int = 1996, end_year: int = 2027) -> dict[tuple[str, str], dict]:
    records: dict[tuple[str, str], dict] = {}
    for year in range(start_year, end_year + 1):
        source = BLS_YEAR.format(year=year)
        text = _get_retry(f"{JINA}/schedule/{year}/home.htm")
        time.sleep(0.25)
        if not text or "cannot be found" in text.lower() or "page not found" in text[:500].lower():
            print(f"BLS {year}: no schedule page")
            continue
        parsed = parse_bls_markdown(text, year, source)
        nfp = sum(1 for k in parsed if k[0] == "nfp")
        cpi = sum(1 for k in parsed if k[0] == "cpi")
        print(f"BLS {year}: nfp {nfp}, cpi {cpi}")
        records.update(parsed)
    lapse = _get_retry(f"{JINA}/bls/2025-lapse-revised-release-dates.htm")
    if lapse:
        overrides = parse_lapse_markdown(lapse)
        print(f"BLS lapse overrides: {len(overrides)}")
        apply_overrides(records, overrides)
    else:
        print("BLS lapse page unavailable; kept annual schedule dates", file=sys.stderr)
    return records


def _statement_dates(html: str) -> set[date]:
    """Dates that appear in FOMC policy-statement URLs, not minutes or memos."""
    found = set()
    patterns = (
        r"press/monetary/\d{4}/(\d{8})",
        r"press/general/\d{4}/(\d{8})",
        r"monetary/(\d{8})",
        r"monetary(\d{8})",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, html, flags=re.I):
            raw = match.group(1)
            try:
                found.add(datetime.strptime(raw, "%Y%m%d").date())
            except ValueError:
                continue
    return found


def _scheduled_dates(html: str) -> set[date]:
    """Decision dates from the current calendar, skipping notation votes.

    When a statement link is present, that link's date wins. Otherwise the
    last day of the announced meeting range is the scheduled decision day.
    """
    found: set[date] = set()
    parts = YEAR_HEAD.split(html)
    # parts = [pre, year, body, year, body, ...]
    if len(parts) < 3:
        return found
    for year_s, body in zip(parts[1::2], parts[2::2]):
        year = int(year_s)
        chunks = MEET_SPLIT.split(body)
        # chunks = [pre, month, rest, month, rest, ...]
        if len(chunks) < 3:
            continue
        for month_name, rest in zip(chunks[1::2], chunks[2::2]):
            month = _month(month_name)
            if not month:
                continue
            # Stop this meeting's text at the next meeting row if the split
            # did not already do that. The split is on the month cell.
            head = rest[:800]
            if re.search(r"notation vote", head, re.I):
                continue
            linked = _statement_dates(head)
            if linked:
                found.update(linked)
                continue
            date_cell = re.search(r'fomc-meeting__date[^>]*>\s*([^<]+)', head)
            if not date_cell:
                continue
            token = date_cell.group(1).strip().rstrip("*").strip()
            nums = re.findall(r"\d{1,2}", token)
            if not nums:
                continue
            end_day = int(nums[-1])
            end_month = month
            end_year = year
            if len(nums) >= 2 and int(nums[-1]) < int(nums[0]):
                end_month += 1
                if end_month == 13:
                    end_month = 1
                    end_year += 1
            try:
                found.add(date(end_year, end_month, end_day))
            except ValueError:
                continue
    return found


def fetch_fomc(start_year: int = 1990, end_year: int = 2020) -> dict[date, str]:
    """Map decision date to source URL. Statement dates are the decision days."""
    found: dict[date, str] = {}
    for year in range(start_year, end_year + 1):
        url = FOMC_YEAR.format(year=year)
        try:
            html = _get(url, timeout=30)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"FOMC {year}: skip ({exc})")
            continue
        dates = _statement_dates(html)
        print(f"FOMC {year}: {len(dates)} statement dates")
        for d in dates:
            found[d] = url
        time.sleep(0.15)
    try:
        current = _get(FOMC_CAL, timeout=40)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"FOMC current calendar failed ({exc})", file=sys.stderr)
        current = ""
    if current:
        scheduled = _scheduled_dates(current)
        # Also pick up any statement links the row parser missed.
        scheduled |= _statement_dates(current)
        print(f"FOMC current calendar: {len(scheduled)} dates")
        for d in scheduled:
            found.setdefault(d, FOMC_CAL)
    return found


def fetch_nyse_holidays(start: str = "1990-01-01", end: str = "2027-12-31") -> list[dict]:
    """Full-day NYSE closures from the exchange holiday rules plus special closures.

    The installed session calendar only reaches back about twenty years, so the
    holiday list is built from the named rules and the special-closure list,
    then checked against actual sessions where those sessions exist.
    """
    import pandas as pd
    import exchange_calendars as xc

    cal = xc.get_calendar("XNYS")
    start_ts = pd.Timestamp(start)
    end_ts = pd.Timestamp(end)
    names: dict[date, str] = {}
    for rule in cal.regular_holidays.rules:
        try:
            ruledates = rule.dates(start_ts, end_ts)
        except Exception:
            continue
        for ts in ruledates:
            d = pd.Timestamp(ts).date()
            if d.weekday() >= 5 or d < start_ts.date() or d > end_ts.date():
                continue
            names.setdefault(d, rule.name.replace(" Holiday", ""))
    for ts in cal.adhoc_holidays:
        d = pd.Timestamp(ts).date()
        if d.weekday() >= 5 or d < start_ts.date() or d > end_ts.date():
            continue
        names.setdefault(d, "NYSE special closure")

    # Where the session calendar has coverage, a weekday off the session list
    # should be in this set, and a listed holiday should not be a session.
    sess_start = max(start_ts, pd.Timestamp(cal.first_session))
    sess_end = min(end_ts, pd.Timestamp(cal.last_session))
    if sess_start <= sess_end:
        sessions = {pd.Timestamp(ts).date() for ts in cal.sessions_in_range(sess_start, sess_end)}
        weekdays = [ts.date() for ts in pd.bdate_range(sess_start, sess_end)]
        missing = [d for d in weekdays if d not in sessions and d not in names]
        extra = [d for d in names if sess_start.date() <= d <= sess_end.date() and d in sessions]
        print(f"NYSE check {sess_start.date()} to {sess_end.date()}: "
              f"{len(missing)} unnamed closures, {len(extra)} holidays that were open")
        for d in missing:
            names[d] = "NYSE special closure"
        for d in extra:
            names.pop(d, None)

    source = "https://www.nyse.com/markets/hours-calendars"
    return [
        {"date": d.isoformat(), "name": names[d], "source_url": source}
        for d in sorted(names)
    ]


def fetch_prices() -> list[dict]:
    text = _get(TSP_URL, timeout=60)
    rows = []
    reader = csv.DictReader(text.splitlines())
    for rec in reader:
        raw_date = (rec.get("Date") or "").strip()
        if not raw_date:
            continue
        try:
            d = datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            continue
        def num(key: str) -> str:
            value = (rec.get(key) or "").strip()
            if not value:
                return ""
            float(value)  # validate
            return value

        try:
            row = {
                "date": d.isoformat(),
                "c_fund": num("C Fund"),
                "s_fund": num("S Fund"),
                "i_fund": num("I Fund"),
                "f_fund": num("F Fund"),
            }
        except ValueError:
            continue
        if not all(row[k] for k in ("c_fund", "s_fund", "i_fund", "f_fund")):
            continue
        rows.append(row)
    rows.sort(key=lambda r: r["date"])
    # Drop duplicate dates, keeping the last copy.
    dedup = {}
    for row in rows:
        dedup[row["date"]] = row
    out = [dedup[k] for k in sorted(dedup)]
    print(f"TSP prices: {len(out)} sessions, {out[0]['date']} to {out[-1]['date']}")
    return out


def _write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(prices, bls, fomc, holidays) -> None:
    _write_csv(PRICE_CSV, prices, ["date", "c_fund", "s_fund", "i_fund", "f_fund"])
    for series, filename in (("nfp", "nfp.csv"), ("cpi", "cpi.csv")):
        rows = []
        for rec in bls.values():
            if rec["series"] != series:
                continue
            rows.append({k: rec[k] for k in (
                "release_date", "reference_month", "release_time", "status", "note", "source_url"
            )})
        rows.sort(key=lambda r: r["release_date"])
        _write_csv(
            CAL_DIR / filename,
            rows,
            ["release_date", "reference_month", "release_time", "status", "note", "source_url"],
        )
        print(f"wrote {filename}: {len(rows)}")
    fomc_rows = [
        {"decision_date": d.isoformat(), "source_url": url, "note": "statement or scheduled decision day"}
        for d, url in sorted(fomc.items())
    ]
    _write_csv(CAL_DIR / "fomc.csv", fomc_rows, ["decision_date", "source_url", "note"])
    print(f"wrote fomc.csv: {len(fomc_rows)}")
    _write_csv(CAL_DIR / "nyse_holidays.csv", holidays, ["date", "name", "source_url"])
    print(f"wrote nyse_holidays.csv: {len(holidays)}")


def main() -> None:
    prices = fetch_prices()
    bls = fetch_bls()
    fomc = fetch_fomc()
    holidays = fetch_nyse_holidays()
    nfp_n = sum(1 for key in bls if key[0] == "nfp")
    cpi_n = sum(1 for key in bls if key[0] == "cpi")
    # Refuse to replace a good snapshot with a truncated download.
    if len(prices) < 4000 or nfp_n < 200 or cpi_n < 200 or len(fomc) < 100 or len(holidays) < 200:
        raise SystemExit(
            "Refusing to write calendars or prices: "
            f"sessions={len(prices)} nfp={nfp_n} cpi={cpi_n} "
            f"fomc={len(fomc)} holidays={len(holidays)}"
        )
    write_outputs(prices, bls, fomc, holidays)


if __name__ == "__main__":
    main()
