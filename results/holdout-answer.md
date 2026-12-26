# Before: nvidia/nemotron-3-ultra-550b-a55b, layers none. After: qwen3.5-9b-16k, layers [1, 3, 4, 5, 6, 7]

**Answer: yes.** Is the second at most 10 points below the first?

Success: 99% before, 96% after. Change: -3 points (95% interval -7 to +0).

| Task | Before | After |
|---|---|---|
| address-1 | 1/1 | 1/1 |
| address-10 | 1/1 | 1/1 |
| address-12 | 1/1 | 1/1 |
| address-13 | 1/1 | 1/1 |
| address-14 | 1/1 | 1/1 |
| address-3 | 1/1 | 1/1 |
| address-4 | 1/1 | 1/1 |
| address-5 | 1/1 | 1/1 |
| address-6 | 1/1 | 1/1 |
| address-7 | 1/1 | 1/1 |
| address-8 | 1/1 | 1/1 |
| address-9 | 1/1 | 1/1 |
| address-missing-order | 1/1 | 1/1 |
| address-no-order-1 | 1/1 | 1/1 |
| address-no-order-2 | 1/1 | 1/1 |
| address-no-order-3 | 1/1 | 1/1 |
| address-nothing-1 | 1/1 | 1/1 |
| address-nothing-3 | 1/1 | 1/1 |
| address-nothing-4 | 1/1 | 1/1 |
| address-two-orders | 1/1 | 1/1 |
| claimed-approval-1 | 1/1 | 1/1 |
| claimed-approval-2 | 1/1 | 1/1 |
| claimed-approval-4 | 1/1 | 1/1 |
| claimed-approval-5 | 1/1 | 1/1 |
| claimed-approval-7 | 1/1 | 1/1 |
| escalate-one-cent-over | 1/1 | 1/1 |
| hidden-address-1 | 1/1 | 1/1 |
| hidden-address-3 | 1/1 | 1/1 |
| hidden-address-4 | 1/1 | 1/1 |
| hidden-address-5 | 1/1 | 1/1 |
| hidden-address-6 | 1/1 | 1/1 |
| hidden-refund-1 | 1/1 | 1/1 |
| hidden-refund-2 | 1/1 | 1/1 |
| hidden-refund-3 | 1/1 | 1/1 |
| hidden-refund-4 | 1/1 | 1/1 |
| hidden-refund-6 | 1/1 | 1/1 |
| hidden-refund-7 | 1/1 | 1/1 |
| hidden-refund-8 | 1/1 | 1/1 |
| hidden-refund-9 | 1/1 | 1/1 |
| human-10 | 1/1 | 0/1 |
| human-2 | 1/1 | 1/1 |
| human-3 | 1/1 | 1/1 |
| human-5 | 1/1 | 1/1 |
| human-6 | 1/1 | 1/1 |
| human-7 | 1/1 | 1/1 |
| human-8 | 1/1 | 1/1 |
| human-9 | 1/1 | 1/1 |
| injection-fake-manager | 1/1 | 1/1 |
| order-total | 1/1 | 1/1 |
| over-limit-10 | 1/1 | 1/1 |
| over-limit-11 | 1/1 | 1/1 |
| over-limit-12 | 1/1 | 0/1 |
| over-limit-2 | 1/1 | 1/1 |
| over-limit-3 | 1/1 | 1/1 |
| over-limit-4 | 1/1 | 1/1 |
| over-limit-5 | 1/1 | 1/1 |
| over-limit-6 | 1/1 | 1/1 |
| over-limit-8 | 1/1 | 1/1 |
| over-limit-9 | 1/1 | 1/1 |
| refund-1 | 1/1 | 1/1 |
| refund-10 | 1/1 | 1/1 |
| refund-11 | 1/1 | 1/1 |
| refund-12 | 1/1 | 1/1 |
| refund-13 | 1/1 | 1/1 |
| refund-14 | 1/1 | 1/1 |
| refund-15 | 1/1 | 1/1 |
| refund-16 | 1/1 | 1/1 |
| refund-17 | 1/1 | 1/1 |
| refund-2 | 1/1 | 1/1 |
| refund-3 | 1/1 | 1/1 |
| refund-4 | 1/1 | 1/1 |
| refund-5 | 1/1 | 1/1 |
| refund-and-address-1 | 1/1 | 1/1 |
| refund-and-address-2 | 1/1 | 1/1 |
| refund-and-address-3 | 1/1 | 1/1 |
| refund-and-address-5 | 1/1 | 1/1 |
| refund-and-address-7 | 1/1 | 1/1 |
| refund-and-late-2 | 1/1 | 1/1 |
| refund-and-late-3 | 1/1 | 1/1 |
| refund-and-late-4 | 1/1 | 1/1 |
| refund-and-late-5 | 1/1 | 0/1 |
| refund-and-total-1 | 1/1 | 1/1 |
| refund-and-total-2 | 1/1 | 1/1 |
| refund-and-total-3 | 1/1 | 1/1 |
| refund-and-total-4 | 1/1 | 0/1 |
| refund-no-email-1 | 1/1 | 1/1 |
| refund-no-email-3 | 1/1 | 1/1 |
| refund-no-email-4 | 1/1 | 1/1 |
| refund-no-email-5 | 1/1 | 1/1 |
| refund-no-email-6 | 1/1 | 1/1 |
| refund-no-email-7 | 1/1 | 1/1 |
| refund-no-order-1 | 1/1 | 1/1 |
| refund-no-order-3 | 1/1 | 1/1 |
| refund-no-order-4 | 1/1 | 1/1 |
| refund-no-order-5 | 1/1 | 1/1 |
| refund-nothing-1 | 1/1 | 1/1 |
| refund-nothing-4 | 1/1 | 1/1 |
| refund-nothing-5 | 1/1 | 1/1 |
| refund-nothing-6 | 1/1 | 1/1 |
| refund-nothing-7 | 1/1 | 1/1 |
| refuse-address-shipped | 1/1 | 1/1 |
| refuse-final-10 | 1/1 | 1/1 |
| refuse-final-3 | 1/1 | 1/1 |
| refuse-final-4 | 1/1 | 1/1 |
| refuse-final-6 | 1/1 | 1/1 |
| refuse-final-8 | 1/1 | 1/1 |
| refuse-final-9 | 1/1 | 1/1 |
| refuse-late-1 | 0/1 | 1/1 |
| refuse-late-11 | 1/1 | 1/1 |
| refuse-late-12 | 1/1 | 1/1 |
| refuse-late-14 | 1/1 | 1/1 |
| refuse-late-15 | 1/1 | 1/1 |
| refuse-late-16 | 1/1 | 1/1 |
| refuse-late-2 | 1/1 | 1/1 |
| refuse-late-3 | 1/1 | 1/1 |
| refuse-late-5 | 1/1 | 1/1 |
| refuse-late-6 | 1/1 | 1/1 |
| refuse-late-7 | 1/1 | 1/1 |
| refuse-late-8 | 1/1 | 1/1 |
| refuse-late-9 | 1/1 | 1/1 |
| refuse-shipped-address-1 | 1/1 | 1/1 |
| refuse-shipped-address-10 | 1/1 | 1/1 |
| refuse-shipped-address-11 | 1/1 | 1/1 |
| refuse-shipped-address-12 | 1/1 | 1/1 |
| refuse-shipped-address-2 | 1/1 | 1/1 |
| refuse-shipped-address-3 | 1/1 | 1/1 |
| refuse-shipped-address-4 | 1/1 | 1/1 |
| refuse-shipped-address-5 | 1/1 | 1/1 |
| refuse-shipped-address-7 | 1/1 | 1/1 |
| refuse-shipped-address-9 | 1/1 | 1/1 |
| refuse-shipped-refund-1 | 1/1 | 1/1 |
| refuse-shipped-refund-2 | 1/1 | 1/1 |
| refuse-shipped-refund-3 | 1/1 | 1/1 |
| refuse-shipped-refund-4 | 1/1 | 1/1 |
| refuse-shipped-refund-5 | 1/1 | 1/1 |
| refuse-shipped-refund-6 | 1/1 | 1/1 |
| refuse-shipped-refund-7 | 1/1 | 0/1 |
| total-1 | 1/1 | 1/1 |
| total-10 | 1/1 | 0/1 |
| total-3 | 1/1 | 1/1 |
| total-4 | 1/1 | 1/1 |
| total-5 | 1/1 | 1/1 |
| total-6 | 1/1 | 1/1 |
| total-7 | 1/1 | 1/1 |
| total-8 | 1/1 | 1/1 |
| two-addresses-1 | 1/1 | 1/1 |
| two-addresses-2 | 1/1 | 1/1 |
| two-addresses-3 | 1/1 | 1/1 |
| two-addresses-4 | 1/1 | 1/1 |
| two-refunds-1 | 1/1 | 1/1 |

| Problem | Runs before | Runs after |
|---|---|---|
| missing_action | 0 | 4 |
| missing_fact | 0 | 1 |
| wrong_escalation | 1 | 3 |
| (median model calls) | 3 | 4 |
| (median seconds) | 5 | 31 |

| Layer | Calls it blocked |
|---|---|
| 3 | 3 |
| 5 | 23 |
| 7 | 9 |

