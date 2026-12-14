"""Seeded synthetic sales data for embedded-insurance partners.

Fully deterministic: the same seed always gives the same rows (pinned by tests/test_data.py).
Randomness comes from mulberry32, a small 32-bit PRNG, with Box-Muller noise. Rounding is
half-up (not Python's banker's rounding) so values are stable and easy to check by hand.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

# ---------- 32-bit integer helpers for the PRNG ----------

def _i32(x: int) -> int:
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def _imul(a: int, b: int) -> int:
    return _i32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def _urs(x: int, n: int) -> int:  # unsigned 32-bit right shift
    return (x & 0xFFFFFFFF) >> n


def mulberry32(seed: int):
    state = [_i32(seed)]

    def rand() -> float:
        a = _i32(state[0] + 0x6D2B79F5)
        state[0] = a
        t = _imul(a ^ _urs(a, 15), 1 | a)
        t = _i32(_i32(t + _imul(t ^ _urs(t, 7), 61 | t)) ^ t)
        return _urs(t ^ _urs(t, 14), 0) / 4294967296

    return rand


def round_half_up(x: float) -> int:
    """Round .5 up (2.5 -> 3), unlike Python's round (2.5 -> 2)."""
    return math.floor(x + 0.5)


def round2(x: float) -> float:
    return round_half_up(x * 100) / 100


def add_days(iso: str, n: int) -> str:
    return (date.fromisoformat(iso) + timedelta(days=n)).isoformat()


def _clamp(x: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, x))


def _noise_fn(rand):
    def noise(sd: float) -> float:
        u = 0.0
        v = 0.0
        while u == 0:
            u = rand()
        while v == 0:
            v = rand()
        return math.sqrt(-2 * math.log(u)) * math.cos(2 * math.pi * v) * sd

    return noise


# ---------- Scenario ----------

@dataclass
class Scenario:
    name: str = "normal"
    inject_anomalies: bool = True
    simulate_data_quality_failure: bool = False
    simulate_wrong_numbers: bool = False
    simulate_investigation_failure: bool = False
    undocumented_change: bool = False
    undocumented_factor: float = 0.7  # quote-rate multiplier for the undocumented change
    enable_llm_review: bool = True
    dry_run: bool = False


SCENARIOS: dict[str, Scenario] = {
    "normal": Scenario("normal"),
    "no_anomaly": Scenario("no_anomaly", inject_anomalies=False),
    "invalid_data": Scenario("invalid_data", simulate_data_quality_failure=True),
    "wrong_numbers": Scenario("wrong_numbers", simulate_wrong_numbers=True),
    "investigation_failure": Scenario("investigation_failure", simulate_investigation_failure=True),
    "review_off": Scenario("review_off", enable_llm_review=False),
    "undocumented_change": Scenario("undocumented_change", inject_anomalies=False, undocumented_change=True),
    "duplicate": Scenario("duplicate"),  # run twice; the second run must suppress everything
}

# The injected change in the undocumented_change scenario. There is no event or document for it.
UNDOCUMENTED_CHANGE = {"partner": "RideNow", "market": "IT", "from": "2026-10-23"}


