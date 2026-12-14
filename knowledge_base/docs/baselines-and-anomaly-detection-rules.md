---
doc_name: Baselines and Anomaly Detection Rules
version: "2.0"
topic: metrics
partner: all
market: all
---
Windows: the current window is the last 14 days; the baseline is the 28 days before it. The previous period (the 14 days before the current window) is reported for context.
Percentage change = (current - baseline) / baseline * 100, where rates are ratios of summed counts (for example attachment rate = total purchases / total offers), not averages of daily rates.
Rates (attachment, quote and conversion rate) are tested with a two-proportion z-test on summed counts, widened by an overdispersion factor estimated from how much daily rates varied in the baseline. This stops high-volume segments from alerting on tiny moves.
Levels (offers, purchases, GWS per day and average premium) are tested on log values against a same-weekday baseline, so normal weekday patterns do not create alerts.
Every run tests every partner, market and metric. The Benjamini-Hochberg procedure keeps the expected share of false alerts at or below 5 percent across all tests. A significant change must also be practically meaningful: at least 10 percent for rates and average premium, at least 15 percent for volumes.
A segment is only tested when it is reliable: at least 30 purchases expected in the current window at the baseline rate, at least 80 percent of days present in the current and baseline windows, and the newest data no more than 3 days old. Otherwise it is rejected with a written reason.
Detection runs per partner and market and raises at most one incident per partner and market, headed by the most important metric that moved; other moved metrics are listed as related changes. If only one sales channel moved, the incident is reported for that channel.
The change start date is the most likely day the metric shifted; the change is called sustained when a cumulative-sum check confirms it persisted.
Repeat detections of the same metric, partner, market and channel are not re-published while the earlier insight's action is still open.
