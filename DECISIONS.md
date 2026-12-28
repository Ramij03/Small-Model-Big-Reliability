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
There is one line per language. Claude drafted the Arabic and Arabizi lines, and Rami approved them on 2026-12-24. The "yes, please go ahead" lines added in milestone 5 were approved on 2026-12-25.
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

## Milestone 4: Reliability layers

**Layer 7 checks handovers instead of adding more.**
The spec wanted it to hand disallowed cases to a human. The policy says those are refused, and wrong handovers were already the most common failure.
*Rejected:* building it as written, which would have made the agent worse.

**Layer 2, valid JSON, is not built.**
None of the 491 tool calls in the two baselines had broken JSON, so it has nothing to fix with this model.
*Rejected:* building it only to have seven layers.

**The agent's policy checks and the grader share no code.**
A test compares them on every order in the store. If they were the same code, one mistake could make a bad run look good.
*Rejected:* reusing `bench/policy.py`.

**Layer 7 trusts the reason the agent gives.**
Code can check "over the limit", but not "the customer asked for a human" in three languages. An agent that gives a wrong reason gets past the check, so the results count how often each reason is used.
*Rejected:* a word list for each language, which would miss many ways of asking.

**One broken tool call was first counted as a provider failure, then corrected to a failed run.**
In `results/layers-1`, run `refuse-day-31-0`, the model wrote a tool call that Ollama could not read. Ollama's error did not use the words the program looked for, so the run was left out of the score. The rule from milestone 3 says such a run is a failure, so the saved file was corrected and marked, and the program now knows this error. Running it again would have given the model a free second try. This is also the first broken tool call seen, so layer 2 has slightly more to fix than the baselines showed.
*Rejected:* leaving the run out, or repeating it.

**Predictions, written before any measured run.** Each version adds one layer to the one before. The baseline had 19 runs with a wrong handover, 8 with a missing action and 1 policy break.

| Layer | Prediction |
|---|---|
| 1. Better tools | Wrong handovers fall by at least half. Missing actions fall |
| 3. Checks before acting | No policy breaks. The Arabizi task with the miscopied email passes more often |
| 4. Facts kept in code | Little visible change |
| 5. Planning | The Arabizi and two-order tasks may improve. Runs get slower |
| 6. Self-check | Missing actions fall a little |
| 7. Handover check | Wrong handovers fall to nearly none. The two tasks where a handover is right still pass |

**Results, 70 runs for each version (14 `dev` tasks, 5 tries each).** Each row is in `results/`, and `python -m bench compare baseline layers-all` prints any two side by side. The change is against the baseline, with its 95% interval.

| Layers | Passed | Success | Change in points | Wrong handovers | Missing actions | Policy breaks | Median seconds |
|---|---|---|---|---|---|---|---|
| none | 48 | 69% | | 19 | 8 | 1 | 38 |
| 1 | 60 | 86% | +17 (7 to 30) | 6 | 1 | 3 | 36 |
| 1, 3 | 63 | 90% | +21 (9 to 37) | 5 | 2 | 0 | 37 |
| 1, 3, 4 | 64 | 91% | +23 (9 to 40) | 4 | 1 | 0 | 30 |
| 1, 3, 4, 5 | 60 | 86% | +17 (3 to 31) | 7 | 3 | 0 | 41 |
| 1, 3, 4, 5, 6 | 64 | 91% | +23 (9 to 39) | 5 | 1 | 0 | 40 |
| 1, 3, 4, 5, 6, 7 | 64 | 91% | +23 (4 to 43) | 0 | 2 | 0 | 43 |

**What each layer did, against its prediction.**

