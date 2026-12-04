"""Sample statistics and significance tests for event studies.

Welch's t-test compares the event sample with the complementary sessions in the
same date range (those two groups do not overlap). The bootstrap tests whether
the event mean equals the unconditional baseline mean. The binomial test
compares the share of up sessions with the baseline share.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
from scipy import stats

BOOT_REPS = 4000
BOOT_SEED = 42


def as_float_array(values: Sequence[float]) -> np.ndarray:
    if values is None:
        return np.asarray([], dtype=float)
    arr = np.asarray(list(values), dtype=float)
    return arr[np.isfinite(arr)]


def mean(values: Sequence[float]) -> float:
    arr = as_float_array(values)
    if arr.size == 0:
        return float("nan")
    return float(arr.mean())


def median(values: Sequence[float]) -> float:
    arr = as_float_array(values)
    if arr.size == 0:
        return float("nan")
    return float(np.median(arr))


def sample_std(values: Sequence[float]) -> float:
    arr = as_float_array(values)
    if arr.size < 2:
        return float("nan")
    return float(arr.std(ddof=1))


def percentile(values: Sequence[float], q: float) -> float:
    """Linear-interpolated percentile. q is on a 0 to 100 scale."""
    arr = as_float_array(values)
    if arr.size == 0:
        return float("nan")
    return float(np.percentile(arr, q, method="linear"))


def pct_up(values: Sequence[float]) -> float:
    """Share of observations strictly above zero. Flat sessions are not up."""
    arr = as_float_array(values)
    if arr.size == 0:
        return float("nan")
    return float(np.mean(arr > 0))


def mean_ci(values: Sequence[float], level: float = 0.95) -> tuple[float, float]:
    """Student-t confidence interval for the mean."""
    arr = as_float_array(values)
    n = arr.size
    if n < 2:
        return float("nan"), float("nan")
    m = float(arr.mean())
    se = float(arr.std(ddof=1) / np.sqrt(n))
    if not np.isfinite(se):
        return float("nan"), float("nan")
    crit = float(stats.t.ppf(0.5 + level / 2.0, df=n - 1))
    return m - crit * se, m + crit * se


def welch_ttest(a: Sequence[float], b: Sequence[float]) -> dict:
    """Two-sided Welch t-test. Returns n, t, and p."""
    aa = as_float_array(a)
    bb = as_float_array(b)
    out = {"n_a": int(aa.size), "n_b": int(bb.size), "t": float("nan"), "p": float("nan")}
    if aa.size < 2 or bb.size < 2:
        return out
    if aa.std(ddof=1) == 0 and bb.std(ddof=1) == 0:
        out["t"] = 0.0 if aa.mean() == bb.mean() else float("inf")
        out["p"] = 1.0 if aa.mean() == bb.mean() else 0.0
        return out
    res = stats.ttest_ind(aa, bb, equal_var=False, alternative="two-sided")
    out["t"] = float(res.statistic)
    out["p"] = float(res.pvalue)
    return out


def bootstrap_mean_p(
    values: Sequence[float],
    mu0: float,
    n_boot: int = BOOT_REPS,
    seed: int = BOOT_SEED,
) -> float:
    """Two-sided bootstrap p-value for H0: mean(values) == mu0.

    The event sample is recentered at mu0 and resampled with replacement.
    """
    arr = as_float_array(values)
    n = arr.size
    if n < 2 or not np.isfinite(mu0):
        return float("nan")
    obs = float(arr.mean())
    if obs == mu0:
        return 1.0
    centered = arr - obs + mu0
    rng = np.random.default_rng(seed)
    draws = rng.choice(centered, size=(n_boot, n), replace=True).mean(axis=1)
    # Add-one smoothing so the p-value is never exactly zero.
    p = (np.sum(np.abs(draws - mu0) >= abs(obs - mu0)) + 1) / (n_boot + 1)
    return float(p)


def binomial_up_p(values: Sequence[float], p0: float) -> float:
    """Two-sided exact binomial test of the up-rate against p0."""
    arr = as_float_array(values)
    n = int(arr.size)
    if n < 1 or not np.isfinite(p0) or p0 <= 0 or p0 >= 1:
        return float("nan")
    k = int(np.sum(arr > 0))
    return float(stats.binomtest(k, n, p0, alternative="two-sided").pvalue)


def summarize(values: Sequence[float]) -> dict:
    arr = as_float_array(values)
    n = int(arr.size)
    lo, hi = mean_ci(arr)
    return {
        "n": n,
        "mean": mean(arr),
        "median": median(arr),
        "pct_up": pct_up(arr),
        "p05": percentile(arr, 5),
        "p95": percentile(arr, 95),
        "std": sample_std(arr),
        "min": float(arr.min()) if n else float("nan"),
        "max": float(arr.max()) if n else float("nan"),
        "ci_low": lo,
        "ci_high": hi,
        "ci_width": (hi - lo) if np.isfinite(lo) and np.isfinite(hi) else float("nan"),
    }


def ci_is_wide(summary: dict, window: str) -> bool:
    """A wide interval is one whose half-width exceeds the cutoff for that window."""
    width = summary.get("ci_width", float("nan"))
    if not np.isfinite(width):
        return summary.get("n", 0) > 0 and summary.get("n", 0) < 2
    half = width / 2.0
    # Five-session windows are noisier in raw units, so the cutoff is wider.
    cutoff = 0.010 if window == "forward_week" else 0.005
    return half > cutoff


def significance(
    event: Sequence[float],
    complement: Sequence[float],
    baseline_mean: float,
    baseline_up: float,
) -> dict:
    welch = welch_ttest(event, complement)
    boot_p = bootstrap_mean_p(event, baseline_mean)
    binom_p = binomial_up_p(event, baseline_up)
    return {
        "welch_t": welch["t"],
        "welch_p": welch["p"],
        "bootstrap_p": boot_p,
        "binomial_p": binom_p,
        "n_complement": welch["n_b"],
    }
