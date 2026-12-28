# Plan: Stop made-up promises

**Source PRD**: [small-model-big-reliability.prd.md](../prds/small-model-big-reliability.prd.md), a new milestone 9
**Complexity**: Medium
**Status**: Built and measured on 2026-12-28. Three goals met, one missed

## Summary
The agent tells customers things the store never said, most often that a refund takes "3-5 business days". Add a check that stops such a message before the customer gets it and makes the model write it again. Then measure it on new tasks that the agent has never seen.

## What the saved practice runs show
Counted by word patterns in `results/layers-all` and `results/trial-all`, without opening the hidden runs.

| | layers-all | trial-all |
|---|---|---|
| Refund runs | 34 | 18 |
| ... with a made-up time | 13 | 10 |
| ... with any made-up claim | 18 | 12 |
| Handover runs | 10 | 6 |
| ... with a made-up claim | 3 | 4 |

- Four kinds: when the money arrives, where it goes ("your original payment method"), an email or confirmation, and when a person will write ("shortly").
- No run had such a claim only outside the last message, the one sent with `finish`. One check there covers these cases.

## Decisions
| # | Decision | Chosen | Why |
|---|---|---|---|
| 1 | Where the check lives | `live/`, not `bench/` | The published scores are tied to the exact files in `bench/`. They stay as they are |
| 2 | How it works | The instruction for the last message says what the store does not know, and code looks for the four kinds of claim | An instruction alone cannot guarantee anything. Code alone would cost a second try each time |
| 3 | When the model writes a claim | It is told which words to drop and writes again. After two refusals the chat goes to a person and the customer gets nothing | Only the model writes to customers, so code never edits the message |
| 4 | What counts as true | Text from the policy and the shop, such as the 30 days and the days since delivery | A refusal must still be able to say "delivered 48 days ago" |
| 5 | How the result is counted | Not by the check itself. Claude reads all final messages in mixed order, without seeing which version wrote them, and marks the claims. The marks are published | A check that counts its own mistakes would miss the same ones twice |

*Rejected:* a second model call that judges every message. It is slower, and nobody has measured how well the small model judges. It comes back if the new tasks show many claims of other kinds.

## Files
| File | Action | Why |
|---|---|---|
| `live/promises.py` | CREATE | The check, and the layers with it |
| `live/chat.py` | UPDATE | The live agent uses it, also for replies without `finish` |
| `live/refunds.py` | UPDATE | The model is told that the answer comes in the chat and not by email |
| `live/measure.py` | CREATE | Runs tasks with and without the check, through the existing benchmark code |
| `tasks/promises.toml` | CREATE | 40 new tasks |
| `tests/test_promises.py`, `tests/test_live.py` | CREATE / UPDATE | |
| `results/promises-*`, `README.md`, `DECISIONS.md`, `LATER.md`, the PRD | CREATE / UPDATE | The result, whatever it is |

`bench/`, `store/`, the 200 tasks and the saved results do not change. `docs/` did not change for the measurement. Afterwards, at Rami's request, the page got a section with the results.

## Tasks
Tests come first and are seen failing.

1. **The check.** It must stop every claim found in the saved practice runs, and let through the refusals and address changes that hold none. This needs no model.
2. **Connect it** to the live agent and to `live/measure.py`.
3. **40 new tasks:** 24 refunds and 8 requests for a human from unused Bitext messages, and 8 Arabic refunds that Claude drafts and **Rami corrects or approves**.
4. **Fix the goal in `DECISIONS.md`** before any new task is run.
5. **Practice run:** the 50 practice tasks once with the check. One correction round is allowed, on these tasks only.
6. **The measurement:** the 40 new tasks once without the check and once with it. No changes after that.
7. **Try the live code** with the real model and the invented shop from the tests: one refund and one address change.
8. **Code review**, all tests, README, then Rami's yes before the commit and push.

## The goal, fixed before the measurement
| | Goal |
|---|---|
| Refund runs with a made-up time, of 32 | At most 2 with the check |
| Runs with any made-up claim, of 40 | At most 4 with the check |
| Tasks passed | At most 1 fewer than without the check |
| Median time for a customer | At most 10 seconds longer |

A missed goal is published as missed.

## Time and memory
- One and a half to one and three quarter hours of model time: 130 to 154 tasks at about 40 seconds each.
- Only the model runs, without Docker, under the 20% memory limit. On 28 December the model server kept memory after each answer, so it is unloaded between tasks.

## Risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| The patterns miss a new wording, or Arabizi | High | The published count is made by reading, so misses show up in the result |
| The check stops a true sentence | Medium | Tested on all saved practice messages first |
| The model repeats the claim and the chat goes to a person | Medium | Counted as a failed task |
| Other inventions, such as "we may ask for photos" | Medium | Only the instruction covers them. Counted and reported |

## Acceptance
- [x] The 40 tasks were run once for each version, after the goal was written down
- [x] The README shows the result, also if the goal was missed
- [x] The published benchmark files are unchanged
- [x] All tests pass here and on GitHub
