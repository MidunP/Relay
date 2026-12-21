import datetime
import json
import os
import threading
import unittest
from unittest.mock import MagicMock, patch

os.environ.update(DB=":memory:", ENABLE_EVAL="1", TMS_KEY="", OPS_PASSWORD="")
import server as s


class Checks(unittest.TestCase):
    def setUp(self):
        self.e = dict(
            awb="TEST",
            brand="Pilot",
            customer={},
            address={"city": "Delhi"},
            reason_code="CUSTOMER_NOT_REACHABLE",
        )
        self.c = s.start(self.e)
        self.api = MagicMock()

    def turn(self, t):
        s.turn(self.c, t, s.model, self.api)

    def test_stop(self):
        self.turn("STOP")
        self.turn("Yes")
        self.api.assert_called_once_with("opt_out", {})
        self.assertEqual(self.c["state"], "blocked")

    def test_desk(self):
        self.c["state"] = "human"
        self.turn("tomorrow morning")
        self.assertEqual(self.c["events"][-1][1], "customer")

    def test_reminder(self):
        for t in [1800, 1805, 3600, 4200]:
            s.tick(self.c, t)
        self.assertEqual(len(self.c["events"]), 4)
        self.assertEqual(self.c["state"], "ops")

    @patch("agent.today", return_value=datetime.date(2026, 12, 26))
    def test_sunday(self, _):
        self.turn("Tomorrow morning")
        self.turn("yes")
        self.api.assert_not_called()

    def test_pin(self):
        self.api.return_value = False
        self.turn("Flat 7, Gandhi Road, near Bank, 110001")
        self.turn("yes")
        self.api.assert_called_once_with("pin", "110001")

    @patch("server.time.sleep")
    @patch("server.u.urlopen")
    def test_lost_response(self, open_, sleep):
        seen = set()

        def transport(req, **kw):
            seen.add(req.get_header("Idempotency-key"))
            if open_.call_count == 1:
                raise TimeoutError()
            res = MagicMock()
            res.__enter__.return_value.read.return_value = b"{}"
            return res

        open_.side_effect = transport
        s.request("test", "shipments/TEST/reattempt", {}, "stable")
        self.assertEqual(open_.call_count, 2)
        self.assertEqual(seen, {"stable"})

    @patch("agent.today", return_value=datetime.date(2026, 12, 21))
    def test_http(self, _):
        with (
            s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler) as http,
            patch("server.request", return_value={"data": [self.e]}) as req,
        ):
            threading.Thread(target=http.serve_forever, daemon=True).start()
            root = "http://127.0.0.1:%d" % http.server_port

            def post(path, b):
                return json.load(
                    s.u.urlopen(
                        s.u.Request(
                            root + "/api/eval/conversations" + path,
                            json.dumps(b).encode(),
                            {"Content-Type": "application/json"},
                        )
                    )
                )

            try:
                self.assertIn(b"Relay", s.u.urlopen(root).read())
                cid = post("", dict(awb="TEST", tms_api_key="demo"))["conversation_id"]
                for t in ["kal shaam", "no", "yes", "tomorrow morning", "yes", "yes"]:
                    post("/" + cid + "/messages", dict(text=t))
                self.assertEqual(req.call_count, 2)
                self.assertEqual(req.call_args.args[2]["slot"], "morning")
            finally:
                http.shutdown()


class EdgeCases(unittest.TestCase):
    def setUp(self):
        clock = patch("agent.today", return_value=datetime.date(2026, 12, 21))
        clock.start()
        self.addCleanup(clock.stop)
        self.e = dict(
            awb="EDGE",
            brand="Pilot",
            customer={},
            address={"city": "Delhi"},
            reason_code="CUSTOMER_NOT_REACHABLE",
        )

    def play(self, *texts):
        c = s.start(self.e)
        calls = []

        def api(a, d):
            if a == "pin":
                return d == "110001"
            calls.append((a, d))

        for t in texts:
            s.turn(c, t, s.model, api)
        return c, calls

    def test_ambiguous(self):
        for text in [
            "tomorrow morning or evening",
            "not tomorrow morning",
            "tomorrow evening instead of morning",
            "next Tuesday morning",
            "tomorrow or today afternoon",
            "2026-12-29 evening",
            "2026-02-31 morning",
            "tomorrow morning 9am",
            "tomorrow evening nahi",
            "Sunday morning",
        ]:
            with self.subTest(text=text):
                self.assertFalse(self.play(text, "yes")[1])

    def test_weekday_iso(self):
        for text in [
            "Tuesday evening",
            "2026-12-22 evening",
            "kal shaam",
            "நாளை மாலை",
            "कल शाम",
            "Hello! Tomorrow evening",
        ]:
            with self.subTest(text=text):
                c, calls = self.play(text, "yes")
                self.assertEqual(calls[0][1]["date"], "2026-12-22")
                self.assertEqual(calls[0][1]["slot"], "evening")

    def test_correction(self):
        c, calls = self.play("tomorrow morning", "evening", "go ahead")
        self.assertEqual(calls[0][1]["slot"], "evening")

    def test_fragments(self):
        self.e["reason_code"] = "ADDRESS_ISSUE"
        c, calls = self.play(
            "Flat 14, Lake Road", "near Metro Gate", "999999", "110001", "yes"
        )
        self.assertEqual(
            calls,
            [
                (
                    "address_update",
                    dict(
                        line1="Flat 14, Lake Road",
                        landmark="Metro Gate",
                        city="Delhi",
                        pincode="110001",
                    ),
                )
            ],
        )

    def test_negation(self):
        for text in [
            "don't cancel",
            "I do not want to return it",
            "cancel mat karo",
            "don't want prepaid",
            "I can't pay online",
        ]:
            with self.subTest(text=text):
                self.assertFalse(self.play(text, "yes", "yes")[1])

    def test_stop_variants(self):
        for text in ["Please STOP", "stop messaging me", "संदेश बंद", "செய்தி அனுப்ப வேண்டாம்"]:
            c, calls = self.play("tomorrow morning", text, "yes")
            self.assertEqual(calls, [("opt_out", {})])
            self.assertEqual(c["state"], "blocked")

    def test_pending_payment(self):
        c, calls = self.play("pay online", "yes")
        self.assertEqual(c["state"], "payment_pending")

    def test_retry_after_failure(self):
        c = s.create(self.e, "recovery")
        with patch("server.request", side_effect=[TimeoutError(), {}]) as req:
            s.turn(c, "tomorrow morning", s.model, s.adapter(c))
            with self.assertRaises(TimeoutError):
                s.turn(c, "yes", s.model, s.adapter(c))
            stored = s.read("id=?", (c["id"],))[0]
            stored["retry"]["due"] = 0
            s.save(stored)
            with patch("server.today", return_value=datetime.date(2026, 12, 21)):
                s.recover(c["id"])
                s.recover(c["id"])
            self.assertEqual(req.call_count, 2)
            self.assertEqual(*req.call_args_list)
            self.assertEqual(s.read("id=?", (c["id"],))[0]["state"], "resolved")

    def test_page_isolation(self):
        for i in range(51):
            s.create(dict(self.e, awb="PAGE" + str(i)), "")
        s.create(dict(self.e, awb="PAGEprivate"), "another tenant")
        data = s.desk("q=page&page=2")
        self.assertEqual(data["total"], 51)
        self.assertEqual(len(data["items"]), 1)
        self.assertNotIn("events", data["items"][0])
        self.assertEqual(s.desk("q=page&state=resolved")["total"], 0)
