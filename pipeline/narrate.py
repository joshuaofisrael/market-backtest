"""Turn a computed study into page copy.

Every number in the output comes from the study result. Wording changes with
the shape of that result (sign, skew, regimes, sample size), so two questions
do not share one sentence with the figures swapped.
"""

from __future__ import annotations

import math
from zlib import crc32

from pipeline.engine import REGIMES, StudyResult
from pipeline.instruments import INSTRUMENTS

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

WINDOW_TEXT = {
    "forward_close": "the next session, measured from this close to the next close",
    "forward_week": "the following five sessions, measured from this close to the close five sessions later",
    "forward_gap": "the gap from this close to the next open",
    "forward_intraday": "the next session from its open to its close",
    "event_close": "the anchor session itself, measured from the prior close to this close",
    "event_gap": "the gap from the prior close into this open",
    "event_intraday": "the anchor session from its open to its close",
    "prior_close": "the session before the anchor",
}


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def pick(slug: str, options: list[str]) -> str:
    if not options:
        return ""
    return options[crc32(slug.encode("utf-8")) % len(options)]


def pct_table(value: float) -> str:
    if not _finite(value):
        return "n/a"
    scaled = abs(value) * 100
    if value < 0:
        return f"\u2212{scaled:.2f}%"
    if value > 0:
        return f"+{scaled:.2f}%"
    return "0.00%"


def move_words(value: float) -> str:
    if not _finite(value):
        return "unavailable"
    scaled = abs(value) * 100
    if abs(value) < 0.0000005:
        return "flat at 0.00 percent"
    if value > 0:
        return f"up {scaled:.2f} percent"
    return f"down {scaled:.2f} percent"


def p_words(value: float) -> str:
    if not _finite(value):
        return "not available"
    if value < 0.001:
        return "below 0.001"
    return f"{value:.3f}"


def signed_number(value: float, digits: int = 3) -> str:
    if not _finite(value):
        return "not available"
    text = f"{abs(value):.{digits}f}"
    if value < 0:
        return "\u2212" + text
    return text


def date_words(iso: str) -> str:
    year, month, day = (int(part) for part in iso.split("-"))
    return f"{MONTHS[month - 1]} {day}, {year}"


def share_words(value: float) -> str:
    if not _finite(value):
        return "n/a"
    return f"{value * 100:.1f} percent"


def condition_text(result: StudyResult) -> str:
    bits = []
    for cond in result.study.conditions:
        kind = cond["type"]
        if kind == "weekday":
            bits.append(f"the anchor session is a {WEEKDAYS[cond['weekday']]}")
        elif kind == "return":
            lookback = int(cond.get("lookback", 1))
            span = "that session" if lookback == 1 else f"the prior {lookback} sessions combined"
            threshold = float(cond["threshold"])
            size = abs(threshold) * 100
            op = cond["op"]
            if op == "<" and threshold == 0:
                bits.append(f"{span} finished lower")
            elif threshold < 0 and op in ("<", "<="):
                word = "more than" if op == "<" else "at least"
                bits.append(f"{span} lost {word} {size:.2f} percent")
            elif threshold > 0 and op in (">", ">="):
                word = "more than" if op == ">" else "at least"
                bits.append(f"{span} gained {word} {size:.2f} percent")
            elif threshold == 0 and op in (">", ">="):
                bits.append(f"{span} finished higher")
            else:
                bits.append(f"the move in {span} meets the stated cutoff")
        elif kind == "streak":
            bits.append(f"each of the last {cond['length']} sessions finished lower")
        elif kind == "event":
            names = {
                "nfp": "jobs report (Employment Situation) release",
                "cpi": "CPI release",
                "fomc": "FOMC decision",
                "holiday": "full-day NYSE holiday",
            }
            when = {
                "on": "falls on a",
                "before": "is the last session before a",
                "after": "is the first session after a",
            }[cond.get("when", "on")]
            bits.append(f"the anchor {when} {names[cond['which']]}")
    if result.study.require_next_weekday == 0:
        bits.append("the next session is a Monday, so holiday weekends are left out")
    if not bits:
        return "every session in the file"
    return ", and ".join(bits)