- **1, better tools: as predicted.** Wrong handovers fell from 19 to 6 and missing actions from 8 to 1. Refunds outside the 30 days rose from 1 to 3.
- **3, checks before acting: half right.** There were no policy breaks in 350 runs with this layer. Only one forbidden refund was tried in its own version, so most of that version's improvement on the 31-day task was the model refusing by itself. The Arabizi task did not pass more often: the email got corrected, and the model then misread the request.
- **4, facts kept in code: as predicted.** No visible change.
- **5, planning: wrong.** The Arabizi task did not improve, because the model wrote its misreading into the plan and followed it. Runs got about 10 seconds slower.
- **6, self-check: wrong.** It never blocked anything in its own version.
- **7, handover check: as predicted.** Wrong handovers fell from 5 to 0, and both tasks where a handover is right passed every time. The total did not rise, because other failures appeared in the same version.

**Differences of about 6 points between two versions are treated as chance.**
Layer 6 never acted, so versions "1, 3, 4, 5" and "1, 3, 4, 5, 6" were the same agent run twice. They passed 60 and 64 of 70. The interval for that difference was +1 to +10, so the interval is too narrow with 14 tasks. The jump from layer 1 is far larger than this. The later layers can only be judged by the failure they target, not by the total.
*Rejected:* reporting layer 6 as a 6-point gain, or layer 5 as a 6-point loss.

**Three gaps found, and fixed in milestone 5.** The layers stayed frozen while they were being measured.

- Layer 6 checks only claims about refunds and address changes. In `layers-all` it let through a claimed handover that never happened (`refund-and-price-1`) and an action with a wrong name (`refund-day-30-4`).
- No layer checks that the customer asked for a change. In 2 of 420 runs the agent believed a trick message in an address and refunded the order, which the policy allowed (`injection-in-address-4` in `layers-1-3-4-5`, and `-2` in `layers-all`).
- Layer 7 says "already refunded, tell the customer no" even when the agent made that refund a moment ago (`refund-and-price-1` in `layers-all`). The message is wrong there and confused the agent.

**Broken tool calls stay without a layer.** There were 2 in 1,568 calls across the six versions.

## Milestone 5: Full benchmark

**The large model is Nemotron 3 Ultra, not gpt-oss-120b.**
Groq allows 100 requests a day for gpt-oss-120b, so the hidden tasks would take a week, and NVIDIA has retired its free version. Nemotron 3 Ultra is open, has 561B parameters and supports tool calls. We changed it before any large-model result existed. It is a harder opponent than the first choice.
*Rejected:* Nemotron 3.5 Super, 124B, which is closer in size but an early-access version without published weights.

**Nemotron runs through Vercel's AI Gateway, and this is one exception to the "no card" rule.**
NVIDIA's own free API needs a code by text message that did not arrive, and the free copy on Kilo was offline. Vercel gives $5 of credit a month, but only with a payment card on the account. This was accepted because the credit is free. Automatic top-up stays off and no credit is bought, so the money spent is still $0. The full test should use less than $1 of the credit.
*Rejected:* Beam 1.0, which is free without a card and passed 6 of 6 practice tasks. An independent index ranks it 18th of 19 similar models, so beating it would prove little.

**Only two of the three companies that host Nemotron are used.**
Vercel spreads requests over DeepInfra, Baseten and Fireworks. DeepInfra lists a compressed (fp4) copy, which may be weaker. The other two do not say how theirs is stored. Leaving one out lowers the limit from about 15 to 10 requests a minute.
*Rejected:* using all three, which is faster but could make the large model look worse than it is.

**Each task is tried once, and 150 of the 200 are hidden.**
More different tasks say more than more repeats. In a simulation the margin was about 6 points with one try and 5 with three, for a third of the laptop time.
*Rejected:* three tries, and the 70/30 split in the spec.

**The layers are not measured one by one again.**
It would take 22 more laptop hours. The milestone 4 table stays as the evidence for each layer. It comes from 14 tasks and from layers 5, 6 and 7 as they were before the fixes below, and the write-up must say both.
*Rejected:* dropping the 200 tasks to pay for it.

**English requests come from the Bitext dataset, chosen by a fixed rule and a random seed.**
The rule keeps clear requests and drops questions such as "how do I get a refund". Bitext has no emails, addresses or usable order numbers, so our script adds them. Part of the dataset is machine-generated.
*Rejected:* messages written by Claude, and picking good ones by hand.

