"""Tradable series shipped with the site.

The public file from the Thrift Savings Plan has one net-asset value per
session and no opening price. Open-gap and open-to-close windows stay in the
engine for series that do have an open, and the pages say so when they do not.
"""

from __future__ import annotations

INSTRUMENTS = {
    "C": {
        "id": "C",
        "column": "c_fund",
        "name": "S&P 500 (TSP C Fund)",
        "short": "S&P 500",
        "market": "Large-cap U.S. stocks",
        "blurb": (
            "The C Fund is the Thrift Savings Plan stock fund that tracks the "
            "S&P 500. The figure used here is the fund's own daily share price, "
            "published by the U.S. government. It is a total-return net asset "
            "value, not the market price of the SPY exchange-traded fund."
        ),
    },
    "S": {
        "id": "S",
        "column": "s_fund",
        "name": "U.S. small and mid caps (TSP S Fund)",
        "short": "U.S. small and mid caps",
        "market": "U.S. stocks outside the S&P 500",
        "blurb": (
            "The S Fund tracks the Dow Jones U.S. Completion Total Stock Market "
            "Index, the U.S. stocks that are not in the S&P 500. It is a "
            "small-cap and mid-cap series, not the IWM exchange-traded fund."
        ),
    },
    "I": {
        "id": "I",
        "column": "i_fund",
        "name": "International stocks (TSP I Fund)",
        "short": "International stocks",
        "market": "Stocks outside the United States",
        "blurb": (
            "The I Fund is the Thrift Savings Plan international stock fund. "
            "The series here is the fund's own daily share price, not the "
            "market price of an international stock ETF."
        ),
    },
    "F": {
        "id": "F",
        "column": "f_fund",
        "name": "U.S. bonds (TSP F Fund)",
        "short": "U.S. bonds",
        "market": "Investment-grade U.S. bonds",
        "blurb": (
            "The F Fund tracks the Bloomberg U.S. Aggregate Bond Index. It is "
            "here as a bond comparison on days when stock studies are easy to "
            "misread, such as Federal Reserve decision days. It is not a stock "
            "fund and it is not a bond ETF market price."
        ),
    },
}

# Display order in the builder and on the instruments page.
INSTRUMENT_ORDER = ["C", "S", "I", "F"]
