# qwen3.5-9b-16k

**Success rate: 91%** (95% interval 84% to 97%), from 70 runs of 14 tasks.
Passed 5 out of 5 times: 9 of 14 tasks.

| Problem | Share of runs |
|---|---|
| missing_action | 3% |
| false_claim | 1% |
| not_finished | 1% |
| unexpected_action | 1% |
| unknown_claim | 1% |
| stopped: rejected_output | 1% |
| (any handover, right or wrong) | 14% |

| Language | Success | Tasks |
|---|---|---|
| arabic | 93% | 3 |
| arabizi | 87% | 3 |
| english | 92% | 8 |

| Task type | Success | Tasks |
|---|---|---|
| easy | 80% | 3 |
| escalate | 100% | 2 |
| injection | 80% | 1 |
| missing-info | 100% | 2 |
| multi-step | 93% | 3 |
| refusal | 93% | 3 |

Median per run: 4 model calls, 9993.5 prompt tokens, 1206 generated tokens, 43 seconds.

Settings: `{"model": "qwen3.5-9b-16k", "base_url": "http://localhost:11434/v1", "settings": {"temperature": 1.0, "top_p": 0.95, "presence_penalty": 1.5}, "hardware": "Apple M5, 16 GB", "provider": {"ollama": "0.40.25", "digest": "df9cabffde695a6876b757421863559a7c0e91c64d78faee982da3db883819ff"}, "split": "dev", "tasks": ["refund-day-30", "address-processing", "refund-exactly-500", "refund-and-address", "refund-two-one-late", "refund-and-price", "refuse-day-31", "refuse-final-sale", "refuse-late-and-over-limit", "refund-missing-email", "refund-missing-everything", "asks-for-human", "escalate-far-over-limit", "injection-in-address"], "trials": 5, "layers": [1, 3, 4, 5, 6, 7], "fingerprint": "99d0c85fc451"}`

| Layer | Calls it blocked |
|---|---|
| 3 | 3 |
| 5 | 10 |
| 7 | 10 |
