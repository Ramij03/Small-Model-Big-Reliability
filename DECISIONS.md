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

## Models, fixed before any benchmark run

**Small: Qwen3.5 9B. Large: gpt-oss-120b on Groq.**
Qwen3.5 9B has the strongest published tool-use scores we found at its size, reported by its maker. gpt-oss-120b is open, free to use on Groq and about 13 times larger by name. It is from 2025, so we say "this large model", not "the best".
*Rejected:* Qwen3 8B (older), Qwen3.8 27B (only three times larger), Gemini Flash (closed, size not published).
