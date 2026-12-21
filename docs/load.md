# Load and carrier verification

## What failed

At a91d5eb, the local HTTP listener used a backlog of five. With 32 clients, 10 of 96 lightweight payment chats and 11 of 96 hybrid payment chats never left waiting. The hybrid handoff probe reached ops in 62 of 96 cases. Ten remained waiting and 24 reached the handler but stayed active under encoder contention. The payment p95 was approximately 20.55 seconds including errors.

The listener now queues bursts of up to 128 connections subject to OS limits, caps active handlers at 64 and returns 503 with Retry-After when saturated. SQLite uses write-ahead logging with FULL synchronization. Keep the database and its companion files on the same local persistent volume. Inactive conversation locks can be reclaimed. One encoder worker batches up to eight turns, routes results back to individual waiters and skips cancelled work. A queue timeout can still cause a fallback under heavier traffic.

## Local results

The harness runs loopback HTTP clients and the server in one Windows process with a temporary on-disk SQLite database. It precreates independent conversations, uses the real evaluation message handler and simulates carrier writes. The payment scenario sends a request, a repeat and a confirmation. The handoff scenario reuses one indirect staff request. The lightweight agent stays active on that phrase, so a successful HTTP response alone does not imply correct routing.

| Mode | Clients | Chats per scenario | Scenario | End state count | HTTP errors | Chats/s | Median / p95 ms | CPU cores | Peak MiB |
| --- | ---: | ---: | --- | --- | ---: | ---: | --- | ---: | ---: |
| Hybrid | 32 | 96 | Payment | 96 pending | 0 | 46.0 | 342 / 1044 | 1.20 | 940.1 |
| Hybrid | 32 | 96 | Handoff | 96 ops | 0 | 21.5 | 1380 / 1585 | 2.72 | 950.2 |
| Hybrid | 64 | 384 | Payment | 384 pending | 0 | 44.7 | 1069 / 1483 | 1.33 | 933.4 |
| Hybrid | 64 | 384 | Handoff | 384 ops | 0 | 28.5 | 1957 / 3328 | 3.30 | 933.4 |
| Lightweight | 64 | 384 | Payment | 384 pending | 0 | 29.2 | 1516 / 2976 | 0.98 | 64.9 |
| Lightweight | 64 | 384 | Handoff | 384 active, zero ops | 0 | 145.9 | 426 / 589 | 1.09 | 64.9 |

Times cover complete local conversations. CPU is process CPU seconds divided by wall seconds. Memory is cumulative process peak working set including clients, not a container limit. The lightweight 64-client run overlapped other tests. These runs vary with host load and do not establish a speed ranking. They are short bursts, not an endurance test.

With cached weights the two hybrid starts took 24.83 and 25.12 seconds. A serial pass over 40 varied phrases after each workload measured encoder median 221 and 129 ms, p95 377 and 228 ms respectively. Allow startup and memory headroom. Measure inside the intended container before choosing a hosting tier. The default image does not bundle the encoder.

## Reproduce

Run from the repository root in a fresh process. For hybrid mode use the [local encoder setup](semantic.md). The command checks HTTP results and mode-specific end states. The lightweight active state is a documented capability gap.

    python load_check.py --clients 32 --chats 96
    python load_check.py --clients 64 --chats 384
    python -m unittest -q

## Live sandbox

Two fresh tenants, one run before and one after the changes. Each returned a first page of 50 open records with a next page. Each run used one unused shipment, four concurrent confirmations and one deliberately discarded successful response. In each run the carrier received two attempts with an identical idempotency key and body. The timeline contained one booking for the requested date and evening slot. One confirmation reached the client. See [live reproduction instructions](reliability.md).

Only the booking flow was exercised live in this phase. The 30 requests per minute per key sandbox quota applies to reads, retries and writes combined. Local throughput cannot predict live throughput. The tests cover one server process. In-memory locks and rate limits do not coordinate independent replicas.
