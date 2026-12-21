"""Reproducible CPU and queue timings. No API calls, files or customer messages saved."""

import os
import statistics
import time


def measure(fn, rounds=17):
    fn()
    elapsed = []
    for _ in range(rounds):
        start = time.perf_counter_ns()
        fn()
        elapsed.append((time.perf_counter_ns() - start) / 1e6)
    return statistics.median(elapsed)


def main():
    os.environ.update(DB=":memory:", TMS_KEY="", ENABLE_EVAL="0")
    import agent
    import server

    messages = [
        "yes",
        "Tomorrow morning works for me",
        "சரி",
        "मुझे कल शाम चाहिए",
        "haan, parso dopahar",
        "Apartment 18, Street 4, near Big Bazaar, 110001",
        "I prefer to pay via UPI",
        "don't cancel it",
        "please stop",
        "help",
    ] * 10

    def predict():
        for t in messages:
            agent.predict(t, server.model)

    def play():
        for t in messages:
            c = agent.start(event)
            agent.turn(c, t, server.model, lambda *_: True)

    event = dict(
        awb="TEST",
        brand="Pilot",
        customer={},
        address=dict(city="Delhi"),
        reason_code="CUSTOMER_NOT_REACHABLE",
    )
    print(f"Lookup median per message {measure(predict) * 10:.2f} us")
    print(f"Start plus turn median per message {measure(play) * 10:.2f} us")
    for i in range(2000):
        server.create(dict(event, awb=f"TEST{i:04d}"), "")
    print(
        f"2000 rows, first page median {measure(lambda: server.desk('page=1')):.3f} ms"
    )
    print(
        f"2000 rows, filtered median {measure(lambda: server.desk('q=test11&state=waiting')):.3f} ms"
    )


if __name__ == "__main__":
    main()
