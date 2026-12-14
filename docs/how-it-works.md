# How it works

The details behind the [README](../README.md).

## Stage by stage

### Detection ([stats.py](../src/anomaly_agent/detection/stats.py), [detect.py](../src/anomaly_agent/detection/detect.py))

- **Windows:** the current window is 14 days; the baseline is the 28 days before it.
- **Rates** (attachment, quote and conversion rate): ratio of summed counts.
  - z = (p₁ − p₀) / √(φ · p̄(1−p̄) · (1/n₁ + 1/n₀)), where φ ≥ 1 is an overdispersion factor in the style of Laney and Spiegelhalter: the variance of the daily binomial z-scores in the baseline, floored at 1.
- **Levels** (offers/day, purchases/day, GWS/day, avg premium): log values with a same-weekday baseline.
  - σ is the pooled SD within weekday groups.
  - t = Δ mean log / (σ · √(1/n₁ + 1/n₀)), with a Student t p-value on days − weekdays degrees of freedom (21 for a full baseline).
- **Filtering:** Benjamini–Hochberg at q = 0.05 across all tests, then a minimum change (10% for rates and premium, 15% for volumes).
- **Reliability gates** run before testing:
  - stale data (more than 3 days old);
  - window coverage of at least 80%;
  - at least 30 expected purchases.
- **One incident per partner × market**, headed by the most important metric (attachment > conversion > quote > premium > offers > GWS > purchases). Other moved metrics are listed as related changes.
- **Localisation:** if only one channel moved, the incident is for that channel.
- **Start date:** `change_start_date` is the best single change-point in the standardized daily residuals. `sustained` comes from CUSUM (k = 0.5, h = 4).

**Worked example (TravelCo DE)**
- **The change:** attachment rate 8.85% vs a 13.93% baseline (−36.46%) on 20,064 offers and 1,776 purchases; φ = 1.0, z = −17.85, p ≈ 3e−71.
- **Timing:** it started on 2026-10-21 and is sustained, across both channels.
- **Related changes:** quote rate −36.6%, avg premium +16.3%, purchases −34.5%, GWS −23.8%.
- **Rejected as unreliable:** RideNow PT (6 of 28 baseline days present) and ShopNest BE (stale: last record 6 days old).

### Evidence pack ([evidence.py](../src/anomaly_agent/investigation/evidence.py))

- **Funnel split:** the share of Δln(attachment) explained by Δln(quote rate) and by Δln(conversion), plus points by LMDI (Ang 2005).
- **Breakdown** by channel and product: current vs baseline, each group's share of the change, and rate vs mix effects (Kitagawa 1955).
- **Peers:** the same metric in the partner's other markets and for other partners in the market.
- **Matched events** from [knowledge_base/events.yaml](../knowledge_base/events.yaml): the same partner, market and channel, starting 7 days before to 2 days after `change_start_date`.

### Investigator ([claude_api.py](../src/anomaly_agent/investigation/claude_api.py), [tools.py](../src/anomaly_agent/investigation/tools.py), [prompts.py](../src/anomaly_agent/investigation/prompts.py))

- **Model settings:** `claude-opus-5-5` with adaptive thinking and effort `medium`. The final answer is constrained to the insight JSON schema with structured outputs (`output_config.format`).
- **Caching:** the system prompt is cached across incidents.
- **Refusals:** server-side fallback (`fallbacks: "default"`).
- **The loop:**
  - one isolated conversation per incident, with at most 10 model turns;
  - parallel tool calls are answered in one message, and errors are returned with `is_error`;
  - `refusal` and `max_tokens` are handled;
  - on the last turn tools are switched off;
  - one fresh retry if no insight comes back.
- **Tools** (read-only, strict schemas with enums):

| Tool | Returns |
|---|---|
| `metric_trend` | 14 daily + 8 weekly values, current vs baseline, estimated start |
| `funnel_compare` | every funnel metric: current vs previous vs baseline |
| `breakdown` | one metric by partner, market, channel or product, with share of change |
| `search_business_docs` | BM25 top-5 passages from the 13 business documents |

- **Insight fields:**
  - title, summary;
  - copied incident values;
  - `driver_class`;
  - `hypotheses[{statement, status: supported|refuted|inconclusive, evidence}]`;
  - `likely_reason` (null if insufficient);
  - `[Data]` and `[Context]` evidence;
  - limitations, source references, confidence.

### Checks ([checks.py](../src/anomaly_agent/quality/checks.py)) and reviewer ([reviewer.py](../src/anomaly_agent/quality/reviewer.py))

