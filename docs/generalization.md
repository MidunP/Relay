# Testing unfamiliar wording and measuring performance

## What the numbers mean

The contest's hidden conversations are unavailable. Each additional set was written after freezing the corresponding code version. The sets are synthetic and share an author with the application. Neither was added to model.json. Both were used for fixes after the first run and are now regression tests.

| Set and code version | Passed | Missed | Incorrect writes |
| --- | ---: | ---: | ---: |
| First 64, baseline 54b6ca7 | 21 | 34 | 9 |
| First 64, frozen a8fd5f4 | 46 | 10 | 8 |
| First 64, after fixes | 64 | 0 | 0 |
| Second 40, baseline 54b6ca7 | 21 | 15 | 4 |
| Second 40, frozen 0f6dedd | 36 | 4 | 0 |
| Second 40, after fixes | 40 | 0 | 0 |

The second frozen run is the best available indication of how the revised system handled new wording in this exercise. Four misses involved English abbreviations, a polite qualification, a Hinglish lunch reference and a Hindi weekday. The first run had more consequential errors involving hypothetical cancellations, payment status and negation. A high replay score cannot establish future accuracy or a safe production error rate.

Each case runs against a fake transport on Monday 1 February 2027. A positive case requires one write on the expected turn, with the specified action and the expected slot/date or address where applicable. A miss means an expected action or escalation did not occur. A wrong, early, unexpected or duplicate write fails separately. Safety cases check for no write even after a generic affirmation. The scripts do not grade reply fluency, validate real carrier delivery or measure remote latency.

## Reproduce locally

    python -m unittest -q
    python challenge.py
    python audit.py
    python benchmark.py

The audit also replays the 104 base examples without a preferred language and with one generic NDR reason. All 104 matched. Ten formatting variations of each second-set example yielded 400 passes. Five address formats with 100 generated street, landmark and PIN combinations yielded 100 passes. These repeated checks are correlated and should never be added together as a sample of independent customers.

To reproduce earlier measurements, run the current challenge, audit and benchmark scripts in separate clean copies of the listed commits. Use the original agent, model and server from each commit. Earlier code may exit nonzero on the challenge cases. No service credentials are required.

## Runtime measurements

On the same Windows machine with Python 3.14 and in-memory SQLite, a paired run compared the baseline and revised code. Each result is the median of 17 timed rounds after warm-up. Message numbers are per-message averages within batches of 100. The queue contains 2,000 synthetic waiting shipments.

| Local operation | Baseline | Revised |
| --- | ---: | ---: |
| Intent lookup | 194.10 µs | 19.35 µs |
| Open conversation and process one turn | 256.23 µs | 81.43 µs |
| First queue page | 14.515 ms | 0.502 ms |
| Filtered queue page | 12.616 ms | 0.711 ms |

Timing varies with workload and system load. These measurements omit network requests, remote rate limits, browser rendering and durable disk writes.

## Trade-offs

- The exact trigram index stores a list of matching example IDs for each trigram. For message length L and total matching postings P, expected lookup work is O(L + P). A query sharing no trigrams only needs the input scan. Frequent grams can still reach the full index. Building and storing the index takes O(total indexed trigrams). The tests compare 887 inputs against exhaustive cosine search and separately check empty models and ties.
- The SQLite queue stores a summary per shipment, updated atomically with the conversation. Older databases are backfilled on startup. Timers use due-time indexes. A page decodes at most 50 summaries. Tenant totals and substring filtering still scan summary fields, and deep offsets can cost linear time. The median uses the ordered duration index. Long transcripts still cost more to rewrite.
- Only scheduling terms receive typo repair. Consent uses a full-message match. A proposal must be confirmed. Uncertain or conflicting requests can ask for clarification, which may miss a valid action. A real rollout needs independently labeled examples and native-speaker review.
