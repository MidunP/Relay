"""Optional live sandbox fault test. Use only a disposable, open shipment."""

import argparse
import datetime as dt
import json
import os
import re
import threading
import urllib.request as client
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch


def run(key, awb):
    # Use the real HTTP handlers, isolated from the desktop or deployed database.
    os.environ.update(DB=":memory:", ENABLE_EVAL="1", TMS_KEY="", OPS_PASSWORD="")
    import server
    import tms

    def timeline():
        shipment = tms.request(key, "shipments/" + awb)
        return [e for e in shipment["timeline"] if e["event"] == "REATTEMPT_SCHEDULED"]

    if timeline():
        raise RuntimeError("Use a fresh sandbox AWB without an earlier reattempt")

    target = server.today() + dt.timedelta(days=1)
    if target.weekday() == 6:
        target += dt.timedelta(days=1)

    original = client.urlopen
    attempts = []
    dropped = False

    def transport(req, *args, **kwargs):
        nonlocal dropped
        if not req.full_url.endswith("/reattempt"):
            return original(req, *args, **kwargs)
        attempts.append((req.get_header("Idempotency-key"), req.data))
        response = original(req, *args, **kwargs)
        if not dropped:
            with response:
                response.read()
            dropped = True
            raise TimeoutError("Simulated lost acknowledgement")
        return response

    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
        root = f"http://127.0.0.1:{http.server_port}/api/eval/conversations"

        def post(path, body):
            request = client.Request(
                root + path,
                json.dumps(body).encode(),
                {"Content-Type": "application/json"},
            )
            with original(request, timeout=150) as response:
                return json.load(response)

        threading.Thread(target=http.serve_forever, daemon=True).start()
        try:
            conversation = post("", {"awb": awb, "tms_api_key": key})
            path = "/" + conversation["conversation_id"] + "/messages"
            reply = post(path, {"text": str(target) + " evening"})
            if not any(str(target) in item["text"] for item in reply["messages"]):
                raise RuntimeError("Expected a dated booking proposal")
            with (
                patch("tms.u.urlopen", transport),
                ThreadPoolExecutor(max_workers=4) as pool,
            ):
                replies = list(
                    pool.map(lambda _: post(path, {"text": "yes"}), range(4))
                )
        finally:
            http.shutdown()
    events = timeline()
    replies_sent = sum(bool(r["messages"]) for r in replies)
    print(
        f"Discarded success: {dropped}. Attempts: {len(attempts)}. Distinct requests: {len(set(attempts))}. Bookings: {len(events)}. Confirmations: {replies_sent}."
    )
    if not (
        dropped
        and len(attempts) >= 2
        and len(set(attempts)) == 1
        and attempts[0][0]
        and len(events) == 1
        and str(target) in events[0]["detail"]
        and "evening" in events[0]["detail"]
        and replies_sent == 1
    ):
        raise RuntimeError(
            "Live verification failed. Check the shipment before retrying."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--awb", required=True)
    parser.add_argument("--confirm-sandbox-write", action="store_true", required=True)
    args = parser.parse_args()
    if not os.getenv("TMS_KEY") or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", args.awb):
        parser.error("Set TMS_KEY and supply a valid sandbox AWB")
    run(os.environ["TMS_KEY"], args.awb)
