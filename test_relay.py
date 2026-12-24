import datetime
import json
import os
import threading
import unittest
import urllib.error as err
import urllib.request as u
from unittest.mock import MagicMock, patch

import policies
import tms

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
        self.assertEqual(self.c["events"][-1][2], s.say(self.c, "need_pin"))
        self.api.return_value = True
        self.turn("110002")
        self.assertEqual(self.api.call_count, 2)
        self.turn("yes")
        self.api.assert_called_with(
            "address_update",
            dict(
                line1="Flat 7, Gandhi Road",
                landmark="Bank",
                pincode="110002",
                city="Delhi",
            ),
        )

    def test_partial_address_asks_for_missing_landmark(self):
        self.turn("Flat 7, Gandhi Road, 110001")
        self.turn("yes")
        self.assertEqual(self.c["events"][-1][2], s.say(self.c, "need_landmark"))
        self.api.assert_called_once_with("pin", "110001")

    @patch("tms.time.sleep")
    @patch("tms.u.urlopen")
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
                    u.urlopen(
                        u.Request(
                            root + "/api/eval/conversations" + path,
                            json.dumps(b).encode(),
                            {"Content-Type": "application/json"},
                        )
                    )
                )

            try:
                self.assertIn(b"Relay", u.urlopen(root).read())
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


class Policies(unittest.TestCase):
    def setUp(self):
        self.c = s.demo_case("policy")
        self.api = MagicMock()

    def test_restricted_action_and_stop(self):
        s.turn(self.c, "UPI link please", s.model, self.api)
        self.assertEqual(self.c["state"], "ops")
        self.api.assert_not_called()
        s.turn(self.c, "STOP", s.model, self.api)
        self.api.assert_called_once_with("opt_out", {})

    def test_language_handoff(self):
        s.turn(self.c, "நாளை காலை", s.model, self.api)
        self.assertEqual(self.c["state"], "ops")
        self.assertEqual(self.c["lang"], "en")
        self.api.assert_not_called()

    def test_invalid_config(self):
        for value in [
            {"actions": ["refund"]},
            {"languages": []},
            {"tone": "custom"},
            {"action": []},
        ]:
            with self.assertRaises(ValueError):
                policies.validate({"Brand": value})

    @patch("agent.today", return_value=datetime.date(2026, 12, 21))
    def test_policy_at_confirmation(self, _):
        s.turn(self.c, "tomorrow evening", s.model, self.api)
        self.assertIsNotNone(self.c["pending"])
        restricted = policies.validate({"Demo Essentials": {"actions": []}})
        with patch.dict(policies.POLICIES, restricted):
            s.turn(self.c, "yes", s.model, self.api)
        self.api.assert_not_called()
        self.assertEqual(self.c["state"], "ops")


class Transport(unittest.TestCase):
    def test_sparse_pages(self):
        fetch = MagicMock(
            side_effect=[
                {"data": [1], "next_page": 3},
                {"data": [2], "next_page": None},
            ]
        )
        self.assertEqual(list(tms.open_events("k", fetch)), [1, 2])
        self.assertTrue(fetch.call_args.args[1].endswith("page=3"))

    def test_cursor_cycle(self):
        with self.assertRaises(ValueError):
            list(tms.open_events("k", lambda *_: {"data": [], "next_page": 1}))

    @patch("tms.time.sleep")
    @patch("tms.u.urlopen")
    def test_retry_budget(self, open_, sleep):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"{}"
        open_.side_effect = [
            err.HTTPError("url", 429, "slow", {"Retry-After": "7"}, None),
            err.HTTPError("url", 500, "error", {}, None),
            response,
        ]
        tms.request("retry-test", "ndr")
        self.assertEqual(open_.call_count, 3)
        self.assertIn(7, [c.args[0] for c in sleep.call_args_list])

    @patch("tms.time.sleep")
    @patch("tms.u.urlopen")
    def test_permanent_failure(self, open_, sleep):
        open_.side_effect = err.HTTPError("url", 400, "invalid", {}, None)
        with self.assertRaises(err.HTTPError):
            tms.request("invalid", "ndr")
        self.assertEqual(open_.call_count, 1)


