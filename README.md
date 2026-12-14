# Proactive anomaly agent

[![tests](https://github.com/alirezaalv/proactive-anomaly-agent/actions/workflows/test.yml/badge.svg)](https://github.com/alirezaalv/proactive-anomaly-agent/actions/workflows/test.yml)

An AI agent that watches a sales funnel. Every day it:
1. **detects** KPI changes against a baseline, with calibrated statistics;
2. **explains** the likely reason, with evidence;
3. **recommends** a fix or an improvement as tasks for the right team.

Code does all the maths. Claude reads the evidence and writes the explanation. Code checks every answer before anything is published.

```
data ─► validate ─► detect ─► evidence pack ─► Claude investigates ─► checks + reviewer ─► playbook ─► report + tasks
        (code)      (code)       (code)        (Claude + 4 tools)      (code + Claude)      (code)
```

All data is synthetic. "Shieldly" (an embedded-insurance provider) and its partners TravelCo, ShopNest, RideNow, PayFlex and StageTix are fictional. See a [sample report](docs/examples/report.md).

The project is written up as one decision story:

**[Problem](#1-problem) → [Constraints](#2-constraints) → [Hypotheses](#3-hypotheses) → [Evidence](#4-evidence) → [Options](#5-options) → [Trade-off](#6-trade-off) → [Decision](#7-decision) → [Experiment](#8-experiment)**

Then: [Quick start](#quick-start) · [Repo layout](#repo-layout) · [How it works](docs/how-it-works.md) · [Research notes](docs/research.md)

---

## 1. Problem

Partners show insurance offers in their checkout. Revenue depends on a funnel:

> **offers → quotes → purchases**, where **attachment rate = quote rate × conversion rate**

Common KPI monitoring has three gaps:

| Gap | Why it matters |
|---|---|
| A recent average is compared with a historical average and one standard deviation | It ignores weekday patterns and sample size. Small partners look alarming and real shifts in big partners hide. |
| Dozens of segment × metric checks run every day with no correction | Several false alerts per run are expected, so teams learn to ignore alerts. |
| An alert does not say when the change began, which funnel step moved, or why | An analyst spends hours slicing dashboards. An LLM summary that is not tied to queried numbers can't be trusted. |

## 2. Constraints

- **Synthetic, reproducible data only:** seed 42, end date 2026-11-02.
- **Numbers come from code, never from the model.**
- **No credentials in files, logs or outputs.**
- **Simple first:** one detection method, 4 read-only tools, one investigation per incident, no agent framework.
- **Honest reporting:** nothing counts as passing unless it ran. Results are shown as measured, failures included.
- **Scope:** heads-ups and role tasks. A chat analyst and Slack or Jira delivery are out of scope.

## 3. Hypotheses

Pass criteria were fixed before running.

| | If we… | …then |
|---|---|---|
| **H1** Detection | use a volume-aware test with an overdispersion factor, a weekday baseline and false-discovery control | we get fewer false alerts than standard detectors without missing real changes, and we can date each change |
| **H2** Explanation | give Claude a pre-computed evidence pack (funnel split, breakdowns, matched change events) | it finds the right reason more often than with tools alone |
| **H3** Safety | check every answer in code and add a reviewer that can only reject | wrong, overclaimed or uncited insights are not published |
| **H4** Action | map each reason to a fixed playbook | every published insight gets owned, testable tasks, and compliance risks are flagged |

## 4. Evidence

The key findings behind the design. The full list, with every source, is in [docs/research.md](docs/research.md).

- **A mean/SD z-score is mis-scaled for a window.** It divides a 14-day change by the spread of single days, so |z| ≥ 2 needs a shift of about 6 standard errors of the 14-vs-28-day difference (2 / √(1/14 + 1/28) ≈ 6.1). Small real changes are missed.
- **Rates need volume-aware tests with an overdispersion factor.** Binomial limits get very narrow at high volume, so big partners alert on tiny moves. Sources: [Minitab on Laney P′ charts](https://support.minitab.com/minitab/21/help-and-how-to/quality-and-process-improvement/control-charts/supporting-topics/understanding-attributes-control-charts/overdispersion-and-underdispersion/), Spiegelhalter, [*Handling over-dispersion of performance indicators*](https://pmc.ncbi.nlm.nih.gov/articles/PMC1744077/) (2005).
- **Many tests need false-discovery control plus a minimum meaningful change.** One run makes 56 tests. Source: [Microsoft ExP alerting](https://www.microsoft.com/en-us/research/articles/alerting-in-microsofts-experimentation-platform-exp/).
- **Most outages follow a change**, roughly 70% according to the [Google SRE book](https://sre.google/sre-book/introduction/). Matching a KPI change to a change log is therefore a strong first signal.
- **Production root-cause systems narrow candidates in code, then let an LLM rank and explain.** Meta withholds low-confidence answers. Sources: [RCACopilot](https://arxiv.org/abs/2305.15778), [Meta incident response](https://engineering.fb.com/2024/06/24/data-infrastructure/leveraging-ai-for-efficient-incident-response/).
- **Agents work best as simple workflows:** few tools, strict schemas, and evals that grade outcomes. Sources: Anthropic, [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) and [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents).

## 5. Options

| | Rules + dashboards | No-code workflow + LLM step | **Pipeline + LLM investigator** | One autonomous LLM agent | Managed agent platform or AIOps product |
|---|---|---|---|---|---|
| Numbers are correct | yes | partly (logic in nodes) | **yes (tested code)** | no (the model does arithmetic) | depends |
| Explanation is grounded | manual | weak | **yes (tool results logged)** | partly | partly |
| Testable offline | partly | hard | **yes (unit tests + replays)** | hard (paths vary) | hard |
| Cost per run | ~0 | low | **low (LLM only on flagged items)** | high (many turns) | medium–high or licence |
| Operating effort | low, but humans triage | low | **medium** | medium | low |
| Lock-in | low | high | **low** | medium | high |
| Auditability | medium | low | **high** | low | depends on vendor |

## 6. Trade-off

- **The pipeline + investigator** keeps the maths exact and testable, and uses Claude only for judgement. The cost is a small tool loop and a recorder that we own.
- **Rules + dashboards** are cheap but leave the "why" to people.
- **A no-code workflow** is quick to start, but its logic is hard to test and version.
- **One autonomous agent** is the most flexible, but it breaks "numbers only from code" and is hard to test.
- **A managed platform or AIOps product** means less to run, but offline tests are hard and you are tied to the vendor.

## 7. Decision

**The pipeline + LLM investigator.**
- **Code:** data, validation, detection, evidence, checks, playbook and reports.
- **Claude:** investigates each incident with 4 read-only tools. A second Claude call reviews the result and can only reject it.
- **Consequences:** we own the tool loop and the record/replay layer, and there is no UI; output is a report plus task files.

Two backends call Claude with the same prompts, tools and schema:
- **Claude Code** (`--backend claude-code`) on a claude.ai plan. There is no per-token bill; it uses the plan's usage limits. All live runs below used this backend with Claude Sonnet.
- **The Claude API** (`--backend api`) with Claude Opus. It is billed per token. It is covered by offline tests only and has **not** been run live in this repo.

## 8. Experiment

Every result below came from a real run and is shown as measured. Every change made because of a result is in [experiments/decision_log.md](experiments/decision_log.md).

### H1 Detection: not supported as stated ([results](experiments/results/h1.md))

Our detector against four standard ones:
- **A.** mean/SD z;
- **B.** plain z-test, with and without Benjamini–Hochberg;
- **C.** robust seasonal z;
- **D.** EWMA chart.

All five see the same segments, gates and windows. There were 200 noise-only runs and 100 runs with 6 injected changes. Reproduce with `python -m experiments.h1_detection` (offline, about 2 minutes).

| | Ours | A | B | B + BH | C | D |
|---|---|---|---|---|---|---|
| **With the minimum-change floor (as the agent runs)** | | | | | | |
| False alerts per noise run | 0 | 0 | 0 | 0 | 0 | 0 |
| Injected changes found | 600/600 | 600/600 | 600/600 | 600/600 | 600/600 | 600/600 |
| A −15% change found (of 100) | 92 | 84 | 94 | 92 | 94 | 94 |
| **Without the floor (the test alone)** | | | | | | |
| False alerts per noise run | 0.06 | 0 | 1.22 | 0.05 | 4.06 | 1.94 |
| A −10% change found (of 100) | 68 | 15 | 98 | 67 | 100 | 99 |

**What this shows:**
- **The gates and the minimum-change floor do most of the work.** With them, every method has zero false alerts and finds every injected change. Our test is about as sensitive as the standard tests, and better than mean/SD on small changes (92 vs 84 at −15%).
- **Without the floor**, the plain tests (B, C, D) are the most sensitive but raise 1–4 false alerts per run. Mean/SD never alerts, but misses most −10% changes. Ours and B + BH sit in between.
- **A fix this experiment found:** the first version raised 0.18 false alerts per run without the floor, mostly small volume moves. Its weekday SD comes from only 4 baseline days per weekday, but the p-value assumed it was exact. With a Student t p-value it is now 0.06, the same level as B + BH, and sensitivity is unchanged.
- **What only ours gives:** the start date of each change (median error 0 days, worst 1 day over 600 incidents) and channel localisation. The investigator and the change-log match both use them.

### H2 Explanation: no difference detected ([results](experiments/results/h2.md))

The same 6 incidents were run live, one run per arm, with Claude Sonnet via Claude Code. Reproduce with `python -m experiments.h2_explanation`.

| | With evidence pack | Tools only |
|---|---|---|
| Correct driver (pricing, placement…) | 6/6 | 6/6 |
| Published (all checks + reviewer) | 4/6 | 4/6 |
| Change event cited | 6/6 | 0/6 |
| Tool calls per incident | 2.2 | 3.8 |
| API-equivalent cost of the whole run | $0.36 | $0.40 |

- **Same accuracy in both arms.** Claude found the right driver every time even without the pack. With n = 1 per arm this shows no difference, not superiority.
- **What the pack added:** it cited the matching change event and needed fewer tool calls.
- **Next test:** harder cases, such as several changes on the same day.

**Latest recorded run, after all fixes** (n = 1; replay it with the offline command below):
- **5 of 6 insights published**, all with the correct driver.
- **The reviewer blocked TravelCo DE.** Claude claimed the drop was "larger than price elasticity implies", but −1.5 to −2.5 × 18% gives −27% to −45%, and −36.5% is inside that range.
- **Undocumented change:** Claude labelled it `unexplained` with Low confidence and no guessed reason. The playbook assigned a Data/Analytics task.

### H3 Safety: supported in all test cases

- **Offline tests:** each of 11 kinds of bad insight is blocked by the right check. They include wrong numbers, invented numbers or ranges, "caused by" claims, uncited sources, unsupported High confidence and a wrong driver.
- **The `wrong_numbers` scenario** is never published.
- **The live runs also found false alarms in my own checks** and two data problems. Each is fixed with a regression test; see the [decision log](experiments/decision_log.md).

### H4 Action: supported

- **Owned tasks:** every published insight gets tasks with role, action, success metric, guardrail metric, due date and recheck date. That was 6/6 in the scripted tests and 5/5 in the latest recording.
- **Fix or improve:** drops get "fix" tasks and rises get "improve" tasks.
- **Compliance:** the pre-selected-tier case is flagged for compliance review, with an explicit-choice action instead of a rollout.

---

## Quick start

Requires Python 3.11+.

```bash
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -q                                                            # offline tests, no API calls
.venv/bin/anomaly-agent run --scenario normal --backend claude-code --offline  # replay a recorded live run
```

Run it live:

```bash
.venv/bin/anomaly-agent run --scenario normal --backend claude-code   # your Claude Code login (plan usage limits)
.venv/bin/anomaly-agent run --scenario normal --backend api           # Claude API: ANTHROPIC_API_KEY in your shell
```

- **Scenarios:** `normal`, `no_anomaly`, `invalid_data`, `wrong_numbers`, `investigation_failure`, `review_off`, `undocumented_change`, `duplicate`.
- **Output:** written to `out/`:
  - `report.md`, the human-readable heads-up;
  - `tasks.jsonl`, the role tasks;
  - `run_report.json`, everything.

## Repo layout

The code folders follow the pipeline, in order.

```
src/anomaly_agent/
  pipeline.py        the whole flow in one function (start here)
  data/              1. generate synthetic data, validate it
  detection/         2. metrics, statistical tests, detector
  investigation/     3. evidence pack, tools, knowledge search, prompts, schema, Claude API and Claude Code backends
  quality/           4. deterministic checks, Claude reviewer
  actions/           5. playbook tasks, duplicate suppression, report writer
config/              settings.yaml (thresholds, models), playbook.yaml (driver → tasks)
knowledge_base/      docs/ (13 fictional business documents), events.yaml (the change log)
tests/               one file per stage, golden answers (golden/), recorded live runs (cassettes/)
experiments/         H1 and H2 scripts, baseline detectors, results/, decision_log.md
docs/                how-it-works.md, research.md, examples/report.md
```

## Security

- **API keys:** read only from your shell environment, never from files. See [.env.example](.env.example).
- **Recorded runs** (`tests/cassettes/`) hold model output, tool results and token counts only, never credentials.
- **Claude Code backend:** it can run exactly one command, the read-only tool CLI. Every other tool, MCP server and slash command is switched off.

## Limitations and next steps

- **Synthetic data:** the data and the change log are made up. Real use needs real feeds and a change log fed from release and pricing tools.
- **Small samples:** H2 is one run per arm on 6 incidents. It needs repeated runs (pass^k) and harder cases.
- **H1 thresholds:** each method uses its usual default; they were not tuned to a matched false-alert rate.
- **Not built yet:** a chat analyst that answers questions with the same tools, and delivery to Slack, Teams or Jira.

## License

[MIT](LICENSE)
