"""Integration tests for duplicate delivery, interrupted writes and consent persistence."""

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

os.environ.update(DB=":memory:", ENABLE_EVAL="1", TMS_KEY="", OPS_PASSWORD="")
import server as s


def event(awb, phone=None):
    return dict(
        awb=awb,
        brand="Pilot",
        customer={"phone": phone},
        reason_code="CUSTOMER_NOT_REACHABLE",
        address={"city": "Delhi"},
    )


class Consent(unittest.TestCase):
    def test_scope_and_prior_contact(self):
        first = s.create(event("A", "+91 90000 12345"), "brand-a")
        other = s.create(event("B", "9000012345"), "brand-a")
        with patch("server.request", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                s.turn(first, "STOP", s.model, s.adapter(first))
        self.assertEqual(s.read("id=?", (other["id"],))[0]["state"], "blocked")
        later = s.create(event("C", "09000012345"), "brand-a")
        self.assertEqual(later["state"], "blocked")
        self.assertFalse(any(e[1] == "agent" for e in later["events"]))
        self.assertNotIn("9000012345", json.dumps(later))
        self.assertNotIn("contact", s.detail_view(later))
        self.assertEqual(
            s.create(event("D", "9000012345"), "brand-b")["state"], "waiting"
        )
        self.assertEqual(s.create(event("E", None), "brand-a")["state"], "waiting")

    def test_recover_stop_without_key(self):
        c = s.create(event("STOP-RESTART"), "lost-key", evaluation=True)
        del s.secrets[c["scope"]]
        with self.assertRaises(RuntimeError):
            s.turn(c, "STOP", s.model, s.adapter(c))
        saved = s.read("id=?", (c["id"],))[0]
        self.assertEqual(saved["state"], "blocked")
        saved["retry"]["due"] = 0
        s.save(saved)
        with patch("server.request", return_value={}) as request:
            s.recover(c["id"])
            request.assert_not_called()
            s.evaluation_start("lost-key", c["awb"])
            s.recover(c["id"])
            request.assert_called_once_with(
                "lost-key", "shipments/STOP-RESTART/opt-out", {}, c["id"] + "-opt-out"
            )
        saved = s.read("id=?", (c["id"],))[0]
        self.assertNotIn("retry", saved)
        self.assertEqual(saved["state"], "blocked")
        self.assertEqual(saved["events"][-1][1], "system")

    def test_invalid_pin_response(self):
        c = s.create(event("BADPIN"), "pin")
        for response in [
            {"valid": False, "serviceable": True},
            {"serviceable": "false"},
            {},
        ]:
            with patch("server.request", return_value=response):
                self.assertFalse(s.adapter(c)("pin", "999999"))
        with patch(
            "server.request",
            side_effect=urllib.error.HTTPError("url", 404, "unknown PIN", {}, None),
        ):
            self.assertFalse(s.adapter(c)("pin", "999999"))


class Recovery(unittest.TestCase):
    def test_process_exit_after_remote_commit(self):
        # A file in a temporary directory represents the durable remote receipt.
        # Exit without closing SQLite or running a Python finally block.
        child = """
import json,os,sys
from pathlib import Path
import server as s
def event(awb):return dict(awb=awb,brand="Pilot",customer={},reason_code="COD_NOT_READY",address={"city":"Delhi"})
def remote(key,path,body,idem):
    receipt=json.dumps([path,body,idem])
    file=Path(os.environ['DB']+'.receipt')
    if file.exists():
        assert receipt==file.read_text()
    else:
        file.write_text(receipt)
        os._exit(73)
s.request=remote
if sys.argv[1]=='commit':
    c=s.create(event('CRASH'),'crash-test',evaluation=True)
    for text in ('pay online','yes'):s.turn(c,text,s.model,s.adapter(c))
else:
    c=s.evaluation_start('crash-test','CRASH')
    assert c['state']=='review' and c['retry']['attempts']==0
    c['retry']['due']=0
    s.save(c)
    s.recover(c['id'])
    s.recover(c['id'])
    saved=s.read()[0]
    assert saved['state']=='payment_pending' and 'retry' not in saved
    assert sum(e[2]=='Acknowledged prepaid' for e in saved['events'])==1
"""
        with tempfile.TemporaryDirectory() as temp:
            env = dict(os.environ, DB=str(Path(temp) / "case.db"))
            for stage, code in [("commit", 73), ("restore", 0)]:
                result = subprocess.run(
                    [sys.executable, "-c", child, stage],
                    env=env,
                    capture_output=True,
                    timeout=15,
                )
                self.assertEqual(
                    result.returncode, code, result.stderr.decode(errors="replace")
                )

    def test_expired_write(self):
        c = s.create(event("EXPIRED"), "expire")
        c.update(
            action="reattempt",
            state="review",
            payload={"date": "2020-01-01"},
            retry={"due": 0, "attempts": 0},
        )
        s.save(c)
        with patch("server.request") as req:
            s.recover(c["id"])
            req.assert_not_called()
        self.assertNotIn("retry", s.read("id=?", (c["id"],))[0])

    def test_retry_limit(self):
        c = s.create(event("FAIL"), "fail")
        c.update(
            action="prepaid",
            state="review",
            payload={"mode": "prepaid"},
            retry={"due": 0, "attempts": 0},
        )
        s.save(c)
        with patch("server.request", side_effect=TimeoutError) as req:
            for _ in range(5):
                current = s.read("id=?", (c["id"],))[0]
                if current.get("retry"):
                    current["retry"]["due"] = 0
                    s.save(current)
                s.recover(c["id"])
            self.assertEqual(req.call_count, 3)
            self.assertEqual(len({call.args[-1] for call in req.call_args_list}), 1)
        self.assertNotIn("retry", s.read("id=?", (c["id"],))[0])

    @patch("agent.today", return_value=dt.date(2026, 12, 21))
    def test_concurrent_http_confirmations(self, _):
        c = s.create(event("RACE"), "race", evaluation=True)
        with (
            s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler) as server,
            patch("server.request", return_value={}) as req,
        ):
            url = f"http://127.0.0.1:{server.server_port}/api/eval/conversations/{c['id']}/messages"
            threading.Thread(target=server.serve_forever, daemon=True).start()

            def send(text):
                body = json.dumps({"text": text}).encode()
                with urllib.request.urlopen(
                    urllib.request.Request(
                        url, body, {"Content-Type": "application/json"}
                    ),
                    timeout=5,
                ) as r:
                    return json.load(r)["messages"]

            try:
                send("tomorrow evening")
                with ThreadPoolExecutor(max_workers=5) as pool:
                    results = list(pool.map(send, ["yes"] * 5))
                self.assertEqual(sum(bool(r) for r in results), 1)
                self.assertEqual(req.call_count, 1)
            finally:
                server.shutdown()


