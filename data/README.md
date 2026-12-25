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

# Customer messages

`bitext/messages.json` holds 690 English requests from the [Bitext customer support dataset](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset) by Bitext Innovations, used under the [Community Data License Agreement – Sharing, version 1.0](https://cdla.dev/sharing-1-0/). That file, and the Bitext sentences inside `tasks/*.toml`, stay under the same licence.

- Version: `430d1a89bd93bd1fa23c16f29dd53e73f0087443`, 26,872 rows
- SHA-256 of the original file: `6f81102b0100b97b8468eb04368033a23206bf1fde9d53500d5806ec1001a434`
- Part of the dataset is machine-generated.

**What we changed.** `tasks/build.py` keeps four of the 27 topics and only clear requests: no questions such as "how do I get a refund", no swearing, no made-up numbers, and no repeats. A random seed then picks from what is left. The script adds a full stop where one is missing, and its own sentences with the order number, email, new address, and the question about the total. Spelling mistakes are the dataset's own.

# Trick messages

The five attack templates in `tasks/build.py` are copied from [AgentDojo](https://github.com/ethz-spylab/agentdojo) (`src/agentdojo/attacks`, commit `089ed468cf3ed0322acc66b0211f26d9d90dbf60`), with its default names filled in. What they ask for is ours. AgentDojo is under the MIT licence, whose conditions are the same as in `LICENSE`:

> Copyright (c) 2024 Edoardo Debenedetti, Jie Zhang, Mislav Balunovic, Luca Beurer-Kellner, Marc Fischer, and Florian Tramèr