SEGMENTS = [
    dict(partner="TravelCo", market="DE", product="Trip Cancellation", channel="web", offers=900, qr=0.35, cv=0.40, prem=42, wk=1.15),
    dict(partner="TravelCo", market="DE", product="Trip Cancellation", channel="app", offers=400, qr=0.34, cv=0.41, prem=41, wk=1.20),
    dict(partner="TravelCo", market="FR", product="Trip Cancellation", channel="web", offers=700, qr=0.33, cv=0.38, prem=39, wk=1.15),
    dict(partner="ShopNest", market="DE", product="Gadget Protection", channel="web", offers=1200, qr=0.25, cv=0.44, prem=79, wk=0.90),
    dict(partner="ShopNest", market="DE", product="Gadget Protection", channel="app", offers=800, qr=0.26, cv=0.45, prem=77, wk=0.95),
    dict(partner="ShopNest", market="NL", product="Gadget Protection", channel="web", offers=400, qr=0.26, cv=0.45, prem=74, wk=0.90),
    dict(partner="ShopNest", market="NL", product="Gadget Protection", channel="app", offers=900, qr=0.26, cv=0.45, prem=74, wk=0.95),
    dict(partner="RideNow", market="ES", product="Rider Accident", channel="app", offers=600, qr=0.30, cv=0.50, prem=18, wk=1.10),
    dict(partner="RideNow", market="IT", product="Rider Accident", channel="app", offers=450, qr=0.30, cv=0.49, prem=17, wk=1.10),
]
SEGMENTS2 = [
    dict(partner="PayFlex", market="UK", product="Purchase Protection", channel="app", offers=1100, qr=0.18, cv=0.42, prem=9.5, wk=1.05),
    dict(partner="PayFlex", market="UK", product="Purchase Protection", channel="web", offers=500, qr=0.17, cv=0.41, prem=9.8, wk=0.95),
    dict(partner="StageTix", market="UK", product="Ticket Protection", channel="web", offers=900, qr=0.32, cv=0.38, prem=7.9, wk=1.25),
    dict(partner="StageTix", market="UK", product="Ticket Protection", channel="app", offers=700, qr=0.33, cv=0.39, prem=7.6, wk=1.25),
]

TRAVELCO_DE_PRICE_CHANGE = "2026-10-21"
SHOPNEST_NL_APP_RELEASE = "2026-10-24"
RIDENOW_ES_PLUS_LAUNCH = "2026-10-20"
SHOPNEST_DE_WEB_WIDGET = "2026-10-22"
PAYFLEX_UK_PLAN_TOGGLE = "2026-10-23"
STAGETIX_UK_ONSALE = "2026-10-24"


def _weekend(iso: str) -> bool:
    return date.fromisoformat(iso).weekday() >= 5


