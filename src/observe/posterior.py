"""Activity as a probability, not a count.

    theta = P(detection | the satellite could see it)
    posterior = Beta(1 + detected, 1 + observed-but-nothing)

NOT_OBSERVED slots are excluded entirely. They are uninformative, not zeros. Treating "we did
not look" as "nothing was there" is the error that makes count-based monitoring unreliable.
Coverage is reported separately: observed / (observed + not observed).
"""
from __future__ import annotations

import pandas as pd
from scipy.stats import beta


def posterior(led: pd.DataFrame, level: float = 0.9) -> pd.DataFrame:
    """Per object over whatever rows are passed in (caller chooses the window)."""
    g = led.groupby("object_id")
    a = 1 + g["w_detected"].sum()
    b = 1 + g["w_no_detection"].sum()
    observed = g["n_detected"].sum() + g["n_no_detection"].sum()
    unobserved = g["n_unobserved"].sum()
    lo, hi = (1 - level) / 2, 1 - (1 - level) / 2
    return pd.DataFrame({
        "alpha": a, "beta": b, "theta_mean": a / (a + b),
        "theta_lo": beta.ppf(lo, a, b), "theta_hi": beta.ppf(hi, a, b),
        "n_observed": observed, "n_unobserved": unobserved,
        "coverage": observed / (observed + unobserved).where(lambda s: s > 0),
    })
