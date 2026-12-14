"""Standard detectors to compare against ours in experiment H1 (not used by the agent).

Every detector sees the same segments (partner x market that pass the same qualification gates),
the same 7 metrics, the same 14-day current vs 28-day baseline windows and the same minimum
practical change (10% rates/premium, 15% volumes). Only the statistical test differs:

  A  mean/SD z       (window value - mean of baseline days) / SD of baseline days, |z| >= 2
  B  plain z-test    two-proportion z for rates, z on daily log values for levels, p < 0.05;
                     no overdispersion, no weekday adjustment, no multiple-testing correction
  B+BH               B with Benjamini-Hochberg (q = 0.05) across all tests of a run
  C  robust seasonal residual = day - same-weekday median of the baseline; z = mean current
                     residual / (1.4826 * MAD / sqrt(days)), |z| >= 3
  D  EWMA chart      lambda = 0.2, L = 3, mean and SD from baseline days; alert if the EWMA leaves
                     the limits on any day of the current window

Each returns the set of (partner, market) segments it would alert on. floor=False drops the
minimum practical change, to see what the statistical test alone does.
"""
from __future__ import annotations

import math
import statistics as st

from anomaly_agent.config import settings
from anomaly_agent.detection import stats
from anomaly_agent.detection.detect import qualification_gates
from anomaly_agent.detection.metrics import METRICS, RATES, daily, in_window, pct, totals, value_of, weekday, windows


def _daily_value(x: dict, metric: str) -> float:
    if metric in RATES:
        n, d = RATES[metric]
        return 100 * x[n] / x[d] if x[d] else 0.0
    if metric == "avg_premium":
        return x["gws"] / x["purchases"] if x["purchases"] else 0.0
    return x[metric]


def _tests(records: list[dict], as_of: str, floor: bool = True):
    """Yield (segment, metric, data) for every test the detectors run."""
    cfg = settings()
    end = max(r["sales_date"] for r in records)
    w = windows(end, cfg["windows"]["current_days"], cfg["windows"]["baseline_days"])
    segs: dict[tuple[str, str], list[dict]] = {}
    for r in records:
        segs.setdefault((r["partner"], r["market"]), []).append(r)
    for seg, rows in sorted(segs.items()):
        if qualification_gates(rows, w, as_of, cfg):
            continue
        cur = [r for r in rows if in_window(r, w["current"])]
        base = [r for r in rows if in_window(r, w["baseline"])]
        tc, tb = totals(cur), totals(base)
        dc, db = daily(cur), daily(base)
        for m in METRICS:
            yield seg, m, dict(tc=tc, tb=tb, dc=dc, db=db, cur=value_of(tc, m), base=value_of(tb, m),
                               floor=cfg["detection"]["min_change_pct"][m] if floor else 0)


def _big_enough(t: dict) -> bool:
    return abs(pct(t["cur"], t["base"])) >= t["floor"]


def mean_sd(records: list[dict], as_of: str, floor: bool = True) -> set:
    out = set()
    for seg, m, t in _tests(records, as_of, floor):
        b = [_daily_value(x, m) for x in t["db"].values()]
        sd = st.stdev(b) if len(b) > 1 else 0.0
        if sd and abs((t["cur"] - st.mean(b)) / sd) >= 2 and _big_enough(t):
            out.add(seg)
    return out


def _plain_p(m: str, t: dict) -> float:
    if m in RATES:
        n, d = RATES[m]
        x1, n1, x0, n0 = t["tc"][n], t["tc"][d], t["tb"][n], t["tb"][d]
        if not (n1 and n0):
            return 1.0
        p = (x1 + x0) / (n1 + n0)
        se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n0)) if 0 < p < 1 else 0.0
        return stats.norm_sf2((x1 / n1 - x0 / n0) / se) if se else 1.0
    c = [math.log(v) for v in (_daily_value(x, m) for x in t["dc"].values()) if v > 0]
    b = [math.log(v) for v in (_daily_value(x, m) for x in t["db"].values()) if v > 0]
    if len(c) < 2 or len(b) < 2:
        return 1.0
    se = math.sqrt(st.variance(c) / len(c) + st.variance(b) / len(b))
    return stats.norm_sf2((st.mean(c) - st.mean(b)) / se) if se else 1.0


def plain_z(records: list[dict], as_of: str, floor: bool = True, fdr: bool = False) -> set:
    tests = [(seg, t, _plain_p(m, t)) for seg, m, t in _tests(records, as_of, floor)]
    keep = (stats.benjamini_hochberg([p for _, _, p in tests], settings()["detection"]["fdr_q"]) if fdr
            else [p < 0.05 for _, _, p in tests])
    return {seg for (seg, t, _), k in zip(tests, keep, strict=True) if k and _big_enough(t)}


def robust_seasonal(records: list[dict], as_of: str, floor: bool = True) -> set:
    out = set()
    for seg, m, t in _tests(records, as_of, floor):
        by_wd: dict[int, list[float]] = {}
        for k, x in t["db"].items():
            by_wd.setdefault(weekday(k), []).append(_daily_value(x, m))
        med = {wd: st.median(v) for wd, v in by_wd.items()}
        rb = [_daily_value(x, m) - med[weekday(k)] for k, x in t["db"].items()]
        rc = [_daily_value(x, m) - med[weekday(k)] for k, x in t["dc"].items() if weekday(k) in med]
        mad = 1.4826 * st.median([abs(r - st.median(rb)) for r in rb]) if rb else 0.0
        if mad and rc and abs(st.mean(rc) / (mad / math.sqrt(len(rc)))) >= 3 and _big_enough(t):
            out.add(seg)
    return out


def ewma(records: list[dict], as_of: str, floor: bool = True, lam: float = 0.2, L: float = 3.0) -> set:
    out = set()
    for seg, m, t in _tests(records, as_of, floor):
        b = [_daily_value(x, m) for x in t["db"].values()]
        if len(b) < 2:
            continue
        mu, sd = st.mean(b), st.stdev(b)
        limit = L * sd * math.sqrt(lam / (2 - lam))
        z, hit = mu, False
        for x in t["dc"].values():
            z = lam * _daily_value(x, m) + (1 - lam) * z
            hit = hit or abs(z - mu) > limit
        if sd and hit and _big_enough(t):
            out.add(seg)
    return out


BASELINES = {
    "A. Mean/SD z (|z| >= 2)": mean_sd,
    "B. Plain z-test (p < 0.05)": plain_z,
    "B + Benjamini-Hochberg": lambda r, a, floor=True: plain_z(r, a, floor, fdr=True),
    "C. Robust seasonal z (|z| >= 3)": robust_seasonal,
    "D. EWMA chart (lambda 0.2, L 3)": ewma,
}