def _classify(result: StudyResult) -> str:
    mean = result.event_summary["mean"]
    median = result.event_summary["median"]
    base = result.baseline_summary["mean"]
    if not _finite(mean) or not _finite(base):
        return "thin"
    diff = mean - base
    if _finite(median) and abs(mean - median) >= 0.002 and ((mean >= 0) != (median >= 0)):
        return "split"
    if abs(diff) < 0.0004:
        return "close"
    if mean > 0 and diff > 0:
        return "stronger_up"
    if mean < 0 and diff < 0:
        return "stronger_down"
    if mean > 0 and diff <= 0:
        return "up_but_lagging"
    return "down_but_less_bad"


def answer_sentence(result: StudyResult) -> str:
    if result.unavailable_reason:
        return result.unavailable_reason
    event = result.event_summary
    base = result.baseline_summary
    subject = _subject(result)
    return (
        f"Across {event['n']} matching sessions, {subject} was {move_words(event['mean'])} "
        f"on average in this window, against {move_words(base['mean'])} for ordinary "
        f"sessions over the same span. {share_words(event['pct_up'])} of the matching "
        f"sessions finished up."
    )


def _subject(result: StudyResult) -> str:
    name = INSTRUMENTS[result.study.instrument]["short"]
    if name.startswith("S&P"):
        return "the S&P 500"
    return name


def _lead(result: StudyResult, kind: str) -> str:
    event = result.event_summary
    base = result.baseline_summary
    name = _subject(result)
    diff = event["mean"] - base["mean"]
    slug = result.study.slug
    common = (
        f"The average gap versus ordinary sessions is {move_words(diff)} "
        f"({pct_table(diff)} in the table). The median matching result is "
        f"{move_words(event['median'])}, and the share that finished up is "
        f"{share_words(event['pct_up'])}, against {share_words(base['pct_up'])} "
        f"in the baseline."
    )
    opens = {
        "stronger_up": [
            f"{name} has tended to finish this window higher than an ordinary session when the filter matches.",
            f"In this sample, {name} leans positive once the condition is met, and that lean is larger than the baseline average.",
            f"The matching sessions are not a mirror of the baseline. {name} shows a higher average here than it does on an ordinary session.",
        ],
        "stronger_down": [
            f"The matching sessions lean down, and they lean down by more than the baseline.",
            f"{name} has, in this sample, done worse in the window than it does on an ordinary session.",
            f"This is a soft patch in the historical record rather than a bounce. The average sits below the baseline.",
        ],
        "up_but_lagging": [
            f"The average is positive, but it does not clear the baseline. Matching sessions gained less than ordinary sessions.",
            f"{name} finished this window up on average, yet ordinary sessions in the same years did a bit better.",
        ],
        "down_but_less_bad": [
            f"The average is negative, but it is less negative than the baseline. The condition marks a milder patch, not a deeper one.",
            f"Matching sessions lost ground on average, though ordinary sessions lost more.",
        ],
        "close": [
            f"The average sits very close to the baseline. Whatever story is attached to this situation, the mean result in this sample does not separate cleanly from an ordinary session.",
            f"{name} looks ordinary here. The gap between the matching average and the baseline average is only {move_words(diff)}.",
        ],
        "split": [
            f"The mean and the median disagree about the sign. That usually means a few large sessions are pulling the average away from the typical one.",
            f"Read the mean and the median together. They do not point the same way, so a single average overstates how the typical matching session felt.",
        ],
        "thin": [
            "There is not a usable average in this cut of the data.",
        ],
    }
    return pick(slug, opens.get(kind, opens["close"])) + " " + common


def _tails(result: StudyResult) -> str:
    event = result.event_summary
    name = _subject(result)
    worst = move_words(event["worst"])
    best = move_words(event["best"])
    p05 = move_words(event["p05"])
    p95 = move_words(event["p95"])
    std = move_words(event["std"]) if _finite(event["std"]) else "unavailable"
    skew = ""
    if _finite(event["mean"]) and _finite(event["median"]):
        gap = event["mean"] - event["median"]
        if gap <= -0.001:
            skew = (
                " The mean sits below the median, which is the fingerprint of a left tail: "
                "a minority of bad sessions are worse than a typical session."
            )
        elif gap >= 0.001:
            skew = (
                " The mean sits above the median, so a minority of strong sessions are "
                "doing more work than the middle of the distribution."
            )
        else:
            skew = " The mean and the median are close, so the center of the distribution is not being yanked by one tail."
    return (
        f"The worst matching result was {worst} on {date_words(event['worst_date'])}. "
        f"The best was {best} on {date_words(event['best_date'])}. "
        f"A rough worst 5 percent of the sample (the 5th percentile) is {p05}, "
        f"and a rough best 5 percent (the 95th percentile) is {p95}. "
        f"The standard deviation of the matching results is {std}, which is the "
        f"scatter around the average, not a forecast band. "
        f"For {name}, that scatter is the right scale for judging whether the "
        f"average is large enough to matter."
        f"{skew}"
    )


