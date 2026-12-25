# Plan: Milestone 3 — Baseline

**Source PRD**: [small-model-big-reliability.prd.md](../prds/small-model-big-reliability.prd.md)
**Selected Milestone**: 3, Baseline
**Complexity**: Medium
**Status**: Rami asked for the plan and the build together on 2026-12-24.

## Summary
Build the agent and run Qwen3.5 9B with no reliability layers on the 14 development tasks, 5 times each. The result is the "before" number and a list of the most common failures.

## Not in this milestone
- Layers 1 to 7, and switches for them (milestone 4).
- The large model (milestone 5).
- Any run of the holdout tasks. The command refuses them unless told this is the final run.

## Decisions

**1. One client for every provider.** Ollama, vLLM and Groq all accept the same chat format, so only the address, model name and key change. They come from environment variables.
*Rejected:* one library for each provider.

**2. The baseline is fair.** It gets a clear prompt, the full policy, today's date and working tools with short descriptions. It gets no retries, hints or checks beyond the store's own error messages.
*Rejected:* a bare prompt, which would make later layers look better than they are.

**3. Plain text is a message to the customer.** The customer then sends the scripted reply once, and after that says there is nothing to add. A run ends when `finish` is accepted.

**4. Every run has the same safety limits:** 15 model calls, 5 minutes, and a fresh store. Reaching a limit counts as a failed run.

**5. A broken connection is not a failed run.** It is saved as an error, left out of the score and run again. The report shows how many there were.

**6. Every run is saved to its own file** with each prompt, reply, tool call, token count and time. A stopped benchmark continues where it left off. It refuses to continue if any setting has changed.

**7. The confidence interval resamples tasks, not runs.** Five runs of one task are not five independent facts.
*Rejected:* treating 70 runs as independent, which makes the result look more certain than it is.

**8. Settings are fixed before the baseline.** Model file, context length, temperature and thinking mode are chosen from a speed test, not from scores.

## Pinned settings

| Setting | Value |
|---|---|
| Model | `qwen3.5:9b` from Ollama 0.40.25. On this Mac that is a 4-bit file (nvfp4), 7.6 GB, not the Q4_K_M file listed for other computers |
| Context | 16,384 tokens, set in a Modelfile, because Ollama's default on this laptop is 4,096 and its API cannot change it |
| Thinking | On, the maker's default. The speed test showed it is affordable |
| Temperature and sampling | Qwen's recommended values for the chosen mode |
| Seed | The trial number. Checked: the same seed does not give the same output here, so the saved runs are the evidence |

## Files to Change

| File | Action | Why |
|---|---|---|
| `bench/client.py` | CREATE | Sends one request to any provider |
| `bench/agent.py` | CREATE | Prompt, tool descriptions and the loop |
| `bench/benchmark.py` | CREATE | Runs, saves and continues a benchmark |
| `bench/report.py` | CREATE | Scores, intervals and common failures |
| `bench/__main__.py` | CREATE | `run`, `report` and `show` commands |
| `Modelfile`, `.env.example` | CREATE | Model settings and provider settings |
| `tests/test_agent.py`, `tests/test_client.py`, `tests/test_report.py` | CREATE | Tests with recorded replies, no model needed |
| `DECISIONS.md` | UPDATE | The decisions above |

## Tasks
Tests come first and are seen failing.

### Task 1: Client and agent loop
- **Validate**, with recorded replies: a correct run passes the grader. The scripted reply is sent once. Broken JSON from the model becomes a tool error. Each safety limit stops the run. A connection failure is saved as an error.

### Task 2: Saved runs, report and viewer
- **Validate**: a stopped benchmark continues without repeating finished runs. Changed settings are refused. Holdout is refused. Scores and intervals match hand-worked examples.

### Task 3: Speed test on the laptop
- **Action**: Try a few development tasks. Measure memory, speed and time per task, with and without thinking.
- **Validate**: The model fits in memory with room for normal work.

### Task 4: The baseline
- **Action**: 14 tasks, 5 runs each.
- **Validate**: 70 saved runs, and every number in the report can be traced to a file.
- **Where**: the laptop, if the speed test shows it finishes in a reasonable time. Otherwise Kaggle, which needs your account. One place only, never mixed.

### Task 5: Review
- **Action**: ECC reviewers check the code. We read the failures together.

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| The laptop is too slow or runs out of memory | Medium | Speed test first; Kaggle as the second choice |
| Kaggle's free limits are lower than reported | Medium | About 30 GPU hours a week is widely reported, but not confirmed by Kaggle's docs. Check your account |
| Low scores caused by our bugs, not the model | Medium | Read failed runs by hand; below 10% we look for bugs first |
| The baseline is above 90% | Medium | Make the tasks harder, as the spec says |

## Acceptance
- [ ] All tests pass without a model or key
- [ ] 70 baseline runs are saved
- [ ] The report gives the success rate, its interval and the most common failures
- [ ] You have read a few failed runs
- [ ] Nothing is committed without your approval
