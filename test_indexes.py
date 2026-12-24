"""Differential and invariant tests. No external data or TMS access."""

import json
import random
import sqlite3
import string
import unittest
from pathlib import Path

import agent
import queue_store


class Search(unittest.TestCase):
    def test_identical_cosine_results(self):
        rows = json.loads(Path("model.json").read_text())
        indexed = agent.IntentIndex(rows)
        linear = dict(enumerate(rows))
        rng = random.Random(916)
        inputs = ["", " ", "x", "शाम", "நாளை", "🥭", "nothing here", "1" * 1500]
        for grams, _, _ in rows:
            inputs.append(" ".join(rng.sample(grams, min(7, len(grams)))))
        for _ in range(750):
            inputs.append(
                "".join(
                    rng.choices(
                        string.ascii_letters + " 0123456789कக", k=rng.randrange(3, 99)
                    )
                )
            )
        for text in inputs:
            self.assertEqual(agent.predict(text, indexed), agent.predict(text, linear))

    def test_tie_and_empty_model(self):
        for rows in [
            [],
            [([], "unknown", "hi")],
            [(["abc"], "rto", "hi"), (["abc"], "prepaid", "en")],
        ]:
            for t in ["abc", "xyz", ""]:
                self.assertEqual(
                    agent.predict(t, agent.IntentIndex(rows)),
                    agent.predict(t, dict(enumerate(rows))),
                )


class Queue(unittest.TestCase):
    def test_backfill_metrics_and_rollback(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE chats(id PRIMARY KEY,scope,awb,data)")

        def record(i, tenant="a"):
            return dict(
                id=str(i),
                scope=tenant,
                awb="ORDER" + str(i),
                brand="Brand",
                state="resolved",
                action="rto" if i % 2 else "reattempt",
                events=[
                    [0, "agent", "hello"],
                    [i * 60, "system", "Acknowledged"],
                    [30000, "customer", "private"],
                ],
            )

        for n in range(1, 102):
            c = record(n, "b" if n == 101 else "a")
            db.execute(
                "INSERT INTO chats VALUES(?,?,?,?)",
                (c["id"], c["scope"], c["awb"], json.dumps(c)),
            )
        queue_store.setup(db)
        queue_store.setup(db)

        def page(term=""):
            return queue_store.page(db, "a", term, "resolved", 1)

        self.assertEqual(
            page()["metrics"], dict(contacts=100, resolved=100, rescued=50, median=50.5)
        )
        self.assertEqual(page("order99")["total"], 1)
        self.assertEqual(len(page()["items"]), 50)
        self.assertNotIn("private", json.dumps(page()))
        updated = record(1)
        updated.update(state="waiting")
        queue_store.update(db, updated)
        self.assertEqual(page()["metrics"]["median"], 51)
        self.assertEqual(
            db.execute("SELECT reminder FROM queue WHERE id='1'").fetchone()[0], 1800
        )
        db.rollback()
        self.assertEqual(page()["total"], 100)

    def test_priority_and_recency_sorting(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE chats(id PRIMARY KEY,scope,awb,data)")
        queue_store.setup(db)
        for cid, state, ts in [
            ("r1", "resolved", 100),
            ("w1", "waiting", 200),
            ("o1", "ops", 150),
            ("h1", "human", 300),
        ]:
            rec = dict(
                id=cid,
                scope="t",
                awb=cid.upper(),
                brand="Brand",
                state=state,
                events=[[ts, "agent", "hi"]],
            )
            queue_store.update(db, rec)
        prio = [x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority")["items"]]
        self.assertEqual(prio, ["o1", "h1", "w1", "r1"])
        recent = [x["id"] for x in queue_store.page(db, "t", "", "", 1, "recent")["items"]]
        self.assertEqual(recent, ["h1", "w1", "o1", "r1"])
        oldest = [x["id"] for x in queue_store.page(db, "t", "", "", 1, "oldest")["items"]]
        self.assertEqual(oldest, ["r1", "w1", "o1", "h1"])

    def test_global_buckets_filtering_and_oldest_waiting(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE chats(id PRIMARY KEY,scope,awb,data)")
        queue_store.setup(db)
        rows = [
            ("o1", "ops", None, "Mumbai", 2, 500),
            ("w_old", "waiting", None, "Delhi", 1, 100),
            ("w_new", "waiting", None, "Pune", 1, 400),
            ("a1", "active", None, "Chennai", 1, 350),
            ("res1", "resolved", "reattempt", "Bengaluru", 1, 300),
            ("rto1", "resolved", "rto", "Jaipur", 1, 250),
            ("blk1", "blocked", "opt_out", "Surat", 1, 200),
        ]
        for cid, state, action, city, attempt, ts in rows:
            rec = dict(
                id=cid,
                scope="t",
                awb=cid.upper(),
                brand="Brand",
                state=state,
                city=city,
                incident={"attempt": attempt},
                events=[[ts, "agent", "hi"]],
            )
            if action:
                rec["action"] = action
            queue_store.update(db, rec)

        first = queue_store.page(db, "t", "", "", 1, "priority")
        self.assertEqual(
            first["buckets"],
            {"all": 7, "needs": 1, "waiting": 2, "in_chat": 1, "rescued": 1, "closed": 2},
        )
        # Needs you first, then oldest waiting before newer waiting
        ids = [x["id"] for x in first["items"]]
        self.assertEqual(ids[:4], ["o1", "w_old", "w_new", "a1"])
        self.assertEqual(first["items"][0]["city"], "Mumbai")
        self.assertEqual(first["items"][0]["attempt"], 2)

        # Bucket filters cover all rows cleanly
        self.assertEqual(
            [x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority", "needs")["items"]],
            ["o1"],
        )
        self.assertEqual(
            [x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority", "waiting")["items"]],
            ["w_old", "w_new"],
        )
        self.assertEqual(
            [x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority", "in_chat")["items"]],
            ["a1"],
        )
        self.assertEqual(
            [x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority", "rescued")["items"]],
            ["res1"],
        )
        self.assertEqual(
            set(x["id"] for x in queue_store.page(db, "t", "", "", 1, "priority", "closed")["items"]),
            {"rto1", "blk1"},
        )
        # City search works via searchable column
        self.assertEqual(
            [x["id"] for x in queue_store.page(db, "t", "bengaluru", "", 1)["items"]],
            ["res1"],
        )
