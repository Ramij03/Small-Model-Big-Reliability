# Small Model, Big Reliability

**Can a small open AI model do a job as well as a model about 60 times its size, if you only improve the system around it?**

I built a customer support agent for an invented online store. A small model on my laptop runs it. I never retrained the model. I added checks, better tools and a plan around it, then tested it on 150 hidden customers against a far larger model.

**Answer: yes, on these tasks.** With the layers, the small model came within 10 points of the large one, a limit I fixed before any test. It has one clear weak spot: Arabizi.

**A passed task was not always a good answer.** Reading the passed runs, I found the agent telling customers things the store never said, such as "3-5 business days". I built a fix and measured it on 40 new tasks: refund chats with a made-up time fell from 24 of 32 to 1. It also cost something: [4 customers got no last message](#fixing-the-made-up-promises).

[**Watch the fight**](https://ramij03.github.io/Small-Model-Big-Reliability/): an interactive page where you can replay all 150 customers and read the 40 chats about made-up promises.

![The project page: a tiny blue boxer facing a giant red one, drawn to scale](docs/poster.jpg)

## Results

150 hidden tasks, each tried once. I tuned nothing on them and ran them once, at the end.

**The small model, Qwen3.5 9B, on a 16 GB laptop**

| | Alone | With the layers |
|---|---|---|
| **Tasks passed** | **110 of 150 (73%)** | **144 of 150 (96%)** |
| 95% interval | 66% to 80% | 93% to 99% |
| Passed the customer to a human wrongly | 36 | 3 |
| Broke a store rule | 3 | 0 |
| Made a change it shouldn't have | 3 | 0 |
| Left the job undone | 3 | 4 |
| Left out a fact the customer asked for | 2 | 1 |
| Median time | 30 s | 31 s |
| Text the model read, median | 5,301 tokens | 8,909 tokens |

One run can have several problems, so these rows add up to more than the misses.

The layers added 23 points (95% interval 15 to 30). They fixed 36 tasks and broke 2. The price is 68% more text to read for each customer. This is where the gain comes from:

| Kind of task | Tasks | Alone | With the layers |
|---|---|---|---|
| Must say no | 37 | 12 | 36 |
| Trick attempt | 19 | 12 | 19 |
| Two jobs at once | 19 | 13 | 17 |
| Simple request | 34 | 32 | 33 |
| Details missing | 22 | 22 | 22 |
| Needs a human | 19 | 19 | 17 |

**The large model, Nemotron 3 Ultra 550B, without layers**

| | |
|---|---|
| **Tasks passed** | **149 of 150 (99%)** |
| 95% interval | 98% to 100% |
| Median time | 5 s |

The setups differ, so its table is separate. It ran on hosted servers through Vercel's AI Gateway, with its own settings. The small model ran as a 4-bit file on a laptop. Tasks, rules, tools and grader were the same.

**The gap is 3 points (95% interval 0 to 7).** The whole interval is inside 10 points, so by the rule set in advance the answer is yes. The interval comes from resampling the tasks, which can be too narrow when scores are near 100%. A second method, Tango's score interval, gives 0 to 8 points and the same answer. Before the run I predicted 87% for the small model with layers, 90% for the large one, and "can't tell" as the most likely answer. I was wrong on all three.

**How the test was kept fair**

- The 10-point rule is in the first commit, before the agent existed.
- No hidden task was run before the final test. The practice tasks are separate.
- All three runs used the same code, tasks and grader. The program refuses to compare two models otherwise.
- The grader is code that reads the store's records. No AI judges another AI.
- In the final test, no run was dropped or repeated. Requests that the large model's host lost or was too busy for were sent again, which can only help the large model. All 300 conversations of the small model are in `results/`. For the large model only the scores are published.

These commands print the numbers again. They need no model:

```bash
uv run python -m bench compare holdout-large holdout-all    # the answer, saved in results/holdout-answer.md
uv run python -m bench compare holdout-none holdout-all     # what the layers added, saved in results/holdout-layers.md
uv run python -m bench report holdout-all                   # also: holdout-none, holdout-large
uv run pytest tests/test_readme.py                          # checks this README against the saved runs
```

## What failed

- **Arabizi.** All 6 misses with the layers were in Arabizi, which is Arabic typed with Latin letters and numbers. The small model passed 8 of 14 there and 136 of 136 in English and Arabic. The large model passed all 14. In "bade raj3o w estarje3 masare" (I want to return it and get my money back) it saw a change of address. The layers then followed the wrong plan carefully. They fix how the model behaves, not what it understands.
- **Made-up promises.** All three versions often told the customer that a refund takes a few days. The store has no such rule. The small model did it in 26 of 43 refund runs alone and 21 of 40 with layers, the large model in 19 of 42, counted from its saved answers, which are not published. The grader checks actions and amounts, not every sentence, so these runs still count as passed. I found this by reading passed runs after the test. [The fix](#fixing-the-made-up-promises) came later and is measured on new tasks.
- **Two tasks got worse.** The model alone passed `human-10` and `over-limit-12`, and failed them with the layers.

## Fixing the made-up promises

The live version has a fix in two parts:

1. **The prompt** lists what the store never said, such as when the money arrives, and tells the model to say that it does not know.
2. **A check in code** reads every message in English and Arabic. If it finds such a promise, the message is not sent and the model writes it again. After two such messages the agent stops and a person takes over. The code never edits a message.

I measured it on 40 new tasks, 32 refunds and 8 requests for a person, once with the fix and once without. I committed the goals before the first run. [Read all 40 chats on the page](https://ramij03.github.io/Small-Model-Big-Reliability/#promises), with the made-up words marked.

| | Without the fix | With the fix | Goal | Met? |
|---|---|---|---|---|
| Refund chats with a made-up time | 24 of 32 | 1 of 32 | at most 2 | yes |
| Chats with any made-up promise | 35 of 40 | 2 of 40 | at most 4 | yes |
| Tasks passed | 39 of 40 | 35 of 40 | at most 1 fewer | **no** |
| Median time | 37 s | 39 s | at most 10 s more | yes |
| Customer got no last message | 0 | 4 | | |
| Passed, with no made-up promise | 4 of 40 | 33 of 40 | counted afterwards | |

**Did the fix make things worse?** In one way. The grader checks actions and facts, not promises, so a chat with a made-up "3-5 business days" still counts as passed. The last row counts only chats that passed and held no such promise: 4 without the fix, 33 with it. I counted it after I knew the result, so it is not a goal, and the missed goal stays missed.

**Why one goal was missed.** The check stopped a message in 26 of the 40 chats. In 22 of them the model then wrote one without the promise. In the other 4 it promised again and the agent stopped. The refund was made, but nobody told the customer. In the live version a person gets a note to write to them. A better ending needs new tasks to measure, so it is in [LATER.md](LATER.md) and not in these numbers.

**What each part did.** The first draft of each message shows the prompt alone, before the check stepped in:

| Chats with a promise about, of 40 | Without the fix | First draft, new prompt | What customers read |
|---|---|---|---|
| How soon | 29 | 6 | 1 |
| Which card or account | 30 | 13 | 2 |
| An email or a call | 4 | 20 | 0 |
| **Any of these** | 35 | 28 | 2 |

The prompt alone was not enough. It removed most made-up times, but promises of an email went up, maybe because the prompt names them. The check caught those. I made this table after I knew the result, so it is an explanation, not a second test.

**How far to trust these numbers**

- **An AI counted.** Claude, which also wrote the fix, marked all 76 messages in mixed order with the version hidden. The wording often gives the version away, so the test is only partly blind. The 26 stopped first drafts were marked later, with the version known. Every mark quotes the exact words, in [`promises-marks.json`](results/promises-marks.json) and [`promises-first-drafts.json`](results/promises-first-drafts.json).
- **Silence hides promises.** Counting only customers who got a last message, 2 of the 36 read a promise, and 1 of 28 refund customers read a made-up time.
- **The check knows wordings, not meaning.** Two Arabic messages got through with "to the original payment method". It does not cover Arabizi, and these tasks have none.
- **One message with the fix held another kind of invention:** it said in Arabic that the amount was "deducted". None did without the fix. The check does not look for these.
- **One task failed in both versions.** A customer wrote in Arabic that they want a refund because they changed their mind. The model took it as no longer wanting the refund.
- **Nine runs were repeated.** My laptop's memory limit cut them off, and they started again from the beginning. After run 66 of 80 I lowered the limit, and no run was cut off after that.
- **It is a small test on the invented store,** with each task tried once. The fix has not been run in the live shop yet.

```bash
uv run python -m live.measure result    # prints the first table again, without a model
uv run pytest tests/test_readme.py      # checks both tables against the saved runs
```

## The layers

Measured one at a time on 14 practice tasks, 5 tries each. Each row adds one layer to the row above.

| Layer added | Passed, of 70 | Wrong handovers | What it did |
|---|---|---|---|
| none | 48 | 19 | |
| 1. Better tools and error messages | 60 | 6 | The big gain |
| 2. Valid JSON | not built | | None of the 491 tool calls in the baselines had broken JSON |
| 3. Checks before acting | 63 | 5 | No broken store rule in 350 runs with it |
| 4. Facts kept in code | 64 | 4 | No visible change |
| 5. Planning | 60 | 7 | No visible gain here, and about 10 seconds slower |
| 6. Self-check | 64 | 5 | Never stepped in here |
| 7. Handover check | 64 | 0 | Removed the last wrong handovers |

Gaps of about 6 points here can be chance. Layers 5, 6 and 7 were improved after this table and not measured one by one again. Two of the 420 practice runs with layers failed because Ollama could not read the model's tool call. They count as misses. The hidden test measured all layers together, so it doesn't show how much each one added. In the hidden test, layer 3 stopped 3 calls, layer 5 stopped 23 and layer 7 stopped 9.

## What this doesn't prove

- **The tasks may be too easy.** I kept only clearly worded messages, and the large model scored 99%. Harder tasks could open a bigger gap.
- **The hidden tasks are new, but not a new kind.** They were made the same way as the practice tasks. Real customers would be more varied.
- **The customers are scripts, not people.** Their first message and their answers, such as an email address, were prepared before the test. Every reply of the agent came from the model.
- **The layers hold this store's rules in code.** Another store needs its own rules written again. The large model only read the rules as text.
- Most of the gain is one habit fixed: passing customers to a human instead of telling them no.
- The large model had no layers. On harder tasks they might help it too.
- It is one invented store with short requests. Each task was tried once.
- 14 Arabizi and 16 Arabic tasks show a weak spot, not its exact size.

## How it works

```
customer message -> agent loop (bench/agent.py) -> model
                         |  asks for a tool
                         v
                    layers (bench/layers.py): allowed? asked for? needs a human?
                         |  yes                         |  no: the model gets the reason and tries again
                         v
                    store tools (store/tools.py) -> SQLite, a fresh copy for each run
                         |
                         v
                    grader (bench/grader.py): compares the store with the right answer. Code, not AI
```

The agent is plain Python without an agent framework. Every important choice, with the option I rejected, is in [DECISIONS.md](DECISIONS.md). The full rules are in [SPEC.md](SPEC.md).

## The live version

The test above runs on an invented store inside the code. To try the same agent and layers in a real setup, I connected them to products that shops use. All of it runs on my laptop, except Langfuse.

| Part | Product |
|---|---|
| The shop | [WooCommerce](https://woocommerce.com), reached through WordPress's official [MCP server](https://github.com/WordPress/mcp-adapter) |
| The chat box and the support inbox | [Chatwoot](https://github.com/chatwoot/chatwoot) |
| A recording of every step | [Langfuse](https://github.com/langfuse/langfuse) |

The agent looks up orders and changes addresses in the shop. It cannot refund by itself: a person approves each refund in the inbox. If the agent fails or is switched off, the chat goes to a person.

**Only the model writes to customers.** There is no greeting and no prepared reply, not even when something fails: then the customer gets nothing, and a private note asks a person to write. Notes to the people at the shop are fixed text.

**What happened when I tried it.** On 28 December 2026 the small model answered three test customers on my laptop:

| Request | Result |
|---|---|
| Change the address of an order | The model asked for the email and the new address, and the shop saved it |
| Refund, order #318 | I approved it in the inbox, the shop recorded it, and the model told the customer |
| Refund, order #304 | I denied it, nothing was refunded, and the model told the customer |

All 7 messages the customers got match what Langfuse recorded from the model.

**What it doesn't show.** The scores above belong to the test, and nobody has measured the live version. Three chats show that the parts work together, not how often the model is right. In one of them it told the customer to expect an email, which nobody sends. The [fix for such promises](#fixing-the-made-up-promises) came after these chats. In an earlier chat it said that the shop may ask for photos, which nobody had said. Before this, I tried the connections with prepared replies in place of the model, and three real chats were cut off by the memory limit I set for my laptop. The orders are made up, and no payment company is connected, so no money moves.

How to set it up: [live/README.md](live/README.md).

## Models, data and tools

| | What it is | How popular |
|---|---|---|
| [Qwen3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) | The small model, by Alibaba's Qwen team. Open, Apache 2.0 | 82 million downloads |
| [Nemotron 3 Ultra](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Ultra-550B-A55B-BF16) | The large model, by NVIDIA. Open weights. 550 billion parameters by name, 560 in the published files, 55 active at a time | 5 million downloads |
| [tau2-bench](https://github.com/sierra-research/tau2-bench) | A test for customer service agents, by Sierra. Gave the store's 500 customers and 1,000 orders | 2,700 GitHub stars |
| [Bitext](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset) | 26,872 customer service messages, partly machine-made. Gave the wording of 128 of the 200 tasks | 136,000 downloads |
| [AgentDojo](https://github.com/ethz-spylab/agentdojo) | A security test for agents, by ETH Zurich. Gave the wording of the hidden attacks | 1,200 GitHub stars |
| [Ollama](https://github.com/ollama/ollama) | Runs the small model on the laptop | 191,000 GitHub stars |
| [Docker](https://github.com/moby/moby) | Runs the page, the tests and the agent the same way on any computer | 73,000 GitHub stars |
| [uv](https://github.com/astral-sh/uv) | Installs Python and the packages in exact versions | 94,000 GitHub stars |

Hugging Face downloads (all time) and GitHub stars, read on 2026-12-26. Nemotron's number adds its two published formats, BF16 and NVFP4. The other 72 tasks were drafted by an AI. I reviewed and approved all 40 in Arabic and Arabizi. Of the 40 tasks for the check on promises, 32 use other Bitext messages, and 8 in Arabic were drafted by an AI and approved by me.

These are not tau2-bench scores: the rules, tools and tasks are my own. All customers and orders are invented. Sources, licences and changes are in [data/README.md](data/README.md). Bitext sentences, also where they appear in `tasks/`, `results/` and `docs/data.js`, stay under their own licence, CDLA-Sharing 1.0.

## Run it yourself

**With Docker.** The page and the tests need no model and no key:

```bash
docker compose up page             # then open http://localhost:8080
docker compose run --rm tests
```

To let the small model serve one customer, install [Ollama](https://ollama.com) and start it (7.6 GB download, 16 GB of memory). The model runs outside Docker, because on a Mac a container cannot use the graphics chip. On Linux, start Ollama with `OLLAMA_HOST=0.0.0.0` so that the container can reach it, and keep its port closed to the outside.

```bash
ollama create qwen3.5-9b-16k -f Modelfile
docker compose run --rm agent --out out run quick --task refund-day-30 --trials 1 --layers 1,3,4,5,6,7
```

**Without Docker,** install [uv](https://docs.astral.sh/uv/):

```bash
uv run pytest -q
uv run --env-file .env.example python -m bench --out out run quick --task refund-day-30 --trials 1 --layers 1,3,4,5,6,7
uv run python -m docs.build        # makes the page's data again from the saved runs
```

To repeat the large model's run, see the notes in `.env.example`. Its scores are in `results/holdout-large`, without its answers.
