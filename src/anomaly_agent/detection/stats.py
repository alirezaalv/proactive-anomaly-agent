"""Small, dependency-light statistics used by the detector.

Why these methods (see README > Evidence):
- Rates are compared as ratio-of-sums with a two-proportion z-test, widened by an
  overdispersion factor phi (Laney P' chart idea), so high volume does not over-alert.
- Volumes and avg premium use a t statistic on log values against a same-weekday baseline,
  scaled for the window lengths (sqrt(1/n1 + 1/n0)), not the spread of single days.
- Benjamini-Hochberg controls false discoveries across all tests in a run.
- CUSUM confirms the shift is sustained; a single change-point fit dates when it started.
"""
from __future__ import annotations

import math


def norm_sf2(z: float) -> float:
    """Two-sided p-value for a standard normal z."""
    return math.erfc(abs(z) / math.sqrt(2))


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction for the regularized incomplete beta function (Lentz's method)."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        for num in (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
                    -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))):
            d = 1.0 + num * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + num / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1.0) < 1e-12:
            break
    return h


def t_sf2(t: float, dof: float) -> float:
    """Two-sided p-value for Student's t with dof degrees of freedom."""
    x = dof / (dof + t * t)
    a, b = dof / 2, 0.5
    if x >= 1:
        return 1.0
    if x <= 0:
        return 0.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def rate_test(num1: float, den1: float, num0: float, den0: float,
              daily0: list[tuple[float, float]]) -> dict:
    """Overdispersed two-proportion z-test.

    num/den: summed numerator and denominator in the current (1) and baseline (0) windows.
    daily0: (num, den) per baseline day, used to estimate overdispersion phi.
    """
    p1 = num1 / den1 if den1 else 0.0
    p0 = num0 / den0 if den0 else 0.0
    zs = []
    for n, d in daily0:
        if d > 0 and 0 < p0 < 1:
            zs.append((n / d - p0) / math.sqrt(p0 * (1 - p0) / d))
    phi = 1.0
    if len(zs) > 2:
        mz = sum(zs) / len(zs)
        phi = max(1.0, sum((z - mz) ** 2 for z in zs) / (len(zs) - 1))
    pbar = (num1 + num0) / (den1 + den0) if (den1 + den0) else 0.0
    se = math.sqrt(phi * pbar * (1 - pbar) * (1 / den1 + 1 / den0)) if den1 and den0 and 0 < pbar < 1 else 0.0
    z = (p1 - p0) / se if se else 0.0
    return dict(current=p1, baseline=p0, z=z, p=norm_sf2(z) if se else 1.0, phi=phi)


def level_test(cur: list[float], base: list[float], cur_wd: list[int], base_wd: list[int],
               agg_cur: float, agg_base: float) -> dict:
    """z for level metrics (volumes, avg premium) on log values with a same-weekday baseline.

    Both windows are whole weeks (14 and 28 days), so the weekday pattern cancels in the
    difference of means. The noise sigma is the pooled standard deviation of log values
    around their own weekday mean in the baseline (degrees of freedom = days - weekdays),
    so weekday swings are not counted as noise. The standard error is scaled for the window
    lengths: sigma * sqrt(1/n1 + 1/n0). The p-value uses Student's t with the same degrees of
    freedom, because sigma is estimated from only about 4 baseline days per weekday.
    (A median/MAD version was tried first; with only 4 values per weekday it under-estimated
    sigma: z spread 1.3-1.7 on noise-only data instead of 1.0. See experiments/decision_log.md, entry 1.)
    """
    lb = [(math.log(x), w) for x, w in zip(base, base_wd, strict=True) if x > 0]
    lc = [(math.log(x), w) for x, w in zip(cur, cur_wd, strict=True) if x > 0]
    groups: dict[int, list[float]] = {}
    for v, w in lb:
        groups.setdefault(w, []).append(v)
    dof = len(lb) - len(groups)
    if dof < 3 or not lc:
        return dict(current=agg_cur, baseline=agg_base, z=0.0, p=1.0, sigma=0.0)
    wmean = {w: sum(g) / len(g) for w, g in groups.items()}
    sigma = math.sqrt(sum((v - wmean[w]) ** 2 for v, w in lb) / dof)
    delta = sum(v for v, _ in lc) / len(lc) - sum(v for v, _ in lb) / len(lb)
    se = sigma * math.sqrt(1 / len(lc) + 1 / len(lb))
    z = delta / se if se else 0.0
    resid = lambda xs: [(v - wmean.get(w, sum(wmean.values()) / len(wmean))) / sigma for v, w in xs] if sigma else []
    return dict(current=agg_cur, baseline=agg_base, z=z, p=t_sf2(z, dof) if se else 1.0, sigma=sigma, dof=dof,
                std_residuals=resid(lb) + resid(lc))


def benjamini_hochberg(pvals: list[float], q: float) -> list[bool]:
    """Return which hypotheses are rejected at false discovery rate q."""
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    k_max = 0
    for rank, i in enumerate(order, start=1):
        if pvals[i] <= q * rank / m:
            k_max = rank
    keep = set(order[:k_max])
    return [i in keep for i in range(m)]


def cusum_start(std_resid: list[float], direction: int, k: float, h: float) -> tuple[int | None, bool]:
    """One-sided CUSUM on standardized daily residuals (oldest first).

    Returns (index of the first day of the final excursion, sustained) where sustained
    means the statistic is above h on the last day.
    """
    s = 0.0
    last_zero = -1
    for i, z in enumerate(std_resid):
        s = max(0.0, s + direction * z - k)
        if s == 0.0:
            last_zero = i
    sustained = s > h
    start = last_zero + 1 if sustained and last_zero + 1 < len(std_resid) else None
    return start, sustained


def change_point(std_resid: list[float], min_after: int = 3) -> int | None:
    """Most likely single mean-shift point (index of the first day after the shift).

    Maximises |mean(after) - mean(before)| * sqrt(n_before * n_after / n), the likelihood-ratio
    statistic for one change in mean (PELT with one change-point gives the same answer).
    """
    n = len(std_resid)
    best, best_i = 0.0, None
    for i in range(min_after, n - min_after + 1):
        a, b = std_resid[:i], std_resid[i:]
        stat = abs(sum(b) / len(b) - sum(a) / len(a)) * (len(a) * len(b) / n) ** 0.5
        if stat > best:
            best, best_i = stat, i
    return best_i