class Channels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.root = f"http://127.0.0.1:{cls.http.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def post(self, path, data):
        with u.urlopen(
            u.Request(
                self.root + path,
                json.dumps(data).encode(),
                {"Content-Type": "application/json"},
            )
        ) as r:
            return json.load(r)

    def test_health_does_not_unlock_desk(self):
        with patch("server.password", "test-only"):
            with u.urlopen(self.root + "/healthz") as response:
                self.assertEqual(json.load(response), {"status": "ok"})
            with self.assertRaises(err.HTTPError) as ex:
                u.urlopen(self.root + "/api/list")
            ex.exception.close()
            self.assertEqual(ex.exception.code, 401)

    def test_eval_off(self):
        with patch("server.enabled", False), self.assertRaises(err.HTTPError) as ex:
            self.post("/api/eval/conversations", {})
        ex.exception.close()
        self.assertEqual(ex.exception.code, 404)

    def test_live_desk_cannot_simulate(self):
        with patch("server.key", "live-test"):
            c = s.create(
                dict(
                    awb="REVIEW",
                    brand="test",
                    customer={},
                    address={"city": "Delhi"},
                    reason_code="ADDRESS_ISSUE",
                ),
                "live-test",
            )
            with self.assertRaises(err.HTTPError) as ex:
                self.post(
                    "/api/conversations/" + c["id"] + "/messages", {"text": "yes"}
                )
            ex.exception.close()
            self.assertEqual(ex.exception.code, 403)
            with self.assertRaises(err.HTTPError) as ex:
                self.post("/api/demo", {"scenario": "missed"})
            ex.exception.close()
            self.assertEqual(ex.exception.code, 403)

    def test_customer_link_and_filtering(self):
        c = s.demo_case("missed")
        with self.assertRaises(err.HTTPError) as ex:
            u.urlopen(self.root + "/chat/" + c["id"])
        ex.exception.close()
        self.assertEqual(ex.exception.code, 404)
        with u.urlopen(self.root + "/chat/" + c["chat_token"] + "/feed") as r:
            self.assertEqual([e[1] for e in json.load(r)], ["agent"])
        with self.assertRaises(err.HTTPError) as ex:
            self.post(
                "/api/eval/conversations/" + c["id"] + "/messages", {"text": "STOP"}
            )
        ex.exception.close()
        self.assertEqual(ex.exception.code, 403)

    def test_browser_revision_protects_proposals_and_allows_stop(self):
        c = s.demo_case("missed")
        path = "/chat/" + c["chat_token"]

        def view():
            with u.urlopen(self.root + path + "/feed?view=chat") as r:
                return json.load(r)

        first = view()
        self.assertNotIn("policy", first)
        self.assertTrue(all(w != "system" for _, w, _ in first["messages"]))
        self.post(
            path + "/messages",
            {"text": "Please return it", "revision": first["revision"]},
        )
        self.assertEqual(view()["pending"], "rto")
        with self.assertRaises(err.HTTPError) as ex:
            self.post(
                path + "/messages", {"text": "Yes", "revision": first["revision"]}
            )
        ex.exception.close()
        self.assertEqual(ex.exception.code, 409)
        self.assertEqual(view()["pending"], "rto")
        self.post(path + "/messages", {"text": "STOP", "revision": first["revision"]})
        self.assertEqual(view()["state"], "blocked")

    def test_customer_security_headers_and_script(self):
        import re

        c = s.demo_case("missed")
        nonces = set()
        for _ in range(2):
            with u.urlopen(self.root + "/chat/" + c["chat_token"]) as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
                self.assertEqual(response.headers["X-Frame-Options"], "DENY")
                policy = response.headers["Content-Security-Policy"]
                self.assertIn("frame-ancestors 'none'", policy)
                nonce = re.search(
                    r'<script nonce="([a-f0-9]+)">', response.read().decode()
                )[1]
                self.assertIn("'nonce-" + nonce + "'", policy)
                nonces.add(nonce)
        self.assertEqual(len(nonces), 2)

    def test_cross_site_browser_write_refused(self):
        c = s.demo_case("missed")
        req = u.Request(
            self.root + "/chat/" + c["chat_token"] + "/messages",
            json.dumps({"text": "tomorrow morning"}).encode(),
            {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
        )
        with self.assertRaises(err.HTTPError) as ex:
            u.urlopen(req)
        ex.exception.close()
        self.assertEqual(ex.exception.code, 403)
        self.assertEqual(s.read("id=?", (c["id"],))[0], c)

    def test_tenant_rate_state_and_transport_headers(self):
        marker = "test-only-transport"
        with patch("tms.u.urlopen") as remote, patch("tms.next_start", {}) as budget:
            remote.return_value.__enter__.return_value.read.return_value = b"{}"
            tms.request(marker, "ndr")
            req = remote.call_args.args[0]
            self.assertEqual(req.get_header("Authorization"), "Bearer " + marker)
            self.assertNotIn("Authorization", req.headers)
            self.assertEqual(len(budget), 1)
            self.assertNotIn(marker, budget)

    def test_private_chat_excluded_from_request_logs(self):
        import contextlib, io

        c = s.demo_case("missed")
        out = io.StringIO()
        with contextlib.redirect_stderr(out), contextlib.redirect_stdout(out):
            self.post(
                "/chat/" + c["chat_token"] + "/messages",
                {"text": "Flat 14, Iris Lane, 400021"},
            )
        for private in ("Iris Lane", "400021", c["chat_token"]):
            self.assertNotIn(private, out.getvalue())

    def test_tms_webhook_direct_envelope_secret_and_idempotency(self):
        sample = {
            "ndr_id": "NDR-WH-1",
            "awb": "WH10001",
            "brand": "Wakefit",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "attempt_no": 1,
            "address": {"city": "Bengaluru"},
            "customer": {"preferred_language": "en"},
        }
        with patch("server.webhook_secret", "wh-secret-42"):
            with self.assertRaises(err.HTTPError) as ex:
                self.post("/api/webhooks/tms", sample)
            ex.exception.close()
            self.assertEqual(ex.exception.code, 401)

            req = u.Request(
                self.root + "/api/webhooks/tms",
                json.dumps({"event": "ndr.created", "data": sample}).encode(),
                {
                    "Content-Type": "application/json",
                    "X-Webhook-Secret": "wh-secret-42",
                },
            )
            with u.urlopen(req) as res:
                first = json.load(res)
            self.assertTrue(first["received"])
            self.assertEqual(first["state"], "waiting")

            # Duplicate delivery with ?token= query auth stays idempotent
            req2 = u.Request(
                self.root + "/api/webhooks/tms?token=wh-secret-42",
                json.dumps(sample).encode(),
                {"Content-Type": "application/json"},
            )
            with u.urlopen(req2) as res:
                second = json.load(res)
            self.assertEqual(second["conversation_id"], first["conversation_id"])

            # Non-NDR events are acknowledged cleanly as ignored
            req3 = u.Request(
                self.root + "/api/webhooks/tms",
                json.dumps({"event": "shipment.delivered", "data": {}}).encode(),
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer wh-secret-42",
                },
            )
            with u.urlopen(req3) as res:
                ignored = json.load(res)
            self.assertTrue(ignored["ignored"])

            # Malformed NDR payload returns 400
            req4 = u.Request(
                self.root + "/api/webhooks/tms",
                json.dumps({"awb": "BAD", "brand": "X"}).encode(),
                {
                    "Content-Type": "application/json",
                    "X-Webhook-Secret": "wh-secret-42",
                },
            )
            with self.assertRaises(err.HTTPError) as ex:
                u.urlopen(req4)
            ex.exception.close()
            self.assertEqual(ex.exception.code, 400)

    def test_register_webhook_posts_url(self):
        fetch = MagicMock(return_value={"ok": True})
        out = tms.register_webhook("k", "https://example.test/api/webhooks/tms", fetch)
        self.assertEqual(out, {"ok": True})
        fetch.assert_called_once_with(
            "k", "webhooks", {"url": "https://example.test/api/webhooks/tms"}
        )