class InterruptedConversation(unittest.TestCase):
    """Exercise actual HTTP handling, persistence and the retry worker locally."""

    def setUp(self):
        server = self.enterContext(s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.cid = s.create(event(self._testMethodName), "faults", evaluation=True)[
            "id"
        ]
        self.url = f"http://127.0.0.1:{server.server_port}/api/eval/conversations/{self.cid}/messages"
        self.remote = self.enterContext(patch("server.request"))

    def send(self, text, expected=200):
        req = urllib.request.Request(
            self.url,
            json.dumps({"text": text}).encode(),
            {"Content-Type": "application/json"},
        )
        try:
            result = urllib.request.urlopen(req, timeout=5)
        except urllib.error.HTTPError as exc:
            result = exc
        with result:
            self.assertEqual(result.status, expected)
            return json.load(result)

    def current(self):
        return s.read("id=?", (self.cid,))[0]

    def recover_now(self):
        c = self.current()
        if c.get("retry"):
            c["retry"]["due"] = 0
            s.save(c)
        s.recover(self.cid)

    def interrupted(self):
        self.send("please send a payment link")
        self.send("repeat please")
        self.remote.side_effect = TimeoutError
        self.send("yes", 503)
        self.assertIn("retry", self.current())
        self.remote.side_effect = None

    def test_customer_withdraws_before_retry(self):
        self.interrupted()
        self.send("wait, I changed my mind")
        self.send("yes")
        self.recover_now()
        self.assertEqual(self.remote.call_count, 1)
        self.assertEqual(self.current()["state"], "ops")
        self.assertNotIn("retry", self.current())

    def test_duplicate_confirmation_during_uncertainty(self):
        self.interrupted()
        self.send("yes")
        self.assertEqual(self.remote.call_count, 1)
        self.recover_now()
        self.recover_now()
        first, second = self.remote.call_args_list
        self.assertEqual(first, second)
        self.assertEqual(self.current()["state"], "payment_pending")

    def test_stop_supersedes_unconfirmed_payment(self):
        self.interrupted()
        self.assertEqual(self.send("STOP")["messages"], [])
        self.recover_now()
        self.assertEqual(self.send("yes")["messages"], [])
        self.assertEqual(self.current()["state"], "blocked")
        self.assertEqual(
            [call.args[1].split("/")[-1] for call in self.remote.call_args_list],
            ["payment-mode", "opt-out"],
        )

    def test_pin_timeout_preserves_street_without_writing(self):
        self.remote.side_effect = [TimeoutError(), {"serviceable": True}, {}]
        self.send("Flat 24, Cedar Lane")
        self.send("near Blue Library")
        self.send("110001")
        self.send("yes")
        self.assertEqual(self.remote.call_count, 1)
        self.assertNotIn("retry", self.current())
        self.send("110001")
        self.send("yes")
        self.assertEqual(self.current()["state"], "resolved")
        self.assertEqual(
            self.remote.call_args.args[2],
            dict(
                line1="Flat 24, Cedar Lane",
                landmark="Blue Library",
                city="Delhi",
                pincode="110001",
            ),
        )

    def test_persistent_pin_outage(self):
        self.remote.side_effect = TimeoutError
        self.send("Flat 24, Cedar Lane near Blue Library")
        for _ in range(3):
            self.send("110001")
        self.send("yes")
        self.assertEqual(self.current()["state"], "ops")
        self.assertTrue(
            all(
                call.args[1].startswith("pincodes/")
                for call in self.remote.call_args_list
            )
        )


class TimingAndValidation(unittest.TestCase):
    def test_retry_after_formats(self):
        import tms

        with patch("tms.time.time", return_value=0):
            self.assertEqual(tms.retry_after("Thu, 01 Jan 1970 00:00:42 GMT"), 42)
            self.assertEqual(tms.retry_after("3"), 3)
            for value in ["invalid", "nan", "inf", None]:
                self.assertEqual(tms.retry_after(value), 5)

    def test_sliding_minute(self):
        from unittest.mock import MagicMock

        import tms

        clock = 0
        starts = []

        def advance(seconds):
            nonlocal clock
            clock += seconds

        def remote(*args, **kwargs):
            starts.append(clock)
            r = MagicMock()
            r.__enter__.return_value.read.return_value = b"{}"
            return r

        with (
            patch("tms.next_start", {}),
            patch("tms.time.monotonic", side_effect=lambda: clock),
            patch("tms.time.sleep", side_effect=advance),
            patch("tms.u.urlopen", side_effect=remote),
        ):
            for _ in range(91):
                tms.request("virtual", "ndr")
            for i in range(30, len(starts)):
                self.assertGreaterEqual(starts[i] - starts[i - 30], 60)
            before = clock
            tms.request("other-tenant", "ndr")
            self.assertEqual(before, clock)

    def test_invalid_input_has_no_effect(self):
        with (
            s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler) as server,
            patch("server.request") as req,
        ):
            root = f"http://127.0.0.1:{server.server_port}/api/eval/conversations"
            threading.Thread(target=server.serve_forever, daemon=True).start()
            c = s.create(event("VALIDATION"), "testing", evaluation=True)
            url = root + "/" + c["id"] + "/messages"
            try:
                for path, body in [
                    (root, {}),
                    (root, {"tms_api_key": "bad\nkey", "awb": "X"}),
                    (root, {"tms_api_key": "key", "awb": 12}),
                    (url, []),
                    (url, {"text": None}),
                    (url, {"text": ""}),
                    (url, {"text": " "}),
                    (url, {"text": "x" * 1501}),
                    (url, {"text": "\x00"}),
                    (url, {"text": "\ud800"}),
                ]:
                    with self.subTest(body_type=type(body)):
                        data = json.dumps(body).encode()
                        with self.assertRaises(urllib.error.HTTPError) as error:
                            urllib.request.urlopen(
                                urllib.request.Request(
                                    path, data, {"Content-Type": "application/json"}
                                )
                            )
                        error.exception.close()
                        self.assertEqual(error.exception.code, 400)
                req.assert_not_called()
                self.assertEqual(s.read("id=?", (c["id"],))[0], c)
            finally:
                server.shutdown()