The 8 checks:
1. the values match the detector;
2. the schema is valid;
3. every number is grounded in the incident, the pack or a tool result;
4. there are at least 2 [Data] items and 1 [Context] item;
5. cited documents were actually retrieved;
6. every hypothesis has a status, and High confidence needs a supported hypothesis plus a matched event;
7. no overclaim words;
8. `driver_class` is consistent with the matched events.

The Claude reviewer (effort `low`) judges clarity, relevance, grounding, reasoning and usefulness. It can only add a FAIL.

### Playbook and role tasks ([playbook.py](../src/anomaly_agent/actions/playbook.py), [config/playbook.yaml](../config/playbook.yaml))

- **Inputs:** `driver_class` (pricing, placement, checkout_ux, default_selection, traffic_volume, unexplained) plus the direction.
- **Outputs:** fix or improve tasks, each with role, action, check, success metric, guardrail metric, due date and recheck date.
- **Compliance:** `default_selection` requires a compliance review.
- **When:** tasks are created only for insights that pass.

## Golden cases ([tests/golden/expected.yaml](../tests/golden/expected.yaml))

| Incident | Change | Start | Driver | Event | Roles |
|---|---|---|---|---|---|
| ShopNest DE web offers/day | 765 vs 1,206 (−36.6%) | 10-22 | placement | W-2210 lazy-load | Product/UX, Partner Manager |
| TravelCo DE attachment | 8.85% vs 13.93% (−36.5%) | 10-21 | pricing | DE tariff +18% | Pricing, Partner Manager |
| StageTix UK attachment | 8.25% vs 12.46% (−33.8%) | 10-24 | placement | queue mode | Product/UX, Partner Manager |
| ShopNest NL app attachment | 7.86% vs 11.44% (−31.3%) | 10-24 | checkout_ux | app 5.4 | Product/UX, Partner Manager |
| PayFlex UK app attachment | 10.94% vs 7.71% (+41.9%) | 10-23 | placement | app 8.2 | Product/UX, Partner Manager |
| RideNow ES app avg premium | €23.86 vs €18.02 (+32.4%) | 10-20 | default_selection | Plus pre-selected | Compliance, Pricing |

Should-not-fire and scenario cases:

| Case | Expected |
|---|---|
| RideNow PT | rejected (insufficient baseline) |
| ShopNest BE | rejected (stale) |
| R-BAD-001/002 | quarantined |
| `no_anomaly` × 20 seeds | 0 incidents, no Claude call |
| `invalid_data` | VALIDATION_FAILED |
| `undocumented_change` | an incident with no matched event; the driver is `unexplained`, Low confidence or a null reason |
| `wrong_numbers` | not published |
| `duplicate` | the second run suppresses all 6 (seen_count 2) |
| `investigation_failure` | 2 attempts |
| `review_off` | no reviewer call |

**Test layers**
- **Offline (free, every run):** `pytest`
  - `test_data`: the generator snapshot and the validator;
  - `test_detection`: golden values, rejected segments, no alerts on noise;
  - `test_investigation`: the evidence pack and the locked-down Claude Code command;
  - `test_quality`: each check on good and bad fixtures;
  - `test_actions`: playbook, compliance flag and duplicate suppression;
  - `test_pipeline`: every scenario with a scripted model, plus replays of recorded live runs.
- **Live:** `pytest -m live --live` grades real Claude output in code against the golden file.

## Two ways to call Claude

| Backend | Needs | Cost |
|---|---|---|
| `--backend claude-code` | Claude Code signed in on this machine (`claude auth status`) | nothing extra on a claude.ai plan; counts against its usage limits |
| `--backend api` (default) | `ANTHROPIC_API_KEY` in your shell, never in a file | billed per token; not run live in this repo |

The Claude Code backend ([claude_code.py](../src/anomaly_agent/investigation/claude_code.py)) runs `claude -p` once per incident with the same prompt, evidence pack and JSON schema as the API backend.
- Claude gets exactly one allowed command, `python -m anomaly_agent.cli tool <name> '<json>'`, which runs the same 4 read-only tools.
- Every other Claude Code tool, MCP server and slash command is switched off.
- The API key is removed from its environment, so it always uses the claude.ai login.
- Each tool call is written to a trace file, so the deterministic checks see exactly what Claude saw.
- The default model is Sonnet (`models.claude_code` in [config/settings.yaml](../config/settings.yaml)); pass `--model opus` to change it.

## Recordings (cassettes)

`--record` saves every Claude result to `tests/cassettes/`; `--offline` replays it with no calls. The recordings hold only model output, tool results and token counts, never credentials.
