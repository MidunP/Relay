"""Repeated NDRs, old links, write recovery, and account isolation."""

import os
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

os.environ.update(DB=":memory:", TMS_KEY="", ENABLE_EVAL="1", OPS_PASSWORD="")
import server as s


class Attempts(unittest.TestCase):
    def setUp(self):
        self.key = self.id()
        self.a = dict(
            awb="SHIP",
            ndr_id="first",
            attempt_no=1,
            attempted_at="2027-01-01T00:00:00Z",
            reason_code="CUSTOMER_NOT_REACHABLE",
            customer={"phone": "9000000001"},
            brand="Test",
            address={"city": "Delhi"},
        )
        self.b = dict(
            self.a,
            ndr_id="second",
            attempt_no=2,
            attempted_at="2027-01-02T00:00:00Z",
            reason_code="ADDRESS_ISSUE",
        )
        self.first = s.create(self.a, self.key, evaluation=True)

    def new(self):
        return s.create(self.b, self.key, evaluation=True)

    def test_duplicate_replay_and_stale_order(self):
        self.first.update(
            state="resolved", action="reattempt", payload={"slot": "morning"}
        )
        s.save(self.first)
        second = self.new()
        self.assertNotEqual(self.first["id"], second["id"])
        self.assertNotEqual(self.first["chat_token"], second["chat_token"])
        self.assertNotIn("payload", second)
        self.assertEqual(second["topic"], "address_update")
        self.assertEqual(s.create(self.a, self.key)["id"], second["id"])
        self.assertEqual(self.new()["id"], second["id"])
        self.assertEqual(s.previous_attempts(second)[0]["state"], "resolved")
        self.assertFalse(s.read("id=?", (self.first["id"],)))
        with self.assertRaises(IndexError):
            s.conversation_lock(self.first["id"])
        self.assertEqual(
            s.db.execute(
                "select count(*) from queue where scope=?", (s.scope(self.key),)
            ).fetchone()[0],
            1,
        )

    def test_parallel_event_delivery(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(lambda _: self.new()["id"], range(40)))
        self.assertEqual(len(set(ids)), 1)
        self.assertEqual(len(s.previous_attempts(self.new())), 1)

    def test_closed_ambiguity_routes_to_desk(self):
        self.first.update(
            state="review",
            action="prepaid",
            retry={"attempts": 0, "due": 0},
            payload={"mode": "prepaid"},
        )
        s.save(self.first)
        c = self.new()
        self.assertEqual(c["state"], "ops")
        self.assertFalse(any(e[1] == "agent" for e in c["events"]))
        with patch("server.request") as req:
            s.recover(self.first["id"])
            req.assert_not_called()
        self.assertTrue(s.previous_attempts(c)[0]["unverified"])

    def test_changed_phone_requires_review(self):
        self.b["customer"] = {"phone": "9000000002"}
        self.assertEqual(self.new()["state"], "ops")

    def test_stop_survives_new_attempt(self):
        with patch("server.request", return_value={}):
            s.turn(self.first, "STOP", s.model, s.adapter(self.first))
            s.save(self.first)
        self.assertEqual(self.new()["state"], "blocked")
        self.assertEqual(s.create(self.b, "other-" + self.key)["state"], "waiting")

    def test_rollback(self):
        with patch(
            "server.store_record", side_effect=sqlite3.OperationalError("simulation")
        ):
            with self.assertRaises(sqlite3.OperationalError):
                self.new()
        self.assertEqual(s.read("id=?", (self.first["id"],))[0]["id"], self.first["id"])
        self.assertEqual(s.previous_attempts(self.first), [])
        self.assertEqual(
            s.db.execute(
                "select count(*) from queue where id=?", (self.first["id"],)
            ).fetchone()[0],
            1,
        )

    def test_evaluator_selects_latest(self):
        with patch("server.request", return_value={"data": [self.a, self.b, self.a]}):
            current = s.evaluation_start(self.key, "SHIP")
        self.assertEqual(current["incident"]["ndr_id"], "second")
        self.assertEqual(current["state"], "waiting")

    def test_old_confirmation_cannot_target_new_incident(self):
        s.turn(self.first, "please cancel", s.model, lambda *_: None)
        self.assertIsNotNone(self.first["pending"])
        s.save(self.first)
        c = self.new()
        calls = []
        s.turn(c, "yes", s.model, lambda *args: calls.append(args))
        self.assertFalse(calls)
        self.assertIsNone(c["pending"])

    def test_order_not_proven(self):
        for b in (
            dict(self.b, attempt_no=1),
            dict(self.b, attempted_at="2025-12-30T00:00:00Z"),
            dict(self.b, ndr_id="first"),
        ):
            self.assertEqual(s.create(b, self.key)["id"], self.first["id"])
