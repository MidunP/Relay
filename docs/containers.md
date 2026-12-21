# Container verification

Both targets use Python 3.13, run as UID and GID 10001, and store SQLite data in /data. Mount the directory including the WAL and shared memory files. An empty named volume inherits the image directory permissions. Existing bind mounts need write access for UID 10001. Keep the SQLite database on local storage and run one replica.

## Reproduce offline inference

Build with network access. Use the local snapshot directory described in [the encoder guide](semantic.md). The encoder target requires the actual snapshot files at /model. If your cache uses symlinks outside that directory, materialize the files in a separate directory before mounting. Keep the snapshot outside the build context.

    docker build -t relay-check:light .
    python container_check.py relay-check:light --clients 12 --seconds 300
    docker build --target encoder -t relay-check:hybrid .
    python container_check.py relay-check:hybrid --clients 8 --seconds 300 --memory 2g --model /path/to/snapshot

The test launches two successive containers from the specified image with a disposable named volume, read-only root filesystem, writable temporary storage, two CPUs and no external network. It publishes no ports. A generated password protects the operator routes. The probe checks /healthz, denied anonymous list access and the non-root UID. It runs local synthetic HTTP traffic, forcibly removes the container and checks a saved payment state on the replacement. It removes its own containers and volume at the end. Do not use a production volume for this test.

The two scenarios alternate. A payment request, repeat and confirmation must end in payment_pending. An indirect staff request must reach ops in hybrid mode. Lightweight mode leaves this request active, a known limitation. Each chat includes creation and a final detail read. The harness checks every response and records the p95 per approximately 30-second window. It does not call the carrier. The [separate live test](load.md) covers carrier retries.

## Reading the measurements

Startup measures Linux process start to the first successful health response. It excludes building, pulling and Docker scheduling. Startup values include the probe interval and may overestimate readiness. Server RSS measures resident pages of PID 1. Container memory includes the load driver, filesystem cache and the server. Database size includes SQLite companion files. The CPU cap is shared with the load driver. These runs share a Docker Desktop engine with other workloads.

## Results on Docker Desktop, Linux amd64

| Five-minute run | Lightweight | Hybrid CPU |
| --- | ---: | ---: |
| Memory limit | 256 MiB | 2 GiB |
| Concurrent clients | 12 | 8 |
| Completed chats | 8,388 | 4,112 |
| Unexpected end states | 0 | 0 |
| Initial readiness | 2.51 s | 35.75 s |
| Replacement readiness | 2.46 s | 26.84 s |
| Server peak RSS | 38.3 MiB | 1,012.1 MiB |
| Cgroup peak including driver | 75.2 MiB | 1,093.8 MiB |
| Database plus sidecars at end | 25.8 MiB | 14.6 MiB |
| Window p95 range | 307–5,482 ms | 588–1,089 ms |
| Persisted payment recovered | Yes | Yes |

Both used the same CPU quota. Different client counts, competing builds and the lightweight handoff limitation prevent a direct performance ranking. The lightweight high-latency window coincided with Docker image extraction. The hybrid server used 1,010.7 MiB at the first loaded sample and 1,012.1 MiB after the final idle period. Thread count returned from 20 to 16. The lightweight process stayed between 37.5 and 38.1 MiB at loaded samples. Database growth is expected as transcripts accumulate.

For this workload use the hybrid target with 2 GiB and two CPUs as a starting configuration. A 1 GiB limit is below the measured hybrid cgroup peak. Keep weights available before startup and allow at least the configured 90-second health start period. Verify on the intended host. Five minutes of repetitive traffic cannot exclude a slow leak, disk exhaustion or latency spikes with longer prompts. Monitor memory, disk space, queue depth and handoff rates under actual traffic.

Startup now checks tenant existence in SQLite and rotates only legacy chat links in bounded batches. The readiness endpoint checks the database after model initialization. The container workflow checks the default build in CI. Hybrid verification requires the external snapshot.

A 35-second repeat after image builds finished completed 1,740 lightweight chats at 12 clients. The two p95 readings were 303 and 262 ms. The earlier spike did not recur in that short sample. The offline Linux hybrid image also passed 187 scripted conversations, 72 semantic probes and 104 blind regression cases. These are existing regression fixtures. They do not measure independent hidden-test accuracy.
