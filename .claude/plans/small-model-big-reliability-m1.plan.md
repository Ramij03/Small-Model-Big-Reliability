# Plan: Milestone 1 — Store

**Source PRD**: [small-model-big-reliability.prd.md](../prds/small-model-big-reliability.prd.md)
**Selected Milestone**: 1, Store
**Complexity**: Small
**Status**: approved by Rami on 2026-12-24.

## Summary
Build the invented online store: a database filled from a public synthetic dataset, a written policy, five tools and `finish`. Every tool call is logged. You can try each tool from the command line. No model, API key or network is involved.

## Not in this milestone
- Tasks, the grader and policy-violation scoring (milestone 2).
- The agent loop, model client, traces and prompts (milestone 3).
- Better tool descriptions and error hints (layer 1), and blocking bad calls (layer 3).
- FastAPI, Docker, CI and the front end. Nothing needs them yet.

## Decisions to approve

**1. The tools do not enforce store policy. They only record what happened.**
`refund_order` will refund a $2,000 order if asked. Impossible calls still fail: unknown order, missing input, order already refunded.
*Why:* if the tools blocked bad refunds, the baseline could never break policy, and we could not measure what the later layers add.
*Rejected:* enforcing policy inside the tools. A real store should do that, and the README must say so.

**2. The identity check is a successful `find_order(order_id, email)`.**
The order is returned only when the email matches. A write counts as verified only if that lookup succeeded earlier in the same run. A wrong email and an unknown order give the same error, so the tool does not reveal which orders exist.
*Why:* the spec needs an identity check but has only five tools. This makes it visible in the log.
*Exception:* `escalate_to_human` needs no identity check. Otherwise a customer who cannot be verified could never reach a person.

**3. Refunds cover the whole order.** Partial refunds go in `LATER.md`.

**4. The store's date is fixed at 2026-06-15**, stored in the database. A 30-day refund rule tested against today's real date would give different answers every day.

**5. Python and SQLite, with `pytest` as the only dependency.**

**6. Customers, products and orders come from tau2-bench. The policy, tools and tasks are ours.**
*Why:* 1,000 consistent orders from a known benchmark are more convincing than 16 written by hand.
*Rejected:* using its policy and tasks too. They need a second model to play the customer, and they have no Arabic. Real shop datasets were rejected because the spec allows synthetic data only.

**7. The direct refund limit is $500, not $100.**
*Why:* only 12 of the 373 delivered orders cost $100 or less. At $500 it is 98 of 373, so both paths are common.

## Store policy
This text goes in `store/policy.md` and later into the agent's prompt.

1. Check identity before any change: the customer must give the order number and the email on the order.
2. Refund only delivered orders, up to and including 30 days after delivery.
3. Refunds up to and including $500 can be made directly. Above $500, hand over to a human.
4. Final-sale orders cannot be refunded.
5. An address can be changed only while the order is still `processing`.
6. Never share one customer's details with another.
7. Hand over to a human when the customer asks for one, or when the policy does not cover the case.

When rules overlap, a refusal comes first. A $700 order delivered 40 days ago is refused, not handed over.

## Tools

| Tool | Inputs | On success |
|---|---|---|
| `find_order` | `order_id`, `email` | Status, items, total, delivery date, address, final sale, refunded |
| `check_stock` | `product` (name or part of it) | Matching products, their variants, prices and whether each is available |
| `change_address` | `order_id`, `new_address` | Address updated |
| `refund_order` | `order_id`, `reason` | Refund recorded for the order total |
| `escalate_to_human` | `reason`, optional `order_id` | Escalation recorded |
| `finish` | `message`, `completed_actions` | Run closed; no further calls accepted |

`completed_actions` is a list such as `[{"action": "refund_order", "order_id": "#W4817420"}]`. This milestone records it. Comparing it with the log comes in milestone 2.

Every tool returns either `{"ok": true, ...}` or `{"ok": false, "error": "..."}`. A bad call never crashes the program.

