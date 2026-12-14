# Research notes

The sources behind the design, and what each one supports. The [README](../README.md#4-evidence) lists the key points.

## Detection

| Finding | Used for | Source |
|---|---|---|
| A z-score built from a 14-day mean and the SD of single days needs a shift of about 2 / √(1/14 + 1/28) ≈ 6.1 standard errors to reach \|z\| ≥ 2. | Testing the window difference with its own standard error | Standard error of a difference of means |
| Attribute control charts get very narrow limits at high volume and raise false alarms. Laney's P′ chart widens them with an overdispersion factor. | φ in the rate test | [Minitab: overdispersion and underdispersion](https://support.minitab.com/minitab/21/help-and-how-to/quality-and-process-improvement/control-charts/supporting-topics/understanding-attributes-control-charts/overdispersion-and-underdispersion/) |
| Performance indicators are usually overdispersed. Estimate the factor from the spread of standardised values. | How φ is estimated | Spiegelhalter, [*Handling over-dispersion of performance indicators*](https://pmc.ncbi.nlm.nih.gov/articles/PMC1744077/), Quality & Safety in Health Care, 2005 |
| Alerting on many metrics needs false-discovery control and a minimum practical change. | Benjamini–Hochberg (q = 0.05) plus the minimum-change floor | [Microsoft ExP: alerting](https://www.microsoft.com/en-us/research/articles/alerting-in-microsofts-experimentation-platform-exp/); Benjamini & Hochberg, [*Controlling the false discovery rate*](https://doi.org/10.1111/j.2517-6161.1995.tb02031.x), JRSS B, 1995 |
| CUSUM and EWMA charts detect small, lasting shifts; CUSUM uses k ≈ 0.5 and h ≈ 4–5. | CUSUM (k = 0.5, h = 4) for "sustained"; EWMA as baseline D in H1 | NIST/SEMATECH handbook: [CUSUM](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc323.htm), [EWMA](https://www.itl.nist.gov/div898/handbook/pmc/section3/pmc324.htm) |
| Seasonal decomposition plus a robust (median/MAD) residual test is a common "dynamic threshold" detector. | Baseline C in H1 | Hochenbaum et al., [*Automatic anomaly detection in the cloud via statistical learning*](https://arxiv.org/abs/1704.07706) (Twitter S-H-ESD), 2017 |

## Explanation

| Finding | Used for | Source |
|---|---|---|
| Roughly 70% of outages are due to changes in a live system. | Matching each incident to the change log (`events.yaml`) | Google, [*Site Reliability Engineering*, Introduction](https://sre.google/sre-book/introduction/) |
| A difference between two rates splits into a rate effect and a mix effect. | Breakdown: rate vs mix per channel and product | Kitagawa, [*Components of a difference between two rates*](https://doi.org/10.1080/01621459.1955.10501299), JASA, 1955 |
| A product of factors (attachment = quote rate × conversion) splits exactly with log-mean weights. | Funnel split, in points | Ang, [*The LMDI approach to decomposition analysis: a practical guide*](https://doi.org/10.1016/j.enpol.2003.10.010), Energy Policy, 2005 |
| A change in a total can be localised to the dimension values that explain it. | Channel localisation and the `breakdown` tool | [Adtributor](https://www.usenix.org/conference/nsdi14/technical-sessions/presentation/bhagwan) (NSDI 2014), [RiskLoc](https://arxiv.org/abs/2205.10004) (2022), [PSqueeze](https://arxiv.org/abs/2305.03331) (2023) |
| Production systems collect diagnostics with fixed code first, then use an LLM to rank and explain. | Evidence pack in code, Claude for judgement | [RCACopilot](https://arxiv.org/abs/2305.15778) (Microsoft, 2023); [Meta: AI for incident response](https://engineering.fb.com/2024/06/24/data-infrastructure/leveraging-ai-for-efficient-incident-response/) (2024) |
| Withholding low-confidence answers keeps trust; "not enough evidence" is a valid result. | `unexplained` driver, Low confidence, null likely reason | Meta (above) |
| A ReAct-style agent with tools is competitive for root-cause analysis. | The tool-using investigator | Roy et al., [*Exploring LLM-based agents for root cause analysis*](https://arxiv.org/abs/2403.04123), 2024 (preprint) |

## Agent design and evaluation

| Finding | Used for | Source |
|---|---|---|
| Start with the simplest workflow that works; use fixed code paths where possible. | Pipeline with one LLM step, no framework | Anthropic, [*Building effective agents*](https://www.anthropic.com/engineering/building-effective-agents) |
| A few well-described tools with clear parameters beat many overlapping ones. | 4 read-only tools with enums | Anthropic, [*Writing effective tools for agents*](https://www.anthropic.com/engineering/writing-tools-for-agents) |
| Grade what the agent produced, fix the criteria before running, and read the transcripts. | Golden set, code graders, decision log | Anthropic, [*Demystifying evals for AI agents*](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) |
| Alert on symptoms that matter to users; use causes for diagnosis. | Alert on funnel KPIs, explain with breakdowns and events | Google, [*Monitoring distributed systems*](https://sre.google/sre-book/monitoring-distributed-systems/) |

## Compliance

| Finding | Used for | Source |
|---|---|---|
| UK firms may not sell add-on insurance on an opt-out basis (pre-ticked boxes). | Compliance flag on `default_selection` | FCA [ICOBS 6A.2](https://handbook.fca.org.uk/handbook/ICOBS/6A/2.html) (from policy statement PS15/22) |
| EU consumer law does not allow consent to extra payments to be inferred from default options. Its scope for financial services depends on the product and the date, so Compliance must confirm. | Same flag; the task asks for a review, not a verdict | [Consumer Rights Directive 2011/83/EU, Art. 22](https://eur-lex.europa.eu/eli/dir/2011/83/oj) |

The flagged synthetic case (RideNow, Spain) is a pre-selected higher tier rather than an add-on. The rules above are comparable, not a direct match, which is why the playbook asks for a review.