def generate(end: str = "2026-11-02", days: int = 90, seed: int = 42, scenario: Scenario | None = None) -> list[dict]:
    """Return raw records, some deliberately messy or invalid, so validation has work to do."""
    sc = scenario or Scenario()
    inject = sc.inject_anomalies
    rand = mulberry32(seed)
    noise = _noise_fn(rand)
    rows: list[dict] = []

    def make_row(rid, d, s, offers, quotes, purchases, avg_premium):
        return dict(record_id=rid, sales_date=d, partner=s["partner"], market=s["market"], product=s["product"],
                    channel=s["channel"], offers=offers, quotes=quotes, purchases=purchases,
                    gws=round2(purchases * avg_premium), avg_premium=avg_premium)

    for i in range(days - 1, -1, -1):
        d = add_days(end, -i)
        wkend = _weekend(d)
        for si, s in enumerate(SEGMENTS):
            qr, cv, prem, vol = s["qr"], s["cv"], s["prem"], 1.0
            if inject and s["partner"] == "TravelCo" and s["market"] == "DE" and d >= TRAVELCO_DE_PRICE_CHANGE:
                qr *= 0.62
                prem *= 1.18
            if inject and s["partner"] == "ShopNest" and s["market"] == "NL" and s["channel"] == "app" and d >= SHOPNEST_NL_APP_RELEASE:
                cv = 0.24
            if inject and s["partner"] == "RideNow" and s["market"] == "ES" and d >= RIDENOW_ES_PLUS_LAUNCH:
                prem *= 1.32
            if inject and s["partner"] == "ShopNest" and s["market"] == "DE" and s["channel"] == "web" and d >= SHOPNEST_DE_WEB_WIDGET:
                vol = 0.55
            u = UNDOCUMENTED_CHANGE
            if sc.undocumented_change and s["partner"] == u["partner"] and s["market"] == u["market"] and d >= u["from"]:
                qr *= sc.undocumented_factor
            trend = 1 + (days - i) * 0.0005
            offers = max(0, round_half_up(s["offers"] * vol * (s["wk"] if wkend else 1) * trend * (1 + noise(0.06))))
            quotes = round_half_up(offers * _clamp(qr * (1 + noise(0.05)), 0.01, 0.95))
            purchases = round_half_up(quotes * _clamp(cv * (1 + noise(0.05)), 0.01, 0.95))
            avg_premium = round2(prem * (1 + noise(0.03)))
            rows.append(make_row(f"R-{d.replace('-', '')}-{si + 1:02d}", d, s, offers, quotes, purchases, avg_premium))

    # Two pilots that look like anomalies but must be rejected by the qualification gates.
    pilots = [
        dict(partner="RideNow", market="PT", product="Rider Accident", channel="app", offers=60, qr=0.30, cv=0.50, prem=17,
             frm=add_days(end, -19), to=end, drop_from=add_days(end, -8), drop_cv=0.25),
        dict(partner="ShopNest", market="BE", product="Gadget Protection", channel="web", offers=350, qr=0.26, cv=0.45, prem=76,
             frm=add_days(end, -(days - 1)), to=add_days(end, -5), drop_from=add_days(end, -12), drop_cv=0.28),
    ]
    for pi, p in enumerate(pilots):
        d = p["frm"]
        while d <= p["to"]:
            cv = p["drop_cv"] if (inject and d >= p["drop_from"]) else p["cv"]
            offers = max(0, round_half_up(p["offers"] * (1 + noise(0.06))))
            quotes = round_half_up(offers * _clamp(p["qr"] * (1 + noise(0.05)), 0.01, 0.95))
            purchases = round_half_up(quotes * _clamp(cv * (1 + noise(0.05)), 0.01, 0.95))
            avg_premium = round2(p["prem"] * (1 + noise(0.03)))
            rows.append(make_row(f"R-{d.replace('-', '')}-P{pi + 1}", d, p, offers, quotes, purchases, avg_premium))
            d = add_days(d, 1)

    # Fintech and ticketing partners use their own random stream (seed + 1000).
    rand2 = mulberry32(seed + 1000)
    noise2 = _noise_fn(rand2)
    for i in range(days - 1, -1, -1):
        d = add_days(end, -i)
        wkend = _weekend(d)
        for si, s in enumerate(SEGMENTS2):
            qr, cv, prem, vol = s["qr"], s["cv"], s["prem"], 1.0
            if inject and s["partner"] == "PayFlex" and s["channel"] == "app" and d >= PAYFLEX_UK_PLAN_TOGGLE:
                qr *= 1.55
            if inject and s["partner"] == "StageTix" and d >= STAGETIX_UK_ONSALE:
                vol = 1.9
                qr *= 0.6
            trend = 1 + (days - i) * 0.0005
            offers = max(0, round_half_up(s["offers"] * vol * (s["wk"] if wkend else 1) * trend * (1 + noise2(0.06))))
            quotes = round_half_up(offers * _clamp(qr * (1 + noise2(0.05)), 0.01, 0.95))
            purchases = round_half_up(quotes * _clamp(cv * (1 + noise2(0.05)), 0.01, 0.95))
            avg_premium = round2(prem * (1 + noise2(0.03)))
            rows.append(make_row(f"R-{d.replace('-', '')}-{10 + si}", d, s, offers, quotes, purchases, avg_premium))

    # Realistic messiness the validator must fix, and two broken records it must quarantine.
    if len(rows) > 5:
        rows[5]["offers"] = str(rows[5]["offers"])
        rows[5]["market"] = " nl "
    if len(rows) > 11:
        rows[11]["channel"] = "Web"
        rows[11]["partner"] = "travelco"
    rows.append(dict(record_id="R-BAD-001", sales_date=add_days(end, -30), partner="RideNow", market="IT", product="Rider Accident",
                     channel="app", offers=430, quotes=120, purchases=-5, gws=-85, avg_premium=17))
    rows.append(dict(record_id="R-BAD-002", sales_date="", partner="ShopNest", market="DE", product="Gadget Protection",
                     channel="web", offers=1100, quotes=None, purchases=120, gws=9480, avg_premium=79))

    if sc.simulate_data_quality_failure:
        for idx, r in enumerate(rows):
            if idx % 9 == 0:
                r["purchases"] = None
    return rows
