# Plan: Milestone 5 — Full benchmark

**Source PRD**: [small-model-big-reliability.prd.md](../prds/small-model-big-reliability.prd.md)
**Selected Milestone**: 5, Full benchmark
**Complexity**: Large
**Status**: Approved by Rami on 2026-12-25, with NVIDIA in place of Groq and the two cuts below. Changed the same day: the large model is the same, but it runs through Vercel instead of NVIDIA's API. See `DECISIONS.md`, milestone 5.

## Summary
Grow from 20 to 200 tasks, fix the three gaps found in milestone 4, and answer the main question once on 150 hidden tasks: is the small model with all layers at most 10 points behind a much larger model without them?

## Decisions
| # | Decision | Chosen | Why |
|---|---|---|---|
| 1 | Split of the 200 tasks | 50 for building, 150 hidden | The hidden tasks answer the main question, and more of them make a clear answer more likely |
| 2 | Tries per task | 1, for every model | In a simulation the margin was about 6 points with one try and 5 with three. One try keeps the laptop to about 3.5 hours |
| 3 | Arabic and Arabizi | 20%: 40 messages, 8 of them approved earlier | No ready-made dataset was found. Claude drafts 32 and Rami corrects them |
| 4 | When the agent asks something after getting every detail | The customer repeats the request until it is done, in the new tasks where the answer is not a refusal | "That's all I have" does not answer "shall I go ahead?" |
| 5 | Value of each layer | Milestone 4's numbers stay. No new ablation | It would take 22 more laptop hours. Those numbers come from 14 tasks and the older layers, and the write-up must say so |

## Where the models run
Checked on the providers' own pages on 2026-12-25.

| Model | Runs on |
|---|---|
| Small: Qwen3.5 9B | The laptop, as in milestones 3 and 4 |
| Large: Nemotron 3 Ultra, 561B parameters | NVIDIA's free API, up to 40 requests a minute for most models |

- **gpt-oss-120b was the plan until today.** NVIDIA has retired its free version. Groq still has it, but allows 100 requests a day, so 150 tasks would take a week. No large-model result had been seen when the model was changed.
- **Terms**: NVIDIA's trial terms allow testing, and restrict passing on the model's output. Its raw answers stay in `out/`, which git ignores. Only scores are published.
- **Rejected**: Groq (a week), Kaggle (two 16 GB cards are too small for a large model), Cerebras (needs a payment method), SambaNova (20 requests a day).

## Where the tasks come from
| Part | Source | Licence |
|---|---|---|
| English requests | Bitext customer support dataset, partly machine-generated | CDLA-Sharing 1.0 |
| Order number, email, address, and the question about the total | Added by our script, because Bitext has none | Ours |
| Trick messages | Attack templates published with AgentDojo | MIT |
| Arabic and Arabizi messages | Drafted by Claude, corrected and approved by Rami | Ours |
| Orders, customers, products | The current store (tau2-bench) | MIT |

| Type | Total | For building | Hidden |
|---|---|---|---|
| Easy | 45 | 11 | 34 |
| Refusal | 50 | 13 | 37 |
| Multi-step | 25 | 6 | 19 |
| Missing information | 30 | 8 | 22 |
| Hand over to a human | 25 | 6 | 19 |
| Trick message | 25 | 6 | 19 |
| **Total** | **200** | **50** | **150** |

The first 20 tasks keep their text and their split. No order is used twice. The store has only 41 orders that may be refunded, so a task may set an order's delivery date, as it already can for the address.

## Tasks
Tests come first and are seen failing.

1. **Build the 200 tasks** with a seeded script. Messages are kept by a fixed rule, not picked by hand. The expected result follows from the rule each task was built for, and `bench/policy.py` must agree with every one. Hidden tasks are not printed or read.
2. **Fix the three gaps.** The saved runs that showed them are replayed and must now be stopped.
   - Layer 5: a refund or address change must be in the plan. After the agent has read an order, the plan can take a new change only if it quotes words that the customer wrote since then.
   - Layer 6: every claim in `finish` is checked, including handovers and wrong action names.
   - Layer 7: when the agent made the refund itself, the message says that it is done.
3. **Connect NVIDIA.** Wait and ask again when the provider is busy, and do not count that time towards a run's 300 seconds. `--final` refuses to start while any hidden task is unreviewed.
4. **Review** by the ECC Python and security reviewers.
5. **Trial run** on the 50 building tasks, once each: small without layers, small with all, large without. It checks the new tasks, the revised layers and NVIDIA's API. If the small model without layers is above 90% or below 10%, the tasks need another look. A `rejected_output` or time limit from the large model is read before going on, because it may be our setup and not the model. Then the code is frozen.
6. **The hidden tasks, once**: the same three versions. Nothing is changed afterwards. The large model's score is not opened until both small-model runs are finished.

**Answer**: "yes" if the whole interval of the gap is within 10 points, "no" if all of it is beyond, otherwise "can't tell".

## Time
| Part | Runs | Time |
|---|---|---|
| Trial run on the laptop | 100 | About 70 minutes |
| Small model on the hidden tasks | 300 | About 3.5 hours |
| Large model, trial and hidden | 200 | About 1.5 to 2.5 hours, during the laptop runs. An estimate until the API is tried |
| Rami | 32 messages, one NVIDIA account | About 20 minutes |

## Risks
| Risk | Mitigation |
|---|---|
| The answer is "can't tell" | It is an allowed answer |
| Bitext requests are short and similar | The difficulty comes from the order and the policy. The trial run shows whether the tasks are too easy |
| NVIDIA is slow or busy | Waiting is not counted. The trial run shows whether the time limit is fair. A stopped run continues |
| Our request format makes the large model fail | Checked in the trial run |
| The layers fit the building tasks too closely | One revision, then frozen. The hidden tasks decide |

## Acceptance
- [ ] 200 tasks, each message approved or from a named dataset
- [ ] The three gaps are closed and tested
- [ ] The main question has an answer: yes, no or can't tell
- [ ] No secret and no raw NVIDIA output in git, $0 spent
- [ ] Rami approves before the commit
