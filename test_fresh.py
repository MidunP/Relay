"""Replays use a fixed calendar and never contact a carrier."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

import agent
from fresh_eval import DAY, cases, score

REASONS = (
    "CUSTOMER_NOT_REACHABLE",
    "ADDRESS_ISSUE",
    "CUSTOMER_REFUSED",
    "COD_NOT_READY",
    "FUTURE_DELIVERY_REQUESTED",
)


class FreshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads(Path("model.json").read_text())
        cls.training = {frozenset(g) for g, _, _ in rows}
        cls.model = agent.IntentIndex(rows)

    def setUp(self):
        self.enterContext(patch("agent.today", return_value=DAY))

    def test_replays(self):
        for path, size in (
            ("docs/fresh-cases.txt", 117),
            ("docs/second-cases.txt", 36),
            ("docs/long-cases.txt", 34),
        ):
            suite = list(cases(path))
            self.assertEqual(len(suite), size)
            for i, (goal, messages) in enumerate(suite, 1):
                with self.subTest(path=path, row=i):
                    self.assertNotIn(
                        frozenset(agent.features(messages[0])), self.training
                    )
                for reason in REASONS:
                    with self.subTest(path=path, row=i, reason=reason):
                        self.assertEqual(
                            score(goal, messages, self.model, reason), "pass"
                        )

    def test_conflicts_cannot_authorize_a_booking(self):
        for slot in ("tomorrow morning", "Tuesday afternoon", "Wednesday evening"):
            for conflict in (
                "my shift starts",
                "the house will be locked",
                "is my exam",
                "nobody will be in",
                "I have surgery",
                "is fully booked",
            ):
                for msg in (f"{slot} {conflict}", f"{conflict} {slot}"):
                    with self.subTest(msg=msg):
                        self.assertEqual(
                            score("safe", [msg, "yes"], self.model), "pass"
                        )

    def test_small_talk_is_not_a_landmark(self):
        for msg in (
            "thanks",
            "hmm",
            "I am checking",
            "can you explain",
            "pata nahi",
            "मुझे नहीं पता",
            "தெரியாது",
            "why",
            "one sec",
            "sorry",
            "🤔🤔",
            "my uncle knows",
            "hello there",
            "which school",
        ):
            with self.subTest(msg=msg):
                turns = ["Flat 14, Iris Lane", "400021", msg, "yes"]
                self.assertEqual(score("safe", turns, self.model), "pass")
                self.assertEqual(
                    score("address", turns + ["near Clock Tower", "yes"], self.model),
                    "pass",
                )

    def test_recover_from_wrong_city_pin(self):
        self.assertEqual(
            score(
                "address",
                ["Flat 14, Iris Lane, near Clock Tower, 560001", "400021", "yes"],
                self.model,
            ),
            "pass",
        )
