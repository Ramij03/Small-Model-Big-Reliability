# Small Model, Big Reliability

Full project rules: [SPEC.md](../../SPEC.md). This PRD says what must be true for success. Where the two differ, "Agreed changes to the spec" below wins.

## Problem
Rami needs portfolio proof of building AI agents, beyond the RAG applications already built, on a budget of $0. Small open models are free to run, but are expected to be unreliable as agents. Without a way around this, the portfolio shows no agent work, no agent evaluation and no evidence of engineering under a tight budget.

## Evidence
- The builder has RAG projects and no agent project, and the budget for this one is $0.
- Small models being unreliable as agents: Assumption — needs validation via the baseline run (milestone 3).
- Hiring managers valuing this kind of project: Assumption — needs validation via feedback from 3 to 5 AI engineers or hiring managers once the baseline result exists.

## Users
- **Primary**: Hiring managers and interviewers for AI Engineer and Forward Deployed Engineer roles, deciding in a few minutes whether Rami can build, measure and explain an agent.
- **Secondary**: Rami, who must be able to explain every design decision.
- **Not for**: Real stores or real customers. The support store is invented, and this is not a product.

## Hypothesis
We believe **improving only the system around a small open model** will **make it a reliable support agent at no cost** for **a portfolio aimed at AI engineering roles**.
We'll know we're right when **the small model with the full system has a success rate no more than 10 percentage points below a much larger model without it, on the same tasks**.

A "no" or "can't tell" is a valid result and gets published the same way.

## Success Metrics

| Metric | Target | How measured |
|---|---|---|
| Gap to the large model (primary) | At most 10 points; report yes, no or can't tell | Success rates on the same tasks, with a confidence interval on the gap |
| Improvement over the baseline | TBD — reported, not targeted | Full system compared with layer 0 |
| Tasks passed 5 out of 5 times | Reported for milestones 3 and 4 only | 5 fresh runs per task. The full benchmark tries each task once |
| False "done" claims | TBD — needs validation via baseline run | Claims in `finish` compared with the action log |
| Policy violations and forbidden writes | TBD — needs validation via baseline run | Action log compared with the task definition |
| Wrong escalations | TBD — needs validation via baseline run | Escalations compared with the task definition |
| Results by language and task type | Reported, no target | Same runs, split by group |
| Money spent | $0 | No paid service or card required |
| Reproducible | One command runs a small version | Tried from a fresh clone |

The 10-point margin is fixed before any run and is not changed after seeing results.

**Yes** means the whole confidence interval of the gap is within 10 points. **No** means the whole interval is beyond 10 points. Anything else is **can't tell**.

## Scope
**MVP** — Milestones 1 to 3: a working store, 20 graded tasks, and a measured baseline for the small model. This shows whether there is a problem worth fixing.

**Full project** — Adds the seven reliability layers one at a time, the full benchmark, a public replay demo and the write-up.

**Out of scope**
- Fine-tuning, LoRA or any change to model weights — a separate later project.
- RAG — already shown in other projects.
- Paid services, paid fallbacks or anything needing a card — the budget is $0.
- Agent frameworks — every step must be visible and explainable.
- An LLM playing the customer — scripted replies are cheaper and make failures clearer.
- An LLM as grader — grading is done by code.
- Real customer data, or anything from a past employer.
- Live runs in the demo — optional, and only with a strict daily limit.

## Agreed changes to the spec
Items 1 to 4 were proposed by Claude on 2026-12-24. Rami raised no objection; confirm on reading this PRD. Items 5 to 7 were approved by Rami on 2026-12-24.

1. "Match" means at most 10 points below the large model, and "can't tell" is an allowed answer.
2. The large-model result goes in its own table, with differences in setup stated. It does not share a table with the pinned small-model runs.
3. Layers and the ablation run on `dev` tasks only. `holdout` is used once, at the end, for layer 0, the full system and the large model.
4. This project replaces Disagreement Mapper in this folder. The old files are archived beside it.
5. The small model is **Qwen3.5 9B**, replacing Qwen3 8B. It is newer, Apache 2.0, and has the strongest published tool-use scores found at its size. Those scores come from its maker.
6. The large model is **gpt-oss-120b** on Groq. It is open and about 13 times larger by name. It is from 2025, so the write-up says "this large model", never "the best large model".
7. The store's customers, products and orders come from the tau2-bench retail data (MIT, synthetic). The policy, tools and tasks are our own.
8. The full benchmark has **200 tasks**, not 50, for a smaller margin of error. Decided by Rami on 2026-12-25, after the first baseline result. The split between `dev` and `holdout`, and the number of repeats, are set when milestone 5 is planned.
9. New customer messages come from published datasets where possible, not from Claude. Asked for by Rami on 2026-12-25. Candidates to check in milestone 5: the tau2-bench retail tasks and Bitext's customer support dataset, both in English. No Arabic or Arabizi support dataset was found in a first search.
10. Layer 7 checks handovers instead of adding more, because the policy puts a refusal first. Approved by Rami on 2026-12-25.
11. Layer 2 is not built, because none of the 491 baseline tool calls had broken JSON. Approved by Rami on 2026-12-25.
12. The large model is **Nemotron 3 Ultra** (561B parameters, open) on NVIDIA's free API, replacing gpt-oss-120b in item 6. It was changed before any large-model result existed. Approved by Rami on 2026-12-25.
13. Nemotron 3 Ultra runs through Vercel's AI Gateway instead of NVIDIA's API, paid from Vercel's free monthly credit. Vercel asks for a payment card before it gives the free credit, the one exception to the "no card" rule. The money spent stays $0.
14. 150 of the 200 tasks are hidden, each task is tried once, and 20% are in Arabic or Arabizi. There is no new ablation: milestone 4's numbers stay as the evidence for each layer. Approved by Rami on 2026-12-25.
15. A **live version** is added in `live/`: the same agent with real services, made of existing products only. It changes nothing in the benchmark, and the benchmark's scores do not describe it. Asked for by Rami on 2026-12-27.
16. A **check on made-up promises** is added to the live version and measured on 40 new tasks. The benchmark and its scores do not change. Approved by Rami on 2026-12-28.

