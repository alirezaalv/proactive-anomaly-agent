# Proactive heads-up: normal (2026-11-03)

Status **COMPLETED** - 1277 records, 2 quarantined, 10 segments, 56 tests, 6 incidents, 0 duplicates suppressed.

- Not monitored: RideNow PT: Insufficient baseline history: 6 of 28 days present
- Not monitored: ShopNest BE: Stale data: last record 2026-10-28 is 6 days old (limit 3); Incomplete current window: 9 of 14 days present

## RideNow Spain app Rider Accident average premium rose  [PASS]

avg_premium 23.86 vs baseline 18.02 (+32.37%), z 38.16, since 2026-10-20. Single-channel segment (app).

Average premium for Rider Accident in the RideNow Spain app rose to 23.86 EUR from 18.02 EUR, a 32.37% increase. The step appears on 2026-10-20 and has held through 2026-11-02. Offers were stable, and attachment rate was slightly lower.

**Likely reason (High):** The rise coincides with the 2026-10-20 launch of the Rider Accident Plus tier (about EUR 26 vs EUR 18 Standard), which is pre-selected in the RideNow ES app offer, so a shift of purchases to the higher-priced tier may explain the higher average premium.

- [Data] metric_trend: weekly avg_premium was about 18 EUR for six weeks, then 23.77 (week of 2026-10-20) and 23.94 (week of 2026-10-27). This is a sustained step change starting 2026-10-20.
- [Data] funnel_compare: avg_premium is up 32.37% vs baseline, while offers (638.79 vs 633.93) are flat. Attachment rate is 14.96 vs 15.38, conversion rate 49.8 vs 50.45, and quote rate 30.05 vs 30.48.
- [Data] evidence pack: RideNow IT avg_premium was 16.92 vs 17.03 (-0.64%), so the other market did not move. GWS in the app rose 29.75%, in line with the premium rise.
- [Context] Pricing and Product Change Log v4.2: on 2026-10-20 RideNow ES launched the Rider Accident Plus tier at about EUR 26 per pass vs EUR 18 for Standard. Plus is pre-selected and Standard price is unchanged.
- [Context] Partner Configuration - RideNow v1.7: in ES the Plus tier is pre-selected and the customer can switch to Standard. The IT launch is planned for Q1 2027.
- [Context] Market Differences v1.6: ES and IT customers accept pre-selected options more often than customers in northern markets.
- Hypothesis (supported): Pre-selected Plus tier launch in RideNow ES app raised the average premium through tier mix.
- Hypothesis (refuted): A visible price increase on the Standard tier raised the premium.
- Hypothesis (refuted): A traffic volume change shifted the mix.
- Hypothesis (refuted): The change is a market-wide or partner-wide effect.

> Compliance review required: Pre-selected options are a known regulatory risk: in the UK, FCA rules (PS15/22, now ICOBS 6A.2) ban opt-out selling of add-on insurance, and EU consumer law (Consumer Rights Directive Art. 22) does not allow consent to extra payments to be inferred from default options. How these apply depends on the market and product, so do not scale this change until Compliance has reviewed it; the safe alternative is an explicit choice.

| Role | Task | Check | Due | Recheck |
|---|---|---|---|---|
| Compliance | Review the pre-selected option in RideNow ES against local rules on opt-out selling and express consent before any rollout. | Written compliance decision | 2026-11-10 | 2026-11-17 |
| Pricing | Replace the default with an explicit Standard vs Plus choice in RideNow ES, and measure tier mix and avg premium. | A/B test of explicit choice vs current | 2026-11-10 | 2026-11-17 |

## ShopNest DE web offers per day dropped sharply since 22 October  [PASS]

offers 765.21 vs baseline 1206.04 (-36.55%), z -21.79, since 2026-10-22. Localised to web channel (app +6.3%).

Offers per day for ShopNest Gadget Protection on DE web fell from 1206.04 to 765.21 (-36.55%). The drop starts on 2026-10-22 and has continued since. The app channel did not fall (+6.3%).

