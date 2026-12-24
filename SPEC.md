# Small Model, Big Reliability

## What this project is

Take a small, free, open model (about 8B parameters) that is unreliable as an agent, and make it reliable by improving only the system around it. Measure how much each improvement adds.

**The model's weights never change. This is agent engineering, not fine-tuning.** Do not add fine-tuning, LoRA or RAG to this project.

**Main question:** can a small model with a good system around it match a much larger model without one?

Either answer is a valid result. Never adjust the tasks, grading or numbers to make the result look better.

**Purpose:** a portfolio project for AI Engineer and Forward Deployed Engineer jobs. Rami must be able to explain every design decision in an interview, so prefer simple code he can read over clever code.

## The agent

A customer support agent for an invented online store. Customers write in English, Arabic and Lebanese Arabizi. All data is synthetic. Never use real customer data, or any code, data or policies from a past employer.

Five business tools, backed by a real database:

| Tool | Type |
|---|---|
| `find_order` | read |
| `check_stock` | read |
| `change_address` | write |
| `refund_order` | write |
| `escalate_to_human` | write |

There is also one control action, `finish`, available in every layer. It takes a customer message and a list of the actions the agent claims it completed. Comparing those claims with the database log is how we detect false "done" claims without needing an LLM judge.

The store has a short written policy with real constraints, such as a refund window, an approval limit, no address change after shipping, and an identity check before any write.

## Models and API cost: the budget is $0

Never add a paid service, a credit card requirement or a paid fallback.

| Use | Option |
|---|---|
| Daily development | Ollama on the laptop, starting with Qwen3 8B, or a smaller model if RAM is limited |
| Official benchmark runs | The same open model on Kaggle's free GPUs, batched with vLLM |
| Large-model comparison | One larger open model on Groq's free plan, or a Gemini free-tier model |

Rules:

1. Put every provider behind one small client interface. Model, base URL and key come from environment variables.
2. Check each provider's current official docs for model names, limits and tool-calling support before writing code for it. Free tiers change often, so do not rely on memory.
3. For official results, pin one model, quantization, runtime version, temperature and context length across **all** layers. Never mix Ollama, Kaggle and API results in one table.
4. An 8B model in 16-bit may not fit on one 16 GB T4 with room for context. Test a 4-bit version or splitting across both GPUs first, and record the choice.
5. Estimate requests and tokens before any API run. Print the estimate, respect the daily limits, back off on rate-limit errors, and stop at a hard cap.
6. Save every model response to disk. Runs must be resumable, so an interrupted Kaggle session loses nothing.
7. Cache only to resume or replay. Repeated trials must be fresh generations.
8. Keep keys in `.env`, never in git. Provide `.env.example`.
9. Free API tiers may use prompts for training. Send synthetic data only.

## The layers

Each layer is a config switch, so any combination can run.

| Layer | Adds |
|---|---|
| 0 | Raw model, plain prompt, basic tool descriptions |
| 1 | Better tools: clear names, strict inputs, error messages that say how to fix the call |
| 2 | Constrained output, so tool calls are always valid JSON |
| 3 | Validation before execution, with limited retries that use the error |
| 4 | State kept in code: facts are stored in a structured object, not only in chat history |
| 5 | Planning: tasks split into small steps |
| 6 | Self-check: read the database after a write, before calling `finish` |
| 7 | Escalation: hand uncertain or disallowed cases to a human |

Layer 0 must be a fair baseline: a sensible prompt and a working tool loop. Do not weaken it on purpose.

Safety limits apply to **every** layer, including 0: maximum steps, timeout and a database reset for each run.

## Tasks

- Start with 20 tasks. Grow to 50 only after the baseline works.
- Mix easy, multi-step, policy-refusal, missing-information, should-escalate and prompt-injection tasks.
- About 40% should be in Arabic or Arabizi. **Rami writes or reviews every one of these.** Ask him; do not invent dialect and treat it as correct.
- Version 1 uses scripted customer replies, not an LLM simulator. This saves tokens and makes failures easier to understand.
- Split tasks into `dev` (70%) and `holdout` (30%), balanced by type. Tune only on `dev`. Run `holdout` once, at the end. Do not read holdout failures while tuning.

Each task defines: the starting database state, customer messages, expected final database state, required actions, forbidden actions, and whether escalation is correct.

## Grading and metrics

Grade with code, not an LLM: compare the final database state and action log with the task definition. Unit-test the grader with known passes and known failures before trusting it.

Run every task 5 times per configuration. Report:

- Success rate, with a confidence interval that accounts for repeated runs of the same task
- Tasks passed 5 out of 5 times
- False "done" rate: `finish` claims an action the log does not show
- Policy violations and forbidden writes
- Escalation rate and wrong escalations. **Escalating a task the agent should solve counts as a failure.**
- Tokens, model calls and latency per task, stating the hardware
- Results by language and by task type

Then run an ablation: add layers one at a time, and also remove each layer once from the full system. If a layer does not help, say so.

With this few tasks, small differences may be noise. Say that in the results instead of claiming a win.

## Monitoring

Save each run as a structured trace: every prompt, tool call, tool result, validation error, retry, token count and timing. Build a simple viewer that shows a run step by step. Keep the trace format stable, because these failures will become training data for a separate later project.

## Suggested stack

Python, FastAPI, SQLite for the benchmark (a fresh copy per run), pytest, Docker, GitHub Actions, and a small TypeScript front end for the demo. Write the agent loop directly, without an agent framework, so every step is visible.

CI must run without a model or API key, using recorded responses.

## Build order

Stop at the end of each phase, show Rami the result, and wait for his approval.

1. **Store:** database, policy, five tools, `finish`, unit tests.
2. **Tasks and grader:** 20 tasks, tested grader.
3. **Baseline:** agent loop, model client, traces, layer 0 on `dev` tasks. Report the "before" number and the most common failures.
4. **Layers 1 to 7:** one at a time. Before each, write down which failure it should fix. After it, record what happened.
5. **Full benchmark:** grow to 50 tasks, rerun every layer including 0, run the ablation, compare with the larger model, then run `holdout` once.
6. **Demo:** a public page that replays recorded runs, showing layer 0 beside the full system. Live runs are optional and need a strict daily limit.
7. **Write-up:** README with the question, results table, what failed, limits and how to reproduce it.

After phase 3:

- Baseline above 90%: make the tasks harder.
- Baseline below 10%: look for bugs in the loop, prompt format or grader before adding layers.

## How to work with Rami

- Explain each important decision in two or three plain sentences, and add it to `DECISIONS.md` with the alternative you rejected.
- Never report a result you did not run. Show the command and the output file behind every number.
- Do not add features outside this file. Put new ideas in `LATER.md`.

## Done means

- A stranger can clone the repo and reproduce a small run with one command.
- The README shows measured results for every layer, including layers that did not help.
- The demo is live and costs $0 to run.
- Rami can explain why each layer exists and what it changed.
