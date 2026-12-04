"""Event-study engine.

A condition is known at the close of an anchor session. A forward window is
the move after that close. An event window is the move on the anchor session
itself (prior close to this close), which is the right measurement when the
news arrives before the close, as with an 8:30 a.m. jobs report.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np

from pipeline.series import Calendars, Series
from pipeline.stats import ci_is_wide, significance, summarize

REGIMES = (
    ("before_2008", "Before 2008", date(1900, 1, 1), date(2007, 12, 31)),
    ("y2008_2019", "2008 through 2019", date(2008, 1, 1), date(2019, 12, 31)),
    ("from_2020", "2020 onward", date(2020, 1, 1), date(2100, 1, 1)),
)

OPS = {
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


@dataclass
class Study:
    slug: str
    title: str
    instrument: str
    window: str
    conditions: list[dict]
    category: str
    question: str
    require_next_weekday: int | None = None
    related: list[str] = field(default_factory=list)


@dataclass
class StudyResult:
    study: Study
    series_start: str
    series_end: str
    anchors: list[date]
    event: list[float]
    baseline: list[float]
    event_summary: dict
    baseline_summary: dict
    tests: dict
    regimes: dict
    examples: list[dict]
    small: bool
    noisy: bool
    wide_ci: bool
    open_required: bool
    unavailable_reason: str


def _ret(close: list[float], i_from: int, i_to: int) -> float | None:
    if i_from < 0 or i_to >= len(close) or i_from >= i_to:
        return None
    base = close[i_from]
    if base == 0:
        return None
    return close[i_to] / base - 1.0


def _open_ret(opens: list[float] | None, close: list[float], i_from: int, i_to: int, mode: str) -> float | None:
    if opens is None or i_to < 0 or i_to >= len(opens) or i_from < 0:
        return None
    if mode == "gap":
        base = close[i_from]
        px = opens[i_to]
    else:
        base = opens[i_to]
        px = close[i_to]
    if base == 0 or px is None:
        return None
    return px / base - 1.0


def outcome(series: Series, i: int, window: str) -> float | None:
    n = len(series.close)
    c = series.close
    if window == "forward_close":
        return _ret(c, i, i + 1)
    if window == "forward_week":
        return _ret(c, i, i + 5)
    if window == "forward_gap":
        return _open_ret(series.open, c, i, i + 1, "gap")
    if window == "forward_intraday":
        return _open_ret(series.open, c, i, i + 1, "intraday")
    if window == "event_close":
        return _ret(c, i - 1, i)
    if window == "event_gap":
        return _open_ret(series.open, c, i - 1, i, "gap")
    if window == "event_intraday":
        return _open_ret(series.open, c, i - 1, i, "intraday")
    if window == "prior_close":
        return _ret(c, i - 2, i - 1)
    raise KeyError(window)


def _session_return(close: list[float], i: int, lookback: int) -> float | None:
    return _ret(close, i - lookback, i)


def _prepare_events(dates: list[date], calendars: Calendars) -> dict[str, dict[str, set[int]]]:
    sets = calendars.as_sets()
    prepared = {}
    # Membership test for "on" should be O(1). Build a date-to-index map once.
    index = {d: i for i, d in enumerate(dates)}
    for name, event_dates in sets.items():
        on = {index[d] for d in event_dates if d in index}
        before, after = set(), set()
        for event_date in event_dates:
            prior_i = None
            # Walk is fine at this size, but binary search keeps it tidy.
            lo, hi = 0, len(dates) - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if dates[mid] < event_date:
                    prior_i = mid
                    lo = mid + 1
                else:
                    hi = mid - 1
            if prior_i is not None:
                before.add(prior_i)
            nxt_i = None
            lo, hi = 0, len(dates) - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if dates[mid] > event_date:
                    nxt_i = mid
                    hi = mid - 1
                else:
                    lo = mid + 1
            if nxt_i is not None:
                after.add(nxt_i)
        prepared[name] = {"on": on, "before": before, "after": after}
    return prepared


def _matches(series: Series, i: int, conditions: list[dict], prepared: dict) -> bool:
    close = series.close
    for cond in conditions:
        kind = cond["type"]
        if kind == "weekday":
            if series.dates[i].weekday() != cond["weekday"]:
                return False
        elif kind == "return":
            value = _session_return(close, i, int(cond.get("lookback", 1)))
            if value is None or not OPS[cond["op"]](value, float(cond["threshold"])):
                return False
        elif kind == "streak":
            length = int(cond["length"])
            direction = cond.get("direction", "down")
            for step in range(length):
                value = _session_return(close, i - step, 1)
                if value is None:
                    return False
                if direction == "down" and not value < 0:
                    return False
                if direction == "up" and not value > 0:
                    return False
        elif kind == "event":
            when = cond.get("when", "on")
            which = cond["which"]
            if i not in prepared[which][when]:
                return False
        else:
            raise KeyError(kind)
    return True


def _regime_name(d: date) -> str:
    for key, _label, start, end in REGIMES:
        if start <= d <= end:
            return key
    return "other"


def run_study(series: Series, calendars: Calendars, study: Study) -> StudyResult:
    open_windows = {"forward_gap", "forward_intraday", "event_gap", "event_intraday"}
    open_required = study.window in open_windows
    empty = StudyResult(
        study=study,
        series_start=series.dates[0].isoformat() if series.dates else "",
        series_end=series.dates[-1].isoformat() if series.dates else "",
        anchors=[],
        event=[],
        baseline=[],
        event_summary=summarize([]),
        baseline_summary=summarize([]),
        tests={"welch_t": float("nan"), "welch_p": float("nan"), "bootstrap_p": float("nan"),
               "binomial_p": float("nan"), "n_complement": 0},
        regimes={},
        examples=[],
        small=True,
        noisy=True,
        wide_ci=True,
        open_required=open_required,
        unavailable_reason="",
    )
    if open_required and not series.has_open:
        empty.unavailable_reason = (
            "This window needs an opening price. The public series used here "
            "publishes one share price per session, so the open gap and the "
            "open-to-close move cannot be separated."
        )
        return empty

    prepared = _prepare_events(series.dates, calendars)
    matched: list[tuple[int, float]] = []
    valid: list[tuple[int, float]] = []
    for i in range(len(series.dates)):
        value = outcome(series, i, study.window)
        if value is None or not np.isfinite(value):
            continue
        # Baseline keeps every session with a valid window. The Monday filter
        # is part of the condition, not part of the unconditional window.
        valid.append((i, value))
        if study.require_next_weekday is not None:
            nxt = i + 1
            if nxt >= len(series.dates) or series.dates[nxt].weekday() != study.require_next_weekday:
                continue
        if _matches(series, i, study.conditions, prepared):
            matched.append((i, value))

    if not matched:
        empty.unavailable_reason = "No sessions matched this condition in the available history."
        return empty

    first = series.dates[matched[0][0]]
    last = series.dates[matched[-1][0]]
    event_vals = [v for _, v in matched]
    base_pairs = [(i, v) for i, v in valid if first <= series.dates[i] <= last]
    base_vals = [v for _, v in base_pairs]
    match_idx = {i for i, _ in matched}
    complement = [v for i, v in base_pairs if i not in match_idx]

    event_summary = summarize(event_vals)
    baseline_summary = summarize(base_vals)
    tests = significance(
        event_vals,
        complement,
        baseline_summary["mean"],
        baseline_summary["pct_up"],
    )
    # Attach the anchor date of the extreme outcomes and a few recent prints.
    dated = [(series.dates[i], v) for i, v in matched]
    order = sorted(range(len(dated)), key=lambda k: dated[k][1])
    worst_i = order[0]
    best_i = order[-1]
    event_summary["worst_date"] = dated[worst_i][0].isoformat()
    event_summary["best_date"] = dated[best_i][0].isoformat()
    event_summary["worst"] = dated[worst_i][1]
    event_summary["best"] = dated[best_i][1]
    examples = [
        {"date": d.isoformat(), "weekday": d.strftime("%A"), "value": v}
        for d, v in dated[-3:]
    ]

    regimes = {}
    for key, label, _start, _end in REGIMES:
        vals = [v for d, v in dated if _regime_name(d) == key]
        summary = summarize(vals)
        summary["label"] = label
        regimes[key] = summary

    wide = ci_is_wide(event_summary, study.window)
    small = event_summary["n"] < 30
    welch_p = tests["welch_p"]
    boot_p = tests["bootstrap_p"]
    noisy = small or wide
    if np.isfinite(welch_p) and welch_p > 0.1:
        noisy = True
    if np.isfinite(boot_p) and boot_p > 0.1:
        noisy = True

    return StudyResult(
        study=study,
        series_start=series.dates[0].isoformat(),
        series_end=series.dates[-1].isoformat(),
        anchors=[series.dates[i] for i, _ in matched],
        event=event_vals,
        baseline=base_vals,
        event_summary=event_summary,
        baseline_summary=baseline_summary,
        tests=tests,
        regimes=regimes,
        examples=examples,
        small=small,
        noisy=noisy,
        wide_ci=wide,
        open_required=open_required,
        unavailable_reason="",
    )