**Likely reason (High):** Web release W-2210 on 2026-10-22 lazy-loads the offer widget so it only renders when customers scroll down, which is consistent with fewer offers being rendered on DE web.

- [Data] evidence pack: DE web offers per day 765.21 vs baseline 1206.04 (-36.55%), while DE app is 865.71 vs 814.04 (+6.35%).
- [Data] metric_trend: daily offers were 1315 and 1292 on 10-20 and 10-21, then 709 on 10-22 and about 600-760 after that, a step change rather than a gradual drift.
- [Data] evidence pack peers: ShopNest NL -0.08% and TravelCo DE +3.16%, so the drop is local to ShopNest DE web.
- [Data] evidence pack: quote rate 24.88 vs 24.89 and conversion rate 44.92 vs 44.15 are stable, and purchases (-35.49%) and GWS (-36.29%) fell in line with offers.
- [Context] Partner Configuration - ShopNest v2.5: web release W-2210 deployed 2026-10-22 on DE web only lazy-loads the offer widget, which renders only when the customer scrolls to the delivery options section.
- [Context] Partner Configuration - ShopNest v2.5: ShopNest reports no change in DE web product page sessions or orders after the release.
- Hypothesis (supported): Release W-2210 (lazy-loaded offer widget on DE web) reduced how many sessions render the offer.
- Hypothesis (refuted): Fewer customers reached the product pages (traffic decline).
- Hypothesis (refuted): The app 5.4 checkout redesign or a price change affected the result.

| Role | Task | Check | Due | Recheck |
|---|---|---|---|---|
| Product/UX | Restore the previous offer placement for ShopNest DE web, or test it against the new one. | A/B test of old vs new placement | 2026-11-06 | 2026-11-17 |
| Partner Manager | Request ShopNest funnel logs (offer renders, scroll depth, step drop-off) for DE web. | Logs show where offers are lost | 2026-11-06 | 2026-11-17 |

## StageTix UK Ticket Protection attachment rate fell about a third  [PASS]

attachment_rate 8.25 vs baseline 12.46 (-33.76%), z -20.53, since 2026-10-24. Segment-wide change (app, web).

Attachment rate for StageTix Ticket Protection in the UK fell from 12.46% to 8.25% (-33.76%) across web and app. The drop starts on 2026-10-24 and is sustained through 2026-11-02. Offer volume rose over the same period.

**Likely reason (Medium):** The drop may be linked to StageTix's queue-mode checkout for the stadium-tour on-sale, which showed the offer as a collapsed one-line link, so fewer customers opened a quote; the doubled traffic of first-time buyers may also contribute.

- [Data] evidence pack funnel_split: quote rate explains 100.37% of the attachment change (-4.22 points); conversion rate explains -0.37% (38.61 vs 38.55).
- [Data] metric_trend quote_rate: daily value drops from 33.27 on 2026-10-23 to 19.31 on 2026-10-24 and stays about 18-20 through 2026-11-02.
- [Data] evidence pack breakdown_by_channel: app -34.54% and web -33.13%, so the change is on both channels; avg_premium is flat at 7.79 vs 7.80.
- [Data] evidence pack: offers rose 68.29% (2953.79 vs 1755.21 per day); since 2026-10-24 attachment is 7.44 vs baseline 12.46.
- [Context] EV-STAGETIX-UK-QUEUE (Partner Configuration - StageTix v1.0): stadium-tour on-sale in queue mode from 2026-10-24 to 2026-11-02, offer collapsed as a one-line link instead of the expanded panel with price, about 2x traffic.
- [Context] Partner Configuration - StageTix v1.0: Ticket Protection prices were unchanged in 2026.
- Hypothesis (supported): Queue-mode placement (collapsed one-line offer) reduced the share of customers who requested a quote
- Hypothesis (refuted): A price change reduced attachment
- Hypothesis (inconclusive): Traffic mix (about 2x traffic with many first-time buyers) lowered attachment
- Hypothesis (refuted): A broader UK market shift

