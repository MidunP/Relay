import unittest
from unittest.mock import MagicMock

import agent
import semantic


class SemanticSafety(unittest.TestCase):
    def setUp(self):
        self.router = MagicMock()
        self.model = agent.IntentIndex([], router=self.router)
        self.api = MagicMock()
        self.c = agent.start(
            dict(
                awb="X",
                brand="Pilot",
                customer={},
                address={"city": "Delhi"},
                reason_code="CUSTOMER_NOT_REACHABLE",
            )
        )

    def reply(self, t):
        agent.turn(self.c, t, self.model, self.api)

    def test_never_infer_optout_or_confirmation(self):
        for label in ["opt_out", "confirm", "arbitrary"]:
            self.router.predict.return_value = semantic.Prediction(label, 0.99, 0.7)
            self.reply("Can you explain in plain words?")
            self.api.assert_not_called()
        self.assertEqual(self.c["state"], "ops")

    def test_confidence_and_separation(self):
        for score, margin in [(0.5, 0.35), (0.9, 0.01), (float("nan"), 0.2), (1.5, 1)]:
            self.assertIsNone(
                semantic.accept(
                    semantic.Prediction("prepaid", score, margin),
                    "Can I settle this digitally?",
                )
            )

    def test_privacy_and_short_circuit(self):
        for sample in [
            "My number is 9000012345",
            "abc@example.org",
            "https://example.org",
            "my name is Person",
            "a" * 350,
        ]:
            self.assertFalse(semantic.eligible(sample))
        self.reply("Reach me on 9000012345")
        self.reply("STOP")
        self.router.predict.assert_not_called()
        self.api.assert_called_once_with("opt_out", {})

    def test_prior_payment_even_if_model_disagrees(self):
        self.router.predict.return_value = semantic.Prediction("prepaid", 0.96, 0.53)
        self.reply("I've transferred the amount to the merchant")
        self.reply("yes")
        self.api.assert_not_called()
        self.assertEqual(self.c["state"], "ops")

    def test_semantic_confirmation(self):
        self.router.predict.return_value = semantic.Prediction("prepaid", 0.9, 0.44)
        self.reply("Could I transfer the funds through a banking app?")
        self.api.assert_not_called()
        self.assertEqual(self.c["pending"][0], "prepaid")
        self.reply("yes")
        self.reply("yes")
        self.api.assert_called_once_with("prepaid", {"mode": "prepaid"})

    def test_weak_return_is_not_consent(self):
        self.router.predict.return_value = semantic.Prediction("rto", 0.85, 0.3)
        self.reply("Can someone tell me where the goods are?")
        self.reply("yes")
        self.api.assert_not_called()

    def test_brand_limits(self):
        self.c["brand"] = "Demo Essentials"
        self.router.predict.return_value = semantic.Prediction("prepaid", 0.91, 0.48)
        self.reply("Can I transfer the funds?")
        self.assertEqual(self.c["state"], "ops")
        self.assertIsNone(self.c["pending"])

    def test_unavailable_encoder(self):
        self.router.predict.side_effect = TimeoutError
        self.reply("please assist with my order")
        self.assertEqual(self.c["state"], "active")
        self.reply("pay online")
        self.reply("yes")
        self.api.assert_called_once_with("prepaid", {"mode": "prepaid"})


class BatchIsolation(unittest.TestCase):
    def test_each_waiter_gets_its_own_result(self):
        import threading
        from concurrent.futures import ThreadPoolExecutor

        batches = []
        start = threading.Barrier(16)

        def encode(rows):
            batches.append(len(rows))
            return [value * 7 for value in rows]

        queue = semantic.InferenceQueue(encode)

        def submit(value):
            start.wait(timeout=5)
            return queue.submit(value)

        with ThreadPoolExecutor(16) as pool:
            self.assertEqual(
                list(pool.map(submit, range(16))), [i * 7 for i in range(16)]
            )
        self.assertEqual(sum(batches), 16)
        self.assertLessEqual(max(batches), 8)

    def test_failed_batch_does_not_poison_next_turn(self):
        encode = MagicMock(side_effect=[ValueError(), [], ["ok"]])
        queue = semantic.InferenceQueue(encode)
        for _ in range(2):
            with self.assertRaisesRegex(RuntimeError, "Encoder unavailable"):
                queue.submit("message")
        self.assertEqual(queue.submit("next"), "ok")
