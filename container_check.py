"""Isolated Docker readiness, steady traffic and restart test. No published ports."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid


def exercise(seconds, clients, previous):
    import base64
    from concurrent.futures import ThreadPoolExecutor
    import json
    import math
    import urllib.request as http
    import urllib.error

    auth = base64.b64encode(("ops:" + os.environ["OPS_PASSWORD"]).encode()).decode()

    def call(path, body=None, authorized=True):
        req = http.Request(
            "http://127.0.0.1:8080" + path,
            None if body is None else json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        if authorized:
            req.add_header("Authorization", "Basic " + auth)
        with http.urlopen(req, timeout=15) as response:
            return json.load(response)

    start = time.monotonic()
    while True:
        try:
            if call("/healthz", authorized=False)["status"] == "ok":
                break
        except OSError:
            pass
        if time.monotonic() - start > 120:
            raise TimeoutError("startup")
        time.sleep(0.1)
    boot = float(Path("/proc/uptime").read_text().split()[0])
    launched = int(Path("/proc/1/stat").read_text().split()[21]) / os.sysconf(
        "SC_CLK_TCK"
    )
    print("process_to_ready_s", round(boot - launched, 2), flush=True)
    assert os.getuid() == 10001
    try:
        call("/api/list", authorized=False)
        raise AssertionError("anonymous ops access")
    except urllib.error.HTTPError as exc:
        assert exc.code == 401

    def sample():
        stats = dict(
            line.split(":", 1)
            for line in Path("/proc/1/status").read_text().splitlines()
            if ":" in line
        )
        cg = Path("/sys/fs/cgroup")

        def mib(file):
            return round(int(file.read_text()) / 1048576, 1) if file.exists() else None

        print(
            "rss_MiB",
            round(int(stats["VmRSS"].split()[0]) / 1024, 1),
            "rss_peak_MiB",
            round(int(stats["VmHWM"].split()[0]) / 1024, 1),
            "threads",
            stats["Threads"].strip(),
            "current/peak_MiB",
            mib(cg / "memory.current"),
            mib(cg / "memory.peak"),
            "db_MiB",
            round(
                sum(p.stat().st_size for p in Path("/data").glob("relay.db*"))
                / 1048576,
                1,
            ),
            flush=True,
        )

    sample()
    if previous:
        assert call("/api/conversations/" + previous)["state"] == "payment_pending"
        print("restart persisted")
        return
    hybrid = bool(os.getenv("RELAY_ENCODER_PATH"))

    def chat(i):
        t = time.monotonic()
        cid = call("/api/demo", {"scenario": "missed"})["id"]
        route = "/api/conversations/" + cid
        if i % 2:
            turns = ["I need a conversation with your team leader."]
            expected = "ops" if hybrid else "active"
        else:
            turns = ["send a payment link", "repeat please", "yes"]
            expected = "payment_pending"
        for msg in turns:
            assert call(route + "/messages", {"text": msg})["messages"]
        state = call(route)["state"]
        assert state == expected, (state, expected)
        return cid, 1000 * (time.monotonic() - t)

    first = chat(0)[0]
    Path("/data/probe-id").write_text(first)
    started = time.monotonic()
    count = 0
    with ThreadPoolExecutor(clients) as pool:
        while count == 0 or time.monotonic() - started < seconds:
            times = []
            until = min(started + seconds, time.monotonic() + 30)
            while not times or time.monotonic() < until:
                times.extend(
                    ms for _, ms in pool.map(chat, range(count, count + clients))
                )
                count += clients
            print(
                "seconds",
                round(time.monotonic() - started),
                "chats",
                count,
                "p95_ms",
                round(sorted(times)[math.ceil(len(times) * 0.95) - 1]),
                flush=True,
            )
            assert call("/healthz")["status"] == "ok"
            sample()
    time.sleep(3)
    sample()


def run(args):
    name = "relay-check-" + uuid.uuid4().hex[:12]

    def docker(*command, **kw):
        return subprocess.run(["docker", *command], check=True, **kw)

    env = dict(os.environ, OPS_PASSWORD=uuid.uuid4().hex)
    options = [
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        "/tmp:size=128m",
        "--cpus",
        "2",
        "--memory",
        args.memory,
        "--memory-swap",
        args.memory,
        "--env",
        "OPS_PASSWORD",
        "--volume",
        name + ":/data",
        "--name",
        name,
    ]
    if args.model:
        options.extend(
            [
                "--mount",
                "type=bind,src="
                + str(args.model.resolve(strict=True))
                + ",dst=/model,readonly",
            ]
        )
    docker("volume", "create", name)
    try:
        for attempt in range(2):
            docker("run", "-d", *options, args.image, env=env)
            try:
                docker(
                    "exec",
                    "-i",
                    name,
                    "python",
                    "-u",
                    "-",
                    "--inside",
                    str(args.seconds),
                    str(args.clients),
                    str(attempt),
                    input=Path(__file__).read_bytes(),
                )
            except subprocess.CalledProcessError:
                docker("logs", "--tail", "15", name)
                raise
            finally:
                docker("rm", "-f", name)
    finally:
        docker("volume", "rm", name)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        previous = Path("/data/probe-id").read_text() if int(sys.argv[4]) else None
        exercise(int(sys.argv[2]), int(sys.argv[3]), previous)
        sys.exit(0)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image")
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--clients", type=int, default=8)
    parser.add_argument("--memory", default="256m")
    parser.add_argument("--model", type=Path)
    args = parser.parse_args()
    if not 1 <= args.clients <= 64 or not 1 <= args.seconds <= 86400:
        parser.error("Use 1–64 clients and 1–86400 seconds")
    run(args)