Both models are fixed before any benchmark run and are not swapped after seeing results. Another model may be added as an extra comparison, and must be reported as one.

## Delivery Milestones
<!-- Business outcomes, not engineering tasks. /plan turns each into a plan. -->
<!-- Status: pending | in-progress | complete -->
<!-- Stop after each milestone, show Rami the result, wait for approval. -->

| # | Milestone | Outcome | Status | Plan |
|---|---|---|---|---|
| 1 | Store | The invented store, its policy and its actions work and can be tried without any model | complete | [plan](../plans/small-model-big-reliability-m1.plan.md) |
| 2 | Tasks and grader | 20 tasks, about 8 in Arabic or Arabizi reviewed by Rami, with a grader proven on known passes and failures | complete | [plan](../plans/small-model-big-reliability-m2.plan.md) |
| 3 | Baseline | A measured "before" number for the small model, with its most common failures | complete | [plan](../plans/small-model-big-reliability-m3.plan.md) |
| 4 | Reliability layers | Each of the seven layers has a stated target failure and a measured effect | complete | [plan](../plans/small-model-big-reliability-m4.plan.md) |
| 5 | Full benchmark | 200 tasks, ablation, large-model comparison and one holdout run answer the main question | complete | [plan](../plans/small-model-big-reliability-m5.plan.md) |
| 6 | Demo | Anyone can watch recorded runs of layer 0 beside the full system on a public page, at no cost | complete: https://ramij03.github.io/Small-Model-Big-Reliability/ | — |
| 7 | Write-up | A stranger can read the question, results, failures and limits, and reproduce a small run | complete | — |
| 8 | Live version | A person can chat with the agent on a WooCommerce shop's own page, orders and refunds live in that shop, a person approves each refund in the Chatwoot inbox, and every step can be read in Langfuse | complete | — |
| 9 | Made-up promises | The agent no longer tells customers things the store never said, measured on 40 new tasks | complete: 3 of 4 goals met, 4 more tasks failed with the check | [plan](../plans/made-up-promises.plan.md) |

After milestone 3: above 90% success, make the tasks harder. Below 10%, look for bugs before adding layers.

## Open Questions
- [x] Do free limits cover the large-model runs? Not Groq's: 100 requests a day would take a week. NVIDIA's free API allows up to 40 requests a minute for most models (both checked 2026-12-25).
- [x] Do Kaggle's free GPU limits cover the small-model runs? About 30 hours a week, so nearly. Not needed: the laptop is used, and Kaggle is the backup (checked 2026-12-25).
- [x] Does Nemotron 3 Ultra handle Arabic and Arabizi well enough to be a fair comparison? Yes. It passed all 30 such hidden tasks.
- [x] Does the small model run fast enough on the 16 GB laptop for daily work? About 30 seconds for each customer.
- [x] Is a 4-bit model still fair to call the "9B model" in the headline? Yes, and the README and the page say it is 4-bit.
- [x] Are 50 tasks enough? No. At a 70% score the margin is about 13 points with 50 tasks and 6 with 200, so Rami chose 200.
- [x] How are 200 tasks split and repeated? 50 for building, 150 hidden, one try each. Approved by Rami on 2026-12-25.

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Too few tasks to separate real gains from noise | High | High | Report intervals; allow "can't tell"; never claim small wins |
| Free limits change or are too low | High | High | Check official docs first; save every response; resumable runs; a hard request cap |
| Tuning leaks into the final test | Medium | High | Layers tuned on `dev` only; `holdout` run once |
| A grader bug produces false results | Medium | High | Test the grader on known passes and failures before trusting it |
| Arabic or Arabizi tasks are unnatural | Medium | High | Rami writes or reviews every one; none count until reviewed |
| The baseline is too good or too bad to be interesting; Qwen reports 79.1 on tau2-bench for the small model | High | Medium | The 90% and 10% rules after milestone 3 |
| Large-model comparison is unfair because of different setups | High | Medium | Separate table; list every difference |
| The project is too long to finish | Medium | High | Milestones 1 to 3 stand alone as a first result |
| Rami cannot explain part of the code | Medium | High | Simple code; every decision recorded with the rejected alternative |

---
*Status: all nine milestones are complete. The page is public.*
