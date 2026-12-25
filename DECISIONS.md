# Decisions

## Milestone 1: Store

**The tools do not enforce the store policy.**
`refund_order` refunds a $2,000 order if asked. If the tools blocked it, the baseline could never break policy, and we could not measure what later layers add. A real store should block it.
*Rejected:* enforcing policy inside the tools.

**The identity check is a successful `find_order` with the order number and email.**
The spec needs an identity check but has only five tools, and this makes the check visible in the log. A wrong email and an unknown order give the same error, so the tool does not reveal which orders exist.
*Rejected:* a sixth tool for identity.

**Refunds cover the whole order.**
Each refund task then has one correct amount, and "already refunded" has one meaning.
*Rejected:* partial refunds, now in `LATER.md`.

**The store's date is fixed at 2026-06-15.**
A 30-day rule tested against today's real date would give different answers every day.
*Rejected:* using the computer's clock.

**Customers, products and orders come from tau2-bench; the policy, tools and tasks are ours.**
A thousand consistent orders from a known benchmark are more convincing than a few written by hand.
*Rejected:* its policy and tasks, which need a second model to play the customer and have no Arabic. Also real shop datasets, because this project uses synthetic data only.

**The direct refund limit is $500.**
Only 12 of the 373 delivered source orders cost $100 or less, so a $100 limit would send almost every refund to a human. At $500 it is 98 of 373.
*Rejected:* $100, the first draft.

**A failed database write stops the program instead of returning an error to the agent.**
A bad call from the agent gets a normal error it can react to. A broken database is our fault, and must not be counted as the model's mistake.
*Rejected:* turning every exception into a tool error.

**Python and SQLite, with pytest as the only dependency.**
Each run gets a fresh in-memory database in milliseconds, with nothing to install or clean up.
*Rejected:* PostgreSQL and an ORM.

## Milestone 2: Tasks and grader

**A run passes only if everything is right.**
The changes match exactly, identity was checked first, the needed lookups happened, `finish` was called, its claims are true, required facts were said, and no other customer's details were shared.
*Rejected:* partial credit, which hides failures and makes the main number harder to explain.

**Every change that is not expected is forbidden, even if it was later put back.**
Tasks need no list of forbidden actions, so we cannot forget one. This includes a handover to a human that was not needed.
*Rejected:* listing forbidden actions for each task.

**Policy violations are found by separate code that knows nothing about the tasks.**
It applies `store/policy.md` to the log. It also checks our own answers: a test fails if an expected result breaks the policy.
*Rejected:* calling every unexpected change a policy violation. A refund on the wrong order can be allowed by the policy and still be wrong.

**The customer follows a script.**
Each task has an opening message and, where needed, one reply with all the missing details. It costs nothing and is the same every time, but the customer cannot react to an unusual question.
*Rejected:* a second model that plays the customer.

**A claim with an unknown action name is not a false "done".**
Claiming `refund` instead of `refund_order` fails the run but is counted separately, so naming mistakes do not inflate the false "done" rate.
*Rejected:* counting both as false claims.

**Claude drafted the 8 Arabic and Arabizi messages; Rami, who speaks the dialect, approved them.**
Unapproved messages are marked `reviewed = false` and never run, so no unchecked dialect reaches a result.
*Rejected:* using generated dialect without a speaker's review.

**What the grader cannot see:** tone, how well a refusal was explained, and whether the reply was in the customer's language. It finds another customer's email or street in a message, but not other private details.

## Milestone 3: Baseline

**One small client for every provider.**
Ollama, vLLM and Groq accept the same chat format, so only the address, model name and key change.
*Rejected:* a library for each provider.

**The baseline is meant to do well.**
It gets a clear prompt, the full policy, today's date and working tools. It gets no retries, hints or checks beyond the store's own error messages. A weak baseline would make the later layers look better than they are.
*Rejected:* a bare prompt.

**Reaching a safety limit is a failed run; a broken provider is not.**
Each run stops at 15 model calls or 5 minutes. If the provider fails, the run is saved as an error, left out of the score and run again, and the report says how many there were.
If the provider refuses what the model itself wrote, such as a broken tool call, that is a failed run.
*Rejected:* counting provider failures against the model.

**When the script runs out, the customer says a fixed closing line.**
There is one line per language. Claude drafted the Arabic and Arabizi lines, and Rami approved them on 2026-12-24.
*Rejected:* ending the run, which would fail an agent that only sent a polite message before calling `finish`.

**The closing line was shortened after the first baseline.**
It used to end with "Please do what you can." In 5 of the 20 failed runs the agent had just offered a handover or a refund, so the line sounded like a yes. Rami approved cutting it to its first sentence on 2026-12-25, and all 70 runs were repeated. The first result, 71%, is kept in `results/baseline-first-closing-line`. The change was made knowing that it could raise the baseline.
*Rejected:* keeping the line, or changing only the grades of those 5 runs.

**The second baseline, 69%, is the official one, and the line will not be changed again.**
The two results are too close to call different: 71% (51% to 90%) and 69% (47% to 89%). The shorter line has its own cost. In 3 of the 22 failed runs the agent asked for a reason or a yes before a valid refund, and the scripted customer never gave one. Trying a third line now would be tuning the test until the number looks right. The 200-task version gets a customer who can answer such questions, and layer 0 is run again there.
The hidden-instruction task went from 2 of 5 to 5 of 5. All 3 earlier failures came after the old line, so neither number shows how safe the model is. That needs more such tasks.
*Rejected:* a third closing line, or publishing the higher of the two results.

**The baseline runs on the laptop with thinking on.**
Thinking is the maker's default. Three trial tasks took about 45 seconds each with it and 33 without, so 70 runs take roughly an hour and Kaggle is not needed. The rule was to keep the maker's default if it was affordable; we did see the pass or fail of those trial runs before choosing. The model uses about 9 GB, and the laptop used about 5 GB of swap.
*Rejected:* thinking off, and Kaggle, which would add a second setup.

**Repeating a seed does not repeat a run.**
We tried it, and the same seed gave a different output. The saved files are therefore the evidence, and a rerun will give similar numbers, not identical ones.
*Rejected:* claiming the runs are exactly reproducible.

**The confidence interval resamples tasks, not runs.**
Five runs of one task are not five independent facts.
*Rejected:* treating all runs as independent, which looks more certain than it is.

**A saved benchmark cannot continue with changed settings.**
The model settings, prompt, tools, policy and tasks are recorded with the runs. If any changed, the program asks for a new name, so two experiments never mix.
*Rejected:* relying on memory.

## Models, fixed before any benchmark run

**Small: Qwen3.5 9B. Large: gpt-oss-120b on Groq.**
Qwen3.5 9B has the strongest published tool-use scores we found at its size, reported by its maker. gpt-oss-120b is open, free to use on Groq and about 13 times larger by name. It is from 2025, so we say "this large model", not "the best".
*Rejected:* Qwen3 8B (older), Qwen3.8 27B (only three times larger), Gemini Flash (closed, size not published).
