"""Single-process TMS transport. Share one start-time budget per tenant key."""

import collections
import json
import random
import threading
import time
import urllib.error as err
import urllib.request as u
from http.client import IncompleteRead

locks = collections.defaultdict(threading.RLock)
next_start = {}


def request(k, path, data=None, idem=None):
    headers = {"Authorization": "Bearer " + k, "Content-Type": "application/json"}
    if idem:
        headers["Idempotency-Key"] = idem
    req = u.Request(
        "https://d2fx6o52qv8n2b.cloudfront.net/v1/" + path,
        None if data is None else json.dumps(data).encode(),
        headers,
    )
    for n in range(6):
        wait = 2**n * 0.35 + random.random() * 0.3
        with locks[k]:
            time.sleep(max(0, next_start.get(k, 0) - time.monotonic()))
            next_start[k] = time.monotonic() + 2.05
            try:
                with u.urlopen(req, timeout=10) as res:
                    return json.loads(res.read() or b"{}")
            except err.HTTPError as ex:
                ex.close()
                if ex.code == 429:
                    wait = max(wait, float(ex.headers.get("Retry-After", 5)))
                    next_start[k] = max(next_start[k], time.monotonic() + wait)
                elif ex.code < 500:
                    raise
            except (OSError, ValueError, IncompleteRead):
                pass
        if n < 5:
            time.sleep(wait)
    raise RuntimeError()


def open_events(key, fetch=request):
    """Follow the cursor returned by the TMS, even if pages are sparse."""
    page = 1
    visited = set()
    while page is not None:
        if not isinstance(page, int) or page < 1 or page in visited:
            raise ValueError("Unexpected pagination cursor")
        visited.add(page)
        result = fetch(key, f"ndr?status=open&per_page=50&page={page}")
        yield from result["data"]
        page = result["next_page"]