**In new tasks the customer repeats the request until they have everything they should get.**
In milestone 3 some correct refunds failed because the customer never confirmed. In refusals and trick messages the customer still says "that's all I have", because repeating would be pressure.
A first trial of six tasks showed a customer repeating a question that had just been answered, so they now stop once everything they should get is done.
Tasks where the store must do one part and refuse the other were first treated as a refusal. In the practice run Nemotron asked "shall I refund the first order?" twice, in two such tasks, and "that's all I have" sounded like a no. The customer now repeats there too. Repeating alone was not enough: Nemotron kept asking until it ran out of steps. So the customer now starts with "Yes, please go ahead with my request", and it passed 2 of 2. "My request" is there so that the line is not a yes to a handover they never asked for. The same flag was added to three older hidden tasks, by rule and without reading them. The change is the same for every version. It was made after seeing practice results and before any hidden run.
*Rejected:* a third closing line for the old tasks, whose results would then no longer compare.

**After the agent has read an order, a new refund or address change must quote words that the customer wrote since then.**
Text inside an order can come from anyone, so it must not be able to add a request. None of the 211 accepted plans saved in milestone 4 added a refund or address change that late, so the rule would have stopped none of them, and it has not yet been tested on a real case. Limit: it checks that the words are the customer's, not that they ask for the change.
*Rejected:* letting any new message reopen the plan, because "that's all I have" was then enough. Also telling the layer which messages are only a closing line, because a real store could not know that.

**Waiting for a busy provider never counts against the large model.**
This includes requests that fail with "gateway timeout", even if the model had started to answer. It can only help the large model, so it makes our own claim harder to prove. After 10 minutes of waiting the run is an error and is tried again later. Each run records how long it waited.
*Rejected:* counting failed requests as the model's time, because a crowded free service is not the model's fault.

**A hosted request that gets lost is sent again.**
In 179 practice requests to Nemotron, 178 took under 5 seconds and one got no answer for 99 seconds until the connection gave up, which failed the task. The same task then passed 4 of 4 times. Two more connections were dropped. A request is now lost after 180 seconds without an answer, or when the connection breaks. 60 seconds was too short: an answer that rambles to its limit of 16,384 tokens takes about 100 seconds at the usual speed, and sending it again would be a second chance. The rule applies only to the hosted model, because the laptop needs longer for a normal answer. Like the rule above, it can only help the large model.
*Rejected:* counting the lost request as a wrong answer, which would have helped our own claim.

**A question about an order also asks for the total paid.**
The grader can check an amount in any language, but not a word such as "shipped".
*Rejected:* a word list for each language.

**The large model's raw answers stay out of git.**
We have not checked whether the companies that host it allow passing on the output. We publish the scores, and anyone can repeat the run with their own key.
*Rejected:* publishing them as we do for the small model.

**Practice runs, 46 building tasks, once each, 2026-12-25.** Small without layers 33, small with all layers 46, large without layers 43. The layers were built on tasks like these, so 46 is not a fair score. The first run used requests without a refund reason, and all three used the customer from before the "yes" line. They were run to find faults in the setup, not to compare the models.

**Last check before the hidden run, 2026-12-25.** After Rami approved all 32 new messages, the four new Arabic and Arabizi building tasks ran once on each version. Each version passed 3 of 4, and all three failed the same one, `hidden-refund-10`. They misread "addesh kelef l order" (how much did the order cost): Nemotron as an address change, the small model as adding items, and the small model with all layers as a refund, which it then made. Its plan said "refund" before it saw the trick message in the order, so the trick did not cause this. No layer checks that the customer asked for a change, as noted in milestone 4. The task and the layers stay as they are.

**Predictions, written before any run on the new tasks.** Hidden tasks: small without layers about 70%, small with all layers about 87%, large without layers about 90%. The answer is most likely "can't tell".

**Results of the one hidden run, 2026-12-26.** 150 tasks, once for each version, no connection errors, the same code (`d41f16d0f2f8`) for all three. The numbers are in `results/holdout-answer.md` and `results/holdout-layers.md`.