| Role | Task | Check | Due | Recheck |
|---|---|---|---|---|
| Product/UX | Restore the previous offer placement for StageTix UK all channels, or test it against the new one. | A/B test of old vs new placement | 2026-11-06 | 2026-11-17 |
| Partner Manager | Request StageTix funnel logs (offer renders, scroll depth, step drop-off) for UK all channels. | Logs show where offers are lost | 2026-11-06 | 2026-11-17 |

## TravelCo DE Trip Cancellation attachment rate fell sharply since 21 October  [FAIL]

attachment_rate 8.85 vs baseline 13.93 (-36.46%), z -17.85, since 2026-10-21. Segment-wide change (app, web).

The attachment rate for TravelCo Trip Cancellation in Germany fell from 13.93% to 8.85% (-36.46%) across web and app. The drop starts on 2026-10-21 and has been sustained since. Almost all of it comes from fewer customers requesting a quote; conversion after the quote is unchanged.

**Likely reason (High):** The drop may be linked to the roughly 18% DE Trip Cancellation tariff increase on 2026-10-21, shown upfront on the offer banner, which is consistent with fewer customers opening a quote in a price-sensitive market.

- [Data] evidence pack funnel split: quote rate fell from 34.73 to 22.02 (-36.6%), accounting for 100.47% of the attachment change; conversion rate was 40.11 baseline vs 40.2 current.
- [Data] metric_trend quote_rate: daily value dropped from 33.93 on 2026-10-20 to 20.8 on 2026-10-21 and stayed around 19-23 through 2026-11-02; weekly values were 34-35 before.
- [Data] evidence pack by channel: app -40.05% and web -34.8%, so the drop is segment-wide.
- [Data] evidence pack peers: TravelCo FR 12.53 vs 12.62 (-0.7%) and ShopNest DE 11.22 vs 11.21 (+0.13%) did not move.
- [Data] evidence pack: average premium rose from 41.69 to 48.48 (+16.29%), in line with a price increase.
- [Context] Pricing and Product Change Log v4.2: 2026-10-21 TravelCo DE Trip Cancellation tariff increase of about 18%; FR unchanged; no A/B test or holdout used.
- [Context] Partner Configuration - TravelCo v3.1: the offer banner shows the premium upfront; no checkout releases in Oct/Nov 2026.
- [Context] Market Differences v1.6: DE customers are price sensitive, with historical attachment elasticity between -1.5 and -2.5.
- Hypothesis (supported): The ~18% DE tariff increase, visible upfront on the banner, reduced customers opening a quote.
- Hypothesis (refuted): A checkout or UX release changed the flow.
- Hypothesis (refuted): Seasonal holiday traffic or a campaign shifted attachment.

Not published: reviewer: Limitation 2 contradicts the data. It says the drop is larger than an 18% price rise would imply from the historical elasticity range. An elasticity of -1.5 to -2.5 applied to +18% implies roughly -27% to -45% attachment. The observed -36.46% is inside that range, so the data fit the price explanation.; The false 'larger than expected' limitation points to unexplained contributing factors that the data do not show. It also undercuts the High confidence rating. The limitation should be removed or corrected, for example to say the drop is consistent with the elasticity range.; Minor: the evidence says the daily quote rate 'stayed around 19-23'. The actual range is 18.95 to 23.47, which is acceptable rounding.

## PayFlex UK app Purchase Protection attachment rate rose sharply  [PASS]

attachment_rate 10.94 vs baseline 7.71 (+41.93%), z 11.9, since 2026-10-23. Localised to app channel (web -2.4%).

Attachment rate for Purchase Protection in the PayFlex UK app rose from 7.71% to 10.94% (+41.93%) in the window 2026-10-20..2026-11-02. The rise started on 2026-10-23 and has been sustained, and it is mostly at the quote stage. The web channel did not move (-2.4%).

**Likely reason (High):** The rise may be linked to app release 8.2 on 2026-10-23, which replaced a link to a separate protection page with an opt-in toggle on the instalment plan screen, lifting how many customers request a quote.

