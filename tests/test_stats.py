"""Stats function tests with known inputs."""

import math

from pipeline.stats import (
    binomial_up_p,
    bootstrap_mean_p,
    mean,
    mean_ci,
    median,
    pct_up,
    percentile,
    sample_std,
    summarize,
    welch_ttest,
)


def test_mean_median_percentile_std():
    values = [1, 2, 3, 4]
    assert mean(values) == 2.5
    assert median(values) == 2.5
    assert percentile(values, 50) == 2.5
    # Sample standard deviation of 1,2,3,4 is sqrt(5/3).
    assert math.isclose(sample_std(values), math.sqrt(5 / 3), rel_tol=1e-12)
    assert math.isclose(percentile([10, 20, 30, 40, 50], 5), 12.0)
    assert pct_up([-1, 0, 2, 3]) == 0.5


def test_empty_and_singleton():
    assert math.isnan(mean([]))
    assert math.isnan(median([]))
    summary = summarize([5.0])
    assert summary["n"] == 1
    assert summary["mean"] == 5.0
    assert math.isnan(summary["std"])
    lo, hi = mean_ci([5.0])
    assert math.isnan(lo) and math.isnan(hi)


def test_welch_same_and_shifted():
    same = welch_ttest([1, 2, 3, 4, 5], [1, 2, 3, 4, 5])
    assert same["p"] > 0.99
    shifted = welch_ttest([10, 11, 12, 13, 14], [0, 1, 2, 3, 4])
    assert shifted["p"] < 0.001
    assert shifted["t"] > 0


def test_bootstrap_null_and_shift():
    # Recentering at the sample mean must not reject.
    calm = bootstrap_mean_p([0.01, -0.02, 0.015, -0.005, 0.0, 0.008], 0.001333333333)
    # Use the actual mean as mu0.
    sample = [0.01, -0.02, 0.015, -0.005, 0.0, 0.008]
    p_null = bootstrap_mean_p(sample, mean(sample))
    assert p_null == 1.0 or p_null > 0.2
    p_shift = bootstrap_mean_p([0.05] * 40, 0.0, n_boot=1000, seed=1)
    assert p_shift < 0.01
    assert calm > 0  # function returns a probability


def test_binomial_up_rate():
    # 9 ups out of 10 against a 50 percent baseline is unlikely.
    p = binomial_up_p([1] * 9 + [-1], 0.5)
    assert p < 0.05
    # 5 of 10 against 0.5 is not.
    p_even = binomial_up_p([1, 1, 1, 1, 1, -1, -1, -1, -1, -1], 0.5)
    assert p_even > 0.5


def test_ci_covers_mean():
    lo, hi = mean_ci([1, 2, 3, 4, 5, 6, 7])
    assert lo < mean([1, 2, 3, 4, 5, 6, 7]) < hi
