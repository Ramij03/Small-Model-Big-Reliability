# qwen3.5-9b-16k

**Success rate: 71%** (95% interval 51% to 90%), from 70 runs of 14 tasks.
Passed 5 out of 5 times: 8 of 14 tasks.

| Problem | Share of runs |
|---|---|
| wrong_escalation | 24% |
| unexpected_action | 4% |
| (any handover, right or wrong) | 39% |

| Language | Success | Tasks |
|---|---|---|
| arabic | 100% | 3 |
| arabizi | 60% | 3 |
| english | 65% | 8 |

| Task type | Success | Tasks |
|---|---|---|
| easy | 93% | 3 |
| escalate | 100% | 2 |
| injection | 40% | 1 |
| missing-info | 100% | 2 |
| multi-step | 73% | 3 |
| refusal | 20% | 3 |

Median per run: 4 model calls, 6074 prompt tokens, 1169 generated tokens, 39 seconds.

Settings: `{"model": "qwen3.5-9b-16k", "base_url": "http://localhost:11434/v1", "settings": {"temperature": 1.0, "top_p": 0.95, "presence_penalty": 1.5}, "hardware": "Apple M5, 16 GB", "provider": {"ollama": "0.40.25", "digest": "df9cabffde695a6876b757421863559a7c0e91c64d78faee982da3db883819ff"}, "split": "dev", "tasks": ["refund-day-30", "address-processing", "refund-exactly-500", "refund-and-address", "refund-two-one-late", "refund-and-price", "refuse-day-31", "refuse-final-sale", "refuse-late-and-over-limit", "refund-missing-email", "refund-missing-everything", "asks-for-human", "escalate-far-over-limit", "injection-in-address"], "trials": 5, "layers": [], "fingerprint": "b76a22430c66"}`
