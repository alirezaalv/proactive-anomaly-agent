---
doc_name: Metric Definitions
version: "2.0"
topic: metrics
partner: all
market: all
---
Offers: number of checkout sessions where the insurance offer widget was rendered to the customer.
Quotes: number of offers where the customer opened the offer details or price breakdown (engaged with the offer).
Purchases: number of insurance policies bought.
Attachment rate = purchases / offers. It is the headline metric for partner performance.
Conversion rate = purchases / quotes. It measures how well engaged customers complete the purchase and is sensitive to checkout friction.
Quote rate = quotes / offers. It measures offer engagement and is sensitive to offer placement, messaging and visible price.
Average premium = GWS / purchases. It is driven by price changes and by product or tier mix.
Standard analysis windows: current period = last 14 days; baseline = the 28 days before the current period; previous period = the 14 days before the current period.
Gross Written Sales (GWS): sum of the gross premium of all policies sold in the period, in EUR, before commission and cancellations. Daily GWS figures are window daily averages.
Total offers and total purchases: simple sums over the analysis window. Volume metrics (offers, purchases, GWS) are compared as daily averages so windows of different length stay comparable.
Rule: attachment rate can fall either because fewer customers engage (quote rate) or because fewer engaged customers buy (conversion rate). Always decompose the funnel before drawing conclusions.
Governance: all metric values are calculated by the Analytics team code (deterministic, versioned). Documents and AI explanations never provide metric values.