class ServerLimits(unittest.TestCase):
    def test_transient_keys_are_released(self):
        import gc

        identity = ("TEST", "transient")
        first = s.keyed_lock(identity)
        self.assertIs(first, s.keyed_lock(identity))
        del first
        gc.collect()
        self.assertNotIn(identity, s.locks)

    def test_full_listener_returns_retry_after(self):
        from unittest.mock import MagicMock

        with s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler) as listener:
            listener.capacity = threading.BoundedSemaphore(1)
            request = MagicMock()
            with listener.capacity:
                listener.process_request(request, ("127.0.0.1", 0))
            response = request.sendall.call_args.args[0]
            self.assertIn(b"503 Service Unavailable", response)
            self.assertIn(b"Retry-After: 2", response)
            request.close.assert_called_once()


class TenantStartup(unittest.TestCase):
    def test_legacy_token_batches_and_empty_tenant(self):
        tenant = s.scope("migration-test")
        self.assertFalse(s.prepare_tenant(tenant))
        rows = [s.create(event(f"MIGRATE{i}"), "migration-test") for i in range(68)]
        for c in rows[:-1]:
            c.pop("chat_token")
            s.save(c)
        self.assertTrue(s.prepare_tenant(tenant))
        tokens = {c["chat_token"] for c in s.read("scope=?", (tenant,))}
        self.assertEqual(len(tokens), len(rows))
        self.assertIn(rows[-1]["chat_token"], tokens)
        with patch("server.save") as save:
            self.assertTrue(s.prepare_tenant(tenant))
            save.assert_not_called()