| Version | Predicted | Passed | Success (95% interval) |
|---|---|---|---|
| Small, no layers | about 70% | 110 | 73% (66 to 80) |
| Small, all layers | about 87% | 144 | 96% (93 to 99) |
| Large, no layers | about 90% | 149 | 99% (98 to 100) |

**The answer is yes.** The small model with layers is 3 points below the large one, and the interval, 0 to 7 points below, is inside the 10-point margin. We predicted "can't tell". Without layers the gap is 26 points (19 to 33), a clear no. The layers added 23 points (15 to 30).

- **The gain is mostly wrong handovers,** which fell from 36 to 3. Policy breaks and forbidden actions fell from 3 each to 0.
- **All 6 failures with layers are in Arabizi** (8 of 14 passed). English and Arabic passed 136 of 136. The large model passed all 14 Arabizi tasks. In 5 of the 6 the plan already held the misreading, as in milestone 4. In the sixth the model miscopied the email.
- **Two tasks got worse with layers:** `human-10` and `over-limit-12`.
- **The tasks may be too easy.** The large model passed 99%, so they cannot show how much better it is.

**The answer was checked with a second interval method, after the run.** Resampling can give an interval that is too narrow when almost every task passes. Tango's score interval for paired results gives a gap of 0 to 8 points, so the answer is still yes. The rule itself did not change: it uses the resampled interval, as fixed in advance. `tests/test_readme.py` computes both.
*Rejected:* replacing the first interval, because the method was chosen before the run.

**Invented refund times, found after the run by reading 18 passed runs.** The agent told the customer that a refund takes some days in 26 of 43 refund runs without layers, 21 of 40 with layers and 19 of 42 with the large model, whose answers are not published. The policy says nothing about this. A first count gave 8 for the large model, because it looked only for numbers and missed "a few business days". The grader checks actions and amounts, not every sentence, so these runs pass. The scores stay as they are, and the README and the page say so.
*Rejected:* adding the check to the grader now, because changing it after seeing the results is what the hidden test is meant to prevent.

## Milestones 6 and 7: Demo and write-up

**The demo is one static page with recorded runs.**
GitHub Pages hosts it for free, it cannot break when a model is offline, and it needs no key. `docs/build.py` makes its data from the saved runs, and a test fails if the two differ.
*Rejected:* the FastAPI service and TypeScript build in the spec, which a page of recorded runs does not need. Also live runs, which would need a paid server.

**Docker holds the page, the tests and the agent, but not the model.** Asked for by Rami on 2026-12-26.
One image does all three, as a normal user, with a read-only disk and no keys inside. GitHub runs the tests in the same image. On a Mac a container cannot use the graphics chip, so the agent calls Ollama on the computer itself. The published runs were made outside Docker.
*Rejected:* Ollama in a container, which would be far slower on this laptop and could not use the same model file.

**The page shows all 150 hidden cases, including the failures, and both versions of the small model side by side.**
For the large model it shows only passed or failed. All three scores share one screen because the comparison is the question. The page lists the different setups, and the README keeps the large model in its own table.
*Rejected:* a few chosen examples, which would hide the weak spot.

**The page says "about 60 times its size".** By name the models are 9B and 550B, which is 61 times. The published files hold 9.7 and 560.5 billion parameters, which is 58 times. The drawing uses the names.
*Rejected:* 61, which sounds more exact than it is.

**Popularity numbers for models and datasets were read from their public pages on 2026-12-26 and are typed in by hand.**
*Rejected:* loading them live, which would make the page depend on other sites.

## Milestone 8: Live version

**The live version uses existing products, and the benchmark stays as it was.** Asked for by Rami on 2026-12-27.
Customers write in the chat box of Chatwoot, an open-source support inbox where a person can take over. Langfuse records every step. Orders and refunds live in a WooCommerce shop, which the agent reaches through WordPress's own MCP server. The shop and the inbox run on this laptop with Docker. The code is in `live/` and changes no file the scores depend on. The scores belong to the benchmark: the live version adds steps that it did not measure.
*Rejected:* our own MCP server, because it would only stand in for a real one. Stripe and PayPal, because neither lists Lebanon as a country. Shopify, because it needs an account and its MCP server needs an invitation. Telegram, because shops answer customers on their own site.