def _baseline_paragraph(result: StudyResult) -> str:
    tests = result.tests
    event = result.event_summary
    base = result.baseline_summary
    diff = event["mean"] - base["mean"]
    welch = p_words(tests["welch_p"])
    boot = p_words(tests["bootstrap_p"])
    binom = p_words(tests["binomial_p"])
    slug = result.study.slug
    meaning = {
        True: (
            "A p-value above 0.10 means the data do not draw a sharp line between "
            "this situation and ordinary sessions. Describe the sample. Do not "
            "promote it to a rule."
        ),
        False: (
            "A smaller p-value means the averages differ by more than the tests "
            "expect from chance alone, inside this sample and under the test's "
            "assumptions. It is still a description of the past."
        ),
    }
    soft = (not _finite(tests["bootstrap_p"])) or tests["bootstrap_p"] > 0.1 or (
        _finite(tests["welch_p"]) and tests["welch_p"] > 0.1
    )
    opener = pick(slug, [
        f"Set next to the baseline, the matching average differs by {move_words(diff)}.",
        f"Ordinary sessions in the same date range averaged {move_words(base['mean'])}. The matching sessions averaged {move_words(event['mean'])}.",
        f"The baseline is every session in the same span, using the same window and no extra filter. Its average is {move_words(base['mean'])}.",
    ])
    return (
        f"{opener} Welch's two-sample t-test, which compares matching sessions "
        f"with the other sessions in that span, has a two-sided p-value of {welch} "
        f"(the t statistic is {signed_number(tests['welch_t'])}, "
        f"and the comparison group has {tests['n_complement']} sessions). "
        f"A bootstrap that asks whether the matching average equals the baseline "
        f"average has a two-sided p-value of {boot}. "
        f"A binomial test of the up-rate against the baseline up-rate has a "
        f"p-value of {binom}. {meaning[soft]}"
    )


def _regimes(result: StudyResult) -> str:
    pieces = []
    usable = []
    for key, label, _start, _end in REGIMES:
        summary = result.regimes.get(key) or {}
        n = summary.get("n", 0)
        if n <= 0:
            pieces.append(f"{label} does not contain a matching session in this file.")
            continue
        usable.append((label, summary))
        pieces.append(
            f"{label}: {n} sessions, average {move_words(summary['mean'])}, "
            f"median {move_words(summary['median'])}, "
            f"{share_words(summary['pct_up'])} up."
        )
    if len(usable) >= 2:
        ranked = sorted(usable, key=lambda item: item[1]["mean"])
        low_label, low = ranked[0]
        high_label, high = ranked[-1]
        signs = {("up" if item[1]["mean"] >= 0 else "down") for item in usable}
        if len(signs) > 1:
            flip = (
                f" The sign is not stable across periods. {high_label} averages "
                f"{move_words(high['mean'])}, while {low_label} averages "
                f"{move_words(low['mean'])}. A result that changes sign is a weak "
                f"candidate for a single story about 'how this always trades.'"
            )
        else:
            flip = (
                f" The sign agrees across these periods, but the size does not. "
                f"The strongest average is {high_label} at {move_words(high['mean'])}. "
                f"The weakest is {low_label} at {move_words(low['mean'])}."
            )
        small_bits = [
            f"{label} has only {summary['n']} sessions"
            for label, summary in usable
            if summary["n"] < 30
        ]
        small = ""
        if small_bits:
            small = " " + ", and ".join(small_bits) + ". Treat those slices as sketches, not as separate findings."
        pieces.append(flip.strip() + small)
    elif len(usable) == 1:
        pieces.append("Only one of the three periods has matching sessions, so a regime comparison is not available.")
    # Order the period sentences by slug so pages do not all open on the same era.
    slug = result.study.slug
    if len(pieces) > 3:
        head = pieces[:3]
        tail = pieces[3:]
        shift = crc32(slug.encode("utf-8")) % 3
        head = head[shift:] + head[:shift]
        pieces = head + tail
    return " ".join(pieces)


