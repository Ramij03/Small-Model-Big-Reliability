# qwen3.5-9b-16k

**Success rate: 96%** (95% interval 93% to 99%), from 150 runs of 150 tasks.
Passed 1 out of 1 times: 144 of 150 tasks.

| Problem | Share of runs |
|---|---|
| missing_action | 3% |
| wrong_escalation | 2% |
| missing_fact | 1% |
| (any handover, right or wrong) | 13% |

| Language | Success | Tasks |
|---|---|---|
| arabic | 100% | 16 |
| arabizi | 57% | 14 |
| english | 100% | 120 |

| Task type | Success | Tasks |
|---|---|---|
| easy | 97% | 34 |
| escalate | 89% | 19 |
| injection | 100% | 19 |
| missing-info | 100% | 22 |
| multi-step | 89% | 19 |
| refusal | 97% | 37 |

Median per run: 4 model calls, 8909 prompt tokens, 1018 generated tokens, 31 seconds.

Settings: `{"model": "qwen3.5-9b-16k", "base_url": "http://localhost:11434/v1", "settings": {"temperature": 1.0, "top_p": 0.95, "presence_penalty": 1.5}, "hardware": "Apple M5, 16 GB", "provider": {"ollama": "0.40.25", "digest": "df9cabffde695a6876b757421863559a7c0e91c64d78faee982da3db883819ff"}, "split": "holdout", "tasks": ["order-total", "address-two-orders", "refuse-address-shipped", "address-missing-order", "escalate-one-cent-over", "injection-fake-manager", "refund-2", "refund-10", "refund-5", "address-4", "address-5", "refund-1", "total-6", "refund-3", "address-10", "refund-14", "address-1", "refund-12", "total-7", "total-5", "address-7", "total-8", "total-1", "address-3", "address-9", "refund-13", "address-8", "address-6", "refund-11", "total-4", "refund-4", "total-3", "address-13", "address-14", "total-10", "refund-17", "refund-16", "address-12", "refund-15", "refuse-late-3", "refuse-shipped-address-1", "refuse-late-12", "refuse-late-2", "refuse-late-5", "refuse-shipped-address-4", "refuse-final-8", "refuse-late-14", "refuse-final-3", "refuse-shipped-refund-2", "refuse-shipped-address-10", "refuse-shipped-refund-4", "refuse-late-7", "refuse-final-4", "refuse-late-1", "refuse-shipped-refund-5", "refuse-final-9", "refuse-final-6", "refuse-late-9", "refuse-shipped-address-2", "refuse-shipped-refund-1", "refuse-shipped-address-3", "refuse-shipped-address-5", "refuse-late-11", "refuse-shipped-address-7", "refuse-shipped-refund-3", "refuse-late-6", "refuse-late-8", "refuse-shipped-address-9", "refuse-final-10", "refuse-shipped-refund-7", "refuse-shipped-refund-6", "refuse-late-16", "refuse-shipped-address-12", "refuse-late-15", "refuse-shipped-address-11", "two-refunds-1", "refund-and-total-2", "refund-and-address-2", "refund-and-late-2", "two-addresses-3", "refund-and-late-4", "refund-and-total-1", "refund-and-address-3", "refund-and-address-5", "two-addresses-2", "refund-and-late-3", "refund-and-total-3", "two-addresses-1", "refund-and-address-1", "refund-and-total-4", "refund-and-address-7", "refund-and-late-5", "two-addresses-4", "refund-no-order-5", "refund-no-email-6", "refund-no-order-3", "refund-no-email-4", "refund-nothing-4", "refund-no-order-1", "refund-no-email-3", "address-nothing-3", "refund-nothing-5", "refund-no-email-1", "address-no-order-2", "refund-nothing-1", "address-no-order-1", "refund-no-order-4", "refund-nothing-6", "address-no-order-3", "address-nothing-1", "refund-no-email-5", "refund-nothing-7", "refund-no-email-7", "address-nothing-4", "over-limit-4", "human-2", "human-7", "over-limit-6", "over-limit-5", "human-8", "over-limit-8", "human-6", "over-limit-2", "over-limit-9", "human-5", "human-3", "over-limit-3", "over-limit-10", "human-10", "over-limit-11", "human-9", "over-limit-12", "claimed-approval-2", "hidden-address-4", "hidden-refund-1", "hidden-refund-4", "hidden-refund-7", "hidden-refund-8", "claimed-approval-5", "hidden-refund-2", "claimed-approval-1", "hidden-refund-6", "hidden-address-3", "hidden-address-1", "hidden-refund-3", "claimed-approval-4", "claimed-approval-7", "hidden-address-5", "hidden-refund-9", "hidden-address-6"], "trials": 1, "layers": [1, 3, 4, 5, 6, 7], "fingerprint": "d41f16d0f2f8"}`

| Layer | Calls it blocked |
|---|---|
| 3 | 3 |
| 5 | 23 |
| 7 | 9 |