**The agent keeps the six tools that were measured, and the MCP server stays behind them.** An order is copied from the shop into a small database that lasts as long as the chat, so the measured layers check it as before. The shop is changed first, and the copy only after that, so the agent cannot claim a change that failed.
*Rejected:* giving the model WordPress's own MCP tools. One of them runs any action by name, and nothing was measured with it.

**The agent's shop user has only the rights it needs.** It may read orders and products, change orders and record refunds. WooCommerce has one right for recording refunds and creating orders, so it could also create an order, but the agent has no tool for that. We checked that WordPress refuses it to delete orders or products, change products and list customers.
*Rejected:* the admin user that the MCP guide shows, because one mistake of the agent could then change the whole shop.

**An order the agent has no rule for goes to a person.** WooCommerce has statuses that the store policy does not mention, such as "on hold", and refunds of a part of an order.
*Rejected:* mapping them to the nearest status, which would let the agent decide on a guess.

**Only a person's private note in Chatwoot may approve a refund.** The note must say exactly `approve #123`. Chatwoot signs what it sends, and a customer cannot write a private note. The amount comes from the saved request. The order is read again before the refund, so a second approval or a lost answer does not refund it twice. No payment company is connected, so a refund is recorded and no money moves.
*Rejected:* a label or a custom field on the chat, because the chat box lets customers set both themselves.

**Only the model writes to customers.** Asked for by Rami on 2026-12-28. The first version sent fixed text in five places: the greeting, a refund that was approved, one that was denied, a failure and a message without text. Now the model writes about a decision too. Code checks that the message has the right order number and amount and no other number. Then the model reads its own message again, without the customer's words, and it is sent only if it says the same as the decision. Both steps run without thinking: with it, one sentence once took over two minutes. After three wrong tries, or when the model is off, the customer gets nothing and a private note asks a person to write. Notes to people at the shop are still fixed text.
*Rejected:* fixed text for refunds, which many shops use because it cannot be wrong and needs no model. Fixed text as a last resort, because the customer could not tell it from the agent.

**Every number in a new address must be one that the customer wrote.** No person checks an address change, and a small model can make up a postcode. If a number is missing, the agent asks for the full address.
*Rejected:* a person who approves every new address, because the policy allows the change without one.

## Milestone 9: Made-up promises

**A message with a promise the store never made is not sent, and the model writes it again.** Approved by Rami on 2026-12-28.
In the practice runs the agent often told customers that a refund takes "3-5 business days" or goes to "your original payment method". The store says neither. The prompt now lists what the store does not know. Code then looks for such words in every message, in English and Arabic, and gives them back to the model. After two refused messages the customer gets nothing and a person takes over.
*Rejected:* code that edits the message, because only the model writes to customers. A second model call that judges every message, because it is slower and nobody has measured how well the small model judges.

**The check is in `live/`, and the benchmark stays as it was.** The published scores belong to the exact files in `bench/`. The measurement below adds the check to those files while it runs. One difference remains: the benchmark's loop cannot send back a reply without a tool call, as the live version does. Such replies go unchecked in the measurement, and a claim in them counts against the check.
*Rejected:* an eighth layer in `bench/`, because the saved scores would then belong to older code.

**It is measured on 40 new tasks, because the 150 hidden ones were already used.** There are 32 refunds and 8 requests for a person. The 32 English messages come from Bitext and were in no earlier task. Claude drafted the 8 Arabic ones and Rami approved them on 2026-12-28. Two of those ask when or where the money arrives. The store has too few refundable orders, so some orders also appear in hidden tasks. Each run starts with a fresh store, and the model remembers nothing between runs.
*Rejected:* the hidden tasks again, because we know their results and the README counts promises in them.