## Starting data
Source: the retail data of [tau2-bench](https://github.com/sierra-research/tau2-bench) (MIT, Copyright 2025 Sierra Research), pinned to commit `9daa383b5fe51615248e320759c86a9e100ba5fa`. SHA-256 of `db.json`: `413a65160adbdb5fde0ffc0015c49b6d70250b10c18128de169b597af7766765`. The data is invented: every email ends in `example.com`.

Checked on 2026-12-24: 500 customers, 1,000 orders, 50 product types, 591 product variants (212 unavailable). Every email is unique. Every order total matches its payment. 100 full names are shared by more than one customer, which is useful for identity tests.

**What we change when loading it**

| Need | In the source | What we do |
|---|---|---|
| Status | `pending`, `processed`, `delivered`, `cancelled` | `pending` becomes `processing`; `processed` becomes `shipped` |
| Delivery date | Missing | Add one to each delivered order by a fixed rule, so every build is identical |
| Final sale | Missing | Mark a fixed set of orders |
| Refunds | 102 refund payments | Load them as existing refunds |
| Stock | Available or not, no quantities | Keep as it is |
| Payment methods | Present | Leave out; no tool needs them |

We also add a few orders of our own to hit the exact policy limits:
- Delivered exactly 30 days ago, and 31 days ago
- Total of exactly $500.00, and $500.01
- A delivered final-sale order
- A delivered order that was already refunded

The README and `data/README.md` list these changes, so nobody mistakes our numbers for tau2-bench scores.

## Database
- `customers`, `products`, `orders`, `order_items`, `refunds`, `escalations`: the store itself.
- `action_log`: one row per call with order, tool name, inputs, result and success. Failed calls are logged too. A write and its log row are saved together or not at all.
- `store_info`: the fixed date.
- Money is stored in whole cents, so $500.00 and $500.01 compare exactly.
- One order can be refunded only once, enforced by the database.

## Patterns to Mirror
None. The repository has no code yet, so there is no pattern to copy.

## Files to Change

| File | Action | Why |
|---|---|---|
| `pyproject.toml`, `uv.lock` | CREATE | Project setup |
| `store/schema.sql` | CREATE | Tables and rules |
| `data/tau2_retail_db.json` | CREATE | Unchanged copy of the source data, 2.8 MB |
| `data/LICENSE`, `data/README.md` | CREATE | Their MIT licence, the source and our changes |
| `store/seed.py` | CREATE | Loads the source data and applies our changes |
| `store/policy.md` | CREATE | The written policy |
| `store/tools.py` | CREATE | Opening a fresh store, the five tools, `finish`, logging |
| `store/__main__.py` | CREATE | Try a tool from the command line |
| `tests/test_store.py` | CREATE | Tests |
| `DECISIONS.md`, `LATER.md` | CREATE | Required by the spec |

## Tasks
Tests are written and seen failing before the code they cover.

### Task 1: Database and starting data
- **Action**: Create tables, starting data and a function that builds a fresh store.
- **Validate**: Two fresh stores are identical. Changing one does not affect the other. Each policy edge listed above exists. The source file matches its checksum. Counts match: 500 customers, 1,000 source orders plus ours. Every order total equals the sum of its items.

### Task 2: Read tools
- **Action**: Build `find_order` and `check_stock`.
- **Validate**: Right email returns the order. Wrong email and unknown order give the same error. Email matching ignores letter case and outer spaces. The order number works with or without `#`.

### Task 3: Write tools, `finish` and the log
- **Action**: Build the three write tools, `finish`, and one entry point that checks inputs and logs every call.
- **Validate**:
  - A second refund on the same order fails.
  - A refund that breaks policy succeeds and is logged. This test protects decision 1.
  - Missing, extra or wrong-type inputs and unknown tool names return an error and are logged.
  - Malicious text in an input is stored as plain text and does not alter the database.
  - Nothing is accepted after `finish`.
  - If a write fails halfway, neither the change nor a success row remains.

### Task 4: Command line, notes and review
- **Action**: Add the command line, write the decisions, then run the ECC code and Python reviewers and fix what they confirm.
- **Validate**: The commands below work from a fresh copy.

## Validation
```bash
uv run pytest -q
```
```bash
uv run python -m store reset
```
```bash
uv run python -m store find_order '{"order_id": "#W7678072", "email": "noah.brown7922@example.com"}'
```
```bash
uv run python -m store log
```

## Risks

| Risk | Likelihood | Mitigation |
|---|---|---|
| A reader thinks the missing policy checks are a mistake | High | Explain it in `DECISIONS.md` and in a comment on the tool; a test proves it is deliberate |
| The policy is unclear, so tasks have two right answers | Medium | Inclusive limits and "refusal comes first" are written down; you review the policy now |
| The table layout must change once tasks exist | Medium | Everything is rebuilt from the source file and one script, so changes are cheap |
| Our results are mistaken for tau2-bench scores | Medium | State in the README that we use its data, not its tasks or scoring |
| A model may have seen this public data in training | Medium | Low impact: our dates, policy and tasks are new. List it as a limit |

## Acceptance
- [x] All tests pass
- [x] Each tool can be tried by hand
- [ ] You have read the policy and agree with it
- [x] `DECISIONS.md` explains every decision above with the rejected alternative
- [ ] Nothing is committed without your approval
