# Decision log (changes made because a measurement failed)

Each entry: what was planned, what was measured, what changed. Thresholds in config/settings.yaml
were otherwise fixed before the experiment and not tuned.

## 1. Level metrics: median/MAD replaced by a same-weekday pooled SD
- Planned: robust z on weekday-adjusted log values, sigma = 1.4826 x MAD (weekday factor = median of the 4 baseline values per weekday).
- Measured on 20 noise-only seeds (a calibrated z should have spread about 1.0):
  avg_premium 1.33, offers 1.71, purchases 1.53, gws 1.49. With only 4 values per weekday, the
  weekday medians absorb part of the noise, so MAD under-estimates sigma and z is inflated.
  One noise-only test (PayFlex UK avg premium, -1.5%) passed the FDR step and was stopped only by the min-change gate.
- Change: z on log values with a same-weekday baseline; sigma = pooled SD of log values around
  their own weekday mean (degrees of freedom = days - weekdays).
- Re-measured spread: avg_premium 0.92, offers 1.09, purchases 1.01, gws 0.97. FDR-significant tests
  on the seed-42 noise run: 0 (was 1). Rates were already conservative (spread 0.65-0.72) and are unchanged.

## 2. Change start date: CUSUM last-zero replaced by a single change-point fit
- Planned: change_start_date = last day the one-sided CUSUM (k=0.5, h=4) was at zero.
- Measured (H1, 20 seeds x 6 incidents): 103 of 120 within 2 days, but 17 were 3-12 days early
  (worst 12 days, StageTix UK seed 7). Noise drifting the same way before the change keeps the CUSUM above zero.
- Change: the start date is the most likely single mean-shift point in the 42 standardized daily
  residuals (likelihood-ratio statistic). CUSUM is kept only to report whether the shift is sustained.
- Re-measured: worst error 1 day over all 120 incidents.

## 3. Deterministic checks: three false FAILs found by the first live run (H2 run 1)
- Measured: in run 1, 3 of the 12 insights failed a deterministic check, and all 3 were wrong verdicts by the check:
  "…though this is **not proven**" was flagged as an overclaim; a **refuted** hypothesis worded
  "…caused the drop" was flagged; the end of a date range ("2026-10-13..10-19") was read as the number 19.
- Change: the overclaim check ignores negated phrases and looks only at the title, summary, likely reason and
  *supported* hypotheses; the end of a date range is skipped by the grounding check. Each case is now a regression test,
  and a supported hypothesis that says "caused the drop" still fails.

## 4. Evidence pack: segments rejected by the reliability gates were used as peers
- Measured: the reviewer pointed out that ShopNest BE "also fell about 33%" and used it against the NL explanation. BE was
  rejected for stale and incomplete data, so that peer value is an artefact.
- Change: rejected segments are never used as peers (listed under `excluded_unreliable_segments`), and the
  `breakdown` tool marks them with a warning. The pack also gives the metric since `change_start_date`, because the
  14-day window can include days before the change.

## 5. Confidence rubric: the investigator and the reviewer used different definitions
- Measured: 5 of the 12 insights were failed by the reviewer, mostly because it demanded A/B-level proof for "High" and
  "supported", while the investigator's prompt defined High as "localised + matched event".
- Change: one shared rubric, in both prompts. Confidence measures how well the data and a documented change agree;
  "supported" = matching timing, scope and funnel stage with peers flat; High also needs no unexplained contrary
  evidence; Medium when two changes cannot be separated. The reviewer judges by these definitions only.

## Status of H2 (2026-12-13)
- Run 1 (before fixes 3-5): [results/h2_run1.md](results/h2_run1.md), complete.
- Run 2 (after fixes): INCOMPLETE (not kept). 5 of 6 with-pack investigations ran
  (3 published; 2 failed by the reviewer on real issues). The 6th, and all of the tools-only arm, returned no output, most likely because
  the claude.ai Pro usage limit was reached. These are not results; re-run `python -m experiments.h2_explanation` after the limit resets.
- Run 3 (after fixes 3-5, full tool results for the reviewer, one clean process): [results/h2.md](results/h2.md), complete.

## 6. After H2 run 3: short dates, and related changes on the wrong scope
- Measured: 3 of the 4 `numbers_grounded` failures in run 3 were short dates ("on 20 and 21 Oct", "10-12 to 10-25",
  "on 10-21"). The 4th was a real violation: "about 600-750 per day", a rounded range not in any tool result.
- Change: short month-day dates are skipped by the grounding check; an invented range still fails (regression tests).
- Measured: the reviewer noticed that the PayFlex UK **app** incident listed related changes (quote rate 23.0) for **all channels**
  while the app funnel shows 25.59. Real detector bug: related changes were computed on the whole segment.
- Change: for a channel-localised incident, related changes are recomputed on that channel and carry `scope`.
- Effect on run 3 (re-applying the fixed checks to the recorded insights, no new model calls): 2 more insights pass
  the deterministic checks (TravelCo DE with pack, ShopNest DE tools only); the reviewer was not run on them, so they
  are not counted as published.

## 7. Latest recording, after fixes 1-6 (n = 1)
- Recorded with `anomaly-agent run --scenario normal --backend claude-code --record` (Claude Sonnet), saved as
  `tests/cassettes/normal_cc.json`; replay with `--offline`. The output is [docs/examples/report.md](../docs/examples/report.md).
- Measured: 5 of 6 insights published, all with the correct driver. The reviewer failed TravelCo DE for a real error:
  the insight said the drop was larger than price elasticity implies, but -1.5 to -2.5 x 18% gives -27% to -45%,
  and the observed -36.5% is inside that range. No change made: this is the reviewer doing its job.

## 8. H1 redone against standard detectors
- Planned: compare against one naive mean/SD rule (20 seeds).
- Change: compared against four standard detectors (mean/SD z, plain z-test with and without Benjamini-Hochberg, robust
  seasonal z, EWMA chart), all with the same gates and windows, on 200 noise-only and 100 injected runs, with and without the
  minimum-change floor ([results/h1.md](results/h1.md)).
- Measured: with the floor every method has 0 false alerts and finds 600/600 changes, so the floor and gates do most of the
  work. Without the floor our test raises 0.18 false alerts per run, mostly small volume moves, because 4 baseline days per
  weekday give a noisy SD. Fixed in entry 9.

## 9. Level tests: normal p-value replaced by Student t
- Measured (entry 8): 0.18 false alerts per noise-only run without the floor, almost all on volume and premium. Sigma is
  estimated from about 4 baseline days per weekday (21 degrees of freedom), but the p-value treated it as known.
- Change: the level test's p-value uses Student's t with those degrees of freedom. The statistic itself is unchanged, so
  the golden values, the recorded runs and the sample report are unchanged.
- Re-measured: 0.06 false alerts per run without the floor (B + BH: 0.05); a -10% change is still found in 68 of 100 runs
  (was 69); with the floor, every result is unchanged except -10% found in 17 of 100 runs (was 18).