def _examples(result: StudyResult) -> str:
    if not result.examples:
        return ""
    bits = []
    for row in result.examples:
        bits.append(f"{date_words(row['date'])} ({row['weekday']}) finished {move_words(row['value'])}")
    joined = "; ".join(bits)
    return (
        f"The three most recent matching sessions, which are the easiest ones "
        f"to go and look up, were: {joined}. Recent prints are not a trend. "
        f"They are a check that the average is made of real dates."
    )


def _does_not(result: StudyResult) -> str:
    category = result.study.category
    name = INSTRUMENTS[result.study.instrument]["short"]
    shared = (
        f"It does not say what {name} will do next time. It does not include "
        f"trading costs, taxes, or the difference between a fund's valuation "
        f"and an ETF's traded price. It does not know the economic surprise "
        f"versus what forecasters expected, so strong reports and weak reports "
        f"are mixed in the same average. A single page is also one of many "
        f"questions on this site, so a lone p-value is not a discovery."
    )
    extra = {
        "weekend": (
            " It does not separate Monday's opening gap from the rest of Monday. "
            "The public series has one price per session, so Friday's close to "
            "Monday's close includes both the weekend gap and Monday's session."
        ),
        "jobs": (
            " It does not split payrolls from the unemployment rate or from wages. "
            "The Employment Situation is one release with several headlines, and "
            "this page treats the calendar day as the event."
        ),
        "cpi": (
            " It does not split headline CPI from core CPI, and it does not mark "
            "whether the print was above or below consensus."
        ),
        "fomc": (
            " It does not separate rate hikes, cuts, and holds, and it does not "
            "score the tone of the statement. Decision days are pooled."
        ),
        "holiday": (
            " It pools every full-day NYSE closure, from Thanksgiving to an "
            "unscheduled closure. Those sessions do not share one cause."
        ),
        "moves": (
            " A down day is not a reason. Some of these sessions are crashes, "
            "some are ordinary noise, and the next session does not inherit the cause."
        ),
        "weekday": (
            " A weekday average over twenty years mixes very different macro regimes. "
            "The period table is the check on that mix."
        ),
    }
    return shared + extra.get(category, "")


def _window_caveat(result: StudyResult) -> str:
    window = result.study.window
    if window == "forward_week":
        return (
            "The five-session window overlaps. A session can sit inside several "
            "later windows, so the observations are not independent and the "
            "p-values are too optimistic. Read the average and the percentile "
            "range. Do not treat the p-value as exact."
        )
    if window == "event_close":
        return (
            "For a release that hits the wires at 8:30 a.m. Eastern, this "
            "close-to-close window already includes the move from the prior "
            "close through the end of the session. It is the full day, not the "
            "cash session after the open. An opening print would be required "
            "to split those two pieces, and this file does not have one."
        )
    if window == "forward_close" and result.study.require_next_weekday == 0:
        return (
            "Monday here means the next session is a Monday. A Friday before a "
            "holiday Monday is excluded, because the next session is then "
            "Tuesday and the gap covers a longer closure. The baseline is still "
            "every session in the same years, not only other Mondays."
        )
    if window == "forward_close":
        return (
            "The next-session window is one close to the next close. It mixes "
            "the overnight gap and the following session. With one price per "
            "day, those two pieces cannot be split."
        )
    return "The window is defined in the methodology section below."


def _sample_warning(result: StudyResult) -> list[str]:
    notes = []
    n = result.event_summary["n"]
    if result.small:
        notes.append(
            f"This sample has {n} sessions. A count under 30 is small: a handful "
            f"of dates can move the average, and the confidence interval is easy "
            f"to overread."
        )
    if result.wide_ci:
        lo = pct_table(result.event_summary["ci_low"])
        hi = pct_table(result.event_summary["ci_high"])
        notes.append(
            f"The 95 percent confidence interval for the average runs from {lo} "
            f"to {hi}. That interval is wide relative to a one-step market move, "
            f"so the average is estimated noisily."
        )
    boot = result.tests["bootstrap_p"]
    welch = result.tests["welch_p"]
    if (_finite(boot) and boot > 0.1) or (_finite(welch) and welch > 0.1):
        notes.append(
            "At least one of the significance tests has a p-value above 0.10. "
            "That is the site's marker for a noisy comparison with the baseline. "
            "The table is still a fair description of the sessions that matched. "
            "It is not evidence of a stable difference."
        )
    if not notes and n >= 30:
        notes.append(
            f"The sample has {n} sessions, which is large enough to describe "
            f"without the small-sample flag. Large is not the same as predictive. "
            f"The average can still be a mix of eras, and the tests above are "
            f"the check on whether it even differs from ordinary sessions."
        )
    return notes


