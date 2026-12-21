"""Local HTTP workload, temporary on-disk database, no carrier calls."""

import argparse
from collections import Counter
import sys
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
import tempfile
import threading
import time
import urllib.request as http
from pathlib import Path


def peak_mib():
    if os.name == "nt":
        import ctypes as c

        counters = (c.c_size_t * 12)()
        handle = c.c_void_p(-1)
        if not c.windll.psapi.GetProcessMemoryInfo(
            handle, c.byref(counters), c.sizeof(counters)
        ):
            raise OSError("GetProcessMemoryInfo")
        return round(counters[8 // c.sizeof(c.c_size_t)] / 2**20, 1)
    import resource

    return round(
        resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        / (2**20 if sys.platform == "darwin" else 1024),
        1,
    )


def run(directory, workers, count):
    if "server" in sys.modules:
        raise RuntimeError("Start a fresh process to isolate the benchmark database")
    os.environ.update(
        DB=str(Path(directory) / "load.db"),
        TMS_KEY="",
        ENABLE_EVAL="1",
        OPS_PASSWORD="",
    )
    started = time.perf_counter()
    import server as s

    print(
        "startup_s",
        round(time.perf_counter() - started, 2),
        "peak_MiB",
        peak_mib(),
        "encoder",
        bool(s.model.router),
        flush=True,
    )
    failures = 0
    with s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler) as listener:
        threading.Thread(target=listener.serve_forever, daemon=True).start()

        def post(cid, text):
            url = f"http://127.0.0.1:{listener.server_port}/api/eval/conversations/{cid}/messages"
            req = http.Request(
                url,
                json.dumps({"text": text}).encode(),
                {"Content-Type": "application/json"},
            )
            with http.urlopen(req, timeout=30) as res:
                if not json.load(res)["messages"]:
                    raise ValueError("missing reply")

        try:
            for mode in ("rules", "semantic"):
                ids = [
                    s.create(
                        dict(
                            awb=f"{mode}{i}",
                            brand="Load",
                            customer={},
                            reason_code="CUSTOMER_NOT_REACHABLE",
                            address={"city": "Mumbai"},
                        ),
                        "",
                        evaluation=True,
                    )["id"]
                    for i in range(count)
                ]

                def client(cid):
                    start = time.perf_counter()
                    try:
                        if mode == "rules":
                            post(cid, "send a payment link")
                            post(cid, "repeat please")
                            post(cid, "yes")
                        else:
                            post(cid, "I need a conversation with your team leader.")
                        result = "ok"
                    except Exception as exc:
                        result = type(exc).__name__
                    return (time.perf_counter() - start) * 1000, result

                start = time.perf_counter()
                cpu = time.process_time()
                with ThreadPoolExecutor(workers) as pool:
                    rows = list(pool.map(client, ids))
                elapsed = time.perf_counter() - start
                cores = (time.process_time() - cpu) / elapsed
                times = sorted(ms for ms, _ in rows)

                outcomes = Counter(s.read("id=?", (cid,))[0]["state"] for cid in ids)
                expected = (
                    "payment_pending"
                    if mode == "rules"
                    else ("ops" if s.model.router else "active")
                )
                errors = sum(status != "ok" for _, status in rows)
                misses = count - outcomes[expected]
                failures += errors + misses
                print(
                    mode,
                    "chats",
                    count,
                    "clients",
                    workers,
                    "chats/s",
                    round(count / elapsed, 1),
                    "p50/p95/max_ms",
                    [round(times[math.ceil(count * q) - 1]) for q in (0.50, 0.95, 1)],
                    "cpu_cores",
                    round(cores, 2),
                    "peak_MiB",
                    peak_mib(),
                    "errors",
                    errors,
                    "states",
                    dict(outcomes),
                    flush=True,
                )
            if s.model.router:
                from semantic_eval import PROBES
                from semantic import eligible

                times = []
                for phrases in PROBES.values():
                    for phrase in phrases:
                        if not eligible(phrase):
                            continue
                        started = time.perf_counter()
                        if s.model.router.predict(phrase) is None:
                            failures += 1
                        times.append(1000 * (time.perf_counter() - started))
                times.sort()
                print(
                    "serial_encoder",
                    len(times),
                    "p50/p95/max_ms",
                    [
                        round(times[math.ceil(len(times) * q) - 1], 1)
                        for q in (0.5, 0.95, 1)
                    ],
                )
        finally:
            listener.shutdown()
            s.db.close()
    return int(failures > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", type=int, default=16)
    parser.add_argument("--chats", type=int, default=96)
    args = parser.parse_args()
    if not 1 <= args.clients <= 64 or not 1 <= args.chats <= 5000:
        parser.error("Use 1–64 clients and 1–5000 chats")
    with tempfile.TemporaryDirectory() as directory:
        raise SystemExit(run(directory, args.clients, args.chats))
