"""Engine tests: windows, AND filters, and calendar alignment."""

from datetime import date, timedelta

from pipeline.engine import Study, outcome, run_study
from pipeline.series import Calendars, Series, load_calendars


def _series(rows):
    """rows: list of (date, close, open or None)."""
    opens = [r[2] for r in rows]
    has_open = any(v is not None for v in opens)
    return Series(
        id="T",
        name="Test",
        short="Test",
        dates=[r[0] for r in rows],
        close=[r[1] for r in rows],
        open=opens if has_open else None,
    )


def _d(year, month, day):
    return date(year, month, day)


def test_forward_close_and_monday_filter():
    # Thu 100, Fri 98 (down 2%), Mon open 99, Mon close 100.
    # Gap Friday close to Monday open = 99/98 - 1.
    # Monday open to close = 100/99 - 1.
    # Friday close to Monday close = 100/98 - 1.
    rows = [
        (_d(2024, 1, 4), 100.0, 100.0),  # Thursday
        (_d(2024, 1, 5), 98.0, 100.0),   # Friday
        (_d(2024, 1, 8), 100.0, 99.0),   # Monday
        (_d(2024, 1, 9), 100.0, 100.0),
    ]
    series = _series(rows)
    fri = 1
    assert abs(outcome(series, fri, "forward_close") - (100 / 98 - 1)) < 1e-12
    assert abs(outcome(series, fri, "forward_gap") - (99 / 98 - 1)) < 1e-12
    assert abs(outcome(series, fri, "forward_intraday") - (100 / 99 - 1)) < 1e-12


def test_down_friday_and_conditions():
    # Two Fridays: one down, followed by Monday; one up, followed by Monday.
    # A holiday Friday followed by Tuesday must not count as "Monday after".
    rows = [
        (_d(2024, 1, 4), 100, 100),
        (_d(2024, 1, 5), 97, 100),    # Friday down 3%
        (_d(2024, 1, 8), 100, 98),    # Monday
        (_d(2024, 1, 11), 100, 100),
        (_d(2024, 1, 12), 110, 100),  # Friday up
        (_d(2024, 1, 15), 110, 110),  # Monday
        (_d(2024, 1, 18), 100, 100),
        (_d(2024, 1, 19), 90, 100),   # Friday down, next session is Tuesday
        (_d(2024, 1, 23), 90, 90),
    ]
    series = _series(rows)
    study = Study(
        slug="t",
        title="t",
        question="t",
        instrument="T",
        window="forward_close",
        category="weekend",
        require_next_weekday=0,
        conditions=[
            {"type": "weekday", "weekday": 4},
            {"type": "return", "lookback": 1, "op": "<", "threshold": 0},
        ],
    )
    result = run_study(series, Calendars(), study)
    # Only Jan 5 qualifies. Jan 19 is down but the next session is Tuesday.
    assert result.anchors == [_d(2024, 1, 5)]
    assert abs(result.event[0] - (100 / 97 - 1)) < 1e-12


def test_jobs_day_and_day_before():
    # Sessions Wed-Fri. Jobs report on Friday.
    rows = [
        (_d(2024, 1, 3), 100, None),
        (_d(2024, 1, 4), 101, None),  # day before
        (_d(2024, 1, 5), 104, None),  # release day, +3/101 approx
        (_d(2024, 1, 8), 104, None),
    ]
    # rebuild without open
    series = Series("T", "T", "T", [r[0] for r in rows], [r[1] for r in rows])
    cals = Calendars(nfp=[_d(2024, 1, 5)])
    on_day = Study(
        slug="on", title="on", question="on", instrument="T", window="event_close",
        category="jobs", conditions=[{"type": "event", "which": "nfp", "when": "on"}],
    )
    before = Study(
        slug="before", title="before", question="before", instrument="T", window="event_close",
        category="jobs", conditions=[{"type": "event", "which": "nfp", "when": "before"}],
    )
    day = run_study(series, cals, on_day)
    eve = run_study(series, cals, before)
    assert day.anchors == [_d(2024, 1, 5)]
    assert abs(day.event[0] - (104 / 101 - 1)) < 1e-12
    assert eve.anchors == [_d(2024, 1, 4)]
    assert abs(eve.event[0] - (101 / 100 - 1)) < 1e-12


def test_open_window_unavailable_without_opens():
    series = Series("T", "T", "T", [_d(2024, 1, 4), _d(2024, 1, 5)], [100, 99])
    study = Study(
        slug="gap", title="gap", question="gap", instrument="T", window="forward_gap",
        category="weekend", conditions=[{"type": "weekday", "weekday": 3}],
    )
    result = run_study(series, Calendars(), study)
    assert result.unavailable_reason
    assert result.event_summary["n"] == 0


def test_holiday_eve_uses_prior_session_not_calendar_yesterday():
    # Monday holiday. Friday is the eve. Sunday is not a session.
    friday = _d(2024, 1, 12)
    monday_holiday = _d(2024, 1, 15)
    tuesday = _d(2024, 1, 16)
    series = Series(
        "T", "T", "T",
        [_d(2024, 1, 11), friday, tuesday],
        [100, 102, 101],
    )
    cals = Calendars(holidays=[monday_holiday])
    eve = Study(
        slug="eve", title="eve", question="eve", instrument="T", window="event_close",
        category="holiday",
        conditions=[{"type": "event", "which": "holiday", "when": "before"}],
    )
    after = Study(
        slug="after", title="after", question="after", instrument="T", window="event_close",
        category="holiday",
        conditions=[{"type": "event", "which": "holiday", "when": "after"}],
    )
    assert run_study(series, cals, eve).anchors == [friday]
    assert run_study(series, cals, after).anchors == [tuesday]


def test_real_calendar_contains_known_official_dates():
    cals = load_calendars()
    assert date(2024, 1, 5) in cals.nfp
    assert date(2013, 10, 4) not in cals.nfp
    assert date(2013, 10, 22) in cals.nfp
    assert date(2025, 11, 20) in cals.nfp
    assert date(2024, 1, 11) in cals.cpi  # CPI for December 2023, from the 2024 schedule
    assert date(2008, 1, 22) in cals.fomc
    assert date(2024, 7, 4) in cals.holidays
    assert date(2024, 7, 3) not in cals.holidays
    # Day-before logic on the real NYSE list: July 4 2024 was a Thursday.
    assert date(2024, 7, 4).weekday() == 3


def test_streak_and_week_lookback_are_and_filters():
    # Build 8 rising then a three-day drop.
    start = _d(2024, 1, 2)
    dates = [start + timedelta(days=i) for i in range(12)]
    # Keep weekdays only by picking known business days manually.
    dates = [
        _d(2024, 1, 2), _d(2024, 1, 3), _d(2024, 1, 4), _d(2024, 1, 5),
        _d(2024, 1, 8), _d(2024, 1, 9), _d(2024, 1, 10), _d(2024, 1, 11),
        _d(2024, 1, 12),
    ]
    close = [100, 101, 102, 103, 104, 90, 80, 70, 77]
    series = Series("T", "T", "T", dates, close)
    study = Study(
        slug="streak", title="streak", question="streak", instrument="T",
        window="forward_close", category="moves",
        conditions=[{"type": "streak", "length": 3, "direction": "down"}],
    )
    result = run_study(series, Calendars(), study)
    # The third down day is Jan 11 (70), and the next close is 77.
    assert _d(2024, 1, 11) in result.anchors
    assert _d(2024, 1, 10) not in result.anchors