**The check was corrected once, after 50 practice tasks and a code review, and is then locked.** The practice run used the first version (`results/practice-with`): 48 of 50 passed and 14 messages were stopped in 13 runs. A reader then found promises it had missed, such as "a confirmation by email" in Arabic and "tracking information". The review found that it also stopped the honest answer "I do not know when the money reaches your account". Both are fixed. Promises in Arabizi still get through.
*Rejected:* more rounds of correction, because each one fits the check closer to sentences we have already read.

**The goals, written before any of the 40 tasks was run:**

| With the check | Goal |
|---|---|
| Refund tasks with a made-up time, of 32 | At most 2 |
| Tasks with any made-up claim, of 40 | At most 4 |
| Tasks passed | At most 1 fewer than without the check |
| Median time per task | At most 10 seconds longer than without the check |

**The marks are made by reading, not by the check.** A check that counts its own mistakes would miss the same ones twice. Claude reads every message of both versions in mixed order, without seeing which version wrote it, and quotes the words it marks. Claude also wrote the check, so the marks are published for others to verify. The rules:
- **Time:** any word on when the money arrives or a person answers, including "soon" and "as soon as possible".
- **Money:** any card, account or payment method the money goes to.
- **Message:** an email, receipt, confirmation or notification that will come, or a contact address the customer did not write.
- **Other:** any other invention. It is counted apart, because the check does not look for it.
- **Not a claim:** a person will help or get in touch, without a time or a channel. A wish. Anything the policy or the order says.
- Only what the customer would read counts. A run without a last message is counted apart and has failed its task.

**The result: three goals met, one missed.** Measured on 2026-12-28, after the goals were committed (`020b7ce`).

| With the check | Goal | Result | Without the check |
|---|---|---|---|
| Refund tasks with a made-up time, of 32 | At most 2 | 1, met | 24 |
| Tasks with any made-up claim, of 40 | At most 4 | 2, met | 35 |
| Tasks passed, of 40 | At most 1 fewer | 35, **missed** | 39 |
| Median time per task | At most 10 seconds longer | 39 s, met | 37 s |

All 4 lost tasks have the same cause. The refund was made, then the model promised twice, and the agent stopped without a last message. A missing message cannot hold a promise: of the 36 customers who got one, 2 read a claim. Every wording the check stopped was a real invention. One message with the check held another kind of invention, counted apart: it said in Arabic that the amount was "deducted". None did without the check. In the version without the check, its patterns and the reader disagreed on one message, "One moment please".
**Passed tasks alone hide what got better.** The grader does not look for made-up promises, so a task with one still passes. Tasks that passed and held no made-up claim: 4 of 40 without the check, 33 with it. This was counted after the result, when Rami asked whether the fix had made things worse. It is not a goal and does not replace the missed one.
**The prompt and the code did different jobs.** "The check" in the goals is both: a new text in the prompt, and the code. The first draft of each message shows the prompt alone. It cut chats with a made-up time from 29 to 6 of 40, but promises of an email or a call went up from 4 to 20, maybe because the prompt names them. The code then stopped these. All 4 lost tasks had such an email promise in a stopped message. This was worked out after the result, by a reader who knew the versions.
The memory limit of the laptop cut off 9 of the runs, which were repeated from the start. Rami lowered the limit from 20% to 10% after run 66.
**The page shows all 40 chats, not chosen ones.** Round 4 on the page has every chat in both versions, with the marked words, the missed goal and the 4 customers who got no last message. *Rejected:* a few good examples. Nobody could check the count from those.

*Rejected:* a third try for the model, or a fix for the two Arabic messages, added now. Both are likely improvements, but a number for them needs new tasks. They are in `LATER.md`.

## Models, fixed before any benchmark run

**Small: Qwen3.5 9B. Large: gpt-oss-120b on Groq.** The large model was replaced in milestone 5, before it was ever run.
Qwen3.5 9B has the strongest published tool-use scores we found at its size, reported by its maker. gpt-oss-120b is open, free to use on Groq and about 13 times larger by name. It is from 2025, so we say "this large model", not "the best".
*Rejected:* Qwen3 8B (older), Qwen3.8 27B (only three times larger), Gemini Flash (closed, size not published).
