"""Load the committed price file and event calendars."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from pipeline.config import ROOT
from pipeline.instruments import INSTRUMENTS

PRICE_CSV = ROOT / "data" / "prices" / "tsp_funds.csv"
CAL_DIR = ROOT / "data" / "calendars"


def parse_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()


@dataclass
class Series:
    id: str
    name: str
    short: str
    dates: list[date]
    close: list[float]
    open: list[float] | None = None

    @property
    def has_open(self) -> bool:
        return self.open is not None

    def index(self) -> dict[date, int]:
        return {d: i for i, d in enumerate(self.dates)}


@dataclass
class Calendars:
    nfp: list[date] = field(default_factory=list)
    cpi: list[date] = field(default_factory=list)
    fomc: list[date] = field(default_factory=list)
    holidays: list[date] = field(default_factory=list)

    def as_sets(self) -> dict[str, set[date]]:
        return {
            "nfp": set(self.nfp),
            "cpi": set(self.cpi),
            "fomc": set(self.fomc),
            "holiday": set(self.holidays),
        }


def _read_dates(path: Path, column: str) -> list[date]:
    dates = []
    with path.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            raw = (row.get(column) or "").strip()
            if raw:
                dates.append(parse_date(raw))
    return sorted(set(dates))


def load_calendars() -> Calendars:
    return Calendars(
        nfp=_read_dates(CAL_DIR / "nfp.csv", "release_date"),
        cpi=_read_dates(CAL_DIR / "cpi.csv", "release_date"),
        fomc=_read_dates(CAL_DIR / "fomc.csv", "decision_date"),
        holidays=_read_dates(CAL_DIR / "nyse_holidays.csv", "date"),
    )


def load_prices() -> dict[str, Series]:
    columns = {meta["column"]: sid for sid, meta in INSTRUMENTS.items()}
    buckets = {sid: [] for sid in INSTRUMENTS}
    with PRICE_CSV.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            d = parse_date(row["date"])
            for column, sid in columns.items():
                raw = (row.get(column) or "").strip()
                if not raw:
                    continue
                buckets[sid].append((d, float(raw)))
    out = {}
    for sid, meta in INSTRUMENTS.items():
        pairs = sorted(buckets[sid])
        out[sid] = Series(
            id=sid,
            name=meta["name"],
            short=meta["short"],
            dates=[d for d, _ in pairs],
            close=[px for _, px in pairs],
        )
    return out
