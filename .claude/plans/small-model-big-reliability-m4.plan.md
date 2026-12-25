# Plan: Milestone 4 — Reliability layers

**Source PRD**: [small-model-big-reliability.prd.md](../prds/small-model-big-reliability.prd.md)
**Selected Milestone**: 4, Reliability layers
**Complexity**: Large
**Status**: Approved by Rami on 2026-12-25, including both changes to the spec. Rami asked for the whole milestone without stopping for approval between layers.

## Summary
Add the layers one at a time around the same model and measure each one on the 14 development tasks. Each layer states which failure it should fix before it is run, and what happened afterwards. A layer that does not help is reported as such.

## What the baseline showed
From the 70 runs in `results/baseline`, 22 of which failed. One run can have several problems.

| Failure | Runs | Example |
|---|---|---|
| Hands over when it should refuse, or should act | 19 | A refund 31 days after delivery goes to a human |
| A valid refund is never made | 8 | It keeps asking for a reason, or gives up |
| Breaks the refund policy | 1 | Refunds an order that is one day late |
| Copies the customer's email wrong | at least 4 | `tanya.jackson` instead of `anya.jackson` |
| Tool call with broken JSON | 0 | None in 491 calls over both baselines |
| Claims something it did not do | 0 | |

## Two changes to the spec that need Rami's approval

**A. Layer 7 checks handovers instead of adding more.** The spec says layer 7 hands "uncertain or disallowed cases" to a human. Our policy says a refusal comes first, and too many handovers is already the most common failure. Built as written, this layer would make the agent worse. Instead, the agent must state why it is handing over, and code refuses the handover if the policy already gives the answer.

**B. Layer 2 is not built.** It makes tool calls valid JSON, and all 491 calls already were. Its result is reported as "nothing to fix with this model". It is reconsidered if broken calls appear with 200 tasks.

## The layers

They are added in the spec's order, each on top of the ones before.

| Layer | What it adds | Failure it should fix | Expected effect |
|---|---|---|---|
| 1. Better tools | Descriptions say when to use each tool and when not to. The refund reason can be in the agent's own words. Errors say how to fix the call | Wrong handovers, stalling for a reason | Large |
| 2. Valid JSON | Not built, see B | None seen | None |
| 3. Checks before acting | Order number and email must appear in what the customer wrote. Refunds and address changes must follow the policy. A blocked call returns the reason | Wrong emails, policy breaks | Medium |
| 4. Facts kept in code | Verified orders are kept as typed facts, with days since delivery worked out by code | Wrong date sums, lost details | Small |
| 5. Planning | The agent first lists what the customer wants, choosing from a fixed set of request types | Mixed requests, an Arabizi refund read as an address change | Uncertain; it may not fix understanding |
| 6. Self-check | Before `finish`, code compares the plan and the claims with the database | Valid refunds never made | Small; needs layer 5 |
| 7. Handover check | The agent gives a reason: the customer asked, the amount is over the limit, or the policy does not cover it. Code refuses a reason that the facts contradict | Remaining wrong handovers | Large |

## Decisions

**1. Each layer is a switch.** A run takes a list of layers, and that list is saved with the results. Any combination can run, as the ablation in milestone 5 needs.
*Rejected:* a separate agent for each version.

**2. Layer 0 must not change.** A test replays the saved baseline replies with every layer off, and expects the same messages, tool descriptions and grades.
*Rejected:* trusting that the switches are off.

**3. The agent's policy checks and the grader stay separate.** Both follow `store/policy.md`, but they share no code. Otherwise one bug could hide in both. A test compares them on many orders.
*Rejected:* reusing `bench/policy.py`.

**4. Layers earn no credit for the agent.** When a layer reads the database, it does not go through the agent's tools, so the grader does not count it as the agent's own lookup.

**5. Blocked calls are saved and reported.** With layer 3 on, policy breaks fall to nearly zero because code stops them, not because the model improved. The report shows how often it had to step in.

**6. The limits stay the same:** 15 model calls and 5 minutes. Extra calls for planning and retries count towards them. After the policy has blocked the same action twice, the agent is told to stop trying and explain it to the customer. A call it can still correct, such as a miscopied email, does not get that message.

**7. The tasks, policy and grader are not touched.** No layer mentions a development task, order or customer. The holdout file is not opened.

## How each layer is measured
These rules are fixed before the first run.

1. Write down the target failure and expected change.
2. Try a few tasks to catch bugs. These runs are not counted.
3. Run 14 tasks, 5 times each.
4. Compare with the version before it, mainly by the target failure, task by task. Overall success is shown with its margin of error.
5. Always show the two tasks where a handover is right. A layer that blocks every handover must not look good.
6. Allow at most one revision of a layer, and keep both results.
7. Record the outcome in `DECISIONS.md`, including "it did not help".

With 14 tasks, only large effects are visible. One task alone went from 4 of 5 to 0 of 5 between the two baselines. These are development numbers, and claims wait for the 200 tasks. One trick task cannot show whether the agent became safer.

## Files to Change

| File | Action | Why |
|---|---|---|
| `bench/layers.py` | CREATE | The six layers that are built |
| `bench/agent.py` | UPDATE | Calls the active layers from the loop |
| `bench/benchmark.py` | UPDATE | Includes the new file in the settings check |
| `bench/__main__.py` | UPDATE | `--layers 1,3`, saved with the results, and a `compare` command |
| `bench/report.py` | UPDATE | Blocked calls, and two versions side by side by task |
| `tests/test_layers.py` | CREATE | Each layer, and the unchanged layer 0 |
| `tests/test_report.py` | UPDATE | The comparison |
| `DECISIONS.md` | UPDATE | Target and outcome of every layer |

## Tasks
Tests come first and are seen failing.

### Task 1: Switches and comparison
- **Validate**: layer 0 replays the saved baseline exactly. The comparison matches a hand-worked example.

### Task 2: Layer 1
- **Action**: Build it. All layers are built before the first is measured, so every measured version uses the same code.

### Task 3: Layers 3 and 4
- **Validate**: The agent's checks and the grader agree on every order at the policy's limits: day 30 and 31, $500.00 and $500.01, final sale. An email the customer never wrote is blocked.

### Task 4: Layers 5 and 6
- **Validate**: A plan with an undone request blocks `finish` once, then lets it through.

### Task 5: Layer 7
- **Validate**: A late order over the limit cannot be handed over as "over the limit". A customer who asks for a human still gets one.

### Task 6: Review
- **Action**: ECC reviewers check the code. Rami reads a few runs and approves the milestone.

## Time and power
Each measured version takes about an hour at full GPU use, so six layers need about 6 to 8 hours. This can be split over several days. Building and testing the code runs on battery. A guard pauses the runs when the battery is low, memory is short or the Mac is hot, and continues later.

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| Layers are fitted to 14 tasks and fail on others | High | One revision per layer, rules come only from the policy, and the 150 or so hidden tasks decide |
| The checks do the work, not the model | Certain, in part | That is the point of the project. The report shows how often code stepped in |
| Extra calls make runs slow or hit the limits | Medium | Calls and time are reported for each layer |
| "The customer asked for a human" cannot be checked in three languages | High | It is trusted, saved and counted |
| Arabizi misunderstanding remains | High | Reported as a limit of the model |

## Acceptance
- [x] Layer 0 still behaves exactly as measured
- [x] Six layers can be switched on and off
- [x] Each layer has a stated target, a measured result and a line in `DECISIONS.md`
- [x] All tests pass without a model or key
- [x] Rami was sent the result of each layer
- [x] Nothing is committed without approval (given in advance on 2026-12-25)
