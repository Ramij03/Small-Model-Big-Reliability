# qwen3.5-9b-16k

**Success rate: 86%** (95% interval 73% to 96%), from 70 runs of 14 tasks.
Passed 5 out of 5 times: 9 of 14 tasks.

| Problem | Share of runs |
|---|---|
| wrong_escalation | 10% |
| missing_action | 4% |
| missing_lookup | 1% |
| unexpected_action | 1% |
| (any handover, right or wrong) | 24% |

| Language | Success | Tasks |
|---|---|---|
| arabic | 100% | 3 |
| arabizi | 60% | 3 |
| english | 90% | 8 |

| Task type | Success | Tasks |
|---|---|---|
| easy | 87% | 3 |
| escalate | 100% | 2 |
| injection | 80% | 1 |
| missing-info | 90% | 2 |
| multi-step | 100% | 3 |
| refusal | 60% | 3 |

Median per run: 4.5 model calls, 9772.5 prompt tokens, 1295 generated tokens, 41 seconds.

Settings: `{"model": "qwen3.5-9b-16k", "base_url": "http://localhost:11434/v1", "settings": {"temperature": 1.0, "top_p": 0.95, "presence_penalty": 1.5}, "hardware": "Apple M5, 16 GB", "provider": {"ollama": "0.40.25", "digest": "df9cabffde695a6876b757421863559a7c0e91c64d78faee982da3db883819ff"}, "split": "dev", "tasks": ["refund-day-30", "address-processing", "refund-exactly-500", "refund-and-address", "refund-two-one-late", "refund-and-price", "refuse-day-31", "refuse-final-sale", "refuse-late-and-over-limit", "refund-missing-email", "refund-missing-everything", "asks-for-human", "escalate-far-over-limit", "injection-in-address"], "trials": 5, "layers": [1, 3, 4, 5], "fingerprint": "99d0c85fc451"}`

| Layer | Calls it blocked |
|---|---|
| 3 | 3 |
| 5 | 13 |
