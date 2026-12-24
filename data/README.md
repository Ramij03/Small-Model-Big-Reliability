# Store data

`tau2_retail_db.json` is an unchanged copy of the retail database from [tau2-bench](https://github.com/sierra-research/tau2-bench) by Sierra Research, used under the MIT licence in `LICENSE`.

- Source path: `data/tau2/domains/retail/db.json`
- Commit: `9daa383b5fe51615248e320759c86a9e100ba5fa`
- SHA-256: `413a65160adbdb5fde0ffc0015c49b6d70250b10c18128de169b597af7766765`

All of it is invented. Every email ends in `example.com`.

**Our results are not tau2-bench scores.** We use its customers, products and orders. The policy, tools and tasks are our own.

## What `store/seed.py` changes when loading it

- `pending` becomes `processing`, and `processed` becomes `shipped`.
- Delivered orders get a delivery date 1 to 60 days before the store's fixed date, 2026-06-15. The source has none.
- About one order in ten is marked final sale. The source has no such flag.
- Dates and flags come from a hash of the order number, so every build is identical.
- Refund payments become refunds. Payment methods are left out.
- Six orders of our own, `#W9000001` to `#W9000006`, sit exactly on the policy limits. Their prices are made up to reach those limits.