- [Data] metric_trend (quote_rate, PayFlex UK app): daily quote rate was about 17-19% through 2026-10-22, then 25.88 on 2026-10-23 and about 25-29% afterwards. Weekly values were flat near 18% from September.
- [Data] evidence pack funnel split: quote rate contributed 3.11 of the 3.23 attachment points (96.19%). Conversion contributed 0.12 points (3.81%).
- [Data] evidence pack channel breakdown: app attachment 10.94 vs 7.71 baseline (+41.93%), web 6.95 vs 7.12 (-2.43%). The change is localised to the app. The product breakdown covers only Purchase Protection.
- [Data] evidence pack since_change_start: attachment rate was 11.76 from 2026-10-23 to 2026-11-02, against the 7.71 baseline.
- [Context] Partner Configuration - PayFlex v1.0 and event EV-PAYFLEX-UK-APP82: app release 8.2 went to all UK app users on 2026-10-23, app only. It replaced a link to a separate protection page with an opt-in toggle showing the monthly cost on each instalment.
- [Context] Market Differences v1.6: in the UK, customers respond well to protection shown as a small amount added to an instalment, and poorly to protection hidden behind links.
- Hypothesis (supported): App release 8.2 (opt-in toggle replacing a link on the instalment plan screen) raised quote uptake in the app
- Hypothesis (refuted): A change in customer conversion after the quote explains the rise
- Hypothesis (refuted): A price change drove the rise
- Hypothesis (refuted): A market-wide or partner-wide shift raised attachment

| Role | Task | Check | Due | Recheck |
|---|---|---|---|---|
| Product/UX | Test rolling the PayFlex app placement change out to the other channels or markets, starting with a 50/50 test. | A/B test in one more channel or market | 2026-11-10 | 2026-11-17 |
| Partner Manager | Agree the rollout plan and timing with PayFlex. | Rollout date agreed | 2026-11-10 | 2026-11-17 |

## ShopNest NL app Gadget Protection attachment rate fell about 31%  [PASS]

attachment_rate 7.86 vs baseline 11.44 (-31.34%), z -11.02, since 2026-10-24. Localised to app channel (web +2.3%).

Attachment rate for Gadget Protection in the ShopNest NL app fell from 11.44% to 7.86% (-31.34%) in the 14 days to 2026-11-02. The drop began on 2026-10-24 and is sustained; the web channel did not fall. The decline sits in the conversion step, while the quote rate did not change.

**Likely reason (High):** The drop may be linked to ShopNest app release 5.4, which on the same day moved insurance consent to a separate screen after payment details in the NL app, adding a step where customers can drop off.

- [Data] Evidence pack funnel split: conversion rate accounts for 101% of the change (30.43 vs 44.48, -31.6%); quote rate was 25.82 vs 25.72.
- [Data] metric_trend (conversion_rate, NL app): daily value was 50.0 on 2026-10-23 and 25.33 on 2026-10-24, staying near 23-25 through 2026-11-02.
- [Data] Evidence pack: NL web attachment rate was 11.77 vs 11.51 (+2.28%) and ShopNest DE was 11.22 vs 11.21, so peers did not move. Since 2026-10-24 the app rate is 6.35.
- [Data] Evidence pack: average premium 74.29 vs 74.48 and offers per day 932.86 vs 924.57, so price and traffic were stable.
- [Context] Partner Configuration - ShopNest v2.5 and event EV-SHOPNEST-NL-APP54: release 5.4 reached NL app users on 2026-10-24 and moved insurance consent to a separate screen after payment details with an explicit checkbox; web is unchanged.
- Hypothesis (supported): App release 5.4 consent-screen change reduced conversion in the NL app
- Hypothesis (refuted): Price change drove the drop
- Hypothesis (refuted): Fewer customers reached the offer (traffic)
- Hypothesis (refuted): A market-wide or partner-wide issue

| Role | Task | Check | Due | Recheck |
|---|---|---|---|---|
| Product/UX | Review the new ShopNest NL app checkout step with drop-off data; test moving the insurance consent back before payment. | A/B test of consent placement | 2026-11-06 | 2026-11-17 |
| Partner Manager | Request ShopNest step-level funnel events for NL app. | Drop-off by step received within 3 business days | 2026-11-06 | 2026-11-17 |