def narrative(result: StudyResult) -> dict:
    """Sections for the question page. Values are HTML-escaped later."""
    if result.unavailable_reason:
        return {
            "answer": result.unavailable_reason,
            "paragraphs": [result.unavailable_reason],
            "warnings": [],
            "condition": condition_text(result),
            "window": WINDOW_TEXT.get(result.study.window, result.study.window),
        }
    kind = _classify(result)
    paragraphs = [
        _lead(result, kind),
        _tails(result),
        _baseline_paragraph(result),
        "Broken out by period, the same filter does not have to tell one story. "
        + _regimes(result),
        _examples(result),
        "What this does not tell you: " + _does_not(result),
        _window_caveat(result),
    ]
    paragraphs = [p for p in paragraphs if p]
    return {
        "answer": answer_sentence(result),
        "paragraphs": paragraphs,
        "warnings": _sample_warning(result),
        "condition": condition_text(result),
        "window": WINDOW_TEXT.get(result.study.window, result.study.window),
    }


def pack_result(result: StudyResult) -> dict:
    """Preformatted figures for long-form pages. Templates do not do their own math."""
    event = result.event_summary
    base = result.baseline_summary

    def regime(key: str, prefix: str, packed: dict) -> None:
        summary = result.regimes.get(key) or {}
        packed[f"{prefix}_n"] = int(summary.get("n") or 0)
        packed[f"{prefix}_mean"] = move_words(summary.get("mean", float("nan")))
        packed[f"{prefix}_median"] = move_words(summary.get("median", float("nan")))
        packed[f"{prefix}_up"] = share_words(summary.get("pct_up", float("nan")))

    packed = {
        "n": event.get("n", 0),
        "mean": move_words(event.get("mean", float("nan"))),
        "mean_table": pct_table(event.get("mean", float("nan"))),
        "median": move_words(event.get("median", float("nan"))),
        "up": share_words(event.get("pct_up", float("nan"))),
        "p05": move_words(event.get("p05", float("nan"))),
        "p95": move_words(event.get("p95", float("nan"))),
        "std": move_words(event.get("std", float("nan"))),
        "base_n": base.get("n", 0),
        "base_mean": move_words(base.get("mean", float("nan"))),
        "base_median": move_words(base.get("median", float("nan"))),
        "base_up": share_words(base.get("pct_up", float("nan"))),
        "boot": p_words(result.tests.get("bootstrap_p", float("nan"))),
        "welch": p_words(result.tests.get("welch_p", float("nan"))),
        "binom": p_words(result.tests.get("binomial_p", float("nan"))),
        "ci_low": pct_table(event.get("ci_low", float("nan"))),
        "ci_high": pct_table(event.get("ci_high", float("nan"))),
        "worst": move_words(event.get("worst", float("nan"))),
        "worst_date": date_words(event["worst_date"]) if event.get("worst_date") else "n/a",
        "best": move_words(event.get("best", float("nan"))),
        "best_date": date_words(event["best_date"]) if event.get("best_date") else "n/a",
        "start": date_words(result.series_start) if result.series_start else "n/a",
        "end": date_words(result.series_end) if result.series_end else "n/a",
        "title": result.study.title,
        "slug": result.study.slug,
        "answer": answer_sentence(result),
        "regime_note": _regimes(result),
        "tail_note": _tails(result),
        "baseline_note": _baseline_paragraph(result),
    }
    regime("before_2008", "before", packed)
    regime("y2008_2019", "mid", packed)
    regime("from_2020", "recent", packed)
    return packed


def histogram(values: list[float], bins: int = 16) -> list[dict]:
    clean = [v for v in values if _finite(v)]
    if not clean:
        return []
    lo = min(clean)
    hi = max(clean)
    if lo == hi:
        return [{"lo": lo, "hi": hi, "count": len(clean), "up": lo > 0}]
    width = (hi - lo) / bins
    counts = [0] * bins
    for value in clean:
        idx = int((value - lo) / width)
        if idx == bins:
            idx = bins - 1
        counts[idx] += 1
    rows = []
    for i, count in enumerate(counts):
        edge = lo + i * width
        nxt = edge + width
        rows.append({
            "lo": edge,
            "hi": nxt,
            "count": count,
            "up": (edge + nxt) / 2 > 0,
        })
    return rows
